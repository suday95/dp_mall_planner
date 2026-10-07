import pytest
from django.db import connection

from mall.session import DaySession
from mall.store import repo
from tests.helpers import random_day, to_domain

KW = dict(dp_max_cells=10**9, series_points=5, ring_size=50)


def run_and_persist(day_id="d1", seed=7, n=30, batch=8):
    params, evs = to_domain(*random_day(seed, n_items=3, n_events=n))
    s = DaySession.prepare(day_id, params, evs, "dp_optimal", **KW)
    pks = repo.create_day(day_id, list(params.values()), s.meta())
    for e in evs:
        s.process(e)
        if len(s.buf_events) >= batch or s.status == "finished":
            ev, ln = s.take_buffer()
            ser = s.series() if s.status == "finished" else None
            repo.flush_batch(day_id, ev, ln, s.snapshot(), pks, ser)
    return s, evs


@pytest.mark.django_db
def test_round_trip_and_reconciliation():
    s, evs = run_and_persist()
    snap = s.snapshot()
    assert repo.list_finished_days() == [("d1", snap["totals"]["total_cost"], snap["totals"]["lost_revenue"],
                                         snap["savings_vs_baseline"])]
    day, items = repo.load_day("d1")
    assert day["status"] == "finished" and day["events_processed"] == 30 and day["finished_at"]
    assert {k: day[k] for k in snap["totals"]} == snap["totals"]
    assert [(i["item_id"], i["shelf_qty"], i["lost_revenue"]) for i in items] == \
           [(i["item_id"], i["shelf_qty"], i["lost_revenue"]) for i in snap["items"]]
    page = repo.get_events_page("d1", 0, 1000)
    assert [e[0][0] for e in page] == list(range(1, 31))
    assert [len(lines) for _, lines in page] == [len(e.lines) for e in evs]
    assert sum(l[-1] for _, lines in page for l in lines) == day["total_cost"]
    assert [e[0][0] for e in repo.get_events_tail("d1", 3)] == [30, 29, 28]
    assert [e[0][0] for e in repo.get_events_page("d1", 10, 5)] == [11, 12, 13, 14, 15]
    assert repo.get_series("d1")["seq"][-1] == 30


@pytest.mark.django_db
def test_reload_replaces_rows():
    run_and_persist(seed=7)
    run_and_persist(seed=8, n=12)
    with connection.cursor() as c:
        c.execute("SELECT count(*) FROM event WHERE day_id='d1'")
        assert c.fetchone()[0] == 12
    assert len(repo.list_finished_days()) == 1
