"""Domain types shared by the simulation, policies and validation. Pure Python, no Django."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ItemParams:
    item_id: str
    name: str
    category: str
    price: int        # unit_price_paise
    cap: int          # initial_shelf_qty: start level and refill target
    refill_unit: int  # refill_cost_per_unit_paise
    pull_unit: int    # online_pull_cost_per_unit_paise

    @property
    def refill_total(self) -> int:
        """Cost of one refill (always moves exactly `cap` units)."""
        return self.cap * self.refill_unit


@dataclass(frozen=True, slots=True)
class Line:
    item_id: str
    qty: int


@dataclass(frozen=True, slots=True)
class Event:
    seq: int
    ts: int
    type: str  # "walk_in" | "online"
    order_id: str
    lines: tuple[Line, ...]


@dataclass(frozen=True, slots=True)
class LineResult:
    """What one line did, as plain ints. Produced by the engine, consumed by metrics and the ledger."""
    item_id: str
    qty: int
    from_shelf: int | None  # online only
    sold: bool | None       # walk-in only
    shelf_after: int
    refilled: bool
    refill_cost: int
    pull_cost: int
    lost_revenue: int
    units_lost: int
    units_pulled: int
    walk_in_revenue: int
    online_revenue: int

    @property
    def line_cost(self) -> int:
        return self.refill_cost + self.pull_cost + self.lost_revenue
