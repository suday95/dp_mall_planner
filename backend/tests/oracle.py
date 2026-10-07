"""Independent, deliberately naive §2 simulator (a copy of the harness logic). Used ONLY by tests."""


def run(items, events, decide):
    shelf = {i["item_id"]: i["initial_shelf_qty"] for i in items}
    by_id = {i["item_id"]: i for i in items}
    t = dict(refill_cost=0, refill_count=0, online_pull_cost=0, lost_revenue=0, units_lost=0,
             units_pulled_from_inventory=0, walk_in_revenue_captured=0, online_revenue=0)

    def refill(iid):
        if shelf[iid] == 0:
            it = by_id[iid]
            t["refill_cost"] += it["initial_shelf_qty"] * it["refill_cost_per_unit_paise"]
            t["refill_count"] += 1
            shelf[iid] = it["initial_shelf_qty"]

    for ev in events:
        for ln in ev["lines"]:
            iid, q, it, s = ln["item_id"], ln["qty"], by_id[ln["item_id"]], shelf[ln["item_id"]]
            if ev["type"] == "walk_in":
                if q <= s:
                    shelf[iid] = s - q
                    t["walk_in_revenue_captured"] += q * it["unit_price_paise"]
                    refill(iid)
                else:
                    t["lost_revenue"] += q * it["unit_price_paise"]
                    t["units_lost"] += q
            else:
                su = max(0, min(decide(ev["seq"], iid, q, s), min(q, s)))
                inv = q - su
                shelf[iid] = s - su
                t["online_pull_cost"] += inv * it["online_pull_cost_per_unit_paise"]
                t["online_revenue"] += q * it["unit_price_paise"]
                t["units_pulled_from_inventory"] += inv
                refill(iid)
    t["total_cost"] = t["refill_cost"] + t["online_pull_cost"] + t["lost_revenue"]
    t["gross_revenue"] = t["walk_in_revenue_captured"] + t["online_revenue"]
    return t
