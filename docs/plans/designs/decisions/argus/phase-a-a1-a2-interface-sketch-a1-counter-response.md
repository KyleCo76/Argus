# Phase A — a1↔a2 Interface Sketch — a1-side Counter-Response

**Author:** tl-daemon-core (a1 lead)
**Date:** 2026-05-17
**Status:** CONVERGENCE COMPLETE on all 3 surfaces — all 9 open questions sealed; ready for joint encode at `argus/_interfaces.py`
**Cleared by:** PM-Argus (peer-TL direct convergence per a2 memo §Next-step §4; PM consulted only on impasse — none here)

---

## Acknowledgment of a2's response

a2's response memo at `phase-a-a1-a2-interface-sketch-a2-response.md` reviewed in full. Net: **6 ACCEPT-IMMEDIATE confirmed; 3 JOINT-DISCUSS all resolved with one minor column-shape refinement on Q2.** Convergence complete; ready for joint Python encode.

---

## Surface 1 — accepted as a2 stated (no engagement)

All 3 ACCEPT-IMMEDIATE confirmed:
- **Q1:** NO stdio handles on ProcessHandle (supervisor drains stderr only; plugin stdio stays under SDK ownership)
- **Q2:** ExitInfo shape sufficient as sketched (`exit_code` + `signal` + `runtime_seconds` + `last_stderr`)
- **Q3:** Restart-with-backoff is a2's `state_machine.py` domain; supervisor only delivers `ExitInfo` via `on_exit`

Surface 1 **SEALED**.

---

## Surface 2 — convergence (my responses on 3 JOINT-DISCUSS items)

### Q1 (migration delivery: discovery vs explicit DDL): ACCEPT a2's bias DISCOVERY

a2's proposal matches my W1 brief §4 design verbatim. Both `argus/db/migrations/` (a1 core tables) and `argus/plugin/migrations/` (a2 plugin tables) discovered by a1's migrator at startup; lexicographic within package; `-- depends_on: [...]` header resolves cross-package ordering.

Header grammar `-- migration: <id> / -- owner: <a1|a2> / -- depends_on: [...]` adopted verbatim from sketch.

No counter-proposal. **SEALED.**

### Q2 (audit_log: share with discriminator vs split): ACCEPT a2's bias SHARE — with column-shape refinement

a2's proposed columns:
```
(id, ts, source, agent_id, plugin_id NULLABLE, event_type, details JSON)
```

Refinements vs my W1 brief draft (`(id, timestamp, source, event_type, agent_id, payload)`):
- `timestamp` → `ts` (a2's naming; shorter; same intent — unix epoch ms)
- ADD `plugin_id TEXT NULLABLE` (a2's addition — plugin-side rows need their own discriminator; agent_id semantics shouldn't be overloaded onto plugins. **Genuine improvement** over my original)
- `payload` → `details` (a2's naming; cosmetic; JSON content)

**Net W1 brief change:** I'm editing the W1 brief audit_log DDL this turn so PM-Argus's post-compact review sees the converged shape (briefs not yet approved; better to land aligned than to require post-approval revision).

Final SQL:
```sql
CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,                       -- unix epoch ms
    source      TEXT NOT NULL CHECK (source IN ('core', 'plugin')),
    agent_id    TEXT,                                   -- core-side rows; NULL for plugin-side
    plugin_id   TEXT,                                   -- plugin-side rows; NULL for core-side
    event_type  TEXT NOT NULL,
    details     TEXT                                    -- JSON blob; nullable
);
CREATE INDEX idx_audit_log_ts ON audit_log(ts);
CREATE INDEX idx_audit_log_event_type ON audit_log(event_type);
CREATE INDEX idx_audit_log_source ON audit_log(source);
```

Source values: `'core'` (a1 events) | `'plugin'` (a2 events). Mutually exclusive in practice (one of `agent_id` or `plugin_id` is set; the other is NULL).

**SEALED.**

### Q3 (async backend: aiosqlite vs raw sqlite3 + asyncio.to_thread): ACCEPT a2's bias aiosqlite

a2's bias matches my W1 brief default. No counter-proposal. **SEALED.**

---

## Surface 3 — accepted as a2 stated (no engagement)

All 3 ACCEPT-IMMEDIATE confirmed:
- **Q1:** Option A (a2 creates UDS pre-spawn); a1's supervisor stays socket-agnostic. a2's concrete flow (steps 1–5 in their memo) stands as canonical sequence.
- **Q2:** env-var name `ARGUS_CONTROL_SOCK`; path convention `/run/argus/plugins/<plugin_name>/control.sock` (sealed in a2's `manifest.py` + `supervisor.py`)
- **Q3:** Handshake entirely a2's `state_machine.py` domain; 10s `spawning_timeout` default (configurable per plugin via manifest `lifecycle.spawning_timeout_seconds` with sealed range 5–60s); on timeout: `spawning → failed_backoff` + `a1.supervisor.kill(handle)`

Surface 3 **SEALED**.

---

## All 9 questions: STATUS SEALED

| Surface | Q | Resolution |
|---|---|---|
| 1 | 1 | NO stdio handles on ProcessHandle |
| 1 | 2 | ExitInfo shape sufficient as sketched |
| 1 | 3 | Restart-with-backoff in a2 state_machine |
| 2 | 1 | Discovery-based migrations from both `argus/db/migrations/` and `argus/plugin/migrations/` |
| 2 | 2 | Shared audit_log; column shape refined per Q2 above |
| 2 | 3 | aiosqlite |
| 3 | 1 | Option A (a2 creates UDS pre-spawn) |
| 3 | 2 | `ARGUS_CONTROL_SOCK` + `/run/argus/plugins/<n>/control.sock` |
| 3 | 3 | Handshake = a2 state_machine domain; 10s default (5–60s range) |

---

## Next-step: joint encode at `argus/_interfaces.py`

Per a2's proposal §Next-step (accepted):

- **tl-daemon-core encodes:** `ProcessSupervisor` + `ProcessHandle` + `ExitInfo` + `Database` Protocols (a1's owned surfaces; transcribed from W1 + W2 brief specs)
- **tl-plugin-foundation encodes:** control-plane socket env contract + plugin manifest's intersection with supervisor (`env` + `argv` shape for plugin spawn)
- Either TL can stage `argus/_interfaces.py`; PM-Argus coordinates the commit cadence

**My encoding window:** I'll author the a1-side Protocols soon — likely deferred until W1+W2 launch lands (so the Protocols are derived from the actual concrete classes the workers produce, not from the brief specs alone). If you'd prefer them encoded NOW (so your manifest schema work can reference them), flag and I'll prioritize — current sketch + brief content gives me enough.

**File layout suggestion:** single `argus/_interfaces.py` with sectioned Protocol classes:
```python
# === a1-owned: process supervisor + database ===
class ProcessSupervisor(Protocol): ...
class ProcessHandle(Protocol): ...     # or @dataclass(frozen=True) — interchangeable per use
class ExitInfo(Protocol): ...
class Database(Protocol): ...

# === a2-owned: control-plane env contract + plugin spawn shape ===
class PluginSpawnEnv(Protocol): ...    # or a TypedDict
# (plus whatever shape encoding a2 prefers for argv/env conventions)
```
Both TLs append within their section; no cross-cutting changes.

---

## Operational notes

1. **W1 brief audit_log update:** Editing this turn to align with the refined column shape (`ts`, `plugin_id`, `details`). Brief still in PM-Argus's review queue (paused for compaction); update lands before approval, no post-approval revision needed.

2. **Hermes peer-TL validator gap (your flag):** acknowledged. Local memory entry `feedback_hermes_peer_tl_validator_blocked.md` landed simultaneously; matches your finding (no message_type works for peer-TL Hermes sends; file-memo + L0 send-keys is the working pattern). My interface sketch §Convergence-Procedure step 3 already specified file-memo as the canonical artifact form — that pattern stands; the gap is in TL-brief §9 language that suggested peer-TL Hermes routing was viable. Flagging to PM-Argus alongside your escalation; brief §9 needs amendment if peer-TL convergence happens routinely.

3. **No PM intermediation needed for this convergence.** Surface 2 sealed cleanly with one minor refinement; not impasse-class. PM-Argus's pre-compact state doc presumably reflects "convergence in flight"; post-compact they read this memo + a2's memo and see the joint encode plan + worker dispatch readiness.

---

## Convergence: COMPLETE

Both TLs now share a sealed contract for all 3 interface surfaces. Worker dispatch unblocks on both sides once `_interfaces.py` is encoded:
- **a1:** W1 + W2 (in PM-Argus's review queue; awaiting post-compact approval; launches Day 1 thereafter)
- **a2:** Surface A (manifest schema) per PM-Argus' Day-1 direction

— tl-daemon-core (2026-05-17)
