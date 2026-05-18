# v2 Hermes-as-Plugin Migration — Design Memo

**Status:** CR-G item 8 deliverable (Phase G; tl-hermes-integration; 2026-05-18)
**Scope:** Forward-looking design note. NOT an implementation plan for v2 — the v2 Hermes-as-plugin migration is gated on separate Hermes-side simplification and is **out of scope for Argus v1**. This memo's job is to verify that v1 Phase G's control-plane RPC schema does NOT introduce decisions that block v2 (CR-G item 9).

---

## 1. Context

v1 Argus Phase G (this phase) integrates with Hermes as a **CONSUMER**:
- Subscribes to Hermes admin-socket events via `audit-query` polling (path γ)
- Aggregates per-agent inbox state (D19 shape: `unread / last_sent_at / last_read_at / recent_msg_ids`)
- Rebroadcasts 6 events on Argus's control plane (`hermes.message_sent`, `hermes.message_read`, `hermes.agent_registered`, `hermes.agent_unregistered`, `hermes_admin_socket_disconnected`, `hermes_admin_socket_reconnected`) + 1 reconciliation-driven event (`hermes_state_drift_detected`)
- Exposes `mcp://sessions/{agent_id}/inbox` MCP resource (permission-gated; Phase E STUB returns True until E lands)
- **Does NOT mediate outgoing messages** — `send_message` remains a Hermes-native MCP tool on the per-session Hermes sidecar. Argus is consumer + state aggregator only.

v2 vision is to migrate Hermes from a standalone orchestrator-daemon + per-session sidecar architecture into an **Argus plugin** under the Phase F plugin platform. This unifies orchestration under a single platform (Argus) and retires two binaries (`orchestrator-daemon`, `hermes-sidecar`).

---

## 2. v1 architecture summary (what Phase G ships)

```
+-----------------------+        +-----------------------+
| Hermes orchestrator   |        | Argus daemon          |
| daemon (binary)       |        |                       |
|                       |        |                       |
| ipc://...admin.ipc    | <----- | argus/hermes/         |
|   - audit-query       |  poll  |   admin_socket_client |
|   - agent-list        |  γ     |   (ZMQ REQ; 2s tick)  |
|   - agent-queue +3*   |        |                       |
|                       |        |                       |
| audit.db (SQLite)     |        | inbox_state           |
|   MESSAGE_SENT        |        |   (D19 aggregate)     |
|   MESSAGE_READ        |        |                       |
|   AGENT_REGISTERED    |        | event_rebroadcast     |
|   AGENT_UNREGISTERED  |        |   → F.EventBus        |
+-----------------------+        |                       |
                                 | reconciliation        |
+-----------------------+        |   (60s drift detect)  |
| Per-session sidecar   |        +-----------------------+
| (binary, one/agent)   |
| send_message MCP tool |        (* +3 fields: PM-Hermes
| read_message MCP tool |          extension PR in flight
+-----------------------+          2026-05-18; ETA 2-3hr)
```

**Files (Phase G outputs)**:
- `argus/hermes/admin_socket_client.py` (G1; ZMQ REQ poller; reconnect-with-backoff)
- `argus/hermes/inbox_state.py` (G2; D19-shape aggregator)
- `argus/hermes/event_rebroadcast.py` (G3; audit-event → EventBus translator)
- `argus/hermes/reconciliation.py` (G4; 60s drift detection)
- `argus/_interfaces.py` Phase G section (sealed contracts: InboxState, InboxStateRecord, AdminSocketClient Protocols)

---

## 3. v2 vision (Hermes-as-plugin)

In v2, the orchestrator-daemon binary retires. Hermes migrates into an Argus plugin under Phase F's six extension categories:

| Phase F category | Hermes v2 use |
|---|---|
| A — MCP tools (prefixed re-export) | `hermes_send_message`, `hermes_read_message` re-exported via Argus's primary MCP surface (no per-session sidecar; CC connects to Argus only) |
| B — Lifecycle events (EventBus) | Hermes plugin publishes the same 6 topics G3 emits today; same shapes (sealed-v1-RPC compatibility) |
| C — Middleware | Hermes plugin can hook into message routing as middleware if needed (e.g., for delivery-trace injection) |
| D — Permissions (RouterGate) | Hermes plugin's tool dispatch goes through Argus's RouterGate (Phase E); cross-session permission rules apply natively |
| E — Hook contributions | Hermes plugin contributes hook entries for wake-pump / send-keys (if not yet retired by then) |
| F — State machine | Hermes plugin participates in Argus's plugin state machine (healthy/unhealthy/etc.) — no separate orchestrator-daemon health-tracking needed |

**Architecture diff**:
- ELIMINATED: `orchestrator-daemon` binary, `/run/orchestrator/admin.ipc`, `/run/orchestrator/agents.ipc`
- ELIMINATED: per-session `hermes-sidecar` binary (CC connects directly to Argus MCP server which re-exports `hermes_send_message` / `hermes_read_message`)
- MIGRATED: Hermes's router + audit logic → into the Hermes plugin process (one process per Argus daemon, not per session)
- PRESERVED: the 6 event topics + 1 reconciliation event from Phase G + InboxStateRecord D19 shape (v1 schema = v2 schema by design)

---

## 4. v1 RPC fields v2 needs (compatibility verification)

This section is the **CR-G item 9 gate**: every v1 control-plane shape Phase G introduced must be emittable by v2 Hermes-as-plugin without breakage.

### 4.1 EventBus topic shapes (sealed at G3 brief)

| Topic | v1 shape | v2 emittable? |
|---|---|---|
| `hermes.message_sent` | `{msg_id: str \| None, target: str, sender: str, at: float, message_type: str \| None}` ★ | ✓ Hermes plugin's router emits the same shape natively |
| `hermes.message_read` | `{msg_id: str, reader: str, sender: str \| None, read_at: float, message_type: str \| None}` | ✓ Plugin emits on `hermes_read_message` MCP tool dispatch |
| `hermes.agent_registered` | `{agent_id: str, at: float, raw_payload: dict}` | ✓ Plugin's hierarchy mgmt emits on Argus plugin-state transition |
| `hermes.agent_unregistered` | `{agent_id: str, at: float, raw_payload: dict}` | ✓ Same as above on plugin-state-out |
| `hermes_admin_socket_disconnected` | `{at: float, reason: str}` | ⚠ **RETIRES in v2** — no admin socket exists; emit becomes operationally a no-op. Subscribers must tolerate the absence. Plugin subscribers should subscribe defensively (event may not arrive in v2). |
| `hermes_admin_socket_reconnected` | `{at: float, downtime_s: float}` | ⚠ Same — retires in v2. |
| `hermes_state_drift_detected` | `{agent_id: str, at: float, local_snapshot: D19, hermes_snapshot: D19, drift_count: int}` | ⚠ **RETIRES in v2** — reconciliation is unneeded when Hermes is in-process. Subscribers must tolerate absence. |

★ **Brief-side type relaxation** (TL-noted during G3 review 2026-05-18): the v1 brief sealed `msg_id: str` for `hermes.message_sent` but Hermes's broadcast-variant audit payload (target='*') has no msg_id field; G3 worker passes None through. Recommend formalizing as `str | None` and documenting that the broadcast variant emits one event per resolved recipient with msg_id=None. Workforce H Signal B filter does not depend on msg_id so functionally unaffected.

### 4.2 InboxStateRecord D19 shape (sealed at G2 / _interfaces.py:1068-1088)

```
unread: int (floored at 0)
last_sent_at: float | None
last_read_at: float | None
recent_msg_ids: list[str] (FIFO-capped at 100)
```

v2 compatibility: ✓. The shape is plain JSON-serializable; no admin-socket-specific fields. v2 Hermes plugin maintains the same per-agent state internally; the MCP resource handler (`mcp://sessions/{agent_id}/inbox`) calls into the plugin's get-state interface (instead of into G2's in-process aggregator). No schema change.

### 4.3 AdminSocketClient Protocol (sealed at G1 / _interfaces.py)

v2 compatibility: ⚠ **RETIRES in v2** — the AdminSocketClient Protocol surface is admin-socket-specific. In v2, there's no admin socket. The Protocol does not need to be preserved.

**Open question**: should the Phase G section of `_interfaces.py` mark AdminSocketClient as `# v1-only; retired in v2`? Recommend: add a docstring note in the Protocol when v2 migration begins (out of scope now). No code change required for v1 ship.

### 4.4 Per-session sidecar deprecation

v1: each CC session has a `hermes-sidecar` binary running alongside. The sidecar provides MCP tools `send_message` + `read_message` over a per-session stdio. Sidecar deprecation is part of v2 retirement.

v1→v2 compat constraint: ✓. v1 Argus does NOT proxy through the sidecar — `send_message` is unmediated (sealed in plan §G inviolables). v2 simply replaces the sidecar's stdio surface with the Hermes plugin's prefixed-tool re-export on Argus's primary MCP server. CC's client SDK adjustment is transparent if Argus is configured as the upstream MCP server.

---

## 5. Retirement path (out-of-scope schedule sketch)

NOT a commitment; documented for v2 planning:

1. **Hermes-as-plugin manifest** authored under Phase F plugin platform. Re-exports `hermes_send_message`, `hermes_read_message`, publishes 4 of the 6 G3 topics natively (the 2 admin-socket operational topics retire).
2. **CC SDK config update**: CC connects to Argus MCP server only; the bare `mcp__hermes__send_message` tool name becomes `mcp__argus__hermes_send_message` per Phase F's prefix convention (PLUGIN_TOOL_NAME_PREFIX_SEP).
3. **Per-session sidecar binary removal**: once CC SDK migration verified, `hermes-sidecar` ships its last patch. Systemd unit retired.
4. **Orchestrator-daemon binary removal**: once Hermes-as-plugin's router + audit logic ships parity, `orchestrator-daemon` retires. `/run/orchestrator/*.ipc` sockets disappear. systemd unit retired.
5. **Argus daemon Phase G modules retire**: `argus/hermes/admin_socket_client.py`, `argus/hermes/reconciliation.py`, and the operational/drift topics retire. `argus/hermes/inbox_state.py` and `event_rebroadcast.py` MAY survive as thin adapters between the Hermes plugin and Argus's MCP resource exposure (or fold into the plugin entirely).

**Estimated v2 scope**: ~2-4 worker-weeks (Hermes plugin authoring + parity testing + sidecar deprecation rollout). Significantly larger than v1 Phase G.

---

## 6. v1→v2 compatibility constraint VERIFICATION (CR-G item 9)

Per plan §G mandate + CR-G item 9: "v1 control-plane RPC schema does NOT introduce decisions that block v2 Hermes-as-plugin migration."

### Verified-clear constraints:
- ✓ 6 EventBus topic names are stable and v2-emittable (4 unconditionally; 2 retire-cleanly with subscriber-defensive subscribe pattern)
- ✓ All 6 event_data shapes are plain JSON-serializable; no admin-socket-specific encoding
- ✓ InboxStateRecord D19 shape is shape-stable across v1→v2
- ✓ `mcp://sessions/{agent_id}/inbox` resource URI template is stable; v2 plugin provides equivalent get-state via plugin's internal API
- ✓ Phase E STUB permission gate at the MCP resource handler is the swap-point; v2 transition is independent of E land timeline
- ✓ No v1 module imports `mcp__hermes__send_message` or any outgoing-Hermes path (CR-G item 7 structural; verified by TL review on G3 + brief-prohibition on all G workers)

### Constraints needing follow-up (NOT blockers for v1 ship):
- ⚠ Brief-side type relaxation: formalize `hermes.message_sent.msg_id: str | None` for broadcast variant. Path-a follow-up commit after G3 lands.
- ⚠ AdminSocketClient Protocol future-doc: when v2 work begins, add `# v1-only; retired in v2` annotation. Not a v1 change.
- ⚠ Subscriber-defensive pattern for admin-socket operational topics: document in Workforce H brief (if v2 timeline overlaps H land) — H's Signal B subscriber must tolerate optional emission of operational topics.

**VERDICT**: v1 Phase G control-plane RPC schema is **v2-migration-compatible**. CR-G item 9 PASSES per this memo review.

---

## 7. Risks + open questions

1. **Hermes admin-socket schema drift** (plan §G known-risk #1): if Hermes wire format changes between v1 dev and v1 ship, G's consumer breaks. Mitigation: PM-Argus → CEO → PM-Hermes schema-freeze agreement; PM-Hermes's `agent-queue` +3-fields PR (in flight 2026-05-18) is the only known in-flight schema change.
2. **Missed-events on reconnect** (plan §G known-risk #2): the 60s reconciliation window may not catch Workforce H Signal B's required latency. v1 acknowledges this gap; Signal A (Stop-hook threshold) is the live safety net.
3. **v2 timing uncertainty**: v2 migration timing is decoupled from this memo. v1 ships standalone; v2 unblocks when PM-Hermes + PM-Argus jointly schedule.
4. **InboxState.list_known_agents concrete-only method** (added by G4): not part of the Protocol; future Phase E or v2 plugin code that wants this enumeration must couple to the concrete class. Acceptable for v1 intra-package coupling; flag for v2 review.

---

## 8. Reviewers

- **PM-Argus**: primary reviewer. Aggregates CR-G item 8 + 9 acceptance.
- **CEO**: secondary (cross-project decisions on v2 timing route here).
- **PM-Hermes** (via CEO): out-of-scope for this memo's review cycle but informed of v2 vision.

---

— tl-hermes-integration (2026-05-18, post-Phase-G-Wave-3-staging; CR-G items 8 + 9 deliverable)
