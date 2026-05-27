> **⚠ SUPERSEDED 2026-05-27 → see `2026-05-27-tl-hermes-plugin-server-contract-AGREED.md` (AGREED v1.0, 1-round convergence with PM-Hermes).** This DRAFT is retained for provenance only.

# Plugin ↔ Hermes-Server Integration Contract — DRAFT v0.1

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Status:** DRAFT — proposed by the plugin side, **NOT yet agreed**. PM-Hermes (Hermes-server owner) is not yet live; cross-PM agreement is PENDING. Route: tl-hermes-plugin → pm-artemis → CEO → PM-Hermes.

**Purpose:** This is my FIRST deliverable, before any plugin code (the #1 V1 failure mode per PM-Hermes's META, banked n≥4: *underspecified contracts at boundaries*). It enumerates **exactly** the boundary between the Argus-Hermes **plugin** (Track P, mine) and the standalone **Hermes server** (Track H, PM-Hermes's), with shape-agreement as the integration-test target. msg_id must AGREE on both sides (Memory 2 #3 — V2's synthesized-vs-assigned id mismatch wedged the daemon).

**Canonical basis:** `hermes-minimal-scope-design-notes.md` §1–§10; `artemis-core-architecture-design.md` §3/§9/§10; plan Phase 3 Track P; the canonical event-name table §2.3/§4; PM-Hermes `#60` carry-forward recovery Memory 2/3/4.

**Convention for every clause below:**
- **[P-ASSERTS]** — the plugin owns this; stated so PM-Hermes can verify it doesn't conflict with the server.
- **[H-PROVIDES]** — the Hermes server must provide this; the plugin DEPENDS on it (the #60 (b) verify-list).
- **[OPEN→PM-Hermes]** — a genuine question only PM-Hermes can resolve (signatures, URI scheme, internal store shape).

---

## 0. The boundary in one breath

Dependency is **strictly one-directional: plugin → Hermes's exposed HTTP/MCP surface.** Hermes never knows Artemis exists. The plugin holds a **single privileged broker connection** to Hermes and is the **SOLE sender** — regular sessions never call `hermes_*` directly (load-bearing security, §3/#60-B). The Hermes server's *own* surface is tiny: **3 tools + 1 resource + 1 privileged tool**. The 12 `mcp__hermes__*` names are **plugin-layer behaviors**, NOT server primitives — most do not cross this boundary at all (§2).

---

## 1. Hermes server surface the plugin calls (the actual boundary)

Per hermes-scope §2 (placeholder names; **PM-Hermes finalizes exact signatures** [OPEN→PM-Hermes]). Transport = the shared **HTTP/SSE MCP server** (NOT the dropped ZMQ admin-socket; `argus/hermes/admin_socket_client.py` is V1 and superseded).

### 1.1 Tools

| Hermes tool | Plugin calls it for | Shape the plugin needs |
|---|---|---|
| `hermes_message(sender_uuid, recipient_uuid, content)` | `send_message` after name-resolution + sender attribution; the internal-send primitive; scheduled-message fire | returns **send-state** + the **canonical msg_id** (§4). `sender_uuid` is **explicit** so the broker sends AS any session (§3). |
| `hermes_read(message_uuid)` | `read_message` | returns full content + transitions `unread → read` (the ONLY read-state transition; §4). |
| `hermes_register(hermes_id, wake-target)` | session registration when Artemis is present (Artemis owns the hook; still registers with **Hermes**) | maps `hermes_id` → connection/wake-target. One CLI/tool primitive, same path solo or Artemis-present. |
| `hermes_reassign(session_id, hermes_id)` **[PRIVILEGED — broker only]** | relaunch/resume inbox-continuity: re-point a new `session_id` at its durable `hermes_id` | sessions **cannot** call this; only the plugin broker. |

### 1.2 Resource

| Hermes resource | Plugin uses it for | Shape the plugin needs |
|---|---|---|
| message-container (MCP **resource**, not a tool; URI scheme [OPEN→PM-Hermes]) | observe unread/read progress without a per-sender status tool (there is **NO `hermes_message_status` tool** — §2 of scope doc); `argus_view_messages` wraps it + joins friendly-names on the way out | per message: **msg_id / sender_uuid / first ~100 chars (CR-stripped)**; default = caller's own unread; **privileged caller may query a SPECIFIED session's container**; **read-state-neutral** (browsing must NOT mark read). |

### 1.3 Wake (NOT a plugin-called API — stated for completeness)

The wake (`notifications/claude/channel` push, "you have N unread", <100 chars) is **Hermes server → session directly**; the plugin is **never in the wake path** (artemis-core §10). The plugin only *observes* wake outcomes via Artemis idle/working state (escalation §9 of scope doc). [H-PROVIDES] the channel push; [P-ASSERTS] the force-wake / unread-reminder escalation on top.

---

## 2. The 12 `mcp__hermes__*` tools — which cross the boundary (CRITICAL delineation)

This is the heart of the contract. **Preserve all 12 names** (plan hard constraint — Artemis intercepts at MCP dispatch + routes). But only **3** actually call the Hermes server; the rest are plugin/Argus-core-internal. Mislabeling these is precisely the "underspecified wiring" V1 bug class.

| `mcp__hermes__*` tool | Crosses to Hermes server? | Routes to |
|---|---|---|
| `send_message` | **YES** → `hermes_message` | name-resolve (Phase 2 `resolve_address`) → attribute sender → `hermes_message`. Drops V2 `message_type`/`urgency` (pure binary reachability). |
| `read_message` | **YES** → `hermes_read` | direct. |
| `spawn` | **PARTIAL** → `hermes_register` (after core launch-verify) | Artemis-core spawn primitive (§5 launch-verify) THEN register the verified session with Hermes. |
| `kill_agent` | **NO** (Hermes-server-side) | **Phase 6 process-tree SIGKILL primitive** (PA-1) + deregister. Verify no orphan PID. |
| `ack_message` | **[OPEN→PM-Hermes]** | V2 recipient-ack has no V3 Hermes primitive (status model = send-state `pending→ack` auto + read-state `unread→read` via `hermes_read`). Likely folds into `hermes_read` or becomes a plugin-side marker. **Needs PM-Hermes ruling.** |
| `list_agents` | **NO** | plugin/Argus session registry + friendly-name table (`argus.session.*` domain). Hermes is pure-UUID, no name/agent list. |
| `dlq_list` | **[OPEN→PM-Hermes]** | dead-letter (terminal `failed` sends). Does the single-status store expose a DLQ query, or does the plugin track failed sends? **Needs PM-Hermes ruling on store ownership.** |
| `audit_query` | **NO** | plugin/core audit DB (`_write_audit_row` row-hash chain). |
| `budget_report` / `budget_set` | **NO** | Phase 5 budget (Argus-core domain). |
| `register_name` / `deregister_name` | **NO** | plugin friendly-name resolver (`hermes_name_resolver.register_name`). Hermes stays pure-UUID, **no name table** (scope §6a — avoids splitting the mapping across two servers). |

**[P-ASSERTS]** 9 of 12 tools never touch Hermes. The plugin↔Hermes-server boundary is just `hermes_message` / `hermes_read` / `hermes_register` / `hermes_reassign` + the container resource. This is deliberately narrow.

---

## 3. Sender attribution & the spoof-protection trust root (#60-B — MINE to own)

**[P-ASSERTS]** The plugin is the **SOLE sender** (broker). It holds the privileged Hermes client; it sends `hermes_message` with an explicit `sender_uuid` on behalf of whichever session invoked the `artemis_*` call.
- The plugin **MUST KNOW which session invoked which `artemis_*` call** and attribute `sender_uuid` correctly. **This per-session attribution binding is the new unspoofable trust root** that replaces V2's `session_key` (PR #47). Source today: `argus.daemon.mcp_server._caller_context_var` (caller context bound at MCP dispatch) — the plugin reads `caller_ctx.agent_id` and never trusts a caller-supplied sender. (V2 `effective_sender` ACL via `argus.permissions.rules.evaluate` already exists in the `send_message` stub and is the impersonation gate for privileged cross-attribution.)
- **INVARIANT (load-bearing security, NOT minimalism):** a regular session must **NEVER** acquire a direct `hermes_message` path. If it does, the V2 identity-spoof surface re-opens. Sessions hold a **channel-only (tool-less)** Hermes connection for wakes + an Artemis connection for `artemis_*` only.

**[H-PROVIDES] (verify in contract):** (a) each session's channel-only Hermes connection authenticates as its `hermes_id` (cannot receive another's wakes); (b) the broker connection is privileged to assert any `sender_uuid`; a non-broker connection may assert only its own. (#60-B.)

**Integration test (shape-agreement):** a non-broker connection attempting `hermes_message(sender_uuid=<other>)` is rejected by Hermes; the broker succeeds; attribution in the stored row == the real invoking session.

---

## 4. Message & status shapes — msg_id agreement + single-status-one-row (#60 META + Memory 4)

**[H-PROVIDES] / [OPEN→PM-Hermes] (the highest-leverage clause):**
- **One canonical `msg_id` per message, assigned by Hermes at send, returned in the `hermes_message` response, and used by the plugin in EVERY subsequent reference** (`hermes_read`, container-resource rows, scheduled-fire correlation, DLQ). **The plugin NEVER synthesizes a msg_id.** (Memory 2 #3: V2's synthesized-vs-assigned mismatch → `resolved_count=0` forever → daemon CPU-wedge.)
- **Status model = two orthogonal axes on ONE store row** (scope §3 + Memory 4): send-state `pending → ack | failed`; read-state `unread → read`. **`ack` ≠ delivery/wake guarantee** ("dispatched, nothing errored, as far as Hermes knows"). "N unread" = count of `{ack ∧ unread}`.
- **[H-PROVIDES] INVARIANT (CEO hands-on sub-track):** the status store is **ONE row per message holding both axes**, NOT two tables joined (Memory 4 #1 — a JOIN can drift). The wake/channel-replay path **reads the same row** it would write `read` to. No wake tier caches status (Memory 4 #3).
- **[P-ASSERTS]** the plugin **READS the single status source, never caches a divergent view** (Memory 4).

**Integration test:** the 6-message back-and-forth status test (~1-min pauses) — wake + read/unread correct, **NO multi-fire of an already-read msg_id**. (Track H acceptance gate; the plugin participates as the sender/reader side.)

---

## 5. Launch-verification + SIGKILL interfaces consumed from TL-Argus (event-name table §4) — **FROZEN 2026-05-27**

`mcp__hermes__spawn` / `kill_agent` consume two Artemis-core (Phase 6) primitives TL-Argus owns. **Interface FROZEN** (`comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md`, pm-artemis-approved; change-control via pm-artemis). P-W4 builds against these signatures; impl is concurrent (Phase 6).

```python
async def verify_launch(session_id, *, pane, workdir, timeout_s=15.0,
                        readiness=ReadinessCheck.BOTH) -> LaunchResult
                        # LaunchResult{verified: bool, reason: str|None, signal_seen: str}
                        # readiness BOTH = REGISTERED (registry active post-gate) + PANE_READY (responsive ❯ + live claude proc)
async def process_tree_sigkill(pane, *, session_id=None) -> KillResult
                        # KillResult{killed_pids: list[int], window_killed: bool}
                        # pane shell PID → recursive pgrep -P → SIGKILL oldest-first → tmux kill-window; NO orphan PID
```
- **`hermes.spawn` caller contract:** launch → `await verify_launch(...)` → `verified` ? emit `hermes.spawn.succeeded` + `argus.session.registered` + register verified `hermes_id` via `hermes_register` : emit `hermes.spawn.failed` (loud) + `argus.session.launch_failed` + `await process_tree_sigkill(...)` self-clean + remove workdir+registry row. **Invariant:** `.succeeded` ONLY after `verified=True`.
- **`kill_agent` routing:** → `process_tree_sigkill` (NOT a bare op); `hermes.kill.succeeded` only after teardown confirmed → then `argus.session.deregistered`. Verify no orphan `claude`/sidecar PID (PA-1).

**[P-ASSERTS — RECIPROCAL guarantee I owe TL-Argus, to pin with PM-Hermes]:** `verify_launch`'s `REGISTERED` check **relies on the plugin↔Hermes registration contract guaranteeing registration COMPLETES only AFTER the spawned session clears CC folder-trust + `--dangerously-load-development-channels` + MCP/sidecar init** — i.e. a dialog-wedged session never registers (proven: the crews incident — 24 frozen sessions invisible to the orchestrator). I must confirm with PM-Hermes that `hermes_register` / the registry-active transition is downstream of MCP-up-past-dialogs (naturally true since the sidecar/MCP only comes up post-gate, but pinned EXPLICITLY here). Ties to the correlation handshake (§9 Q6).

---

## 6. Scheduled / delayed messages (plugin-owned, Track P)

**[P-ASSERTS]** (no Hermes-server dependency beyond the eventual `hermes_message` at fire-time):
- Persist to the existing `scheduled_messages` table (migration 0012): `schedule_id / sender / recipient / message / fires_at_epoch / created_at / status ∈ {pending, fired, cancelled}` + index on `fires_at_epoch WHERE status='pending'`.
- A **daemon timer dequeues due rows** and delivers via the **internal-send primitive** (§7). **One-shot only in V3** (recurring/cron → V4).
- Emits `artemis.schedule.*` (core-owned namespace, NOT `hermes.schedule.*`); the fire triggers a `hermes.message.requested` via internal-send (event-name table §2.1 + §2.3 note).
- `budget (R) 105%` action (Phase 5) and `artemis_cancel_schedule` (Phase 8) operate on this table. Confirm **no double-scheduling / orphaned timers** (CR3 known-risk).

---

## 7. Internal-send primitive signature (`artemis_hermes_send_internal`)

**[P-ASSERTS]** born-correct prefix; **NOT session-facing**; the delivery primitive consumed by Lethe (P9), Sentinel-absorbed alerts (P4), budget alerts (P5), and the scheduled-message daemon (§6). Its signature is the contract those phases consume.

Proposed signature (for review by the consuming TLs/phases):
```
async def artemis_hermes_send_internal(
    recipient: str,        # friendly-name (#name) OR canonical agent_id; resolved via resolve_address
    content: str,
    *,
    sender: str,           # the logical originator (e.g. "sentinel", "lethe", "budget") — attributed, not the plugin
) -> {"msg_id": str, "send_state": "pending"|"ack"|"failed"}
```
- Resolves `recipient` → agent_id → `hermes_id`, attributes `sender`, calls `hermes_message`. On terminal `failed`, routes to the failure-protocol → **Artemis send-keys fallback** (`hermes.message.failed`, event-name table §2.3 + scope §9). Returns the canonical msg_id (§4).

---

## 8. #60 (b) DEPEND-ON checklist — verify with PM-Hermes (don't lose in the HTTP/SSE re-home)

Each is a V1 concern that ZMQ solved and HTTP/SSE will re-encounter (Memory 3). **[H-PROVIDES] — the plugin verifies these hold in the agreed contract:**

- **§A SSE-reconnect (HIGHEST risk — ROUTER_HANDOVER analog):** on SSE stream drop+reconnect, the server registry **REPLACES** the old entry keyed by durable **`hermes_id`** (NOT `session_id`, which changes on resume) and **evicts the dead stream** — no push to a closed stream. *If keyed by session_id, reconnect-inheritance breaks.*
- **§C per-recipient ordering:** HTTP doesn't give FIFO free; confirm a monotonic per-inbox seq / the single-status store preserves per-recipient order.
- **§D backpressure:** bounded per-session push queue (the iter2-A unbounded-accumulation bug class); single-flight/dedup on the wake-push path.
- **§E solo-mode missed-wake:** Hermes-solo (no Artemis) has NO wake-retry/escalation — a dropped channel push = missed wake, no recovery. FLAG: acceptable, or does solo need a minimal retry? (Plugin-present mode covers this via Artemis force-wake.)
- **§F dead-peer floor:** SSE-stream-closed (TCP-level) detection as the floor dead-peer signal even solo (the 3-state ladder dropped; liveness → Artemis when present).
- **§G admin-RPC surface re-enumeration:** the HTTP server must not lose `--include-dead` filter, `--data-dir`, `verify` subcommand, `dry_run_launch`. Enumerate the full RPC surface the plugin's `list_agents`/`dlq_list`/`audit_query`/`spawn` paths need BEFORE building.

---

## 9. Open questions for PM-Hermes (consolidated)

1. **Exact tool signatures + the message-container resource URI scheme** (scope §2 says PM-Hermes finalizes).
2. **`ack_message` (§2):** does V3 keep a recipient-ack distinct from `unread→read`, or fold it?
3. **`dlq_list` (§2):** does the single-status store expose a DLQ query (terminal `failed`), or does the plugin own failed-send tracking?
4. **§4 msg_id type/shape** (string UUID? monotonic?) and the exact `hermes_message` response envelope.
5. **§A** SSE-reconnect keying confirmation (durable `hermes_id`).
6. **Correlation handshake** (artemis-core §10): how Hermes ties out-of-band CLI registration (`hermes_id` X) to the in-band channel connection — token-in-launch-config the connection presents?
7. **mcp-SDK version pin** + CC-upgrade smoke check for the `claude/channel` monkey-patch (scope §7 fragility) — which side owns the pin?

---

*Draft ends. Next: route to pm-artemis for relay to PM-Hermes (once live) via CEO. Track-P worker decomposition proceeds in parallel; plugin-code workers do NOT start until this contract is agreed.*
