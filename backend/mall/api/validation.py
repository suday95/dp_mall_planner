"""Trust boundary: turn raw JSON into domain objects or raise ApiError(400) naming the first bad path."""
from mall.api.errors import ApiError
from mall.sim.model import Event, ItemParams, Line

EVENT_TYPES = ("walk_in", "online")


def bad(path, msg):
    return ApiError(400, "invalid_payload", f"{path}: {msg}")


def _int(v, path, minimum=None):
    if isinstance(v, bool) or not isinstance(v, int):
        raise bad(path, "must be an integer")
    if minimum is not None and v < minimum:
        raise bad(path, f"must be >= {minimum}")
    return v


def _str(v, path, max_len=None, non_empty=False):
    if not isinstance(v, str) or (non_empty and not v):
        raise bad(path, "must be a non-empty string" if non_empty else "must be a string")
    if max_len and len(v) > max_len:
        raise bad(path, f"longer than {max_len} characters")
    return v


def parse_items(raw) -> dict[str, ItemParams]:
    if not isinstance(raw, list) or not raw:
        raise bad("items", "must be a non-empty list")
    items = {}
    for k, it in enumerate(raw):
        p = f"items[{k}]"
        if not isinstance(it, dict):
            raise bad(p, "must be an object")
        item_id = _str(it.get("item_id"), f"{p}.item_id", 32, non_empty=True)
        if item_id in items:
            raise bad(f"{p}.item_id", f"duplicate item_id {item_id!r}")
        items[item_id] = ItemParams(
            item_id, _str(it.get("name"), f"{p}.name")[:200], _str(it.get("category"), f"{p}.category")[:100],
            _int(it.get("unit_price_paise"), f"{p}.unit_price_paise", 1),
            _int(it.get("initial_shelf_qty"), f"{p}.initial_shelf_qty", 1),
            _int(it.get("refill_cost_per_unit_paise"), f"{p}.refill_cost_per_unit_paise", 1),
            _int(it.get("online_pull_cost_per_unit_paise"), f"{p}.online_pull_cost_per_unit_paise", 1))
    return items


def parse_event(e, items, path="event") -> Event:
    if not isinstance(e, dict):
        raise bad(path, "must be an object")
    typ = e.get("type")
    if typ not in EVENT_TYPES:
        raise bad(f"{path}.type", "must be 'walk_in' or 'online'")
    raw_lines = e.get("lines")
    if not isinstance(raw_lines, list) or not 1 <= len(raw_lines) <= len(items):
        raise bad(f"{path}.lines", "must be a non-empty list of at most one line per item")
    lines, seen = [], set()
    for j, ln in enumerate(raw_lines):
        lp = f"{path}.lines[{j}]"
        if not isinstance(ln, dict):
            raise bad(lp, "must be an object")
        item_id = ln.get("item_id")
        if item_id not in items:
            raise bad(f"{lp}.item_id", f"{item_id!r} not in items")
        if item_id in seen:
            raise bad(f"{lp}.item_id", f"{item_id!r} repeated in one event")
        seen.add(item_id)
        lines.append(Line(item_id, _int(ln.get("qty"), f"{lp}.qty", 1)))
    return Event(_int(e.get("seq"), f"{path}.seq", 1), _int(e.get("ts"), f"{path}.ts", 0), typ,
                 _str(e.get("order_id"), f"{path}.order_id", 64), tuple(lines))


def parse_load(body, max_events) -> tuple[str, dict[str, ItemParams], list[Event]]:
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "body must be a JSON object")
    day_id = _str(body.get("day_id"), "day_id", 64, non_empty=True)
    items = parse_items(body.get("items"))
    raw = body.get("events")
    if not isinstance(raw, list) or not 1 <= len(raw) <= max_events:
        raise bad("events", f"must be a list of 1..{max_events} events")
    events = []
    for i, e in enumerate(raw):
        ev = parse_event(e, items, f"events[{i}]")
        if ev.seq != i + 1:
            raise bad(f"events[{i}].seq", f"expected {i + 1} (seq must be contiguous from 1)")
        events.append(ev)
    return day_id, items, events


def query_int(params, name, default, lo, hi):
    raw = params.get(name)
    if raw is None:
        return default
    try:
        v = int(raw)
    except ValueError:
        raise bad(name, "must be an integer") from None
    if not lo <= v <= hi:
        raise bad(name, f"must be in {lo}..{hi}")
    return v
