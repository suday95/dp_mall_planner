"""Generate a synthetic day file within the spec's bounds (for stress / multi-day tests).

usage: python scripts/gen_day.py --items ../mall-task/data/items.csv --out day.json --day-id stress_1 \
           --events 60000 --online-share 0.8 --seed 1 [--max-lines 6] [--pad]
Popularity is Zipf-skewed with a seed-dependent set of hot items; traffic comes in bursts.
"""
import argparse
import csv
import json
import random


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--day-id", required=True)
    ap.add_argument("--events", type=int, default=40000)
    ap.add_argument("--online-share", type=float, default=0.5)
    ap.add_argument("--max-lines", type=int, default=6)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--pad", action="store_true", help="pretty-print to approach the 25 MB body limit")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    with open(a.items, newline="", encoding="utf-8") as f:
        ids = [r["item_id"] for r in csv.DictReader(f)]
    rnd.shuffle(ids)  # which items are hot differs per seed
    weights = [1 / (k + 1) ** 1.1 for k in range(len(ids))]
    events, ts = [], 0
    for seq in range(1, a.events + 1):
        burst = (seq // 500) % 4 == 0  # every 4th block of 500 events is a burst
        ts = min(43200, ts + (0 if burst else rnd.choice((0, 0, 1, 1, 2))))
        online = rnd.random() < a.online_share
        n = min(a.max_lines, max(1, int(rnd.expovariate(0.8)) + 1))
        picked = []
        while len(picked) < n:
            i = rnd.choices(ids, weights)[0]
            if i not in picked:
                picked.append(i)
        top = 15 if online else 8
        lines = [{"item_id": i, "qty": rnd.randint(1, top)} for i in picked]
        events.append({"seq": seq, "ts": ts, "type": "online" if online else "walk_in",
                       "order_id": f"{'O' if online else 'W'}{seq:06d}", "lines": lines})
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"day_id": a.day_id, "schema_version": 1, "events": events}, f, indent=1 if a.pad else None)


if __name__ == "__main__":
    main()
