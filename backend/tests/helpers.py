"""Tiny random days for tests (deterministic seeds)."""
import random

from mall.sim.model import Event, ItemParams, Line


def random_day(seed, n_items=3, n_events=60, cap_range=(3, 8), max_walk=5, max_online=6):
    rnd = random.Random(seed)
    items = []
    for k in range(n_items):
        refill = rnd.randint(1, 5)
        pull = refill + rnd.randint(1, 5)
        items.append(dict(item_id=f"I{k}", name=f"Item {k}", category="c",
                          unit_price_paise=pull + rnd.randint(1, 30), initial_shelf_qty=rnd.randint(*cap_range),
                          refill_cost_per_unit_paise=refill, online_pull_cost_per_unit_paise=pull))
    events = []
    for seq in range(1, n_events + 1):
        typ = rnd.choice(["walk_in", "online"])
        ids = rnd.sample([i["item_id"] for i in items], rnd.randint(1, n_items))
        top = max_walk if typ == "walk_in" else max_online
        events.append(dict(seq=seq, ts=seq, type=typ, order_id=f"O{seq}",
                           lines=[dict(item_id=i, qty=rnd.randint(1, top)) for i in ids]))
    return items, events


def to_domain(items, events):
    params = {i["item_id"]: ItemParams(i["item_id"], i["name"], i["category"], i["unit_price_paise"],
                                       i["initial_shelf_qty"], i["refill_cost_per_unit_paise"],
                                       i["online_pull_cost_per_unit_paise"]) for i in items}
    evs = [Event(e["seq"], e["ts"], e["type"], e["order_id"],
                 tuple(Line(l["item_id"], l["qty"]) for l in e["lines"])) for e in events]
    return params, evs
