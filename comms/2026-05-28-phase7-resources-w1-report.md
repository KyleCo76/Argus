# phase7-resources-w1 Report — Phase 7 MCP Resources

**Worker:** phase7-resources-w1 (sonnet, daemon-less)
**Date:** 2026-05-28
**Commit:** 546afc1
**Status:** COMPLETE

---

## Deliverables

### Files created/modified

| File | Change |
|------|--------|
| `argus/daemon/mcp_resources_phase7.py` | NEW — resource implementation |
| `argus/daemon/phase7_resources_test.py` | NEW — 68 test assertions |
| `argus/db/migrations/0018_argus_exemptions.sql` | NEW — argus_exemptions column |
| `argus/daemon/mcp_server.py` | MODIFIED — resource registrations |
| `comms/rename-pending.md` | NEW — exemptions investigation log |

`git diff --cached --stat` (scoped): only the 5 files above. **NO rules.py.**

---

## Part A: session_state_argus

**URI:** `mcp://argus/session_state_argus` (static, registered via `@mcp.list_resources()`)
**Gate:** `mcp_resource_sessions_read` op_name (reused from Phase E — no OP_RULE_REGISTRY addition)

### Columns in output rows

| Column | Source | Notes |
|--------|--------|-------|
| `agent_id` | sessions.agent_id | ✓ |
| `name` | claimed_sessions.tmux_session_name | ✓ |
| `role` | derived (primary/primary-aux/pm/tl/worker/errand/crewmate/ceo) | ✓ |
| `status` | argus_state[role='phase7', state_key='status'] | NULL graceful degrade (Phase 4 not DB-persisted) |
| `last_active_at` | argus_state[role='phase7', state_key='last_active_at'] | NULL graceful degrade |
| `ctx_usage_percent` | argus_state[role='phase7', state_key='ctx_usage_percent'] | NULL graceful degrade (Phase 5 storage not written) |
| `parent_agent_id` | claimed_sessions.parent_agent_id | ✓ |
| `spawned_at` | sessions.created_at | ✓ |
| `argus_exemptions` | claimed_sessions.argus_exemptions (JSON list) | ✓ defaults to [] |
| `is_primary` | sessions.is_primary | ✓ bool |
| `inbox_unread_count` | **OMITTED** (not in output) | Phase 3-P Hermes surface unavailable |
| `model` | **ABSENT** (by design — launch param, not runtime state) | ✓ verified |

**Note on ctx_usage_percent / status:** These are sourced from `argus_state` under `role='phase7'`. The Phase 7 namespace is defined; listeners (Phase 4/5) can write to it. Current graceful NULL is the correct degrade when no data is present.

### Visibility cascade — role visibility matrix

| Caller Role | Visible Set | Test |
|-------------|------------|------|
| primary | entire system | T1 PASS |
| primary-aux | primary + own descendants ONLY (NO PMs, NO peer-aux, NO cross-tree) | T2 PASS (4 assertions) |
| PM | parent primary + peer PMs + own descendants | T3 PASS |
| TL (top-level) | parent PM + peer TLs + own descendants (incl sub-TL chain-down) | T4 PASS (chain-down T4b PASS) |
| sub-TL | parent TL + peer sub-TLs + own descendants | T5 PASS |
| worker | parent ONLY (no siblings) | T6 PASS |
| errand | parent ONLY | T7 PASS |
| crewmate | crew lead + own crewmates only | T8 PASS |

Implementation: `mcp_resources_phase7.py:_build_visible_set()` + `_get_descendants()` (BFS). Uses `claimed_sessions.parent_agent_id` for tree walks. Per-request (no cross-request cache). Parameterized queries throughout.

---

## Part B: team_membership_argus

**URI:** `mcp://argus/team_membership_argus` (static, registered via `@mcp.list_resources()`)
**Gate:** `mcp_resource_sessions_read` op_name (reused)

### Mode selection

| Mode | Condition | Output shape | Test |
|------|-----------|-------------|------|
| 1A | Caller leads ≥2 crews | `[{crew_id, crew_name, members:[{agent_id, name}]}]` | T9 PASS |
| 1B | Caller leads exactly 1 crew | `[{agent_id, name, status}]` | T10 PASS |
| 2 | Caller is crewmate (not lead) | `[{agent_id, name, role_in_crew: lead/member}]` | T11 PASS |
| null | No crew membership | `{mode: null, rows: [], message: ...}` | T15 PASS |

**No combined mode by design** — verified in all mode tests.
**crews.db absent:** graceful empty response — T15b PASS.

Opens `~/.argus/plugins/workforce/crews.db` via `open_workforce_db()` (read-only, graceful degrade if absent).

---

## Part C: argus_exemptions — Investigation + Decision

### Investigation findings

Searched `sentinel_exemptions`, `argus_exemptions`, `exemptions` across:
- `argus/db/migrations/*.sql` — **no match in any file**
- `argus/sentinel/` — no relevant column reference
- `argus/` — no column definition found

**Conclusion:** `sentinel_exemptions` never shipped as a DB column. No rename needed.

### Decision: BORN-CORRECT ADD

**Migration:** `argus/db/migrations/0018_argus_exemptions.sql`
```sql
ALTER TABLE claimed_sessions ADD COLUMN argus_exemptions TEXT;
```
Stores a JSON array of Sentinel role names for which this session is exempt.
Defaults to NULL (treated as `[]` in resource output).

**Migration verified:** `apply_pending_migrations()` applies cleanly; `argus_exemptions` column present in `claimed_sessions` after apply. `0018_argus_exemptions` appears in `_migrations` table.

**Logged to:** `comms/rename-pending.md`

---

## Verification Results

### Test results
```
Results: 68 PASS, 0 FAIL
```

Tests cover:
- Visibility matrix: T1–T8 (all 8 roles, 26 assertions)
- DB-backed visibility: PM test (5 additional assertions)
- inbox_unread_count absent: T12
- no model column: T13
- argus_exemptions populated: T14 (JSON parse)
- argus_exemptions null → []: T14b
- team_membership mode 1A: T9
- team_membership mode 1B: T10
- team_membership mode 2: T11
- no crew membership: T15
- crews.db absent graceful: T15b

### ruff
```
All checks passed! (0 errors on mcp_resources_phase7.py, phase7_resources_test.py, mcp_server.py)
```

### Import check
```
import argus.daemon.server; import argus.daemon.mcp_server; print('IMPORT OK')
→ IMPORT OK
```

### Migration
```
Migration 0018: PASS — applied + argus_exemptions column present
```

### pyright
Pre-existing `reportMissingImports` false-positives for `argus.*` across entire codebase (pyright cannot resolve argus package path from project root). 0 new errors introduced.

---

## Non-scope confirmation

- **rules.py:** NOT TOUCHED ✓
- **artemis_crew_status tool:** NOT IMPLEMENTED (Phase 8 Track A scope) ✓
- **HierarchyResolver / ancestor_walk.resolve_relationship:** CONSUME ONLY ✓ (used `claimed_sessions.parent_agent_id` directly with same BFS pattern)
- **mcp_resource_sessions_read op_name REUSED:** both new resources gate via this existing op_name ✓

---

## Architecture notes

- Resources implemented in `argus/daemon/mcp_resources_phase7.py` (separate module from mcp_server.py to minimize LC-T19 risk on modify-target).
- mcp_server.py additions: `@mcp.list_resources()` handler (static resources) + URI routing in `_read_resource`.
- Lazy imports in mcp_server.py for circular-dep safety (`from argus.daemon.mcp_resources_phase7 import ...` inside handler).
- Phase 7 argus_state namespace (`role='phase7'`) defined for future Phase 4/5 listeners to write `status` and `ctx_usage_percent`.
