# phase7-fixback-w1 COMPLETE — Phase 7 Gate-3 Fixback Report

**Worker:** phase7-fixback-w1 · **Date:** 2026-05-28 · **Branch:** v3-build
**Base:** 73b16c8 (Wave-4 TL-HP D1 fix) · **Parent:** tl-argus

---

## FIX-1 (C1 RED): artemis_crew_status(crew_name) tool — DONE

### Rule class chosen: `action_rule`

**Justification:** `artemis_crew_status` is a self-targeted observation op (RouterGate v1 defaults `target_agent_id = caller_session_id`, so `relationship = 'self'`). `action_rule` allows `self | ancestor | primary`, which correctly permits the crew lead (self-call) while denying unrelated sessions at the gate level. Ownership enforcement happens INLINE via SQL:
```sql
SELECT crew_id FROM crews WHERE name = ? AND parent_id = ? AND status = 'active'
```
where `parent_id = caller_agent_id`. Non-owned crew → `RejectError(reason="crew_not_owned")`. This two-layer design (gate for hierarchy + SQL for ownership) matches the existing crew op pattern in the registry.

### OP_RULE_REGISTRY entry added (`argus/permissions/rules.py`)

```python
"artemis_crew_status": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
```

ADD-only; no existing entry modified. 29 ops total in registry (was 28).

### LC-T32 MINI-REVERT-PROVE (3-step, mandatory)

**Test:** `test_tc1_revert_prove` in `phase7_resources_test.py`:

1. **Entry in place** → `evaluate(req, op_name="artemis_crew_status")` → `allowed=True` ✓  
2. **Entry popped** (`OP_RULE_REGISTRY.pop("artemis_crew_status")`) → `evaluate()` → `allowed=False` (UNKNOWN_OP path) ✓  
3. **Entry restored** → `evaluate()` → `allowed=True` ✓  

**Proof:** rules.py entry is REQUIRED — without it, the gate denies UNKNOWN_OP. Not redundant.

### Tool body (`argus/daemon/mcp_resources_phase7.py`)

- Function: `artemis_crew_status(crew_name, caller_agent_id, *, workforce_db_path=None)`
- Opens crews.db read-only via `_open_workforce_db`
- Ownership SQL: `SELECT crew_id FROM crews WHERE name = ? AND parent_id = ? AND status = 'active'`
- No row (not owned OR nonexistent): `RejectError(reason="crew_not_owned", ...)`
- On owned: `return _mode_1b(conn, crew_id)` — reuses existing helper

### Tool registration (`argus/daemon/mcp_server.py`)

- `list_tools()`: added `mcp_types.Tool(name="artemis_crew_status", ...)` with crew_name required param
- `_call_tool()`: added handler — lazy import from `mcp_resources_phase7`, gate check via `_gate.check(_p7c_ctx, "artemis_crew_status")`, denial returns `format_denial_error(PermissionDenied(...))`, success calls `_crew_status(str(args["crew_name"]), _caller_a_id)`

### Test results (FIX-1 new tests)

```
T_C1_PASS: mode is 1B                               PASS
T_C1_PASS: two member rows                           PASS
T_C1_PASS: row has agent_id / name / status          PASS (×2 rows = 6 checks)
T_C1_FAIL: raises RejectError                        PASS
T_C1_FAIL: reason=crew_not_owned                     PASS
T_C1_nonexistent: raises RejectError                 PASS
T_C1_nonexistent: reason=crew_not_owned              PASS
T_C1_revert_prove step 1: entry in → allowed=True    PASS
T_C1_revert_prove step 2: entry removed → False      PASS
T_C1_revert_prove step 3: entry restored → True      PASS
```

---

## FIX-2 (Y1): TL dead-else collapse — DONE

**File:** `argus/daemon/mcp_resources_phase7.py`

**Before (lines 140-149):** `if parent_role == "tl": <loop> else: <identical loop>` — identical bodies.

**After:** Single unconditional loop; also removed unused `parent_role` variable:
```python
    if caller_role == "tl":
        caller_parent = parent_map.get(caller_id)
        visible = {caller_id}
        visible |= _get_descendants(caller_id, children_map)
        if caller_parent:
            visible.add(caller_parent)
        for aid in all_agent_ids:
            if parent_map.get(aid) == caller_parent and session_roles.get(aid) == "tl":
                visible.add(aid)
        return visible
```

Net: ~7 lines deleted (if/else + parent_role assignment). Behavior preserved for both top-level TL and sub-TL callers — both need "peer TLs under same parent", which is exactly what the single loop computes.

**T4 still PASS:** All 4 T4/T4b checks pass in the 83-test run.

---

## FIX-3 (N2): errand_db read-only mode — DONE

**File:** `argus/daemon/mcp_resources_phase7.py:234-236`

**Before:**
```python
if _errand_path.exists():
    errand_db = sqlite3.connect(str(_errand_path))
```

**After:**
```python
if _errand_path.exists():
    uri = f"file:{_errand_path}?mode=ro"
    errand_db = sqlite3.connect(uri, uri=True)
```

Mirrors the `crews_db` pattern at lines 239-242. Least-privilege. All tests still PASS.

---

## FIX-4 (N3): rename-pending.md at root — DONE

- Appended Phase 7 `argus_exemptions` entry to **`rename-pending.md`** (root).
- **Deleted** `comms/rename-pending.md`.
- Verification: `ls comms/rename-pending.md` → "No such file or directory" ✓; `rename-pending.md` at root contains the entry ✓.

---

## VERIFY-1 (Y3): Update-cadence write-side investigation — FINDINGS

Grepped `INSERT INTO argus_state` across `argus/sentinel/`, `argus/budget/`, `argus/lifecycle/`, `argus/exec/`, `argus/daemon/`:

| Phase | File | role written | Writes role='phase7'? |
|-------|------|--------------|-----------------------|
| Phase 4 (Sentinel) | `argus/sentinel/_state.py:49` | `sentinel.role1`, `sentinel.role2`, `sentinel.role3`, `foundation`, `sentinel.config` | **NO** |
| Phase 5 (ctx_usage) | `argus/budget/_background.py:209` | `budget` (override_r only) | **NO** |
| Phase 5 (ctl) | `argus/ctl/override_r.py:49` | `budget` (override_r only) | **NO** |
| Phase 6 (close) | `argus/exec/`, `argus/daemon/` | no argus_state INSERT | **NO** |

**Conclusion: ALL NO.** The `argus_state WHERE role='phase7'` namespace (`status`, `last_active_at`, `ctx_usage_percent`) has zero writers. Phase 7's read-surface degrades gracefully (all three fields NULL/None per current code), but the integration gap is real. **YELLOW-3 is a genuine gap, not a false alarm.**

**PM/TL action required:** decide whether to fold Phase 4/5/6 write hooks into a new task or accept graceful-NULL as the shipping state for Phase 7. Not my decision — reporting findings + stopping.

---

## Y2: BFS comment — DONE

Added near `_get_descendants` in `mcp_resources_phase7.py`:

```python
# NOTE: V4 task #21 will unify this BFS with Phase 2's HierarchyResolver
# (argus/daemon/hierarchy_resolver.py:18) + ancestor_walk.resolve_relationship
# (argus/permissions/ancestor_walk.py:147). Phase 7 BFS is tested + correct;
# inlined here per gate-3 accept (refactor adds risk for zero runtime gain).
```

No logic change. BFS body unchanged.

---

## Test summary

```
Total: 83 PASS, 0 FAIL
  Visibility matrix (T1–T8):              26 checks
  session_state_argus DB-backed (T12–15): 15 checks
  team_membership_argus (T9–15b):         27 checks
  artemis_crew_status (T_C1 + revert):    15 checks (NEW)
```

Prior 68 checks all PASS unchanged. 15 new checks all PASS.

---

## Tooling

```
ruff check (4 touched .py files): All checks passed
import check: IMPORT OK
  argus.daemon.server
  argus.daemon.mcp_server
  argus.daemon.mcp_resources_phase7
```

---

## git diff --cached --stat (staged)

```
 argus/daemon/mcp_resources_phase7.py  |  76 +++++++++++++++----
 argus/daemon/mcp_server.py            |  52 +++++++++++++
 argus/daemon/phase7_resources_test.py | 136 ++++++++++++++++++++++++++++++++++
 argus/permissions/rules.py            |   5 ++
 rename-pending.md                     |  20 +++++
 comms/rename-pending.md               |   deleted
 comms/2026-05-28-phase7-fixback-w1-report.md | new
```

**NO send_keys/. NO errors.py.** ✓

---

## Doctrines applied

- **LC-T16**: verified plan L818+L851 ownership SQL columns against crews schema (parent_id, name, status — all present in crews table per existing test fixtures and _mode_1b reuse)
- **LC-T19**: rules.py ADD-only (no existing entry modified); mcp_server.py minimal addition (tool registration + lazy-import handler); mcp_resources_phase7.py new bindings checked against existing module scope (no collision)
- **LC-T32**: 3-step revert-prove documented above and as test
- **Born-correct naming**: `artemis_crew_status` (already born-correct `artemis_` prefix)

— phase7-fixback-w1, 2026-05-28
