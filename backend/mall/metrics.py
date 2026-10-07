"""Aggregation of line results into day totals and per-item stats (plain Python ints, no overflow)."""
from dataclasses import dataclass, fields

from mall.sim.model import LineResult


@dataclass(slots=True)
class Totals:
    refill_cost: int = 0
    refill_count: int = 0
    online_pull_cost: int = 0
    lost_revenue: int = 0
    units_lost: int = 0
    units_pulled_from_inventory: int = 0
    walk_in_revenue_captured: int = 0
    online_revenue: int = 0

    @property
    def total_cost(self) -> int:
        return self.refill_cost + self.online_pull_cost + self.lost_revenue

    @property
    def gross_revenue(self) -> int:
        return self.walk_in_revenue_captured + self.online_revenue

    def as_dict(self) -> dict:
        d = {f.name: getattr(self, f.name) for f in fields(self)}
        d["total_cost"], d["gross_revenue"] = self.total_cost, self.gross_revenue
        return d


@dataclass(slots=True)
class ItemStats:
    refill_count: int = 0
    units_lost: int = 0
    lost_revenue: int = 0
    units_pulled: int = 0
    pull_cost: int = 0
    refill_cost: int = 0

    def as_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}


class Metrics:
    def __init__(self, item_ids):
        self.totals = Totals()
        self.items = {i: ItemStats() for i in item_ids}

    def record(self, r: LineResult) -> None:
        t, s = self.totals, self.items[r.item_id]
        t.refill_cost += r.refill_cost
        t.refill_count += r.refilled
        t.online_pull_cost += r.pull_cost
        t.lost_revenue += r.lost_revenue
        t.units_lost += r.units_lost
        t.units_pulled_from_inventory += r.units_pulled
        t.walk_in_revenue_captured += r.walk_in_revenue
        t.online_revenue += r.online_revenue
        s.refill_count += r.refilled
        s.units_lost += r.units_lost
        s.lost_revenue += r.lost_revenue
        s.units_pulled += r.units_pulled
        s.pull_cost += r.pull_cost
        s.refill_cost += r.refill_cost

    @staticmethod
    def event_cost(results) -> int:
        return sum(r.line_cost for r in results)
