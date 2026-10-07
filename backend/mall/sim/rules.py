"""The ONLY implementation of the simulation rules (spec §2). R3: mirror, baselines and the DP planner all call these.

Every function is branch-free (arithmetic on booleans), so `S`, `q`, `y` may be Python ints (live mirror)
or numpy arrays (the DP evaluates all shelf levels at once). Never subtract two boolean arrays.
"""
from typing import NamedTuple

import numpy as np


class Outcome(NamedTuple):
    shelf_after: object      # S after the line AND its refill
    refilled: object
    refill_cost: object
    pull_cost: object
    lost_revenue: object
    units_lost: object
    units_pulled: object
    walk_in_revenue: object
    online_revenue: object
    shelf_units: object      # units an online line took from the shelf

    @property
    def cost(self):
        return self.refill_cost + self.pull_cost + self.lost_revenue


def settle(p, S):
    """Refill rule (§2.6): after every applied line, an empty shelf is instantly restored to `cap`.

    Live-modification point: refill threshold / batch size changes go here only.
    """
    refilled = S == 0
    return S + p.cap * refilled, refilled, refilled * p.refill_total


def walk_in(p, S, q) -> Outcome:
    """§2.4: sell the whole line if the shelf covers it, else lose the whole line (S unchanged, no refill)."""
    fits = q <= S
    S2, refilled, refill_cost = settle(p, S - q * fits)  # a lost line leaves S >= 1, so it never refills
    lost = q * (1 - fits)
    return Outcome(S2, refilled, refill_cost, 0, lost * p.price, lost, 0, q * fits * p.price, 0, 0)


def online(p, S, q, y) -> Outcome:
    """§2.5: take clamp(y, 0, min(q, S)) from the shelf, the rest from the warehouse. Always fully served."""
    shelf = np.minimum(np.maximum(y, 0), np.minimum(q, S))
    inv = q - shelf
    S2, refilled, refill_cost = settle(p, S - shelf)
    return Outcome(S2, refilled, refill_cost, inv * p.pull_unit, 0, 0, inv, 0, q * p.price, shelf)


def coerce_from_shelf(raw) -> int:
    """Harness interpretation of a returned from_shelf: missing/None/non-number -> 0, floats truncated."""
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0
    return int(raw)
