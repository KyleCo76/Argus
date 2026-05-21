# II.2 Entry-Deliverable Q2 — Argus Daemon Concurrency Benchmark

**Date:** 2026-05-21
**Worker:** ii2-concurrency-benchmark-w1 (sonnet INVESTIGATION)
**Parent:** tl-hermes-migration
**Authority:** PM-Argus DISPATCH-NOW 11:31Z; CEO §13 verdict addendum 11:35Z

---

## §1 — Method

- **Tooling:** Python 3.12 + asyncio + httpx 0.28 (HTTP/1.1; no keep-alive pooling)
- **Script:** `argus/scripts/bench_argus_concurrency.py` (committed; reusable for post-II.2 delta)
- **Target:** `http://127.0.0.1:8765/sse` — Argus daemon SSE endpoint
- **Auth:** single bench session token inserted directly into `sessions` table (`INSERT ... status='active'`); `X-Argus-Token` header on every request
- **Measurement:** SSE connection-establishment latency — time from GET `/sse` to receipt of `event: endpoint` / `data: /messages/?session_id=<hex>` line
- **What this exercises:** `XArgusTokenAuthMiddleware` (DB lookup per connection) + asyncio task scheduling + `SseServerTransport.connect_sse()` + endpoint event emission
- **What this does NOT exercise:** full MCP tool dispatch RTT (initialize + tools/call round-trips); those require a second-tier benchmark post-II.2
- **Concurrency model:** `asyncio.gather` fires N simultaneous coroutines; each opens a dedicated HTTP/1.1 connection; exits as soon as endpoint event received
- **Inter-tier pause:** 2s to allow event loop to drain between tiers

---

## §2 — Pre-flight state

- **Daemon was NOT running** at investigation start. TL-authorized self-start (go-ahead in Hermes STATUS_REPORT, trace fc8e2cc2).
- **Start command:** `cd argus; nohup .venv/bin/python -m argus.daemon.server > /tmp/argus-bench-daemon.log 2>&1 &`
- **Data dir:** `~/.local/share/argus/argus.db` (existing DB; survived daemon startup migrations intact)
- **Daemon PID:** 3302349; bound `127.0.0.1:8765` (localhost only)
- **Pre-benchmark RSS:** 66,108 KB (64.6 MB)
- **Pre-benchmark CPU:** 1.3% idle
- **Plugin state at boot:** hermes + workforce plugins unhealthy (expected; sidecars not running in bench context; no effect on SSE/auth measurement)
- **Daemon lifecycle:** killed cleanly (`kill 3302349`) at benchmark completion; left no open port

---

## §3 — Baseline results

Measurement: p50/p95/p99 SSE connection-establishment latency (ms); 0 warm-up rounds.

| N concurrent | p50 (ms) | p95 (ms) | p99 (ms) | error rate |
|---|---|---|---|---|
| 5  | 7.7  | 9.8  | 10.2 | 0% |
| 10 | 13.3 | 13.8 | 13.9 | 0% |
| 20 | 23.3 | 24.9 | 25.0 | 0% |
| 30 | 50.7 | 51.6 | 51.8 | 0% |

**Observation:** Clean linear scaling N=5→N=20 (~2.4ms/connection). Super-linear step at N=20→N=30: latency more than doubles (25ms → 51ms). Possible cause: asyncio event loop scheduling overhead crossing a scheduling quantum, or SQLite WAL read-lock contention under 30 simultaneous DB queries. Error rate 0% throughout.

---

## §4 — Stretch results

| N concurrent | p50 (ms) | p95 (ms) | p99 (ms) | error rate |
|---|---|---|---|---|
| 50  | 60.5  | 63.2  | 63.5  | 0% |
| 100 | 121.7 | 135.6 | 135.9 | 0% |

**Observation:** N=30→N=50 sub-linear growth (51ms → 61ms, +20%). N=50→N=100 roughly linear (~2x). p99 peaks at 135.9ms at N=100 — well short of 1000ms breakpoint criterion. No errors at any stretch tier. Degradation is graceful, not cliff-like.

---

## §5 — Findings

### §5.1 — Latency scaling characterization

**Sub-linear to linear overall:** p95 scales from 9.8ms (N=5) to 135.6ms (N=100). Ratio = 13.8x for a 20x concurrency increase — sub-linear throughput-wise. The N=20→N=30 step-function (+26ms) is the single notable non-linearity; all other tiers grow smoothly.

### §5.2 — Degradation breakpoint

No breakpoint found in tested range. p99 never exceeds 136ms (criterion: >1000ms). Error rate 0% across all tiers. The daemon handles N=100 concurrent SSE auth+connect cycles without connection refusal or timeout.

### §5.3 — Memory and CPU growth

- **Pre-bench RSS:** 66,108 KB; **post-bench RSS:** 75,556 KB; **delta:** +9,448 KB (9.2 MB)
- Delta occurred across the full benchmark run (all 6 tiers + inter-tier pauses); no runaway growth observed
- 9.2 MB total < 100 MB scaling-issue threshold — acceptable

### §5.4 — Comparison to memo §2.8.6 Q2 headroom expectation

Typical fleet: 5–30 concurrent sessions. At N=30: p95 = 51.6ms. This is the worst-case for expected operating range. **Headroom confirmed.**

### §5.x — VERDICT (CEO §13 pre-finalization axis)

Applying TL/CEO verdict thresholds (11:35Z addendum):

| Criterion | Threshold | Observed | Pass? |
|---|---|---|---|
| (a) p95 @ N=30 < 100ms | <100ms | 51.6ms | ✓ PASS |
| (b) p95 @ N=30 > 500ms → escalate | >500ms | 51.6ms | ✓ NOT triggered |
| (c) error rate > 1% at any N | >1% | 0% all tiers | ✓ PASS |
| (d) degradation breakpoint: p99 > 1000ms | >1000ms | 135.9ms peak | ✓ No breakpoint |
| (e) memory growth > 100MB | >100MB | 9.2 MB | ✓ PASS |

**OVERALL VERDICT: CONFIRMED** — Argus daemon SSE concurrency headroom is confirmed for typical fleet sizes (5–30 sessions). Option A architecture is NOT questioned by this benchmark.

---

## §6 — Implications for II.2 post-port baseline

- **This benchmark is the pre-II.2 floor.** The II.2 migration adds router+audit work to every tool-call path (permission check + audit_log INSERT per call). That overhead is NOT reflected here — this measures bare SSE auth + connect only.
- **Estimated post-II.2 overhead:** +2–15ms per connection (one RouterGate.check() call = in-memory dict lookup; one audit_log INSERT = SQLite write). At N=30, if overhead = 15ms, p95 becomes ~67ms — still within 100ms threshold.
- **Recommendation:** Re-run `scripts/bench_argus_concurrency.py` AFTER II.2 W1–W4 land with the same BENCH_TOKEN approach for apples-to-apples delta. The N=20→N=30 step-function is the watch-point: if II.2 audit writes create additional SQLite lock contention, this step could move to N=15–20.
- **Second-tier benchmark needed:** full MCP initialize + tools/list RTT (not just SSE connection establishment). This script does not yet cover that; it should be added as a second function for the post-II.2 run.

---

## §7 — Open questions / surface to PM-Argus

1. **N=20→N=30 step-function:** Likely SQLite WAL read-lock contention under 30 simultaneous auth DB lookups OR asyncio scheduling quantums. Worth profiling with `EXPLAIN QUERY PLAN` + asyncio debug mode if the step shifts post-II.2. Not blocking now (51ms is safe), but flag for II.4 upgrade-pattern planning.
2. **Daemon was not running:** The existing system is issuing POST /hooks/event to 127.0.0.1:8765 (logged as 401 at boot). This implies the fleet expects the daemon to be running. CEO/PM-Argus should verify daemon lifecycle management is wired (systemd unit or launch-script integration) before II.2 ships.
3. **Auth model for benchmark re-runs:** Direct DB INSERT for bench sessions is clean but bypasses `register_session()` audit trail. Post-II.2, a `--bench` flag on the daemon or a dedicated bench-token endpoint would be cleaner for repeated delta runs.
4. **Plugin tools not measured:** At N=100 the aggregator's plugin tool list is evaluated per `list_tools()` call. With hermes + workforce plugins healthy, this adds ~1 DB read per call. The N=100 p95 could shift slightly upward with plugins healthy.
