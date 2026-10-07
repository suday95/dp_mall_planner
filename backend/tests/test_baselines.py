from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy
from mall.sim.engine import simulate_day
from mall.sim.model import Event, ItemParams, Line

P = {"I1": ItemParams("I1", "x", "c", price=100, cap=5, refill_unit=10, pull_unit=15)}
DAY = [Event(1, 0, "online", "O1", (Line("I1", 4),)), Event(2, 1, "walk_in", "W1", (Line("I1", 3),))]


def test_shelf_first_drains_shelf_and_loses_walk_in():
    # online takes 4 of 5 -> S=1; walk-in wants 3 > 1 -> lost 300
    assert simulate_day(P, DAY, ShelfFirstPolicy())[0].totals.total_cost == 300


def test_inventory_only_pays_pull_for_every_online_unit():
    # online 4x15 = 60; walk-in 3 <= 5 sold
    assert simulate_day(P, DAY, InventoryOnlyPolicy())[0].totals.total_cost == 60
