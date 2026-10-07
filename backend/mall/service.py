"""Async use-cases and THE one in-memory day. Memory is authoritative during a run; Postgres is the durable
checkpoint/history store. The shelf mirror changes only inside DaySession.process (no await), single worker."""
import asyncio
import logging

from asgiref.sync import sync_to_async
from django.conf import settings

from mall import summary
from mall.api.errors import ApiError
from mall.api.validation import parse_event, parse_load
from mall.session import DaySession
from mall.store import repo

log = logging.getLogger(__name__)
db = lambda fn: sync_to_async(fn, thread_sensitive=True)  # noqa: E731  one DB thread -> one connection

_current: DaySession | None = None
_day_item_pks: dict = {}
_lifecycle = asyncio.Lock()  # held by every flush and by load while it swaps/deletes


def reset() -> None:  # tests only
    global _current, _day_item_pks
    _current, _day_item_pks = None, {}


async def health() -> dict:
    try:
        await db(repo.ping)()
    except Exception as e:
        raise ApiError(503, "db_unavailable", str(e)) from None
    return {"status": "ok"}


async def load_day(body) -> dict:
    global _current, _day_item_pks
    day_id, items, events = parse_load(body, settings.MAX_EVENTS)  # 400 before touching current state
    async with _lifecycle:
        _current = None  # discard the previous day (dashboard shows idle while planning)
    session = await asyncio.to_thread(  # CPU-heavy, no DB access inside
        DaySession.prepare, day_id, items, events, settings.MALL_POLICY, dp_max_cells=settings.DP_MAX_CELLS,
        series_points=settings.SERIES_POINTS, ring_size=settings.RING_SIZE)
    async with _lifecycle:
        _day_item_pks = await db(repo.create_day)(day_id, list(items.values()), session.meta())
        _current = session  # publish only when fully ready
    log.info("loaded %s: %d events, policy %s, plan %d ms", day_id, len(events), session.policy.name, session.plan_ms)
    return {"day_id": day_id, "status": "ready", "event_count": len(events), "plan_ms": session.plan_ms,
            "policy": session.policy.name}


async def process_event(raw) -> dict:
    s = _current
    if s is None:
        raise ApiError(409, "no_day_loaded", "load a day first")
    if s.status == "finished":
        raise ApiError(409, "day_finished", f"day {s.day_id} already finished")
    if not isinstance(raw, dict):
        raise ApiError(400, "invalid_json", "body must be a JSON object")
    seq = raw.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int):
        raise ApiError(400, "invalid_payload", "event.seq: must be an integer")
    if seq != s.last_seq + 1:
        raise ApiError(409, "out_of_order", f"expected seq {s.last_seq + 1}", expected=s.last_seq + 1)
    response = s.process(parse_event(raw, s.items))
    if s.status == "finished" or len(s.buf_events) >= settings.LEDGER_BATCH:
        await _flush(s)
    return response


async def _flush(s: DaySession) -> None:
    """Persist buffered ledger rows + checkpoint in one transaction. Never raises into the event request."""
    async with _lifecycle:
        if s is not _current:
            return
        events, lines = s.take_buffer()  # snapshot taken in the same sync section as the swap
        snap = s.snapshot()
        series = s.series() if s.status == "finished" else None
        try:
            await db(repo.flush_batch)(s.day_id, events, lines, snap, _day_item_pks, series)
        except Exception:
            log.exception("ledger flush failed for %s; rows kept for retry", s.day_id)
            s.restore_buffer(events, lines)


def _is_current(day_id) -> DaySession | None:
    s = _current
    return s if s is not None and day_id in ("current", s.day_id) else None


async def get_summary(day_id) -> dict:
    if (s := _is_current(day_id)) is not None:
        return s.snapshot()
    if day_id == "current":
        return summary.idle_summary()
    row = await db(repo.load_day)(day_id)
    if row is None:
        raise ApiError(404, "not_found", f"unknown day {day_id!r}")
    d, items = row
    items = [{"item_id": i["item_id"], "name": i["item__name"], "category": i["item__category"],
              "initial_shelf_qty": i["initial_shelf_qty"], **{k: i[k] for k in repo.DayItem.STATS}} for i in items]
    totals = {k: d[k] for k in summary.TOTAL_KEYS}
    return summary.build_summary(d["day_id"], d["status"], d["events_processed"], d["events_total"], totals,
                                 d["baseline_shelf_first_cost"], d["baseline_inventory_only_cost"], items)


async def list_days() -> list:
    return [summary.history_row(*r) for r in await db(repo.list_finished_days)()]


def _shape(rows) -> list:
    return [summary.ledger_event(*ev, [summary.ledger_line(*ln) for ln in lines]) for ev, lines in rows]


async def get_events(day_id, after_seq, limit, tail) -> list:
    s = _is_current(day_id)
    if s is not None and tail is not None:
        return s.tail(tail)
    if s is not None:
        await _flush(s)  # make the DB complete before reading it
        day_id = s.day_id
    elif day_id == "current":
        return []
    elif not await db(repo.load_day)(day_id):
        raise ApiError(404, "not_found", f"unknown day {day_id!r}")
    if tail is not None:
        return _shape(await db(repo.get_events_tail)(day_id, tail))
    return _shape(await db(repo.get_events_page)(day_id, after_seq, limit))


async def get_series(day_id) -> dict:
    if (s := _is_current(day_id)) is not None:
        return s.series()
    if day_id == "current":
        return summary.build_series("", 1, [], [], [], [])
    ser = await db(repo.get_series)(day_id)
    if ser is None:
        raise ApiError(404, "not_found", f"unknown day {day_id!r}")
    if not ser:  # day never finished: no stored series
        return summary.build_series(day_id, 1, [], [], [], [])
    return {**ser, "day_id": day_id}
