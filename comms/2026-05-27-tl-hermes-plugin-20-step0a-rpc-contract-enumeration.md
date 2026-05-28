# #20 Step 0a — Track-P ↔ Hermes-server surface contract enumeration (read-only)

**Date:** 2026-05-27 · **From:** tl-hermes-plugin (#20 integration lead) · **Status:** Step 0a deliverable (read-only; no edits). Basis for Step 0b co-enumeration with PM-Hermes. The #1 de-risk (plan L474: prior 4 Hermes review-gate rounds were underspecified-contract/wiring bugs).

---

## §0 KEY RECONCILIATION (read this first — the load-bearing de-risk)

The brief frames Step 0a as enumerating the **"admin-socket RPC contract"** and names `argus/hermes/admin_socket_client.py` as primary source. **Investigation shows that framing is V1/V2 and superseded under (A):**

- **`argus/hermes/admin_socket_client.py` is a V1 ZMQ admin-socket CONSUMER** (Argus Phase-G path-γ): it connects to `ipc:///run/orchestrator/admin.ipc` (the **now-RETIRED** orchestrator-daemon's admin REP socket — dead per the daemon retirement) and POLLS `agent-list`/`audit-query`/`agent-queue`/`dry_run_launch` to rebroadcast audit events. It is **monitoring/reconciliation plumbing, NOT the plugin's tool-call path.**
- **Track-P does NOT import or call `admin_socket_client.py`** (grep `plugins/hermes/` → NONE). Under (A), the ZMQ daemon + admin-socket are DROPPED (hermes-minimal-scope §7; AGREED §0).
- **The REAL Track-P → Hermes-server surface = the HTTP/MCP surface** via `HermesBrokerClient` over the `HermesTransport` seam (AGREED §1; `plugins/hermes/hermes_client.py`). `get_broker()` returns `HermesBrokerClient(LiveHermesTransport())`; **`LiveHermesTransport` is the LOUD stub** (raises until Track-H lands) — **the e2e's whole job is wiring it to PM-Hermes's real Track-H server.**

⇒ **Co-enumeration (Step 0b) must agree the AGREED §1 HTTP/MCP surface below (§1), NOT the V1 admin-socket RPCs (§3).** Handing PM-Hermes a V1 admin-socket surface Track-P doesn't use would re-create the exact underspecified-contract bug class this step exists to prevent. The canonical authority is hermes-minimal-scope **§9–§10** + AGREED §1 (both = HTTP/MCP), which the brief also cites.

---

## §1 The ACTUAL Track-P → Hermes-server surface (what the e2e validates; what Track-H must expose)

The `HermesTransport` protocol (`hermes_client.py:108-136`) — 6 methods wrapping the AGREED §1 Hermes tools/resources. `LiveHermesTransport` (the stub) is what gets wired to the real server. For each: args(types) · returns · errors · consumer.

| Transport method → Hermes surface | Args (types) | Returns | Errors | Consumer (plugin) |
|---|---|---|---|---|
| `transport_send` → **`hermes_message`** | `sender_uuid:str, recipient_uuid:str, content:str` | `{msg_id:str(uuid4), send_state:pending\|ack\|failed, seq:int, recipient_uuid:str, ts:float}` (durable-before-return) | non-broker asserting other sender → reject; transport down | `send_message`, `internal_send`, `scheduler` fire |
| `transport_read` → **`hermes_read`** (bare) | `message_uuid:str` | `{msg_id, sender_uuid, recipient_uuid, content, seq, ts, read_state:read}` (only unread→read transition) | `message_not_found` (RejectError) | `read_message`, `ack_message` (folded) |
| `transport_register` → **`hermes_register`** | `session_id:str, hermes_id:str, correlation_token:str` | `{hermes_id, registered:bool, prior_connection_evicted:bool, inbox_unread:int}` | bad token / dup | `spawn` (post launch-verify) |
| `transport_reassign` → **`hermes_reassign`** [PRIVILEGED, broker-only] | `session_id:str, hermes_id:str` | `{reassigned:bool, hermes_id, prior_session_id:str\|None}` | non-broker → reject | relaunch/resume inbox-continuity |
| `transport_view_inbox` → **`hermes://inbox/{hermes_id}`** resource | `hermes_id:str, state:unread\|read\|all, limit:int, before_seq:int\|None` | `list[{msg_id, sender_uuid, recipient_uuid, preview(~100ch CR-stripped), seq, ts, read_state}]` (read-state-NEUTRAL) | non-broker reading other inbox → reject | `list_agents` progress / observability |
| `transport_dlq` → **`hermes://dlq/{sender_uuid}`** resource | `sender_uuid:str, limit:int` | `list[{msg_id, recipient_uuid, preview, seq, ts, send_attempts}]` | — | `dlq_list` |

**Cross-cutting server invariants the e2e asserts (AGREED §1.3/§1.4/§3/§7):** msg_id = Hermes-assigned uuid4, plugin NEVER synthesizes (round-trips identically); single-status ONE row per message (no divergent view); per-recipient monotonic `seq` (server-assigned under store write-txn); broker-credential connection-level privilege (non-broker can't assert arbitrary sender); SSE-reconnect keyed by durable `hermes_id` (evict stale stream); backpressure = coalesced "N unread" (≤1 pending wake/session); read-state-neutral container; `ack`≠delivery/wake guarantee.

---

## §2 The 12 `mcp__hermes__*` tools → server-side call map (names PRESERVED — confirmed, all 12 intact)

| Tool | Crosses to Hermes server? | Server call / routing |
|---|---|---|
| `send_message` | **YES** | resolve_address (Phase-2 core) `#name→agent_id` → RouterGate authority (§2.1) → `transport_send`/`hermes_message` |
| `read_message` | **YES** | `transport_read`/`hermes_read` |
| `ack_message` | **YES (folded)** | → `transport_read` (reading IS the ack) |
| `dlq_list` | **YES (resource)** | `transport_dlq`/`hermes://dlq/{caller}` |
| `spawn` | **PARTIAL** | core spawn-verify (`verify_launch`, Phase-6 session_safety) → on verified, `transport_register`/`hermes_register` |
| `kill_agent` | **NO (server)** | **Phase-6 `process_tree_sigkill`** (session_safety adapter) — NOT a bare admin-socket kill (plan L459; PA-1, no orphan PID) ✓ |
| `list_agents` | **NO** | Argus session registry (claimed_sessions + hermes_names) — core/Argus domain |
| `audit_query` | **NO** | plugin/core audit DB (`_write_audit_row` chain) |
| `budget_report`/`budget_set` | **NO** | Phase-5 budget provider seam (LOUD stub until P5 — `budget_not_built`) |
| `register_name`/`deregister_name` | **NO** | friendly-name resolver (Hermes is pure-UUID; no name table) |

**⇒ Only `send_message`/`read_message`/`ack_message`/`dlq_list`/`spawn`(register) cross to the Hermes server.** The e2e server-validation scope is §1's surface; the rest validate against core/plugin (separate).

---

## §3 `admin_socket_client.py` V1 admin-socket RPCs — enumerated + DISPOSITION (NOT the Track-P tool surface)

For completeness (the brief's named source). These are the V1 ZMQ admin RPCs the Argus monitoring consumer polls — **superseded under (A); Track-P does not use them; `argus/hermes/` is core (TL-Argus owns edits/disposition — flagged, not edited).**

| V1 admin RPC | Args | Returns (consumed fields) | Disposition under (A) |
|---|---|---|---|
| `agent-list` | — | `{agents:[{agent_id, status, ...}]}` | RE-HOMES to Artemis-core (AGREED §7-G; session registry is core, not Hermes) |
| `audit-query` | `{agent_id, limit≤200}` | `{events:[{event_type, agent_id, trace_id, timestamp, payload}]}` | audit is core/Argus domain (not the minimal Hermes server) |
| `agent-queue` | `{agent_id}` | `{messages:[{msg_id,sender,type,state,created_at}], (unread,last_sent_at,last_read_at — stubbed)}` | inbox/unread → the `hermes://inbox` RESOURCE (§1 `transport_view_inbox`); status store on Hermes |
| `dry_run_launch` | `{agent_id, role, parent_id, workdir?}` | `{status, ...}` | RE-HOMES to Artemis-core spawn primitive (AGREED §7-G) |

**FLAG for TL-Argus (core-package disposition; do NOT edit — read-only):** `admin_socket_client.py` + its consumers (`event_rebroadcast.py`, `inbox_state.py`, `reconciliation.py` in `argus/hermes/`) are V1 ZMQ-admin-socket monitoring plumbing targeting the retired daemon. Under (A) they are dead/superseded; their CONCERNS re-home (audit/agent-list → core; inbox/unread → the Hermes inbox resource; #60-G surface). Their V3 disposition (archive vs. re-home vs. delete) is a TL-Argus/core call — surfaced here, out of #20-e2e scope (the e2e validates §1, not these).

---

## §4 Required notes (brief items a–d)

- **(a) Gaps to confirm with PM-Hermes (Step 0b co-enumeration):** confirm the Track-H server exposes EXACTLY §1 — esp. (1) the **message-container + DLQ RESOURCE URI scheme** (`hermes://inbox/{hermes_id}?state=&limit=&before_seq=`, `hermes://dlq/{sender_uuid}`); (2) the **registry-status resource** exposing per-`hermes_id` `{registered, connection_active}` (AGREED §5 — `verify_launch`'s REGISTERED keys on `connection_active`); (3) the **correlation-token handshake** field-placement on MCP `initialize` (AGREED §4 [PIN-AT-BUILD, Hermes-owned]); (4) the **broker-credential** connection-privilege mechanism (AGREED §3); (5) `msg_id`=uuid4 + per-recipient `seq` shapes (AGREED §1.3); (6) `ack_message`→`hermes_read` fold + `dlq` keyed-by-sender confirmed both sides; **(7) INBOX-STATUS AGGREGATES — flagged GAP (from TL-Argus):** `admin_socket_client.pull_inbox_snapshot` (`:295-348`) carries **V1 TODO stubs** for `unread` / `last_sent_at` / `last_read_at` (a Hermes-side PR that never landed). **GAP: does the V3 Track-H server expose these aggregates** (unread count + last-sent/last-read timestamps per `hermes_id`), or does the plugin/consumer **DERIVE** them from the §1 inbox-resource per-message rows (`read_state` + `ts`)? The single-status store (AGREED §1.4) makes unread-count derivable (`count(read_state=unread)`); `last_sent_at`/`last_read_at` need either a server aggregate or client derivation from row `ts`. **→ Step-2 msg-status core-fix candidate** (TL-Argus core domain — the `admin_socket_client`/`inbox_state`/`reconciliation` consumers): the Step-2 message-status e2e (read/unread correctness, no multi-fire of an already-read `msg_id`) depends on these being correct through the REAL path; the V1 stubs must resolve (server-provides OR documented client-derivation) before/at Step-2. **This is the one open shape-gap; no net-new TOOL is missing from §1.**
- **(b) `kill_agent` routing:** → Phase-6 `process_tree_sigkill` (session_safety), NOT a bare admin-socket kill — CONFIRMED in code (`tool_shim.kill_agent`); e2e asserts no orphan PID.
- **(c) `not_wired`/stubs the e2e must exercise:** `LiveHermesTransport` (the LOUD stub — the e2e replaces it with the real-server transport; this is the central wiring of Step 1); the Phase-6 `_SessionSafetyAdapter` (now backed by real `argus.exec.session_safety`); budget provider (LOUD `budget_not_built` — plugin/core, NOT server-scope, exclude from the e2e server-validation). No `return dict(_STUB)` tools remain (all 12 wired).
- **(d) `mcp__hermes__*` names:** all 12 PRESERVED (confirmed — manifest + tool_shim); none renamed.

---

## §5 Co-enumeration plan (Step 0b — waits for CEO seam-live + pm-artemis go)
Bring §1 (the HTTP/MCP surface) to PM-Hermes; reconcile against the real Track-H server's exposed surface; resolve any shape deltas → the AGREED Track-P↔Track-H contract for the e2e (Steps 1-3). The §0 reconciliation (HTTP/MCP, not admin-socket) is the first thing to align so we co-enumerate the right surface.

**Ping:** Step 0a DONE (read-only, no edits). Awaiting pm-artemis go on Step 0b (post CEO seam-live confirm).
