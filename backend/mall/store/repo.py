"""The only code that touches Postgres. Plain sync functions (so transactions work); service.py calls them through
sync_to_async(thread_sensitive=True). Returns plain dicts/tuples, never API-shaped JSON."""
from django.db import connection, transaction
from django.db.models.functions import Coalesce, Now
from django.utils import timezone

from mall.store.models import DAY_TOTALS, Day, DayItem, Event, EventLine, Item

ITEM_STATS = DayItem.STATS[1:]  # shelf_qty handled separately


def ping() -> None:
    with connection.cursor() as c:
        c.execute("SELECT 1")


@transaction.atomic
def create_day(day_id: str, items, meta: dict) -> dict[str, int]:
    """Replace any stored data for day_id, upsert the item catalog, insert day + day_item rows.
    Returns {item_id: day_item.pk} for later checkpoints."""
    with connection.cursor() as c:  # raw deletes: the ORM cascade collector would load ~200k rows into Python
        c.execute("DELETE FROM event_line WHERE event_id IN (SELECT id FROM event WHERE day_id = %s)", [day_id])
        c.execute("DELETE FROM event WHERE day_id = %s", [day_id])
        c.execute("DELETE FROM day_item WHERE day_id = %s", [day_id])
        c.execute("DELETE FROM day WHERE day_id = %s", [day_id])
    now = timezone.now()
    Item.objects.bulk_create([Item(item_id=p.item_id, name=p.name, category=p.category, updated_at=now) for p in items],
                             update_conflicts=True, unique_fields=["item_id"], update_fields=["name", "category", "updated_at"])
    Day.objects.create(day_id=day_id, status="ready", **meta)
    rows = DayItem.objects.bulk_create([
        DayItem(day_id=day_id, item_id=p.item_id, unit_price_paise=p.price, initial_shelf_qty=p.cap,
                refill_cost_per_unit_paise=p.refill_unit, online_pull_cost_per_unit_paise=p.pull_unit, shelf_qty=p.cap)
        for p in items])
    return {r.item_id: r.pk for r in rows}


@transaction.atomic
def flush_batch(day_id: str, events: list, lines: list, snap: dict, day_item_pks: dict, series: dict | None) -> None:
    """One transaction: ledger rows + checkpoint of day totals and per-item stats.
    events: (seq, ts, type, order_id, cost); lines: (seq, line_no, item_id, qty, from_shelf, sold, shelf_after,
    refilled, line_cost); snap: the /summary-shaped snapshot of the session."""
    created = Event.objects.bulk_create([Event(day_id=day_id, seq=s, ts=t, type=ty, order_id=o, cost=c)
                                         for s, t, ty, o, c in events])
    ids = {e.seq: e.pk for e in created}
    EventLine.objects.bulk_create([
        EventLine(event_id=ids[s], line_no=n, item_id=i, qty=q, from_shelf=f, sold=so, shelf_after=sa, refilled=r, line_cost=lc)
        for s, n, i, q, f, so, sa, r, lc in lines], batch_size=5000)
    t, b = snap["totals"], snap["baseline"]
    fields = {k: t[k] for k in DAY_TOTALS}
    fields.update(status=snap["status"], events_processed=snap["events_processed"],
                  baseline_shelf_first_cost=b["shelf_first_cost"], baseline_inventory_only_cost=b["inventory_only_cost"],
                  baseline_total_cost=b["total_cost"], savings_vs_baseline=snap["savings_vs_baseline"],
                  started_at=Coalesce("started_at", Now()))
    if snap["status"] == "finished":
        fields.update(finished_at=Now(), series=series or {})
    Day.objects.filter(pk=day_id).update(**fields)
    DayItem.objects.bulk_update(
        [DayItem(pk=day_item_pks[i["item_id"]], shelf_qty=i["shelf_qty"], **{k: i[k] for k in ITEM_STATS})
         for i in snap["items"]], DayItem.STATS)


def list_finished_days() -> list[tuple]:
    return list(Day.objects.filter(status="finished").order_by("finished_at", "day_id")
                .values_list("day_id", "total_cost", "lost_revenue", "savings_vs_baseline"))


def load_day(day_id: str) -> tuple[dict, list[dict]] | None:
    """Day row + its items (joined with the catalog), or None."""
    day = Day.objects.filter(pk=day_id).values().first()
    if day is None:
        return None
    items = list(DayItem.objects.filter(day_id=day_id).order_by("item_id").values(
        "item_id", "item__name", "item__category", "initial_shelf_qty", *DayItem.STATS))
    return day, items


def _with_lines(events: list) -> list[tuple]:
    by_event = {}
    for row in (EventLine.objects.filter(event_id__in=[e[0] for e in events]).order_by("event_id", "line_no")
                .values_list("event_id", "item_id", "qty", "from_shelf", "sold", "shelf_after", "refilled", "line_cost")):
        by_event.setdefault(row[0], []).append(row[1:])
    return [(e[1:], by_event.get(e[0], [])) for e in events]


EVENT_COLS = ("id", "seq", "ts", "type", "order_id", "cost")


def get_events_page(day_id: str, after_seq: int, limit: int) -> list[tuple]:
    """[(event (seq, ts, type, order_id, cost), [line tuples])], ascending seq. Uses UNIQUE(day_id, seq)."""
    return _with_lines(list(Event.objects.filter(day_id=day_id, seq__gt=after_seq).order_by("seq")
                            .values_list(*EVENT_COLS)[:limit]))


def get_events_tail(day_id: str, n: int) -> list[tuple]:
    return _with_lines(list(Event.objects.filter(day_id=day_id).order_by("-seq").values_list(*EVENT_COLS)[:n]))


def get_series(day_id: str) -> dict | None:
    row = Day.objects.filter(pk=day_id).values_list("series", flat=True).first()
    return row
