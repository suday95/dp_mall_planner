import numpy as np
import pytest

from mall.sim import rules
from mall.sim.model import ItemParams

P = ItemParams("I1", "x", "c", price=100, cap=5, refill_unit=10, pull_unit=15)  # §2.10 item


def test_worked_example_2_10():
    S, t = 5, dict(refill=0, refills=0, pull=0, lost=0, units_lost=0, pulled=0, walk=0, online=0)

    def add(o):
        t["refill"] += o.refill_cost; t["refills"] += int(o.refilled); t["pull"] += o.pull_cost
        t["lost"] += o.lost_revenue; t["units_lost"] += o.units_lost; t["pulled"] += o.units_pulled
        t["walk"] += o.walk_in_revenue; t["online"] += o.online_revenue
        return int(o.shelf_after)

    S = add(rules.walk_in(P, S, 3)); assert S == 2
    S = add(rules.online(P, S, 4, 2)); assert S == 5  # shelf 2, inventory 2, S hits 0 -> refill
    S = add(rules.walk_in(P, S, 6)); assert S == 5    # 6 > 5: whole line lost, S unchanged
    S = add(rules.walk_in(P, S, 5)); assert S == 5    # sold, S hits 0 -> refill
    assert (t["refill"], t["refills"], t["pull"], t["lost"]) == (100, 2, 30, 600)
    assert t["refill"] + t["pull"] + t["lost"] == 730
    assert (t["units_lost"], t["pulled"], t["walk"], t["online"]) == (6, 2, 800, 400)
    assert t["walk"] + t["online"] == 1200


def test_lost_walk_in_line_never_refills():
    o = rules.walk_in(P, 1, 2)
    assert (int(o.shelf_after), bool(o.refilled), o.refill_cost, o.lost_revenue, o.units_lost) == (1, False, 0, 200, 2)


def test_refill_only_when_shelf_hits_exactly_zero():
    assert not rules.walk_in(P, 5, 4).refilled and int(rules.walk_in(P, 5, 4).shelf_after) == 1
    o = rules.walk_in(P, 4, 4)
    assert o.refilled and int(o.shelf_after) == 5 and o.refill_cost == 50


@pytest.mark.parametrize("y, shelf_units", [(-3, 0), (0, 0), (2, 2), (3, 3), (4, 3), (99, 3)])
def test_online_clamp(y, shelf_units):  # S=3, q=4 -> allowed range [0, 3]
    o = rules.online(P, 3, 4, y)
    assert int(o.shelf_units) == shelf_units
    assert o.pull_cost == (4 - shelf_units) * 15 and o.units_pulled == 4 - shelf_units
    assert o.online_revenue == 400


def test_online_draining_shelf_refills():
    o = rules.online(P, 3, 4, 3)
    assert o.refilled and int(o.shelf_after) == 5 and o.refill_cost == 50 and o.pull_cost == 15


@pytest.mark.parametrize("raw, want", [(None, 0), ("3", 0), ([1], 0), (True, 0), (2.7, 2), (-1, -1), (4, 4)])
def test_coerce_from_shelf(raw, want):
    assert rules.coerce_from_shelf(raw) == want


def test_array_form_equals_scalar_form():
    S = np.arange(1, P.cap + 1, dtype=np.int64)
    for q in range(1, 9):
        a = rules.walk_in(P, S, q)
        for i, s in enumerate(range(1, P.cap + 1)):
            b = rules.walk_in(P, s, q)
            assert (a.shelf_after[i], a.cost[i]) == (b.shelf_after, b.cost)
        for y in range(0, 6):
            a = rules.online(P, S, q, y)
            for i, s in enumerate(range(1, P.cap + 1)):
                b = rules.online(P, s, q, y)
                assert (a.shelf_after[i], a.cost[i]) == (b.shelf_after, b.cost)
