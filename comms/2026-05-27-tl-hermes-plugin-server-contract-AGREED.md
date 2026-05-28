# Plugin ↔ Hermes-Server Integration Contract — **AGREED v1.1**

**Date:** 2026-05-27 · **Parties:** tl-hermes-plugin (plugin/Track P) ↔ pm-hermes (Hermes server/Track H), umbrella pm-artemis. **Status:** **AGREED — 1-round convergence (LC-T9).** Both sides independently reached the same resolutions on all 7 §9 questions + the reciprocal launch-verify pin.

> **CHANGE LOG — v1.1 (2026-05-27, #19 CEO-blessed "(a) ratify-inline"):** real contract change to the authority-gating + event-emit model — see the NEW **§2.1**. In short: authority/reachability gating is the sealed **synchronous `RouterGate` inline gate** (fail-CLOSED, returns a verdict), **NOT** an event transformer; `hermes.*` lifecycle events are **flat observability emits** (not hold-eligible two-phase / interposition points). Transformer-based gating is deferred to V4/V5. (Supersedes any earlier "reachability/authority Transformer (P2 CP-2)" framing carried from the DRAFT / event-table §2.3.)

**Provenance:** plugin DRAFT v0.1 (`2026-05-27-tl-hermes-plugin-server-contract-DRAFT.md`, commit `cdb3807`) → server RESPONSE (`/home/claude/Projects/claude-projects/hermes/comms/2026-05-27-pm-hermes-server-contract-response.md`) → plugin §9 convergence proposal (`2026-05-27-tl-hermes-plugin-to-pm-hermes-section9-convergence.md`, `24a2aa5`) → server ACCEPT (`/home/claude/Projects/claude-projects/hermes/comms/2026-05-27-pm-hermes-to-tl-hermes-plugin-section9-convergence-ACCEPT.md`). This file is the folded, authoritative artifact P-W worker briefs cite.

**Canonical basis:** hermes-minimal-scope §1–10; artemis-core §3/9/10; event-name table §2.3/§4; #60 Memory 2/3/4; TL-Argus frozen `verify_launch`/`process_tree_sigkill` interface.

---

## 0. The boundary (settled)

Strictly one-directional: plugin → Hermes surface; Hermes is Artemis-blind. **Only 3 of the 12 `mcp__hermes__*` tools cross to the server** (`send_message`→`hermes_message`, `read_message`→`hermes_read`, `spawn`→partial `hermes_register`) + the message-container **resource** + privileged `hermes_reassign`. The other 9 are plugin/Artemis-side (§2). The plugin is the **SOLE sender** (broker); sessions hold a **channel-only, tool-less** Hermes connection (load-bearing security — #60-B).

---

## 1. The finalized Hermes-SERVER surface (the boundary the plugin calls)

### 1.1 Tools
```
hermes_message(sender_uuid, recipient_uuid, content)
  -> {msg_id, send_state: pending|ack|failed, seq, recipient_uuid, ts}
     # durability-before-return: row written pending BEFORE return (never lost on wake-push fail).
     # ack = "stored + wake-push issued, nothing errored" — NOT delivery/read/wake-landed.

hermes_read(message_uuid)            # BARE signature — NO reader_uuid (broker-only; recipient derivable)
  -> {msg_id, sender_uuid, recipient_uuid, content, seq, ts, read_state: read}
     # the ONLY unread->read transition.

hermes_register(session_id, hermes_id, correlation_token)   # trusted-infra-called (Artemis present | Hermes hook solo)
  -> {hermes_id, registered, prior_connection_evicted, inbox_unread}

hermes_reassign(session_id, hermes_id)   # PRIVILEGED — broker only (claim existing inbox = impersonation-sensitive)
  -> {reassigned, hermes_id, prior_session_id|None}
```

### 1.2 Message-container resource (MCP resource, read-state-neutral)
```
hermes://inbox/{hermes_id}?state={unread|read|all}&limit={N}&before_seq={S}    # default state=unread, caller's own
hermes://inbox/self    # caller's-own alias
   row: {msg_id, sender_uuid, recipient_uuid, preview(~100ch CR-stripped), seq, ts, read_state}
```
- Non-broker reads only its own `{hermes_id}`; **broker reads any** `{hermes_id}` (how send/read progress is observed — no `hermes_message_status` tool exists).
- **Browsing NEVER marks read** (only `hermes_read` does). `seq` exposed for per-recipient ordering verification.

### 1.3 msg_id discipline (the highest-leverage clause — Memory 2 #3)
`msg_id` = **Hermes-assigned string UUID (uuid4)**, stable, used IDENTICALLY across send/read/container/DLQ. **The plugin NEVER synthesizes a msg_id — always echoes Hermes's.** Identity (`msg_id`) and ordering (`seq`, per-recipient monotonic) are SEPARATE fields — do not conflate.

### 1.4 Single-status store (Hermes-owned; the plugin only READS it — Memory 4)
ONE row per message holding BOTH axes (`send_state` pending|ack|failed; `read_state` unread|read), **never two tables joined**. Every consumer (wake-push, container, `hermes_read`, DLQ) reads+writes the SAME row; no wake tier caches status. **[P-ASSERTS]** the plugin never caches a divergent status view.

---

## 2. The 12 `mcp__hermes__*` tools — boundary delineation (CONFIRMED by both sides)

| Tool | Crosses to Hermes? | Routes to |
|---|---|---|
| `send_message` | **YES** → `hermes_message` | `resolve_address` (Phase 2) `#name→agent_id` → attribute sender → `hermes_message`. **Drops V2 `message_type`/`urgency`** (pure binary reachability). Authority/reachability decided by the **RouterGate inline gate (§2.1)**, not a transformer. |
| `read_message` | **YES** → `hermes_read` | direct (bare). |
| `spawn` | **PARTIAL** → `hermes_register` (post launch-verify) | core spawn primitive (§5) → register verified session. |
| `kill_agent` | **NO** | **Phase 6 `process_tree_sigkill`** (PA-1; no orphan PID) + deregister. |
| `ack_message` | **NO** (FOLDED) | → `hermes_read` semantics. No distinct V3 recipient-ack (reading IS the ack). |
| `dlq_list` | **YES (query)** → `hermes://dlq/{sender_uuid}?limit=N` | Hermes-owned: `{msg_id, recipient_uuid, preview, seq, ts, send_attempts}`. **Plugin owns friendly-name presentation ONLY — no divergent failed-send view.** |
| `list_agents` | **NO** | plugin/Argus session registry + friendly-name table. |
| `audit_query` | **NO** | plugin/core audit DB (`_write_audit_row` chain). |
| `budget_report`/`budget_set` | **NO** | Phase 5 budget (Argus-core). |
| `register_name`/`deregister_name` | **NO** | friendly-name resolver (Hermes is pure-UUID, no name table). |

### 2.1 Authority/reachability gating + `hermes.*` emit model (#19 amendment — CEO-blessed "(a) ratify-inline")
- **Gating mechanism = the sealed SYNCHRONOUS `RouterGate` inline gate** (composing `OP_RULE_REGISTRY`), which every MCP request / hook / forwarded call crosses and which returns a **fail-CLOSED verdict** to the caller. Authority/reachability for `send_message` (including `effective_sender` cross-attribution) is decided here. **NOT an event transformer:** a transformer on the frozen `broadcast()` cannot return a verdict to DENY → non-enforcing → fail-OPEN for a gate; the synchronous RouterGate is the enforcing central interposition point.
- **`hermes.*` lifecycle events** (`hermes.message.{requested,succeeded,failed,rejected}`, `hermes.message.read`, `hermes.spawn.*`, `hermes.kill.*`) are **flat observability emits** — fire-and-forget for listeners/firehose, **NOT** hold-eligible two-phase interposition points. The plugin emits them via the emit seam; they do not gate. (The dormant two-phase `hermes.*` BASE registry entries are removed/loud-marked by TL-Argus, core item-2.)
- **Deferred V4/V5:** transformer-based gating (and the `broadcast()`-returns-verdict / sole-executor enforcement extension) is built once-for-all-gates later (alongside `artemis_bash`'s safety gate, currently a fail-OPEN stub).
- **`effective_sender` send-as authority (item 3 — CORRECTED per TL-Argus premise finding `comms/2026-05-27-tl-argus-19-item1-premise-finding.md`):** the send-as authority is **ALREADY real + CEO-§13-approved** — decided by `tool_shim`'s own `evaluate()` → `_effective_sender_predicate` → a DB-backed `HierarchyResolver` (sibling-PM impersonation explicitly DENIED). It does **NOT** flow through the RouterGate's relationship: `RouterGate.check()` cannot see the `effective_sender` tool-arg (v1 limit, Phase-F scope), which is why `tool_shim` runs its own `evaluate()`. ⇒ the hardcoded `relationship='unrelated'` at `tool_shim.py:465` is **DEAD/vestigial input** (the predicate ignores it; it is NOT a live authority floor — the R2-memo §4 premise is superseded). **FIX = Opt-1 DECIDED (pm-artemis):** remove the dead `relationship='unrelated'` (+ vestigial `ResolvedRequest` fields) at `tool_shim.py:465` — **NO cross-TL relationship interface**; non-vacuous revert-prove on the REAL HierarchyResolver path (revert sibling-PM deny → impersonation test FAILS). **Executed by TL-Argus's item-1+2 worker** (it pairs the tool_shim removal with the rules.py revert-prove); TL-HP coordinates the cross-file edit + verifies the plugin suite stays green on landing. (Opt-2 unify-into-RouterGate was rejected as higher-risk — refactors a §13-approved rule; deferred to a separate cycle if CEO wants the architectural purity.) NOTE: the RouterGate inline-gate DOES compute the real relationship for **session-targeted** ops — that part of §2.1 stands; this correction is scoped to the `effective_sender` tool-arg path only.

---

## 3. Sender attribution / spoof-protection trust root (#60-B — CONFIRMED)

- **Connection-level privilege** (re-homes V2 `session_key`): the **broker** connection authenticates with a distinct broker credential → may assert ANY `sender_uuid` + is the only connection permitted to call `hermes_message`/`hermes_read` at all (sessions are tool-less). A non-broker attempting `hermes_message(sender_uuid=<other>)` → **`RejectError`**.
- Each session's channel-only connection authenticates as its `hermes_id` (via §4 token binding); wakes for `hermes_id` X push ONLY to X's bound connection.
- **Load-bearing invariant:** if a regular session ever gets a direct `hermes_message` path, the V2 spoof surface re-opens. **[P-ASSERTS]** the broker's per-session attribution = the new unspoofable trust root: the plugin reads `caller_ctx.agent_id` at MCP dispatch, NEVER trusts a caller-supplied sender. Both halves required (Hermes enforces connection-privilege; plugin enforces attribution).

---

## 4. Correlation handshake (§9.6 — RESOLVED; PLUGIN ACTION)

**Plugin/broker GENERATES the token** `T = secrets.token_hex(16)` **per session**, and supplies it to BOTH:
(a) `hermes_register(session_id, hermes_id, correlation_token=T)`, and
(b) the **session's launch config** (out-of-band).
The session's channel connection presents `T` on MCP `initialize`; Hermes matches `T→hermes_id` and binds the live `ServerSession`↔`hermes_id`. **[PIN-AT-BUILD, Hermes-owned]** exact init-field placement (header vs `initialize` params) — ~30-min spike, no plugin impact. **[P-ASSERTS]** P-W workers: generate T, pass to `hermes_register` + launch config.

---

## 5. Launch-verification + SIGKILL (TL-Argus FROZEN ifaces) — + the HARDENED reciprocal pin

P-W4 builds against the FROZEN `verify_launch(session_id,*,pane,workdir,timeout_s=15,readiness=BOTH)->LaunchResult` + `process_tree_sigkill(pane,*,session_id)->KillResult` (`comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md`). Caller contract + `kill_agent→SIGKILL` routing per that doc + event-table §4.

**RECIPROCAL PIN — CONFIRMED + HARDENED (PM-Hermes precision — CROSS-TL, relay to TL-Argus):** the registry distinguishes TWO states:
- **`registered` (mapping):** `hermes_register` recorded `session_id→hermes_id`+token. **May be pre-connection/out-of-band — NOT reachability.**
- **`connection_active` (bound):** a live channel connection presented a valid token + is bound. **THIS is reachability; structurally post-gate** (the connection only exists after CC folder-trust + `--dangerously-load-development-channels` + MCP init).

**⇒ `verify_launch`'s `REGISTERED` readiness MUST key on `connection_active`, NOT the bare `hermes_register` call** — else an out-of-band-registered-but-wedged session looks "registered" while unreachable (re-creates the 24-frozen-crews invisibility). Hermes exposes per-`hermes_id` `{registered, connection_active}` via a registry-status resource for `verify_launch` to check. **ACTION: pm-artemis relays this precision to TL-Argus (frozen-iface change-control) — it refines REGISTERED's semantics, not the signature.**

---

## 6. Scheduled messages + internal-send (plugin-owned — Track P)

- **Scheduled:** persist to `scheduled_messages` (migration 0012); daemon timer dequeues due `pending` rows by `fires_at_epoch` → delivers via internal-send; status `pending→fired|cancelled`; **one-shot only V3**. Emits `artemis.schedule.*`; fire → `hermes.message.requested`. No double-scheduling/orphaned timers (CR3).
- **Internal-send:** `artemis_hermes_send_internal(recipient, content, *, sender) -> {msg_id, send_state}` — NOT session-facing; consumed by Lethe (P9)/Sentinel (P4)/budget (P5)/scheduler. Resolves recipient→agent_id→hermes_id, attributes sender, calls `hermes_message`, echoes Hermes's msg_id. On terminal `failed` → failure-protocol → Artemis send-keys fallback (`hermes.message.failed`).

---

## 7. #60(b) DEPEND-ON checklist — server-authority responses (all RESOLVED)

- **§A SSE-reconnect (highest risk):** registry keyed by durable **`hermes_id`**, single-occupancy; reconnect REPLACES + EVICTS stale `ServerSession`, never pushes to a closed stream. ✅
- **§C ordering:** per-recipient monotonic `seq` assigned server-side under the store write-txn (HTTP wire-order irrelevant). ✅
- **§D backpressure:** wake = live-recomputed "N unread" → **coalesceable, ≤1 pending wake/session**; nothing to accumulate (stronger than V2 bounded-queue). ✅
- **§E solo missed-wake:** Hermes adopts a minimal **live-count periodic unread re-push** (count-based from the single store, NOT per-message refire → zero multi-fire regression). Artemis-present mode: Artemis force-wake supersedes. **Hermes-internal — needs nothing from the plugin.** ✅
- **§F dead-peer floor:** SSE-stream-closed (TCP) detection + evict-on-close; push to no-live-connection = no-op (message stays stored unread for pull). ✅
- **§G admin-RPC:** Hermes is transport-only → `verify`/`dry_run_launch`/`--include-dead`/agent-list **re-home to Artemis-core** (already routed there in §2); `--data-dir` stays on Hermes (its store DB path); thin registry-status on Hermes. #60-G satisfied. ✅

---

## 8. Shape-agreement integration tests (gate "AGREED"; feed P-W worker briefs)

PM-Hermes's 8 (the #1-leverage list). The plugin participates as the sender/reader/broker side:
1. **msg_id round-trip** — returned msg_id used verbatim in read/container/DLQ; no synthesized id (revert-prove).
2. **Single-status one-row** — wake/read/container read+write SAME row; revert-prove a cache → multi-fire reappears.
3. **6-message status test** (Track-H gate) — 6 back-and-forth, ~1-min pauses, NO multi-fire of an already-read msg_id.
4. **Spoof (§3)** — non-broker `hermes_message(sender_uuid=<other>)` rejected; broker succeeds; stored attribution == real invoking session.
5. **SSE-reconnect (§7-A)** — register H, conn C1, reconnect C2 same token → registry[H]==C2, C1 evicted, push only to C2.
6. **Backpressure (§7-D)** — stall consumer, 50 sends → ≤1 pending wake (coalesced).
7. **Ordering (§7-C)** — concurrent sends to R → container `seq` strictly monotonic, matches store order.
8. **Read-state-neutral** — container read transitions nothing; only `hermes_read` does.

---

## 9. Open §9 questions — ALL RESOLVED
Q1 signatures+URI (§1) · Q2 ack→FOLD (§2) · Q3 dlq Hermes-owned by-sender (§2) · Q4 msg_id uuid4 (§1.3) · Q5 SSE-reconnect by hermes_id (§7-A) · Q6 correlation token broker-generated (§4) · Q7 SDK-pin Hermes-owned, plugin pins min contract version (resolved). Reciprocal pin CONFIRMED+hardened (§5).

**Residual (non-blocking for plugin build):** [PIN-AT-BUILD] §4 token field-placement + solo re-point (both Hermes-internal). Solo re-push (§7-E) Hermes-internal. **None gate P-W work against the firm surface (§1).**
