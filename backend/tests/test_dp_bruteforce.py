import itertools

import pytest

from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy
from mall.policy.dp import DPOptimalPolicy
from mall.sim.engine import simulate_day
from tests.helpers import random_day, to_domain


def brute_force_min(params, evs):
    """Try every from_shelf for every online line (any value 0..qty; the clamp handles the rest)."""
    online = [(e.seq, l.item_id, l.qty) for e in evs if e.type == "online" for l in e.lines]
    best = None
    for combo in itertools.product(*[range(q + 1) for _, _, q in online]):
        table = {(s, i): y for (s, i, _), y in zip(online, combo)}

        class Fixed:
            @staticmethod
            def decide(seq, item_id, qty, shelf_qty):
                return table[(seq, item_id)]

        cost = simulate_day(params, evs, Fixed)[0].totals.total_cost
        best = cost if best is None else min(best, cost)
    return best


@pytest.mark.parametrize("seed", range(40))
def test_dp_equals_brute_force(seed):
    items, events = random_day(seed, n_items=2, n_events=8, cap_range=(2, 5), max_walk=4, max_online=3)
    params, evs = to_domain(items, events)
    dp = DPOptimalPolicy()
    dp.plan(params, evs)
    simulated = simulate_day(params, evs, dp)[0].totals.total_cost
    assert dp.optimal_cost == simulated == brute_force_min(params, evs)


@pytest.mark.parametrize("seed", range(10))
def test_dp_never_worse_than_baselines_and_deterministic(seed):
    params, evs = to_domain(*random_day(100 + seed, n_items=4, n_events=300, cap_range=(5, 30), max_online=15))
    a, b = DPOptimalPolicy(), DPOptimalPolicy()
    a.plan(params, evs); b.plan(params, evs)
    cost = simulate_day(params, evs, a)[0].totals.total_cost
    assert cost == a.optimal_cost == b.optimal_cost
    assert cost <= simulate_day(params, evs, ShelfFirstPolicy())[0].totals.total_cost
    assert cost <= simulate_day(params, evs, InventoryOnlyPolicy())[0].totals.total_cost
    assert all((a._choice[i] == b._choice[i]).all() for i in params)
