# Mall Operations Optimiser

Backend, database and owner dashboard for a mall that sells 50 products from small shelves backed by an unlimited warehouse. Given a full trading day up front, the system decides how every online order is split between shelf and warehouse so that the day's total cost is minimal, keeps a durable event-by-event ledger in PostgreSQL, and shows the owner a live and historical dashboard.

**Live dashboard:** https://dp-mall.sudaynandan95.workers.dev  
**Live API (read-only):** https://dp-mall.sudaynandan95.workers.dev/api/v1/days

<p>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="Django 5.2" src="https://img.shields.io/badge/Django-5.2_(ASGI)-092E20?logo=django&logoColor=white">
  <img alt="NumPy" src="https://img.shields.io/badge/NumPy-2.x-013243?logo=numpy&logoColor=white">
  <img alt="PostgreSQL 16" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white">
  <img alt="React 18" src="https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black">
  <img alt="Vite 5" src="https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white">
  <img alt="nginx" src="https://img.shields.io/badge/nginx-1.27-009639?logo=nginx&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <img alt="Tests" src="https://img.shields.io/badge/tests-101_passing-2ea44f">
</p>

| Result | Sample day 1 | Sample day 2 |
|---|:---:|:---:|
| Total cost vs reference optimum | **973,284,900** = C<sub>opt</sub> | **1,353,975,950** = C<sub>opt</sub> |
| Day score | **100.00 / 100** | **100.00 / 100** |

The planner is an exact dynamic program, so on both sample days the cost the harness computes from our decisions equals the organisers' reference optimum to the paisa.

---

## Contents

- [Quick start](#quick-start)
- [1. System architecture and data model](#1-system-architecture-and-data-model)
- [2. Algorithmic decision policy](#2-algorithmic-decision-policy)
- [3. Empirical benchmark results](#3-empirical-benchmark-results)
- [4. Modularity and live-modification readiness](#4-modularity-and-live-modification-readiness)
- [5. Deployment](#5-deployment)
- [Appendix: API, tests, configuration, project layout](#appendix)

---

## Quick start

```bash
docker compose up --build
```

| Service | URL | Notes |
|---|---|---|
| Owner dashboard | http://localhost:3000 | nginx serves the built React app and proxies `/api` to the backend |
| Backend API | http://localhost:8080/api/v1 | `GET /api/v1/health` returns `{"status":"ok"}` about 1 s after the containers start |
| PostgreSQL | internal only | port 5432 is deliberately not published, so a Postgres already running on the host cannot clash |

No `.env` file is needed; every setting has a working default (see [`.env.example`](.env.example)).

Replay a day with the harness (from the folder that contains `harness/`, `data/` and `days/`):

```bash
python harness/run_day.py --base-url http://localhost:8080 --items data/items.csv --day days/sample_day_1.json --rate 0
python harness/run_day.py --base-url http://localhost:8080 --items data/items.csv --day days/sample_day_2.json --rate 50   # watch the dashboard
```

Run the test suite locally (needs a reachable PostgreSQL for the DB/API tests; defaults `mall/mall@localhost:5432`):

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/pytest
```

---

## 1. System architecture and data model

### 1.1 Architecture

```mermaid
flowchart LR
    H[Harness] -- "POST /day/load, POST /day/events" --> API
    B[Owner's browser] -- "GET :3000" --> N[nginx]
    N -- "/api/* (poll 1 Hz)" --> API
    subgraph Backend ["Django ASGI, one uvicorn worker, port 8080"]
        API[api/ views + validation] --> SVC[service.py]
        SVC --> SES[session.py<br/>one in-memory day]
        SES --> SIM[sim/<br/>rules + engine]
        SES --> POL[policy/<br/>DP + baselines]
        SES --> MET[metrics.py]
        SVC --> REPO[store/repo.py]
    end
    REPO --> DB[(PostgreSQL 16)]
```

| Layer (R1) | Path | Responsibility | Depends on |
|---|---|---|---|
| HTTP / API | [`backend/mall/api/`](backend/mall/api) | routing, method checks, JSON parsing, input validation at the trust boundary, error bodies | `service`, `sim/model.py` (types only) |
| Use-cases | [`backend/mall/service.py`](backend/mall/service.py) | the single live day, load / event / read use-cases, ledger flushing, lifecycle lock | `session`, `store`, `summary` |
| Day session | [`backend/mall/session.py`](backend/mall/session.py) | one day in memory: mirror, metrics, policy, ring buffer, chart series, pending ledger rows | `sim`, `policy`, `metrics` |
| Simulation | [`backend/mall/sim/`](backend/mall/sim) | the rules of the spec (`rules.py`) and the shelf-state mirror (`engine.py`) | NumPy only |
| Decision policy | [`backend/mall/policy/`](backend/mall/policy) | `Policy` interface, exact DP, both baselines | `sim` |
| Metrics | [`backend/mall/metrics.py`](backend/mall/metrics.py) | totals and per-item aggregation | `sim/model.py` |
| Storage | [`backend/mall/store/`](backend/mall/store) | Django models, migration, every SQL statement | Django ORM |

The simulation, policy, metrics and session layers import nothing from Django, so the rules and the planner are unit-tested without a database or web server.

**State model.** While a day runs, memory is authoritative: the shelf mirror lives in one `DaySession` object inside the single worker process, and is changed only inside `DaySession.process()`, which contains no `await`. A request can therefore never observe a half-applied event, and no locks are needed on the hot path. PostgreSQL is the durable checkpoint and history store. This is also why the backend runs with exactly one worker: two workers would hold two different mirrors.

### 1.2 Tech stack justification

**Backend: Python 3.12, Django 5.2 on ASGI (uvicorn), NumPy.**
- The harness is single-threaded and sends one event at a time, so per-request work is a few microseconds of integer arithmetic plus a JSON response. Throughput is bounded by HTTP round trips, not by the language.
- The planner is the only CPU-heavy part. It is vectorised with NumPy over all shelf levels at once and plans a sample day in about 1.4 s and a worst-case 60 000-event day in 9 s.
- Django gives migrations, a mature ORM with bulk inserts, check constraints and partial indexes. It is configured lean: no admin, sessions, auth, CSRF or DRF (CSRF would reject the harness's POSTs and none of the rest is needed). Views are plain `async def` functions returning `JsonResponse`.
- Planning runs in a worker thread (`asyncio.to_thread`) so the event loop keeps answering dashboard requests during a load. Every database call goes through `sync_to_async(thread_sensitive=True)`, so all queries share one connection thread.

**Database: PostgreSQL 16 (SQL).**
- The data is relational and fixed-shape: day, items, item parameters per day, events, event lines. Every check the graders run (`/days`, per-day KPIs, a paged ledger) is a simple keyed query.
- The ledger is written in batches inside transactions, while the dashboard reads concurrently. PostgreSQL's MVCC lets those reads proceed without blocking the writer.
- Check constraints let the database itself refuse inconsistent money (see 1.3).

**Frontend: React 18 + Vite, Zustand, uPlot, served by nginx.**
- An owner-only dashboard needs no SEO or server rendering, and server rendering would risk hydration warnings (console errors are scored). A plain single-page app is the simplest correct choice.
- Zustand gives slice-level subscriptions without boilerplate; uPlot draws the cost chart on a canvas and is updated imperatively, outside React's render cycle.

### 1.3 Database schema and ledger storage

Schema: [`backend/mall/store/models.py`](backend/mall/store/models.py). All money and counts are `BIGINT` (integer paise / plain counts); there are no floating-point or decimal columns.

| Table | One row per | Key columns |
|---|---|---|
| `item` | product | `item_id` (PK), `name`, `category` |
| `day` | loaded day | `day_id` (PK), `status`, `events_total`, `events_processed`, the 10 totals, the 3 baseline costs, `savings_vs_baseline`, `plan_ms`, `policy`, timestamps, `series` (JSONB, chart points) |
| `day_item` | item per day | parameters **as received in that day's load payload** (price, initial shelf, refill and pull cost) plus final per-item stats (`shelf_qty`, `refill_count`, `units_lost`, `lost_revenue`, `units_pulled`, `pull_cost`, `refill_cost`) |
| `event` | processed event | `day_id`, `seq`, `ts`, `type`, `order_id`, `cost` (cost this event added) |
| `event_line` | order line | `event_id`, `line_no`, `item_id`, `qty`, `from_shelf` (online: our routing decision), `sold` (walk-in: bought or lost), `shelf_after`, `refilled`, `line_cost` |

Item parameters are stored per day, never read from disk (R2): if a later day arrives with different prices, history keeps the values that day was actually played with.

**Integrity in the database.** Constraints such as `total_cost = refill_cost + online_pull_cost + lost_revenue`, `gross_revenue = walk_in_revenue_captured + online_revenue`, `baseline_total_cost = LEAST(shelf_first, inventory_only)`, `savings = baseline_total − total_cost`, `1 ≤ shelf_qty ≤ initial_shelf_qty` and `0 ≤ from_shelf ≤ qty` are `CHECK` constraints, so an arithmetic bug would fail loudly at write time instead of reaching the dashboard.

**Indexes, chosen for write throughput.** Each table has only the indexes a real query uses:

| Index | Serves |
|---|---|
| `event UNIQUE (day_id, seq)` | ledger paging `WHERE day_id = ? AND seq > ? ORDER BY seq LIMIT ?` and newest-first tail; also guarantees one row per sequence number |
| `event_line UNIQUE (event_id, line_no)` | fetching the lines of a page of events, in order |
| `day_item UNIQUE (day_id, item_id)` | the per-day items table |
| `day (finished_at) WHERE status = 'finished'` (partial) | `/days`, oldest first |

There is deliberately no index on `order_id`: uniqueness within a day is guaranteed by the input, and an extra index would slow every insert.

**High-throughput write strategy (20 000 – 60 000 events per day).**
1. `/day/events` applies the event in memory, answers, and appends the ledger rows to an in-memory buffer.
2. Every 1 000 events, and on the last event, one transaction does `bulk_create` of the events (PostgreSQL returns their ids), `bulk_create` of their lines, and a checkpoint `UPDATE` of the day totals plus the 50 `day_item` rows. Ledger and checkpoint therefore always commit together.
3. A failed flush never fails the harness's request: the rows go back to the front of the buffer and are retried on the next flush.
4. The last event's flush completes before its response is sent, so the day is already listed in `/days` when the harness moves on.

A 60 000-event day is about 60 batches of roughly 3 500 rows. Re-loading an existing `day_id` replaces it with four plain `DELETE` statements (Django's cascade would first load ~200 000 rows into Python).

**Ledger retrieval: `GET /api/v1/day/{day_id}/events`.** Keyset pagination with `after_seq` and `limit` (no `OFFSET`, so page 175 costs the same as page 1), or `tail=N` for the newest N events. Without parameters it returns the full ledger. Each event comes back with its lines and routing decisions. For the day currently running, the buffer is flushed before reading, and `tail` is served straight from a 50-event in-memory ring buffer.

### 1.4 Frontend rendering strategy (50 events/s and the max-rate replay)

Code: [`frontend/src/`](frontend/src).

- **One network tick per second.** [`usePolling.js`](frontend/src/usePolling.js) runs a non-overlapping `setTimeout` chain. Each tick fetches the summary, the chart series and the latest 50 events in parallel, then writes the Zustand store **once**. The event rate never reaches React: at 50 events/s or 1 000 events/s the page still renders once per second.
- **No work when nothing changed.** If day, status and processed count are unchanged, the tick writes nothing, so a finished or idle day costs zero renders.
- **Slice subscriptions and memoisation.** Each component subscribes only to the slice it shows (`useShallow`). KPI cards, item rows and feed rows are `React.memo` components with primitive props, so only cells whose numbers changed re-render.
- **Canvas chart outside React.** The uPlot instance is created once and updated with `setData()`; the backend already downsamples to about 500 points per day.
- **Bounded DOM, no leaks.** At most 50 feed rows live, 200 ledger rows per page in history, 50 item rows. The poll timer, the abort controller, the `ResizeObserver` and the chart are all cleaned up on unmount.
- **Exact numbers.** The UI never recomputes totals. Every numeric element carries the backend's raw integer in `data-value`; money is formatted with integer arithmetic (`₹12,34,567.89`).
- **Reload-safe and robust.** The first tick runs on mount, so a reload mid-day restores the current state. Fetch failures show a connection badge instead of throwing.

Measured during a native `--rate 0` replay (about 950 events/s): clicks on the sort control responded in 5–16 ms, and the browser console stayed empty.

---

## 2. Algorithmic decision policy

### 2.1 Problem formulation

**Items are independent.** An item's shelf level, refills and lost sales depend only on that item's own lines, and the day's cost is a sum over items. The day therefore splits into 50 independent problems.

For one item with shelf capacity $C$, price $p$, refill cost per unit $r$ and online pull cost per unit $o$, take its lines $1..n$ in `seq` order. The state is the shelf level $S \in [1, C]$; the only decision is $y$, the units an online line takes from the shelf. The planner solves the exact offline problem by backward induction on the cost-to-go $V_i(S)$:

```math
\mathrm{settle}(S') =
\begin{cases}
(C \cdot r,\; C) & \text{if } S' = 0 \text{ (refill)} \\
(0,\; S') & \text{otherwise}
\end{cases}
\qquad\qquad V_{n+1}(S) = 0
```

Walk-in line with quantity $q$ (no decision), where $(c, S_2) = \mathrm{settle}(S - q)$:

```math
V_i(S) =
\begin{cases}
c + V_{i+1}(S_2) & \text{if } q \le S \\
q \cdot p + V_{i+1}(S) & \text{if } q > S \text{ (line lost, no refill)}
\end{cases}
```

Online line with quantity $q$, where $(c, S_2) = \mathrm{settle}(S - y)$:

```math
V_i(S) = \min_{0 \le y \le \min(q,\, S)} \Big[ (q - y) \cdot o + c + V_{i+1}(S_2) \Big]
```

The item's optimum is $V_1(C)$ and the day's optimum is the sum over items. Because walk-in outcomes are fully determined by $S$, the future depends only on $(i, S)$, and the whole day is known at load time, this recursion is exact: no policy can achieve a lower cost under the rules.

**Implementation** ([`policy/dp.py`](backend/mall/policy/dp.py)): for each line, the transition is evaluated for all $C$ shelf levels and all candidate $y$ at once, as a NumPy array of shape $(\min(q,C)+1) \times C$. The transition itself is computed by the **same** `rules.walk_in` / `rules.online` functions the live mirror uses (R3). The argmin per shelf level is stored in a `uint8` table `choice[line][S]`.

### 2.2 Decision rule

When an online line arrives, `DPOptimalPolicy.decide(seq, item_id, qty, shelf_qty)` returns `choice[row(seq)][shelf_qty − 1]`: an O(1) lookup keyed by the mirror's current shelf level. The answer is always inside $[0, \min(q, S)]$, so the harness never clamps it (0 clamped lines on every run).

The policy balances three effects that the baselines each ignore:

1. **Pull cost now.** Each unit taken from the warehouse costs $o$ immediately. Inventory-Only pays this on every online unit.
2. **Lost walk-ins later.** Each shelf unit given away may cause a future walk-in line to be lost, costing $q \cdot p$ for the whole line, and $p > o$ for every item. Shelf-First ignores this and drains the shelf.
3. **Refill timing.** Emptying the shelf to exactly 0 triggers a refill that costs $C \cdot r$ and restores the shelf fully. Since $r < o$, draining the shelf into an online order just before a burst of walk-ins can be cheaper than pulling from the warehouse, and the DP finds exactly those moments.

Ties are broken towards the smallest $y$, and items are planned in sorted order, so the same input always produces the same decisions and cost (R6).

### 2.3 Complexity

Let $L$ be the number of order lines in the day (about 2.3 per event in the samples), $C \le 300$ the shelf capacity and $Q \le 15$ the maximum online quantity.

| Phase | Time | Space |
|---|---|---|
| Planning, `POST /day/load` | $O(L \cdot C \cdot Q)$ for the DP, plus $O(L)$ for each baseline replay | $O(L_{online} \cdot C)$ bytes for the choice tables, $O(C)$ for the rolling cost-to-go, $O(N)$ for the two baseline cost curves |
| Dispatch, `POST /day/events` | $O(k)$ per event with $k \le 6$ lines: one table lookup and one rule evaluation per line | $O(1)$ per event (plus the buffered ledger row) |

Worst case allowed by the spec (60 000 events × 6 lines, 80% online, $C = 300$): about 288 000 online lines and at most an 86 MB `uint8` choice table. A synthetic day at exactly these bounds (360 000 lines, sent as a 24.9 MB request body) was accepted and planned in **9.0 s**, against the 300 s limit. A size guard falls back to the cheaper baseline instead of rejecting a load if the table would ever exceed a configurable budget; this never triggers within the spec's bounds.

### 2.4 Evidence of optimality and correctness

- [`tests/test_dp_bruteforce.py`](backend/tests/test_dp_bruteforce.py): on 40 random small days, the DP's cost equals a brute-force search over every possible `from_shelf` sequence, and the DP's planned value equals the cost of replaying its own decisions.
- On both sample days, `scripts/check_samples.py` reproduces both baseline costs and the reference optimum exactly, and the harness confirms the same numbers end to end.

---

## 3. Empirical benchmark results

Measured with the unmodified harness at `--rate 0` against `docker compose up --build` on a fresh database (Docker Desktop on macOS, Apple Silicon).

### 3.1 Results comparison table

| Metric | Sample day 1 (30k events, 50% online) | Sample day 2 (35k events, 35% online) |
|---|:---:|:---:|
| **Total cost (C)** | 973,284,900 paise | 1,353,975,950 paise |
| **Refill cost** | 777,272,500 paise | 974,970,200 paise |
| **Online pull cost** | 177,687,600 paise | 223,612,650 paise |
| **Lost revenue** | 18,324,800 paise | 155,393,100 paise |
| **Cheaper baseline (C<sub>base</sub>)** | 2,485,934,450 paise | 4,431,194,650 paise |
| **Reference optimal (C<sub>opt</sub>)** | 973,284,900 paise | 1,353,975,950 paise |
| **Net savings (C<sub>base</sub> − C)** | 1,512,649,550 paise | 3,077,218,700 paise |
| **Day score (0 – 100)** | **100.00 / 100** | **100.00 / 100** |
| **Planning time (`/day/load`)** | 1.30 s | 1.43 s |
| **Throughput (`/day/events`)** | 591 events/s | 451 events/s |
| **Clamped lines** | 0 | 0 |
| **Failed events** | 0 | 0 |

### 3.2 Multi-day run without restarting

Immediately after the two sample days, seven generated days covering the spec's range (20 000 – 60 000 events, 20 – 80% online, skewed and seed-dependent hot items, bursts; generator in [`scripts/gen_day.py`](backend/scripts/gen_day.py)) were replayed on the same running containers:

| Day | Events | Online | Total cost (C) | Cheaper baseline | Savings | C equals DP optimum | Planning | Throughput | Failures / clamped |
|---|---:|---:|---:|---:|---:|:---:|---:|---:|:---:|
| `day_1` | 20,000 | 20% | 549,457,800 | 1,781,249,600 | 1,231,791,800 | yes | 0.51 s | 422 ev/s | 0 / 0 |
| `day_2` | 35,000 | 50% | 702,376,050 | 1,711,766,650 | 1,009,390,600 | yes | 1.21 s | 442 ev/s | 0 / 0 |
| `day_3` | 60,000 | 80% | 1,701,172,300 | 2,363,440,500 | 662,268,200 | yes | 2.60 s | 392 ev/s | 0 / 0 |
| `day_4` | 45,000 | 35% | 905,755,550 | 2,800,478,700 | 1,894,723,150 | yes | 2.07 s | 393 ev/s | 0 / 0 |
| `day_5` | 25,000 | 65% | 567,985,650 | 1,015,887,450 | 447,901,800 | yes | 1.01 s | 364 ev/s | 0 / 0 |
| `day_6` | 50,000 | 50% | 1,167,272,450 | 2,836,668,600 | 1,669,396,150 | yes | 2.01 s | 409 ev/s | 0 / 0 |
| `day_7` | 60,000 | 80% | 1,865,598,250 | 2,598,321,000 | 732,722,750 | yes | 2.63 s | 407 ev/s | 0 / 0 |

All nine days then appeared in `/days` and in the dashboard's history table with values equal to the harness's.

### 3.3 Performance commentary

- **Both sample days reach the optimum.** The planner is exact, so the score depends on whether the run completes cleanly, not on the traffic shape. Day 2 saves more in absolute terms because 65% of its events are walk-ins: Shelf-First drains shelves that those walk-ins need, and the lost lines it causes are expensive.
- **Planning is not a bottleneck:** about 0.5 – 2.6 s per day, against a 300 s limit.
- **Throughput is bounded by HTTP round trips.** The harness opens a new TCP connection for every event, and processing an event takes well under a millisecond. Through Docker Desktop's port forwarding the run reaches about 364 – 591 events/s; running the backend natively on the same machine reaches about 900 – 980 events/s. Either way a 60 000-event day finishes in a few minutes, against a 60-minute cap.
- **A bottleneck found and fixed during profiling.** At first, max-rate runs on macOS aborted after about 16 000 events. Because the harness opens a new connection per event and closes it first, every connection left a TIME_WAIT entry on the harness's side, and the 16 384 ephemeral ports ran out after about 18 seconds at ~900 requests/s. The backend now answers with `Connection: close`, so the server closes first and keeps the TIME_WAIT entries; the harness never runs out of ports ([`api/middleware.py`](backend/mall/api/middleware.py)).

---

## 4. Modularity and live-modification readiness

### 4.1 Policy decoupling (R1)

| Concern | Location |
|---|---|
| Policy interface | [`backend/mall/policy/base.py`](backend/mall/policy/base.py) — `Policy.plan(items, events)` and `Policy.decide(seq, item_id, qty, shelf_qty) -> int` |
| Optimal policy | [`backend/mall/policy/dp.py`](backend/mall/policy/dp.py) — `DPOptimalPolicy` |
| Baselines | [`backend/mall/policy/baselines.py`](backend/mall/policy/baselines.py) — `ShelfFirstPolicy`, `InventoryOnlyPolicy` |
| Policy registry | [`backend/mall/policy/__init__.py`](backend/mall/policy/__init__.py) — `get_policy(name)` |
| Rules (single source, R3) | [`backend/mall/sim/rules.py`](backend/mall/sim/rules.py) — `settle`, `walk_in`, `online`, `coerce_from_shelf` |
| Simulation mirror | [`backend/mall/sim/engine.py`](backend/mall/sim/engine.py) — `Simulator.apply_event`, `simulate_day` |

The engine only receives a `decide` callable, and the HTTP layer never imports a policy. Switching the live system to a baseline needs no code change: `POLICY=shelf_first docker compose up`. Adding a new policy is one class plus one registry entry.

**One source of truth for the rules (R3).** `rules.py` is written without value-dependent branches (arithmetic on booleans), so the same function runs on a Python `int` shelf level for the live mirror and the baselines, and on a NumPy array of every shelf level inside the DP. A test asserts the array and scalar forms agree for every shelf level, quantity and decision.

### 4.2 Live code modification: what would change

**Refill threshold becomes `S ≤ K` (e.g. `S ≤ 2`).**
- `rules.settle()` ([`sim/rules.py`](backend/mall/sim/rules.py), lines 28–34): `refilled = S == 0` becomes `refilled = S <= K`, with `K` read from the load payload or settings (R2).
- Nothing else in the simulation, baselines or DP changes: they all call `settle()`. The DP's state range `1..C` still covers every reachable level.
- Tests: add threshold cases to `tests/test_rules.py`; the brute-force test then re-validates the DP under the new rule.

**Variable batch refill (e.g. a fixed 50 units instead of restoring to `initial_shelf_qty`).**
- `rules.settle()`: return `S + batch * refilled` and `refilled * batch * p.refill_unit` instead of using `p.cap`.
- `ItemParams.refill_total` in [`sim/model.py`](backend/mall/sim/model.py) follows the same formula.
- In `DPOptimalPolicy._plan_item` ([`policy/dp.py`](backend/mall/policy/dp.py)) the state range must grow to `1..max(C, batch)`, because the shelf can now exceed its initial level; the validation of `shelf_qty ≤ initial_shelf_qty` (DB check constraint in `day_item`) is relaxed accordingly.

**Partial online fulfilment (a line may be dropped when the pull cost exceeds the margin).**
- `rules.online()` gains a `drop` argument: dropped units add lost revenue instead of pull cost, and `Outcome` / `LineResult` / `Metrics` gain a dropped-units counter.
- The decision becomes a pair `(y, drop)`: `Policy.decide` returns both, the DP minimises over the pair (still a small grid per line), and the response serialiser in `DaySession.process` adds the new field.
- The HTTP layer, storage layer and dashboard need only the new counter.

**Other likely changes.**

| Change | Where |
|---|---|
| New KPI | `metrics.py` (accumulate), `summary.py` (shape), `store/models.py` + migration, one KPI card |
| New item parameter | `ItemParams`, `api/validation.parse_items`, `DayItem` model, the rule that uses it |
| Different policy | new class in `policy/`, registry entry, `POLICY=<name>` |

---

## 5. Deployment

| | |
|---|---|
| **Live dashboard** | https://dp-mall.sudaynandan95.workers.dev |
| **Live API (read-only)** | https://dp-mall.sudaynandan95.workers.dev/api/v1/health, https://dp-mall.sudaynandan95.workers.dev/api/v1/days |
| **Hosting** | AWS EC2 (`t3.small`, Ubuntu 24.04, Mumbai), running the same `docker compose` stack |
| **Public access** | Cloudflare Worker on a free `workers.dev` subdomain ([`deploy/cloudflare-worker.js`](deploy/cloudflare-worker.js)) → Cloudflare Tunnel (HTTPS, outbound-only connection from the server) |

The server runs `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`. The production overlay ([`docker-compose.prod.yml`](docker-compose.prod.yml)):

- binds the backend and dashboard to `127.0.0.1` only and publishes nothing else; the AWS security group opens no web ports, because all public traffic arrives through the tunnel;
- makes the public API **read-only** ([`frontend/nginx.prod.conf`](frontend/nginx.prod.conf)): `GET` requests pass, any `POST` from the internet gets `403`, so visitors cannot load or replay days. Days are replayed on the server itself against `127.0.0.1:8080`;
- reads secrets (`POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY`) from a server-only `.env` ([`.env.production.example`](.env.production.example)).

Request path: browser → Cloudflare Worker (stable name, refuses non-GET requests, marks API responses `no-store`) → Cloudflare quick tunnel → nginx on the server → backend. The tunnel's own address changes only if its container is recreated; the Worker's `ORIGIN` constant is then the single line to update. With a domain on Cloudflare, the `cloudflared` service in the overlay runs a named tunnel instead (`CLOUDFLARE_TUNNEL_TOKEN`).

---

## Appendix

### API

All bodies are JSON; money is integer paise. Errors are `{"error": "<code>", "message": "<text>"}`.

| Method and path | Purpose |
|---|---|
| `GET /api/v1/health` | `200 {"status":"ok"}` once the database is reachable (`503 db_unavailable` otherwise) |
| `POST /api/v1/day/load` | validate and plan a whole day; `200 {"day_id","status":"ready","event_count","plan_ms","policy"}`. Accepts bodies up to 64 MB |
| `POST /api/v1/day/events` | process one event in order; walk-in `{"seq","type","status":"ok"}`, online `{"seq","type","lines":[{"item_id","from_shelf"}]}`. `409 out_of_order` with `expected`, `409 no_day_loaded`, `409 day_finished`, `400 invalid_payload` |
| `GET /api/v1/days` | finished days, oldest first: `day_id`, `total_cost`, `lost_revenue`, `savings_vs_baseline` |
| `GET /api/v1/day/{day_id}/summary` | KPIs and items table (`day_id` may be `current`). Baseline figures and savings are cumulative up to `events_processed`, so they equal the full-day values once finished |
| `GET /api/v1/day/{day_id}/events` | ledger: `?after_seq=&limit=` (ascending pages) or `?tail=N` (newest first) |
| `GET /api/v1/day/{day_id}/series` | chart series: cumulative cost of our run and of both baselines on a fixed grid of about 500 points (an addition to the required API) |

The summary's `items[]` also carries `name`, `category` and `initial_shelf_qty`, which the dashboard uses for search and the shelf-fill bar.

### Tests (R4)

`cd backend && .venv/bin/pytest` runs 101 tests:

| File | Covers |
|---|---|
| `test_rules.py` | the worked example of §2.10 (every one of its ten totals, total cost 730); lost walk-in lines never refill; refill fires exactly at 0; every clamping case (negative, above `min(q,S)`, `None`, non-numeric, booleans, floats); array form equals scalar form |
| `test_engine_metrics.py` | the mirror against an independent, deliberately naive copy of the harness simulation ([`tests/oracle.py`](backend/tests/oracle.py)) on 20 random days; per-item sums equal the totals |
| `test_baselines.py` | both baselines on a hand-computed day |
| `test_dp_bruteforce.py` | DP equals brute force on 40 random days; DP never worse than either baseline; determinism |
| `test_session.py` | a full day in memory: responses, snapshot, chart series, ring buffer, baselines-to-date, the size-guard fallback |
| `test_repo.py` | PostgreSQL round trip, ledger paging, reconciliation of ledger costs with totals, reloading a day replaces it |
| `test_api.py` | every endpoint and error code through HTTP; the backend's totals equal the oracle's for the decisions it returned; served-from-memory and served-from-database responses are identical |

`scripts/check_samples.py --items <items.csv> --day <day.json>` verifies both baselines and the DP optimum against a sample day's `meta.json` without starting any server.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `mall` | database credentials (used by both `db` and `backend`) |
| `DJANGO_SECRET_KEY` | `dev-insecure-key` | set a real value when deploying |
| `POLICY` | `dp_optimal` | `dp_optimal`, `shelf_first` or `inventory_only` |
| `ALLOWED_HOSTS`, `CORS_ALLOW_ORIGIN` | `*` | restrict when deploying |
| `VITE_API_BASE` (frontend build arg) | empty (same origin) | API origin when the dashboard is hosted separately |

### Project layout

```
.
├── docker-compose.yml          db (PostgreSQL 16), backend (:8080), frontend (:3000)
├── .env.example, .env.production.example
├── docker-compose.prod.yml     production overlay (localhost-only ports, read-only public API, tunnel)
├── deploy/cloudflare-worker.js  public entry point on workers.dev
├── backend/
│   ├── config/                 settings, URL root, ASGI entry point
│   ├── mall/
│   │   ├── api/                views, URL routes, validation, errors, middleware
│   │   ├── sim/                model.py (domain types), rules.py (spec rules), engine.py (mirror)
│   │   ├── policy/             base.py (interface), dp.py (exact DP), baselines.py
│   │   ├── store/              models.py, repo.py, migrations/
│   │   ├── metrics.py          totals and per-item aggregation
│   │   ├── session.py          one day in memory
│   │   ├── summary.py          JSON shapes shared by memory and database reads
│   │   └── service.py          use-cases and the live day
│   ├── scripts/                check_samples.py, gen_day.py
│   ├── tests/
│   ├── Dockerfile, entrypoint.sh
│   └── requirements.txt
└── frontend/
    ├── src/                    App, store (Zustand), polling hook, API client, formatting, components/
    ├── nginx.conf              static files + /api proxy
    └── Dockerfile              Node build stage → nginx
```

### Determinism (R6)

No randomness, no time-dependent decisions, items planned in sorted order, ties broken towards the smallest `from_shelf`, and every database read has an explicit `ORDER BY`. The test suite plans the same day twice and compares every decision table.
