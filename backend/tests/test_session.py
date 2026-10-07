from mall.session import DaySession
from mall.sim.engine import simulate_day
from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy
from tests.helpers import random_day, to_domain

KW = dict(dp_max_cells=10**9, series_points=7, ring_size=5)


def run_session(seed=3, n=40, policy="dp_optimal", **kw):
    params, evs = to_domain(*random_day(seed, n_items=3, n_events=n))
    s = DaySession.prepare("d1", params, evs, policy, **{**KW, **kw})
    responses = [s.process(e) for e in evs]
    return s, params, evs, responses


def test_end_to_end_in_memory():
    s, params, evs, responses = run_session()
    snap = s.snapshot()
    assert snap["status"] == "finished" and snap["events_processed"] == snap["events_total"] == 40
    assert snap["totals"]["total_cost"] == s.policy.optimal_cost
    sf = simulate_day(params, evs, ShelfFirstPolicy())[0].totals.total_cost
    io = simulate_day(params, evs, InventoryOnlyPolicy())[0].totals.total_cost
    assert snap["baseline"] == {"shelf_first_cost": sf, "inventory_only_cost": io, "total_cost": min(sf, io)}
    assert snap["savings_vs_baseline"] == min(sf, io) - snap["totals"]["total_cost"]
    assert [i["item_id"] for i in snap["items"]] == sorted(params)
    for ev, resp in zip(evs, responses):
        assert resp["seq"] == ev.seq and resp["type"] == ev.type
        if ev.type == "online":
            assert [l["item_id"] for l in resp["lines"]] == [l.item_id for l in ev.lines]
            assert all(isinstance(l["from_shelf"], int) for l in resp["lines"])


def test_series_ring_and_buffer():
    s, _, evs, _ = run_session()
    ser = s.series()
    assert ser["seq"][-1] == 40 and ser["step"] == 6 and ser["ours"][-1] == s.snapshot()["totals"]["total_cost"]
    assert ser["base"] == [min(a, b) for a, b in zip(ser["shelf_first"], ser["inventory_only"])]
    assert [e["seq"] for e in s.tail(50)] == [40, 39, 38, 37, 36]
    ev, ln = s.take_buffer()
    assert len(ev) == 40 and len(ln) == sum(len(e.lines) for e in evs) and s.buf_events == []
    assert sum(r[-1] for r in ln) == s.snapshot()["totals"]["total_cost"]


def test_baseline_to_date_mid_day():
    params, evs = to_domain(*random_day(5, n_items=3, n_events=20))
    s = DaySession.prepare("d", params, evs, "dp_optimal", **KW)
    for e in evs[:10]:
        s.process(e)
    snap = s.snapshot()
    assert snap["status"] == "running" and snap["baseline"]["shelf_first_cost"] == s.base_sf[10]


def test_dp_size_guard_falls_back_to_cheaper_baseline():
    s, *_ = run_session(dp_max_cells=0)
    assert s.policy.name in ("shelf_first", "inventory_only")
    assert s.snapshot()["totals"]["total_cost"] == s.snapshot()["baseline"]["total_cost"]
