# Phase A Complete — tier-b-iter-4-test-infra-w1

**Worker:** tier-b-iter-4-test-infra-w1
**Phase:** A (Reference capture)
**Date:** 2026-05-22

---

## §2.1 acquire-primary chain pattern (from tier-b-46)

```bash
# Setup: clear primary_lock
sqlite3 "$DB" "DELETE FROM primary_lock WHERE id=1;" 2>/dev/null || true

# Execute: initial claim
set +e
OUTPUT=$(timeout 30s argus-ctl acquire-primary --agent-id pm-acquire-test 2>&1)
RC=$?
set -e
```

Pattern: `timeout 30s argus-ctl acquire-primary --agent-id <AGENT_ID> 2>/dev/null || true`
- NO `--no-verify-tmux` flag (CLI only accepts `--agent-id`)
- Cleanup: `sqlite3 "$DB" "DELETE FROM primary_lock WHERE id=1;" 2>/dev/null || true` post-test

---

## §2.2 PluginManifest schema (from argus/plugin/manifest.py)

Path: `/home/claude/Projects/kyle-projects/argus/argus/plugin/manifest.py` (note: `plugin` NOT `plugins`)

**Required fields in PluginManifest:**
- `plugin.name`: str, pattern `^[a-z][a-z0-9_-]{1,63}$`
- `plugin.version`: str, pattern `^\d+\.\d+\.\d+(?:[-+].+)?$` (semver ONLY — "1.0" and "1.1" are INVALID)
- `plugin.entrypoint`: `list[str]`, min_length=1 (MUST be TOML array, NOT bare string)
- `plugin.description`: str | None (optional)
- `plugin.env`: dict[str, str] (optional)
- `permissions.required_relationship`: `list[RelationshipKind]`, validator requires at_least_one entry

**RelationshipKind values:** `"ancestor_of_target"`, `"direct_parent_of_target"`, `"peer"`, `"primary"`, `"break_glass"`

**Optional top-level sections:** `lifecycle`, `capabilities`

**FORBIDDEN:** `[hooks]` section — causes ValidationError (extra="forbid" on all models)

**Correct valid TOML shape:**
```toml
[plugin]
name = "test-plugin"
version = "1.0.0"
description = "Tier B livetest plugin"
entrypoint = ["test_plugin.main"]

[permissions]
required_relationship = ["peer"]
```

**LC-T16 consumption semantics verified:**
- `tomllib.load()` → dict → `PluginManifest.model_validate(data)`
- `entrypoint = ["test_plugin.main"]` → parsed as `["test_plugin.main"]` → list[str] ✓
- `required_relationship = ["peer"]` → parsed as `["peer"]` → list[RelationshipKind] ✓
- `"peer"` is valid RelationshipKind ✓

---

## §2.3 admin-scope caller pattern (from tier-b-26)

tier-b-26 tests non-admin rejection for admin ops (`force-release-primary`, `rotate-break-glass`) via `--by-agent-id pm-not-admin`.

For tier-b-12 (`reclaim-session`): auth is PURELY break-glass-token based (verified in `/home/claude/Projects/kyle-projects/argus/argus/ctl/reclaim_session.py` + `argus/lifecycle/yield_reclaim.py` + `argus/lifecycle/break_glass.py`):
- `verify_break_glass_token(provided)`: if no active row in `break_glass_tokens` → returns False → BreakGlassAuthRequired
- `by_agent_id` is NOT checked for auth — only recorded in result
- No "primary healthy" gate in reclaim_session (it uses INSERT OR REPLACE)
- Therefore: ANY deadbeef token → RC=1 regardless of caller name

**Key F-iter3-5 finding:** tier-b-12 FAILS because `primary_lock` is EMPTY (claim-session doesn't populate primary_lock), so `POST_LOCK != "pm-healthy-primary"` → FAIL. The fix is `acquire-primary` (same as F-iter3-2), not a caller swap.

**No F-iter3-4 deferral needed:** deadbeef token fails even with empty break_glass_tokens (verify returns False on `row is None`).

---

## §2.4 Pre-flight results (10/10 PASS with notes)

1. Brief readable: PASS
2. CEO STAMP readable: PASS
3. Iter-3 results readable: PASS
4. Livetest run dir: 47 scripts, tier-b-{31 deleted} = 46 scenarios ✓
5. Target files: 12/13/15/17/24/25 all exist ✓
6. acquire-primary CLI: PASS (only `--agent-id` flag; NO `--no-verify-tmux`)
7. PluginManifest schema: PASS (actual path: `argus/plugin/manifest.py` not `plugins/`)
8. env.sh: PASS (ARGUS_DATA_DIR + ORCHESTRATOR_AGENT_ENDPOINT + ORCHESTRATOR_ADMIN_ENDPOINT)
9. Aletheia bootstrap: PASS (entry_scope=pm-argus; id=0360989f)
10. Reference scripts: PASS (tier-b-46 + tier-b-26 read)

---

## Phase A Summary

All captures complete. Phase B edits are:
- **12**: Add `acquire-primary pm-healthy-primary` before UPDATE (F-iter3-5 real fix)
- **13**: Add `acquire-primary pm-active-primary` before PRE_HB
- **15**: Replace both TOML heredocs with valid schema (version semver + entrypoint list + permissions.required_relationship)
- **17**: Same TOML fix as 15
- **24**: Add `acquire-primary agent-read-1` before PRE_HB
- **25**: Add `acquire-primary agent-concurrent` before PRE_HB

— tier-b-iter-4-test-infra-w1
