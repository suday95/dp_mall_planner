"""Exact offline DP (see algorithm.md). Items are independent, so each item is solved on its own.

dp(i, S) = min cost from line i to the end of the day with shelf level S. Backward induction over the item's
lines, vectorised over all S in [1, cap]; every transition is evaluated by rules.py (R3).
Planning: O(L · cap · Q) time, O(online lines · cap) bytes. Dispatch: O(1) table lookup per line.
"""
import numpy as np

from mall.policy.base import Policy
from mall.sim import rules

INF = 1 << 60


def item_lines(items, events):
    """item_id -> [(seq, is_online, qty)] in seq order."""
    lines = {item_id: [] for item_id in items}
    for ev in events:
        online = ev.type == "online"
        for ln in ev.lines:
            lines[ln.item_id].append((ev.seq, online, ln.qty))
    return lines


def table_cells(items, events) -> int:
    """Size of the decision tables (Σ online lines × cap); used to guard memory before planning."""
    return sum(items[i].cap * sum(on for _, on, _ in ls) for i, ls in item_lines(items, events).items())


class DPOptimalPolicy(Policy):
    name = "dp_optimal"

    def plan(self, items, events):
        lines = item_lines(items, events)
        self._choice, self._row, self.optimal_cost = {}, {}, 0
        for item_id in sorted(items):  # sorted -> deterministic (R6)
            p = items[item_id]
            V, self._choice[item_id], self._row[item_id] = self._plan_item(p, lines[item_id])
            self.optimal_cost += int(V[p.cap - 1])  # start of day: S = cap

    @staticmethod
    def _plan_item(p, lines):
        C = p.cap
        S = np.arange(1, C + 1, dtype=np.int64)
        idx = np.arange(C)
        V = np.zeros(C, dtype=np.int64)  # cost-to-go after the last line
        n_online = sum(on for _, on, _ in lines)
        max_q = max((q for _, on, q in lines if on), default=0)
        choice = np.zeros((n_online, C), dtype=np.uint8 if max_q < 256 else np.uint16)
        row, r = {}, n_online
        for seq, on, q in reversed(lines):
            if not on:
                o = rules.walk_in(p, S, q)
                V = o.cost + V[o.shelf_after - 1]
                continue
            r -= 1
            row[seq] = r
            Y = np.arange(0, min(q, C) + 1, dtype=np.int64)[:, None]  # candidate from_shelf values, shape (Y, 1)
            o = rules.online(p, S[None, :], q, Y)                       # broadcast to (Y, C)
            cand = np.where(Y <= np.minimum(q, S)[None, :], o.cost + V[o.shelf_after - 1], INF)
            best = cand.argmin(axis=0)  # first minimum -> smallest y on ties (R6)
            choice[r] = best
            V = cand[best, idx]
        return V, choice, row

    def decide(self, seq, item_id, qty, shelf_qty):
        r = self._row[item_id].get(seq)
        return 0 if r is None else int(self._choice[item_id][r, shelf_qty - 1])
