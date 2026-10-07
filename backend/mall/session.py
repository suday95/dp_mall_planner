"""DaySession: everything about the one day in memory. Pure: no DB, no HTTP, no Django."""
import logging
import math
import time
from collections import deque

from mall import summary
from mall.metrics import Metrics
from mall.policy import get_policy
from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy
from mall.policy.dp import table_cells
from mall.sim.engine import Simulator, simulate_day

log = logging.getLogger(__name__)


class DaySession:
    @classmethod
    def prepare(cls, day_id, items, events, policy_name, *, dp_max_cells, series_points, ring_size):
        """CPU-heavy (baselines + planning). Runs in a worker thread; touches no shared state."""
        t0 = time.perf_counter()
        s = cls()
        s.day_id, s.items, s.events_total = day_id, items, len(events)
        s.online_events = sum(e.type == "online" for e in events)
        s.walk_in_events = s.events_total - s.online_events
        _, s.base_sf = simulate_day(items, events, ShelfFirstPolicy())
        _, s.base_io = simulate_day(items, events, InventoryOnlyPolicy())
        if policy_name == "dp_optimal" and table_cells(items, events) > dp_max_cells:
            # A rejected load scores 0; the cheaper baseline scores >= 0. Never triggers within the spec's bounds.
            policy_name = "shelf_first" if s.base_sf[-1] <= s.base_io[-1] else "inventory_only"
            log.warning("day %s too large for the DP table; falling back to %s", day_id, policy_name)
        s.policy = get_policy(policy_name)
        s.policy.plan(items, events)
        s.sim, s.metrics = Simulator(items), Metrics(items)
        s.status, s.last_seq = "ready", 0
        s.series_step = max(1, math.ceil(s.events_total / series_points))
        s.series_seq, s.series_ours, s.series_sf, s.series_io = [], [], [], []
        s.ring = deque(maxlen=ring_size)
        s.buf_events, s.buf_lines = [], []
        s.plan_ms = round((time.perf_counter() - t0) * 1000)
        return s

    def process(self, ev) -> dict:
        """Apply one validated, in-order event. No await inside: callers see either before or after, never half."""
        results = self.sim.apply_event(ev, self.policy.decide)
        for r in results:
            self.metrics.record(r)
        cost = Metrics.event_cost(results)
        self.last_seq = ev.seq
        self.status = "finished" if ev.seq == self.events_total else "running"
        self.ring.append(summary.ledger_event_from_results(ev, results, cost))
        self.buf_events.append((ev.seq, ev.ts, ev.type, ev.order_id, cost))
        self.buf_lines.extend((ev.seq, n, r.item_id, r.qty, r.from_shelf, r.sold, r.shelf_after, r.refilled, r.line_cost)
                              for n, r in enumerate(results))
        if ev.seq % self.series_step == 0 or ev.seq == self.events_total:
            self.series_seq.append(ev.seq)
            self.series_ours.append(self.metrics.totals.total_cost)
            self.series_sf.append(self.base_sf[ev.seq])
            self.series_io.append(self.base_io[ev.seq])
        if ev.type == "walk_in":
            return {"seq": ev.seq, "type": "walk_in", "status": "ok"}
        return {"seq": ev.seq, "type": "online",
                "lines": [{"item_id": r.item_id, "from_shelf": r.from_shelf} for r in results]}

    def snapshot(self) -> dict:
        """The /summary body. Baselines are cumulative up to the last processed event."""
        items = [{"item_id": i, "name": p.name, "category": p.category, "initial_shelf_qty": p.cap,
                  "shelf_qty": self.sim.shelf[i], **self.metrics.items[i].as_dict()} for i, p in self.items.items()]
        k = self.last_seq
        return summary.build_summary(self.day_id, self.status, k, self.events_total, self.metrics.totals.as_dict(),
                                     self.base_sf[k], self.base_io[k], items)

    def series(self) -> dict:
        return summary.build_series(self.day_id, self.series_step, list(self.series_seq), list(self.series_ours),
                                    list(self.series_sf), list(self.series_io))

    def tail(self, n) -> list:
        return list(reversed(self.ring))[:n]

    def take_buffer(self):
        ev, ln = self.buf_events, self.buf_lines
        self.buf_events, self.buf_lines = [], []
        return ev, ln

    def restore_buffer(self, ev, ln):
        """Put rows back in front (seq order kept) after a failed flush."""
        self.buf_events, self.buf_lines = ev + self.buf_events, ln + self.buf_lines

    def meta(self) -> dict:
        return {"events_total": self.events_total, "walk_in_events": self.walk_in_events,
                "online_events": self.online_events, "policy": self.policy.name, "plan_ms": self.plan_ms}
