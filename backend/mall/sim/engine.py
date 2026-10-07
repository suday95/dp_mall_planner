"""Shelf-state mirror. Applies events using rules.py only; owns S per item, nothing else."""
from mall.metrics import Metrics
from mall.sim import rules
from mall.sim.model import Event, ItemParams, LineResult


class Simulator:
    def __init__(self, items: dict[str, ItemParams]):
        self.items = items
        self.shelf = {item_id: p.cap for item_id, p in items.items()}

    def apply_event(self, ev: Event, decide=None) -> list[LineResult]:
        """decide(seq, item_id, qty, shelf_qty) -> int is required for online events."""
        results = []
        online = ev.type == "online"
        for line in ev.lines:
            p, S, q = self.items[line.item_id], self.shelf[line.item_id], line.qty
            if online:
                y = rules.coerce_from_shelf(decide(ev.seq, line.item_id, q, S))
                o = rules.online(p, S, q, y)
            else:
                o = rules.walk_in(p, S, q)
            self.shelf[line.item_id] = S2 = int(o.shelf_after)
            results.append(LineResult(
                item_id=line.item_id, qty=q,
                from_shelf=int(o.shelf_units) if online else None,
                sold=None if online else o.units_lost == 0,
                shelf_after=S2, refilled=bool(o.refilled),
                refill_cost=int(o.refill_cost), pull_cost=int(o.pull_cost),
                lost_revenue=int(o.lost_revenue), units_lost=int(o.units_lost),
                units_pulled=int(o.units_pulled), walk_in_revenue=int(o.walk_in_revenue),
                online_revenue=int(o.online_revenue),
            ))
        return results


def simulate_day(items: dict[str, ItemParams], events: list[Event], policy) -> tuple[Metrics, list[int]]:
    """Run a whole day under `policy`. Returns final metrics and cum[k] = total cost after k events (cum[0] = 0)."""
    sim, m = Simulator(items), Metrics(items)
    cum = [0]
    for ev in events:
        for r in sim.apply_event(ev, policy.decide):
            m.record(r)
        cum.append(m.totals.total_cost)
    return m, cum
