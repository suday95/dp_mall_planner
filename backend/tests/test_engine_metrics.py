import pytest

from mall.sim.engine import simulate_day
from tests import oracle
from tests.helpers import random_day, to_domain


class Half:  # an arbitrary non-trivial policy
    @staticmethod
    def decide(seq, item_id, qty, shelf_qty):
        return (qty + seq) % (qty + 2) - 1  # includes -1 and > qty, exercising the clamp


@pytest.mark.parametrize("seed", range(20))
def test_engine_matches_oracle_and_reconciles(seed):
    items, events = random_day(seed)
    params, evs = to_domain(items, events)
    m, cum = simulate_day(params, evs, Half)
    assert m.totals.as_dict() == oracle.run(items, events, Half.decide)
    assert cum[0] == 0 and cum[-1] == m.totals.total_cost and len(cum) == len(evs) + 1
    for f in ("refill_cost", "refill_count", "units_lost", "lost_revenue"):
        assert sum(getattr(s, f) for s in m.items.values()) == getattr(m.totals, f)
    assert sum(s.pull_cost for s in m.items.values()) == m.totals.online_pull_cost
    assert sum(s.units_pulled for s in m.items.values()) == m.totals.units_pulled_from_inventory
