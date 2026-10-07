"""Verify baselines and the DP optimum against a sample day's meta.json. No Django needed.

usage: python scripts/check_samples.py --items ../mall-task/data/items.csv --day ../mall-task/days/sample_day_1.json
"""
import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy  # noqa: E402
from mall.sim.engine import simulate_day  # noqa: E402
from mall.sim.model import Event, ItemParams, Line  # noqa: E402


def load(items_path, day_path):
    with open(items_path, newline="", encoding="utf-8") as f:
        items = {r["item_id"]: ItemParams(r["item_id"], r["name"], r["category"], int(r["unit_price_paise"]),
                                          int(r["initial_shelf_qty"]), int(r["refill_cost_per_unit_paise"]),
                                          int(r["online_pull_cost_per_unit_paise"])) for r in csv.DictReader(f)}
    with open(day_path, encoding="utf-8") as f:
        day = json.load(f)
    events = [Event(e["seq"], e["ts"], e["type"], e["order_id"], tuple(Line(l["item_id"], l["qty"]) for l in e["lines"]))
              for e in day["events"]]
    return items, events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    ap.add_argument("--day", required=True)
    ap.add_argument("--no-dp", action="store_true")
    a = ap.parse_args()
    items, events = load(a.items, a.day)
    meta_path = a.day.replace(".json", ".meta.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    ok = True

    def check(label, got, key):
        nonlocal ok
        want = meta.get(key)
        match = want is None or got == want
        ok &= match
        print(f"{label:<16} {got:>16,}   meta {want if want is None else f'{want:,}':>16}   {'OK' if match else 'MISMATCH'}")

    t = time.perf_counter()
    sf = simulate_day(items, events, ShelfFirstPolicy())[0].totals.total_cost
    io = simulate_day(items, events, InventoryOnlyPolicy())[0].totals.total_cost
    print(f"baselines simulated in {time.perf_counter() - t:.2f}s")
    check("shelf_first", sf, "baseline_shelf_first_cost")
    check("inventory_only", io, "baseline_inventory_only_cost")
    check("baseline", min(sf, io), "baseline_total_cost")
    if not a.no_dp:
        from mall.policy.dp import DPOptimalPolicy
        t = time.perf_counter()
        dp = DPOptimalPolicy()
        dp.plan(items, events)
        print(f"DP planned in {time.perf_counter() - t:.2f}s")
        check("dp_plan_value", dp.optimal_cost, "reference_optimal_cost")
        t = time.perf_counter()
        check("dp_simulated", simulate_day(items, events, dp)[0].totals.total_cost, "reference_optimal_cost")
        print(f"DP decisions simulated in {time.perf_counter() - t:.2f}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
