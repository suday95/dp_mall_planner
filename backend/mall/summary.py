"""The single place that shapes API JSON. Memory (live day) and DB (history) paths both go through here."""

TOTAL_KEYS = ("refill_cost", "online_pull_cost", "lost_revenue", "total_cost", "refill_count", "units_lost",
              "units_pulled_from_inventory", "walk_in_revenue_captured", "online_revenue", "gross_revenue")
ITEM_STAT_KEYS = ("refill_count", "units_lost", "lost_revenue", "units_pulled", "pull_cost", "refill_cost")


def build_summary(day_id, status, processed, total, totals, sf_cost, io_cost, items) -> dict:
    """`items`: dicts with item_id, name, category, initial_shelf_qty, shelf_qty + ITEM_STAT_KEYS."""
    base = min(sf_cost, io_cost)
    return {
        "day_id": day_id,
        "status": status,
        "events_processed": processed,
        "events_total": total,
        "totals": {k: totals[k] for k in TOTAL_KEYS},
        "baseline": {"shelf_first_cost": sf_cost, "inventory_only_cost": io_cost, "total_cost": base},
        "savings_vs_baseline": base - totals["total_cost"],
        "items": sorted(items, key=lambda i: i["item_id"]),
    }


def idle_summary() -> dict:
    return build_summary("", "idle", 0, 0, dict.fromkeys(TOTAL_KEYS, 0), 0, 0, [])


def ledger_line(item_id, qty, from_shelf, sold, shelf_after, refilled, line_cost) -> dict:
    return {"item_id": item_id, "qty": qty, "from_shelf": from_shelf, "sold": sold,
            "shelf_after": shelf_after, "refilled": refilled, "line_cost": line_cost}


def ledger_event(seq, ts, type_, order_id, cost, lines) -> dict:
    return {"seq": seq, "ts": ts, "type": type_, "order_id": order_id, "cost": cost, "lines": lines}


def ledger_event_from_results(ev, results, cost) -> dict:
    lines = [ledger_line(r.item_id, r.qty, r.from_shelf, r.sold, r.shelf_after, r.refilled, r.line_cost)
             for r in results]
    return ledger_event(ev.seq, ev.ts, ev.type, ev.order_id, cost, lines)


def build_series(day_id, step, seq, ours, sf, io) -> dict:
    return {"day_id": day_id, "step": step, "seq": seq, "ours": ours, "shelf_first": sf, "inventory_only": io,
            "base": [min(a, b) for a, b in zip(sf, io)]}


def history_row(day_id, total_cost, lost_revenue, savings) -> dict:
    return {"day_id": day_id, "total_cost": total_cost, "lost_revenue": lost_revenue, "savings_vs_baseline": savings}
