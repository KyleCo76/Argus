# Tier C §2.1.3 Daemon Concurrent-Session Capacity — Discovery Verdict

**Worker:** tier-c-harness-daemon-discovery-w1
**Date:** 2026-05-23
**Source HEAD:** 8421f9d4d9860b467851e821bd7f01f9d8e5962f (hermes repo)

---

## §1 — Q1: Current concurrent-session capacity

**Cap is established by four independent ceilings; none bind below N=10.**

### 1a. ZMQ ROUTER socket (agent data plane)

`SOCKET_HWM = 1000` applied to both `SNDHWM` and `RCVHWM` on the single
`zmq.ROUTER` socket bound at the agent IPC endpoint.

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:32` — `SOCKET_HWM = 1000`
- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:143-144` — `setsockopt(zmq.SNDHWM, 1000)` + `setsockopt(zmq.RCVHWM, 1000)`

ZMQ ROUTER natively multiplexes N concurrent DEALER connections (one DEALER
per sidecar). No per-connection ceiling below HWM=1000 exists at the
socket layer. **Effective concurrent-agent cap: 1000 at the ZMQ layer.**

### 1b. ZMQ admin REP socket (control plane)

Single `zmq.REP` socket bound at the admin IPC endpoint.

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:150-153` — `socket(zmq.REP)` + `setsockopt(SNDHWM/RCVHWM, 1000)` + `bind`

REP socket **serializes** requests: one `recv_multipart` + `_handle_admin_message`
per `_poll_once` iteration. Concurrent REQ connections (orchestrator-ctl,
sidecar `query_admin`, standalone MCP) are buffered at the ZMQ socket level up to
HWM=1000 and served one-at-a-time. This is a throughput limitation, not a
correctness blocker.

At N=10 with admin queries completing in <1ms each and `ctl.py` default
timeout=5000ms, effective latency for the slowest query ≈ 10 × ~1ms = ~10ms —
well within the 5s timeout.
- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/cli/ctl.py:125-137` — short-lived REQ per invocation, 5000ms RCVTIMEO
- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/wrapper/sidecar.py:152-153` — persistent REQ socket + `_admin_lock` (per-sidecar serialization)

### 1c. SQLite connection model

Single `sqlite3.Connection` per DB (`state_db` + `audit_db`), no pool.
All DB operations are executed within the single asyncio event loop — effectively
single-threaded; no concurrent writers possible even with N=1000 agents.

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:56-58` — single `state_db: sqlite3.Connection`, single `audit_db: sqlite3.Connection` constructor args

### 1d. Per-agent in-memory state

`_routing_ids`, `_verified_connections`, `_agent_sessions`, `_queue_depth`
are all plain Python dicts (O(N) unbounded scaling). No hardcoded limit on
concurrent registered agents.

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/router.py:159`, `169`, `180`, `183` — four separate dicts, all unbounded

**Summary:** effective concurrent-session cap is ZMQ HWM=1000 (agent plane) and
HWM=1000 (admin plane). No ceiling exists below N=1000 in the current code.
N=10 is 1% of either limit.

---

## §2 — Q2: Single-session-assumption code paths

**One single-session assumption exists — bounded to same agent_id, not cross-agent.**

### 2a. ROUTER_HANDOVER=1 (per-agent one-sidecar invariant)

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:146`

```python
self._agent_router.setsockopt(zmq.ROUTER_HANDOVER, 1)
# Bug #18n: replace stale route on sidecar respawn. Side effect: a duplicate
# sidecar with the same agent_id silently disconnects the original
# (operator invariant: one-sidecar-per-agent-id, enforced by launch scripts).
```

This enforces: **for a given agent_id, at most one active sidecar at a time.**
A second sidecar registering with the same `agent_id` silently terminates the
first via ZMQ routing-id overwrite.

**Impact for N≥10 test:** Irrelevant as long as the test uses N *distinct*
agent_ids (one sidecar per test agent). If the harness re-uses agent_ids across
concurrent sessions it will cause silent disconnects. The harness MUST use unique
agent_ids per concurrent session.

### 2b. _agent_sessions: one session_key per agent_id

- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/router.py:180` — `_agent_sessions: dict[str, str]`
- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/router.py:1079-1080` — session_key minted at REGISTER, stored per agent_id

Each REGISTER mints a new `session_key = secrets.token_hex(16)` and overwrites
the prior entry. Per-agent, only one active session_key at a time. Same
impact boundary as ROUTER_HANDOVER: per-agent, not cross-agent.

### 2c. No global singleton assumptions

No code assumes exactly one connected sidecar globally. The registration token
system, hierarchy, routing maps, and queue-depth tracking all key on `agent_id`
strings. With distinct agent_ids the N=10 scenario has zero cross-session
interference.

---

## §3 — Q3: N≥10 stress observations (static analysis only; no runtime)

### (a) ZMQ socket-limit errors

**Not expected.** `SOCKET_HWM=1000` on both ROUTER and admin REP sockets.
N=10 is 1% of HWM. ZMQ ROUTER multiplexes DEALER connections at the kernel
level; no per-connection resource allocation within the socket above HWM. No
file-descriptor pressure expected either: 10 IPC connections at N=10 is
negligible.

### (b) SQLite WAL contention beyond expected

**Not expected at N=10; inherently bounded by the asyncio event loop.**

WAL mode allows concurrent readers + single writer
(`/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:145`).
But all DB writes originate from `_handle_agent_message` and
`_handle_admin_message`, both called sequentially within the single asyncio
`_poll_once` loop
(`/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:194-213`).
There is no multi-threaded concurrent write path. The single asyncio loop is the
sole writer; `busy_timeout=5000` provides 5s headroom for any transient lock
contention from the livetest SQLite file being on a slower FS.

### (c) ROUTER socket identity collision

**Not expected** provided harness uses distinct agent_ids per session.

MA1 invariant
(`/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/router.py:1083`):
`routing_id == agent_id.encode()`. Each agent_id produces a unique routing_id
bytes value. 10 distinct agent_ids = 10 distinct routing_ids = no ROUTER identity
collision.

If the harness reuses an agent_id across concurrent sessions, ROUTER_HANDOVER
will silently overwrite the prior routing entry — not a "collision" in the error
sense, but behaviorally incorrect for the test. Harness MUST use unique agent_ids.

### (d) Admin-socket queue overflow

**Not expected at N=10.** ZMQ buffers incoming REQ messages up to HWM=1000.
At N=10, with 10 concurrent short-lived ctl queries or sidecar `query_admin`
calls, the queue depth is at most 10 — well within HWM=1000.

The throughput concern is serialization latency: with POLLER_TIMEOUT_MS=1000
(`/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/server.py:35`),
and each admin query completing in <10ms, worst-case latency for the 10th
concurrent caller ≈ 10 × 10ms = 100ms, still inside the default 5000ms ctl
timeout. No overflow; modest serialization latency only.

---

## §4 — Q4: SQLite tunables

All pragmas applied in `get_connection()`:

| Pragma | Value | Source |
|--------|-------|--------|
| `journal_mode` | `WAL` | `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:145` |
| `synchronous` | `NORMAL` | `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:146` |
| `busy_timeout` | `5000` (ms) | `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:147` |
| `temp_store` | `MEMORY` | `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:148` |
| `foreign_keys` | `ON` | `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:149` |

**WAL** enables non-blocking concurrent reads during writes.
**NORMAL** synchronous mode is safe with WAL (durability maintained at WAL
checkpoint boundary). **5000ms busy_timeout** provides generous write-lock
headroom. These settings are well-suited for N=10+ concurrent access.

No per-session connection pool: the daemon opens one `state_db` connection and
one `audit_db` connection at startup, reused for the lifetime of the daemon.
- `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/db.py:138-150` — `get_connection()` full pragma block

---

## §5 — Q5: VERDICT

```
EXISTING-CAP-OK
```

The current livetest Hermes daemon implementation supports N≥10 concurrent
sidecar sessions without code changes or configuration tweaks. The binding
constraints are:

1. **ZMQ HWM=1000** — no action needed at N=10
2. **Admin REP serial throughput** — serializes admin queries, but latency is
   <100ms at N=10 vs 5000ms timeout — acceptable
3. **Asyncio single-thread event loop** — all DB writes serialized; no WAL
   contention scenario possible
4. **One-sidecar-per-agent_id invariant** — harness must use distinct agent_ids
   per concurrent session (enforcement already in launch scripts; harness must
   respect the same invariant)

No daemon code change or config tunable is required for §2.7 concurrency stress
at N=10.

---

## §6 — Q6: Patch scope (if PATCH-NEEDED)

N/A — verdict is EXISTING-CAP-OK.

---

## §7 — Q7: Config-doc text (if CONFIG-ONLY)

N/A — verdict is EXISTING-CAP-OK.

The one operational requirement is harness-side (not daemon config): unique
`agent_id` per concurrent test session. This is already enforced by launch
scripts per the server.py:146 comment; no daemon config text needed.

---

## §8 — Confidence + caveats

**Confidence: HIGH (static analysis)**

All four Q3 sub-questions were analyzed via direct source inspection with
LC-T4 symbol verification. No runtime execution performed (per Strategy 1
mandate).

**Caveats:**

1. **Admin REP serialization latency** scales linearly with N. At N=50+
   concurrent ctl invocations with heavier queries (e.g., `audit-query` reading
   200 rows), the 5s timeout could become tight. N=10 is safe; N=50 warrants a
   re-check. The latency concern is not a correctness issue.

2. **Distinct agent_id requirement** is a harness invariant, not a daemon
   config. If the Tier C harness re-uses agent_ids across concurrent sessions
   (e.g., re-using `test-agent-1` in back-to-back test runs without
   de-registration), ROUTER_HANDOVER will silently terminate prior sessions. The
   harness scaffolding must generate unique agent_ids or clean up registrations
   between concurrent test slots.

3. **IPC socket file permissions** (`ipc://...argus-v2-livetest/...`): livetest
   IPC sockets are `0o600` (server.py:158-159). All N concurrent sidecars must
   run as the same Unix user — standard for livetest environment.

4. **Static analysis only**: this verdict is based on code path inspection.
   Runtime pathologies (e.g., Linux IPC buffer limits, file-descriptor ulimit,
   FS latency on livetest SQLite path) cannot be ruled out without a runtime
   smoke test. Given the conservative HWM=1000 and 5s timeouts, these are
   low-probability concerns at N=10.
