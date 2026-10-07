import json

import pytest
from django.test import Client
from django.test.utils import override_settings

from mall import service
from tests import oracle
from tests.helpers import random_day

pytestmark = pytest.mark.django_db(transaction=True)  # DB calls run in the sync_to_async thread


@pytest.fixture(autouse=True)
def fresh():
    service.reset()
    yield
    service.reset()


@pytest.fixture
def c():
    return Client()


def post(c, path, body):
    return c.post(path, data=json.dumps(body), content_type="application/json")


def load(c, day_id="t1", seed=11, n=25):
    items, events = random_day(seed, n_items=3, n_events=n)
    r = post(c, "/api/v1/day/load", {"day_id": day_id, "items": items, "events": events})
    assert r.status_code == 200, r.content
    return items, events, r.json()


def play(c, items, events):
    """Send every event like the harness does and feed the responses to the independent oracle."""
    decisions = {}
    for e in events:
        r = post(c, "/api/v1/day/events", e)
        assert r.status_code == 200, r.content
        body = r.json()
        assert body["seq"] == e["seq"] and body["type"] == e["type"]
        if e["type"] == "online":
            assert [l["item_id"] for l in body["lines"]] == [l["item_id"] for l in e["lines"]]
            decisions.update({(e["seq"], l["item_id"]): l["from_shelf"] for l in body["lines"]})
        else:
            assert body["status"] == "ok"
    return oracle.run(items, events, lambda s, i, q, S: decisions[(s, i)])


def test_health(c):
    assert c.get("/api/v1/health").json() == {"status": "ok"}


@override_settings(LEDGER_BATCH=7)
def test_full_day_flow(c):
    items, events, loaded = load(c)
    assert loaded["status"] == "ready" and loaded["event_count"] == 25 and loaded["policy"] == "dp_optimal"
    assert c.get("/api/v1/day/current/summary").json()["status"] == "ready"
    truth = play(c, items, events)

    s = c.get("/api/v1/day/t1/summary").json()
    assert s["status"] == "finished" and s["events_processed"] == s["events_total"] == 25
    assert s["totals"] == truth  # backend mirror == harness-style authoritative totals
    assert s["savings_vs_baseline"] == s["baseline"]["total_cost"] - truth["total_cost"]
    assert len(s["items"]) == 3 and {"name", "category", "initial_shelf_qty"} <= s["items"][0].keys()

    assert c.get("/api/v1/days").json() == [{"day_id": "t1", "total_cost": truth["total_cost"],
                                             "lost_revenue": truth["lost_revenue"],
                                             "savings_vs_baseline": s["savings_vs_baseline"]}]
    ledger = c.get("/api/v1/day/t1/events").json()
    assert [e["seq"] for e in ledger] == list(range(1, 26))
    assert sum(e["cost"] for e in ledger) == truth["total_cost"]
    assert [e["seq"] for e in c.get("/api/v1/day/t1/events?after_seq=20&limit=3").json()] == [21, 22, 23]
    assert [e["seq"] for e in c.get("/api/v1/day/current/events?tail=3").json()] == [25, 24, 23]
    ser = c.get("/api/v1/day/t1/series").json()
    assert ser["seq"][-1] == 25 and ser["ours"][-1] == truth["total_cost"]

    # the same day served from the DB (after the in-memory day is gone) is identical
    service.reset()
    assert c.get("/api/v1/day/t1/summary").json() == s
    assert c.get("/api/v1/day/t1/events").json() == ledger
    assert c.get("/api/v1/day/t1/series").json() == ser
    assert c.get("/api/v1/day/current/summary").json()["status"] == "idle"


def test_event_errors(c):
    r = post(c, "/api/v1/day/events", {"seq": 1})
    assert r.status_code == 409 and r.json()["error"] == "no_day_loaded"
    items, events, _ = load(c, n=3)
    r = post(c, "/api/v1/day/events", events[1])
    assert r.status_code == 409 and r.json() == {"error": "out_of_order", "message": "expected seq 1", "expected": 1}
    bad = {**events[0], "lines": [{"item_id": "NOPE", "qty": 1}]}
    r = post(c, "/api/v1/day/events", bad)
    assert r.status_code == 400 and r.json()["error"] == "invalid_payload"
    assert c.get("/api/v1/day/current/summary").json()["events_processed"] == 0  # state untouched
    play(c, items, events)
    r = post(c, "/api/v1/day/events", {**events[0], "seq": 4})
    assert r.status_code == 409 and r.json()["error"] == "day_finished"


def test_load_validation_and_misc_errors(c):
    items, events = random_day(1, n_items=2, n_events=3)
    cases = [
        ({"day_id": "", "items": items, "events": events}, "day_id"),
        ({"day_id": "x", "items": [{**items[0], "initial_shelf_qty": 0}], "events": events}, "initial_shelf_qty"),
        ({"day_id": "x", "items": [{**items[0], "unit_price_paise": True}], "events": events}, "unit_price_paise"),
        ({"day_id": "x", "items": items, "events": [{**events[0], "seq": 2}]}, "seq"),
    ]
    for body, needle in cases:
        r = post(c, "/api/v1/day/load", body)
        assert r.status_code == 400 and needle in r.json()["message"], r.content
    r = c.post("/api/v1/day/load", data="{nope", content_type="application/json")
    assert r.status_code == 400 and r.json()["error"] == "invalid_json"
    assert c.get("/api/v1/day/load").status_code == 405
    assert c.get("/api/v1/day/zzz/summary").status_code == 404
    assert c.get("/api/v1/day/zzz/events").status_code == 404
    assert c.get("/api/v1/nope").json()["error"] == "not_found"
    assert c.get("/api/v1/day/current/events?tail=0").status_code == 400
    assert c.get("/api/v1/health")["Access-Control-Allow-Origin"] == "*"


def test_reload_same_day_replaces_history(c):
    for seed in (2, 3):
        items, events, _ = load(c, "same", seed=seed, n=6)
        play(c, items, events)
    days = c.get("/api/v1/days").json()
    assert len(days) == 1 and len(c.get("/api/v1/day/same/events").json()) == 6
