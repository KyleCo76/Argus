# II.7 Joint-Design Memo — Send-As-Other Identity (`effective_sender`) Security Architecture

**Status:** DRAFT-2 — consolidated (pending CEO §13 APPROVE)
**Authors:** tl-hermes-migration (Argus-side) + pm-hermes (Hermes-side); co-authored
**Date range:** 2026-05-21 (draft-1 Argus-side) → 2026-05-21 17:30 UTC (PM-Hermes response)
**Iterations:** 2 (draft-1 Argus-side → PM-Hermes response → draft-2 consolidated)
**Brief:** `comms/2026-05-21-tl-hermes-migration-ii7-joint-design-memo-w1-brief.md`
**PM-Hermes response:** `/home/claude/Projects/claude-projects/hermes/comms/2026-05-21-pm-hermes-ii7-joint-design-response.md`

---

## §A — Header + Parties + Scope Summary

### Parties

| Role | Agent | Responsibility |
|---|---|---|
| Argus-side author | tl-hermes-migration | Fast-Path ACL design, ACL role-tier table, audit row spec, row-hash chain decision, binding decisions for W2/W3/W4 |
| Hermes-side co-author | pm-hermes | Router-side Backstop ACL spec, mark_resolved semantics during restart window, idempotency-marker convention, serialization implementation refinement |

### Scope

This memo covers the formal joint-design of the **send-as-other-identity (`effective_sender`)**
security architecture for V2 Phase II.7. It resolves:

1. `effective_sender` API surface: canonical RPC signature + backward-compat contract
2. ACL role-tier table: `allowed_set(caller_agent_id, caller_role)` design spec for `effective_sender_rule.py` (W2)
3. Row-hash chain: explicit YES decision + rationale + implementation spec (binding for W3)
4. mark_resolved semantics during Argus-restart-window (binding for II.4 cutover)
5. Fast-Path (Argus) vs Backstop (Hermes daemon router) responsibility split

### Authority Chain

| Document | Date | Relevance |
|---|---|---|
| CEO §13 Expanded Memo verdict | 2026-05-21 ~00:08Z | A3 (row-hash chain explicit YES/NO); Observation 4 (sibling-PM DENY explicit); Observation 5 (4-field audit row retain actor_role) |
| PM-Hermes cross-PM signoff | 2026-05-21 ~00:30Z | Concern 1 (defense-in-depth dual-check), concern 3 (row-hash chain LEANS YES), concern 4 (sibling-PM DENY ✓), concern 10 (Fast-Path/Backstop split) |
| II.7 framework DRAFT-2 CEO-APPROVED-FINAL | 2026-05-21 ~12:40Z | §10.1-§10.3 open questions; §3 shared-constant OWNER discipline |
| PM-Argus W1 dispatch authorization | 2026-05-21 ~12:42Z | Formal W1 dispatch |
| PM-Hermes co-author response (this memo) | 2026-05-21 17:30Z | All 9 OPEN items resolved; W2/W3/W4 dispatch unblocked |

---

## §B — `effective_sender` API Surface

### §B.1 — Canonical RPC signature (CONFIRMED — already live; PM-Hermes ✓)

The `effective_sender` parameter is declared in `plugins/hermes/tool_shim.py` (commit `2a87510`
+ F1 modernization `3f5d18e`) as a **top-level RPC argument**:

```python
# plugins/hermes/tool_shim.py:84-91
async def send_message(
    target: str,
    payload: str,
    message_type: str = "TASK_ASSIGN",
    urgency: str = "normal",
    effective_sender: AgentId | None = None,
) -> dict[str, Any]:
```

Equivalently in `SendMessageInput` Pydantic model (`tool_shim.py:25-31`):

```python
class SendMessageInput(BaseModel):
    target: str
    payload: str
    message_type: str = "TASK_ASSIGN"
    urgency: str = "normal"
    effective_sender: AgentId | None = None  # II.7 wires ACL; None → daemon treats as actual_sender
```

**Top-level kwarg (not nested in payload)** is correct from both Argus-side and Hermes-router
perspective (PM-Hermes response §B.1). Nesting in payload would force the router to JSON-
deserialize payload for ACL — wrong layer, new failure modes. Matches CC SDK additive-field
convention. Surface is canonical; W2/W3 extend, do not re-declare.

**Router short-circuit (II.2 W1 Backstop implementation note):** Hermes-router Backstop ACL MUST
short-circuit when `effective_sender` is None or absent — saves a function call per non-
impersonating message (the vast majority of all sends). (PM-Hermes response §B.1.)

### §B.2 — Backward-compatibility contract (PM-Hermes ✓)

- `effective_sender=None` (default) OR `effective_sender` field absent entirely: daemon treats
  `actual_sender` (caller's identity bound in `_caller_agent_id_var`) as the effective sender.
  **Zero breaking change** — including legacy callers that assemble raw RPC frames without the
  field. Field absence ≡ `None` ≡ use `actual_sender` at both Argus and router layers.
- `effective_sender=<agent_id>`: ACL check runs (W2 Fast-Path + II.2 W1 Backstop); if permitted,
  message delivered to `target` with `effective_sender` identity visible to recipient; 4-field
  audit row written.

### §B.3 — Type: canonical `AgentId`

Type is `AgentId` from `argus.plugin.hermes_name_resolver` (commit `b240dd7` + F5 modernization
`3f5d18e`):

```python
# argus/plugin/hermes_name_resolver.py:19
AgentId = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9-]{0,62}[a-z0-9]$', strict=True)]
```

**Bytes-exact pattern preservation (memo §2.5 T5 invariant):** OWNED by
`argus.plugin.hermes_name_resolver:19`. W2/W3 MUST import this canonical type — no re-declaration,
no variation. Hermes-side II.2 W1 Backstop imports this canonical type as well — no parallel
Pydantic regex declaration (PM-Hermes response §F). Cross-PR ID-shape divergence is a
Bug-#18-class failure mode.

### §B.4 — Validation timing

| Layer | When | Responsibility |
|---|---|---|
| Argus Fast-Path | BEFORE any IPC to Hermes router | W2 (`effective_sender_rule.py`) — rejects malformed IDs + forbidden role-tier impersonation |
| Hermes Backstop | At Hermes router-level; short-circuit when effective_sender=None | II.2 W1 router scope — rejects if Argus Fast-Path bypassed; imports canonical `AgentId` type |

Both checks REQUIRED. Per PM-Hermes concern 10: **DO NOT optimize to one layer.**

---

## §C — ACL Role-Tier Table

### §C.1 — `allowed_set` definition

The ACL check `effective_sender ∈ allowed_set(caller_agent_id, caller_role)` governs every
non-None `effective_sender` invocation. Checked at Argus Fast-Path (L2) and Hermes Backstop (L3).

| Caller Role | Allowed `effective_sender` values | Sibling DENY explicit? |
|---|---|---|
| `ceo` | Any known agent_id | N/A (no peer CEOs) |
| `pm` | `{self} ∪ descendants_of(self)` (TLs + workers below); NOT sibling-PMs; NOT upward (no CEO impersonation) | **YES — EXPLICIT per CEO §13 Observation 4** |
| `tl` | `{self} ∪ descendants_of(self)` (workers below); NOT sibling-TLs; NOT cross-tree; NOT parent-PM | YES |
| `worker` | `{self}` only — self-impersonation (effective_sender == actual_sender; no-op) | YES |
| `errand` / `unknown` | `{}` (empty — deny all impersonation) | YES |

### §C.2 — Implementation design spec (for W2)

New file: `argus/permissions/effective_sender_rule.py`

```python
def effective_sender_allowed(
    caller_agent_id: str,
    caller_role: str,
    proposed_effective_sender: str,   # pre-validated as AgentId format before this call
    hierarchy_resolver: "HierarchyResolver",  # lazy-import: circular-load risk
) -> bool:
    if caller_role == "ceo":
        return True  # CEO may impersonate any agent_id

    if caller_role == "pm":
        # CEO §13 Observation 4: sibling-PM DENY MUST be EXPLICIT in rule body
        # — not emergent from allowed_set membership
        if hierarchy_resolver.is_sibling_pm(caller_agent_id, proposed_effective_sender):
            return False  # EXPLICIT DENY — error code: SIBLING_PM_IMPERSONATION_FORBIDDEN
        return (
            proposed_effective_sender == caller_agent_id
            or hierarchy_resolver.is_descendant(proposed_effective_sender, caller_agent_id)
        )

    if caller_role == "tl":
        return (
            proposed_effective_sender == caller_agent_id
            or hierarchy_resolver.is_descendant(proposed_effective_sender, caller_agent_id)
        )

    if caller_role == "worker":
        return proposed_effective_sender == caller_agent_id  # self-only (no-op impersonation)

    return False  # errand, unknown, or unrecognized role → deny all
```

**`HierarchyResolver` interface (W2 implements):**
- `is_descendant(agent_id, ancestor_id) -> bool`: true iff `agent_id` is in the subtree rooted at
  `ancestor_id` in the session/agent hierarchy.
- `is_sibling_pm(a, b) -> bool`: true iff both `a` and `b` have `role='pm'` AND neither is an
  ancestor of the other (symmetric; irreflexive).

**Role-source decision (W2 session-bound approach):** `caller_role` queried from sessions table at
`handle_sse` time and cached in ContextVar triple `(agent_id, role, session_id)` for SSE lifetime.
Existing `_resolve_caller_role` (`mcp_server.py:56-69`) only distinguishes `errand` vs `unknown`
— **W2 must extend to the full 5-tier hierarchy** (ceo/pm/tl/worker/errand).

**Hermes-side Backstop portability (PM-Hermes response §F):** the `effective_sender_allowed`
Python signature is portable. II.2 W1 will copy-adapt the §C.2 implementation rather than import
— to avoid cross-package dependency. Code-duplication is acceptable for ACL clarity.

### §C.3 — Test matrix expectations (for W2/W3)

| Caller | Caller role | Proposed effective_sender | Expected | Reason |
|---|---|---|---|---|
| `ceo-1` | `ceo` | `pm-argus` | ALLOW | CEO impersonates any |
| `ceo-1` | `ceo` | `ii7-joint-design-memo-w1` | ALLOW | CEO impersonates any |
| `pm-argus` | `pm` | `tl-hermes-migration` | ALLOW | TL is descendant of pm-argus |
| `pm-argus` | `pm` | `pm-argus` | ALLOW | Self |
| `pm-argus` | `pm` | `pm-hermes` | **DENY** | Sibling-PM EXPLICIT DENY (CEO §13 Obs 4) |
| `pm-argus` | `pm` | `ceo-1` | **DENY** | Upward impersonation not permitted |
| `tl-hermes-migration` | `tl` | `ii7-joint-design-memo-w1` | ALLOW | Worker is descendant of TL |
| `tl-hermes-migration` | `tl` | `pm-argus` | **DENY** | Parent-PM impersonation not permitted |
| `tl-hermes-migration` | `tl` | `tl-ii2-router-w1` | **DENY** | Sibling-TL (cross-tree) |
| `ii7-joint-design-memo-w1` | `worker` | `ii7-joint-design-memo-w1` | ALLOW | Self (no-op) |
| `ii7-joint-design-memo-w1` | `worker` | `pm-argus` | **DENY** | Worker cannot impersonate upward |
| `errand-abc` | `errand` | any | **DENY** | Errand role: deny all |

---

## §D — Row-Hash Chain: Decision + Rationale

### §D.1 — **DECISION: YES — implement row-hash chain (BINDING — joint decision)**

**Joint decision:** Argus (tl-hermes-migration) + PM-Hermes formal sign-off 2026-05-21 17:30Z.
CEO §13 A3 required explicit YES/NO — this is the binding answer.

### §D.2 — Rationale

**1. V2 centralization makes audit-log integrity the last forensic layer.**
In V1, distributed sidecars meant compromise required multiple process breaches. In V2, central
Argus is the single trust root. WAL-only append protects concurrent writes but NOT privileged
post-hoc deletion by the owning process (CEO §13 A3 verbatim: "WAL-only append is NOT sufficient
for a privileged impersonation audit trail").

**2. Defense-in-depth lens.** The chain detects post-hoc tampering at audit-reader verification
time even if Fast-Path (L2) AND Backstop (L3) both failed. It is the final forensic layer (L5)
and holds even under dual-ACL-layer compromise.

**3. Cost is proportionate.** ~80-120 LoC + 1 migration + 1 audit-reader. This is the once-in-V2
opportunity — retrofitting a hash chain to an operational audit log post-V2 is vastly harder.
Per-write SHA-256 cost is negligible in SQLite WAL hot path (PM-Hermes response §D.1 confirms).

### §D.3 — Implementation specification

**New migration:** `argus/db/migrations/0003_audit_hash_chain.sql` (W3 owns)

```sql
-- migration: 0003_audit_hash_chain
-- owner: ii7-effective-sender-wireup-w1 (W3)
-- depends_on: [0001_core_initial, 0002_audit_effective_sender]  -- W3 sets final depends_on

ALTER TABLE audit_log ADD COLUMN prev_row_hash TEXT;
ALTER TABLE audit_log ADD COLUMN row_hash TEXT;
-- Existing rows: both NULL (pre-chain); chain-break detection starts from first non-NULL row.
```

**Hash computation — canonical implementation (PM-Hermes response §D.2):**

```python
import json
import hashlib

def canonical_serialize(row: dict) -> bytes:
    # Deterministic canonical form:
    # sort_keys=True: deterministic key ordering
    # separators=(',',':'): no whitespace after separators
    # ensure_ascii=False: preserves UTF-8 content verbatim
    return json.dumps(
        row,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
    ).encode('utf-8')

def compute_row_hash(prev_hash: str, row: dict) -> str:
    # Concatenate bytes (not strings) before hashing — avoids UTF-8-vs-ASCII ambiguity
    return hashlib.sha256(
        prev_hash.encode('utf-8') + canonical_serialize(row)
    ).hexdigest()
```

**`row` dict contents for hashing:** 9 canonical fields:
`{ts, source, agent_id, plugin_id, event_type, details, actor_role, effective_sender,
final_effective_sender_at_recipient}`. Excludes `id`, `prev_row_hash`, `row_hash` (metadata).

**Chain-construction:**
```
prev_row_hash[first chain row] = "GENESIS"
prev_row_hash[i] = row_hash[i-1]  (chain rows only; pre-chain NULL rows skipped)
row_hash[i] = compute_row_hash(prev_row_hash[i], canonical_fields[i])
```

**"GENESIS" sentinel confirmed** (PM-Hermes response §D.4): preferred over `""` for loop
uniformity (no empty-string special-case in verifier), unambiguous visually (7 uppercase chars
vs 64-char lowercase hex), self-documenting for log-readers.

**Chain-start policy:** chain begins with the FIRST row written post-migration-0003. Pre-migration
rows have `row_hash=NULL` — excluded from chain walk.

**Chain-break detection (`audit_reader.py` — NEW; W3 owns):**
Reads rows ascending by `id`; for each non-NULL `row_hash` row, recomputes expected hash from
stored `prev_row_hash` + canonical fields; reports first break-point as
`(row_id, expected_hash, actual_hash)`. No break-point = chain intact.

**Chain-break detection is daemon-side only** (PM-Hermes response §D.3 confirmed): Hermes-router
post-II.2 has zero `audit_log` schema knowledge. `audit_reader.py` is the right home. Operational
response to a detected chain-break (alert? halt?) is out of II.7 scope per §H.

---

## §E — mark_resolved Semantics During Argus-Restart-Window

### §E.1 — Context

Per II.2 framework DRAFT-3 §10.2 (6-step short-pause-restart protocol): during II.2 W4 lifespan-
integration cutover, Argus daemon undergoes brief pause-restart. Hermes-side router must handle
pending mark_resolved calls and pending-file writes that land while Argus is offline.

### §E.2 — **DECISION: Option 2 — re-write on Argus reconnect (BINDING — joint decision)**

Joint decision: Argus (tl-hermes-migration) + PM-Hermes sign-off 2026-05-21 17:30Z. Binding for
II.4 cutover brief.

**Responsibility boundary (PM-Hermes response §E.1):**
- Argus daemon does NOT: track pre-restart received messages; implement retry/re-write semantics;
  maintain pending-state across restart. Argus only: announce `reconnect-READY`.
- Hermes-router owns entirely: retry state machine; pending-write queue; idempotency-marker check.
  Argus restarts are opaque beyond the health-poll signal. Argus crashes don't cost messages.

### §E.3 — Idempotency-marker specification (PM-Hermes response §E.2)

**Marker layout — subdirectory (PM-Hermes refinement):**

```
<agent_pending_dir>/
├── pending-messages.json
├── sidecar.pid
├── sidecar.sock
└── .mark_resolved/                ← subdirectory; hidden via dot-prefix
    ├── <message_id_1>             ← marker file (empty; existence = "processed")
    ├── <message_id_2>
    └── ...
```

Rationale: cleaner directory hygiene; whole-subdir cleanup atomic; `open(...,'x')` exclusive-create
idempotency primitive; backup-friendly glob exclusion.

**Creation semantics:** `os.makedirs(exist_ok=True)` + `open(marker_path, 'x')`. On
`FileExistsError`: treat as "already processed" → skip. On other errors: marker write failed →
retry next delivery attempt.

**Retention — defense-in-depth (both mechanisms active):**
- **Primary:** delete-on-processed — when recipient confirms message-fully-handled (via `mark_resolved`
  RPC ACK path), delete the marker file.
- **Backstop:** 24hr TTL via periodic cleanup task (analogous to `wake_control_cleanup` pattern).
  Catches any markers where delete-on-processed failed (recipient crashed mid-ACK, or no ACK).

### §E.4 — Reconnect signal mechanism (PM-Hermes response §E.3)

**Mechanism: health-polling via `GET /argus/health` → `{"status": "ok"}`.**
(No new dedicated RPC surface; reuses existing endpoint.)

**Polling parameters:**

| Mode | Cadence | Notes |
|---|---|---|
| Normal (pre-restart) | 30s | Lightweight liveness; not material to performance |
| Restart-window (heightened) | 500ms – 1s | Triggered when Hermes-router detects pending-queue buildup |
| MAX_RESTART_WINDOW timeout | 60s default | Configurable: `HERMES_ARGUS_RESTART_TIMEOUT_S` env var |

**Post-timeout behavior:** Hermes-router moves to degraded mode — pending writes stay queued;
admin-socket inspection shows backlog; manual recovery via `orchestrator-ctl` flush (follow-on
enhancement; not II.7 scope). Prevents infinite-poll on permanently-dead Argus.

**Health-polling over dedicated RPC rationale:** no new surface to design/ACL/break; loose
coupling (Hermes doesn't need Argus restart-state internals); failure-detection is symmetric
(HTTP 5xx or no-response = still-DOWN); restart windows are rare and brief (~60 GETs worst-case
at 1s cadence). Can be optimized to push-based later without changing the retry-boundary design.

---

## §F — Fast-Path vs Backstop Responsibility Split

### §F.1 — Architectural principle (PM-Hermes concern 10, verbatim)

> "Argus is FAST PATH (rejects before any IPC); daemon is BACKSTOP (rejects forbidden combinations
> if Argus is compromised). **DO NOT optimize to one.**"

Both layers protect different threat surfaces and are independently required.

### §F.2 — Responsibility split table

| Component | Location | Scope | Phase | Worker |
|---|---|---|---|---|
| **Fast-Path ACL** | `argus/permissions/effective_sender_rule.py` (NEW) | All effective_sender ACL checks BEFORE IPC to Hermes; registered in `OP_RULE_REGISTRY` (`rules.py:142`) | II.7 | W2 |
| **ContextVar caller-role triple** | `argus/daemon/mcp_server.py` | Extend `_caller_agent_id_var` (`:49`) to full `(agent_id, role, session_id)` triple; set at `handle_sse` (`:533`) | II.7 | W2 |
| **Backstop ACL** | Hermes router-side validation (NEW) | Router-level ACL; imports canonical `AgentId`; copy-adapts §C.2 logic (no cross-package dependency); short-circuits when effective_sender=None | II.2 W1 | cross-phase coord |
| **Dual-identity audit row** | `plugins/hermes/tool_shim.py` (`_write_audit_row` extend) | 4-field row: `(actor_role, actual_sender, effective_sender, final_effective_sender_at_recipient)` | II.7 | W3 |
| **Cross-PR ID-shape validation** | `argus.plugin.hermes_name_resolver.AgentId` (OWNED at `:19`) | Bytes-exact regex; all II.7 workers + II.2 W1 import; no re-declaration | RESOLVED | — |
| **Row-hash chain** (YES — §D) | `argus/daemon/audit_reader.py` (NEW) | Post-hoc tamper detection via SHA-256 chain walk | II.7 | W3 |

### §F.3 — CEO §13 Observation 5: 4-field audit row (BINDING for W3)

**CEO §13 Observation 5 verbatim:** "actor_role MUST be retained in the audit row alongside
actual_sender + effective_sender + final_effective_sender_at_recipient."

**Reconciliation of §2.5 vs §2.8.4:** §2.8.4 simplified to 3 fields for sketching; §2.5
4-field shape is authoritative. `actor_role` is available at write-time via ContextVar triple
post-W2 — no additional lookup.

**4-field audit row is Argus-owned only** (PM-Hermes response §F): Hermes daemon does NOT write
to `audit_log` post-II.2; Hermes router writes to its own `state.db` for ZMQ/IPC-level events
only. Tables are distinct post-II.2.

**W3 message_id join-key discipline (PM-Hermes response §F — Bug #18 lineage):**
W3 brief MUST specify that `message_id` in the audit row join-key MUST be the daemon-assigned PK
(`messages.id`), NOT any sidecar-synthesized or trace-ID variant. ID-shape mismatch is how
Bug #18 caused `resolved_count=0` → unbounded wake amplification.

**Current `audit_log` schema** (`0001_core_initial.sql:19-27`): 7 columns
(`id, ts, source, agent_id, plugin_id, event_type, details`).

**Post-W3 schema** (after migrations 0002 + 0003):
```
id, ts, source, agent_id(=actual_sender), plugin_id, event_type, details,
actor_role, effective_sender, final_effective_sender_at_recipient,
prev_row_hash, row_hash
```

The `agent_id` column retains existing semantics (actual_sender) for backward-compat.
New columns are additive.

---

## §G — Cross-Phase Coordination Requirements

### §G.1 — II.2 W1 router (Backstop ACL inheritance)

When II.2 W1 brief is authored:
- Brief MUST cite this memo §C as canonical ACL spec; inherit role-tier table without modification.
- Router imports `AgentId` from `argus.plugin.hermes_name_resolver` (no re-declaration).
- Router ACL short-circuits when `effective_sender=None` (skip the full rule; vast majority path).
- II.7-only pre-II.2 window: L3 absent; threat model assumes Argus trusted (accepted gap per §H).

### §G.2 — II.4 cutover (mark_resolved semantics)

When II.4 cutover brief is authored:
- Brief MUST cite this memo §E + implement Option 2 (re-write on reconnect).
- Idempotency-marker layout per §E.3 (`.mark_resolved/` subdirectory).
- Reconnect signal per §E.4 (health-polling; `HERMES_ARGUS_RESTART_TIMEOUT_S` configurable).
- **Bug #18o risk** (PM-Hermes response §G): cascading sidecar restarts during II.4 cutover may
  require SIGKILL fallback within 30-60s if SIGTERM hangs. II.4 brief should review.
- **Vintage queued messages** (PM-Hermes response §G): messages sent during a dead-sidecar window
  are NOT auto-redelivered when sidecar respawns (ROUTER_HANDOVER covers future-delivery only).
  II.4 cutover protocol should NOT send mark_resolved during Argus-DOWN if recipient sidecar
  also potentially down — banked `project_vintage_queued_msgs_not_retried`.

### §G.3 — II.7 W2/W3/W4 sequencing

- W1 landing BLOCKS W2 + W3 + W4 dispatch (this memo is the spec source).
- W2 OWNS `_caller_context_var` triple signature; W3/W4 import.
- W3 OWNS dual-identity audit row 4-field write + row-hash chain; W4 imports.
- `argus_internal_signals.py` touched by BOTH W2 (F-MINOR-2/3/4 cosmetic) AND W3 (F-MINOR-1):
  W2 lands cosmetic first; W3 modifies post-W2-commit. No parallel-overlap on same file.

---

## §H — Defense-in-Depth Summary

Canonical reference table (this memo is authoritative; W2/W3/W4 inherit):

| Layer | Component | Location | Failure-mode coverage |
|---|---|---|---|
| L1 Pre-write ID validation | `AgentId` Pydantic regex | `argus.plugin.hermes_name_resolver:19` | Malformed effective_sender (wrong format, prefix, case, whitespace) rejected at parameter validation |
| L2 Argus Fast-Path ACL | `effective_sender_rule` (W2) | `argus/permissions/effective_sender_rule.py` (NEW) | Forbidden role-tier impersonation rejected BEFORE any IPC to Hermes router |
| L3 Hermes Backstop ACL | Router-side validation (II.2 W1) | Hermes router module (cross-phase; II.2 scope) | Bypass-attempt against Fast-Path caught at independent router-level ACL; different trust domain |
| L4 Dual-identity audit row | `tool_shim._write_audit_row` (W3) | `plugins/hermes/tool_shim.py` | Post-hoc forensic — every effective_sender invocation logged; 4-field shape (actor_role, actual_sender, effective_sender, final_effective_sender_at_recipient) |
| L5 Row-hash chain (YES — §D) | `audit_reader` (W3) | `argus/daemon/audit_reader.py` (NEW) | Post-hoc tamper detection — SHA-256 chain-break indicates audit rows modified or deleted after write |

**Defense gaps acknowledged:**
- L4-L5 are forensic; they detect tampering but do not prevent it. Operational response to
  chain-break is out of II.7 scope (PM-Hermes concurs).
- L3 (Backstop) is absent during the II.7 pre-II.2 window. Architecturally accepted: L3 protects
  against Argus-compromise; in the II.7-only window the threat model assumes Argus is trusted.
  Defense-in-depth becomes complete at II.2 W1 landing.

---

## §I — Decisions Binding for W2/W3/W4 + II.4

### §I.1 — Binding for W2 (`ii7-argus-fast-path-acl-w1`)

1. **ACL role-tier table per §C.1-§C.2:** implement `effective_sender_allowed(caller_agent_id,
   caller_role, proposed_effective_sender, hierarchy_resolver)` in `effective_sender_rule.py`;
   register in `OP_RULE_REGISTRY` (`rules.py:142`) under op-name `"send_message_effective_sender"`.
2. **Sibling-PM DENY EXPLICIT per §C.2:** named check in rule body before allowed_set check;
   returns `False` with error code `SIBLING_PM_IMPERSONATION_FORBIDDEN`.
3. **ContextVar triple:** extend `_caller_agent_id_var` (`mcp_server.py:49`) to full
   `(agent_id, role, session_id)` triple at `handle_sse` setter (`mcp_server.py:533`). Extend
   `_resolve_caller_role` (`mcp_server.py:56-69`) to full 5-tier hierarchy (ceo/pm/tl/worker/errand).
4. **Test matrix:** cover all 12 rows of §C.3.

### §I.2 — Binding for W3 (`ii7-effective-sender-wireup-w1`)

1. **4-field audit row per §F.3:** all 4 fields REQUIRED (CEO §13 Observation 5 binding).
2. **Row-hash chain per §D (YES — binding):** implement `0003_audit_hash_chain.sql` + `audit_reader.py`
   per §D.3 spec. `canonical_serialize` per exact Python impl in §D.3; first-row sentinel `"GENESIS"`;
   chain walk ascending by `id`.
3. **`AgentId` import canonical:** `from argus.plugin.hermes_name_resolver import AgentId`.
4. **message_id join-key discipline (PM-Hermes §F flag):** `message_id` in audit row MUST be the
   daemon-assigned PK (`messages.id`) — NOT sidecar-synthesized or trace-ID variant. Bug #18
   lineage discipline.
5. **Operability caveat (CEO A2):** add `_log.warning("II.7 ACL gate + audit row active; Argus
   router not yet load-bearing pre-II.2")` at startup.

### §I.3 — Binding for W4 (`ii7-lifespan-integration-w1`)

1. `effective_sender_rule` registered in `OP_RULE_REGISTRY` AND wired in `server.py` lifespan.
2. Row-hash chain `audit_reader` loaded in lifespan.
3. Smoke-test: ≥1 ALLOW + ≥1 DENY case via lifespan-mediated path.

### §I.4 — Binding for II.4 cutover (NOT II.7 W2/W3/W4 direct scope)

1. **mark_resolved Option 2 per §E.2:** re-write on reconnect; Hermes-router owns retry state machine.
2. **Idempotency-marker per §E.3:** `.mark_resolved/<message_id>` subdirectory layout; delete-on-
   processed (primary) + 24hr TTL (backstop); `open(...,'x')` exclusive-create.
3. **Reconnect signal per §E.4:** health-polling; 500ms-1s restart-window cadence; 60s timeout
   (`HERMES_ARGUS_RESTART_TIMEOUT_S`); degraded-mode on timeout.
4. **II.4 brief must review** Bug #18o (SIGTERM hang) + vintage-queued-msgs-not-retried (PM-Hermes §G).

---

## §J — PM-Hermes Formal Sign-Off

PM-Hermes (2026-05-21 17:30Z) formally signs off on:

1. All 9 OPEN items in Argus draft-1 §B + §D + §E — resolved per PM-Hermes response file.
2. §I.1 Binding for W2: as finalized — no Hermes-side changes.
3. §I.2 Binding for W3: as finalized + message_id PK discipline added.
4. §I.3 Binding for W4: as finalized — no Hermes-side changes.
5. §I.4 Binding for II.4 cutover: Option 2, idempotency-marker subdirectory, health-polling.

**PM-Hermes BLOCKS on: none.** W2/W3/W4 dispatch + II.4 cutover brief authoring unblocked.

---

*Cross-authored: tl-hermes-migration (Argus-side draft-1 + §C §D §E §F §H §I) + pm-hermes
(Hermes-side co-author; §B §D §E §F §G §J responses; 2026-05-21 17:30 UTC). Pending CEO §13 APPROVE.*
