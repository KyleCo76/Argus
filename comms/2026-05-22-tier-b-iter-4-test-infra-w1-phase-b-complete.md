# Phase B Complete — tier-b-iter-4-test-infra-w1

**Worker:** tier-b-iter-4-test-infra-w1
**Phase:** B (6 file edits)
**Date:** 2026-05-22

---

## Files Modified

All 6 edits applied to `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/`:

### tier-b-12-run.sh (F-iter3-5)
- **Added after `claim-session` line:** `timeout 30s argus-ctl acquire-primary --agent-id pm-healthy-primary 2>/dev/null || true`
- **Comment:** `# F-iter3-5 fix: populate primary_lock so POST_LOCK check works; auth rejection still fires (deadbeef token)`
- **Expected result:** PASS — deadbeef token fails (BreakGlassAuthRequired, no active row in break_glass_tokens) → RC=1; POST_LOCK=pm-healthy-primary (unchanged) → PASS condition met
- **No F-iter3-4 deferred needed:** verify_break_glass_token returns False on empty DB; test exercises wrong-token rejection path

### tier-b-13-run.sh (F-iter3-2)
- **Added after `claim-session` line:** `timeout 30s argus-ctl acquire-primary --agent-id pm-active-primary 2>/dev/null || true`
- **Comment:** `# F-iter3-2 fix: establish primary_lock before primary-touching operation`
- **Expected result:** PASS — primary_lock now has pm-active-primary; heartbeat updates last_heartbeat; POST_HB ≠ PRE_HB

### tier-b-15-run.sh (F-iter3-3)
- **Replaced v1.0 TOML heredoc** from invalid (version="1.0", [hooks], no entrypoint, no permissions) to valid schema
- **Replaced v1.1 TOML heredoc** from invalid to valid schema
- **Valid v1.0 shape:** `version = "1.0.0"`, `entrypoint = ["test_plugin.main"]`, `[permissions] required_relationship = ["peer"]`
- **Valid v1.1 shape:** `version = "1.1.0"`, same entrypoint + permissions
- **Expected result:** PASS — upgrade-plugin validates manifests → RC=0; post-upgrade version contains "1.1"

### tier-b-17-run.sh (F-iter3-3)
- **Same TOML fix as tier-b-15** applied to both v1.0 and v1.1 heredocs
- **Expected result:** PASS — upgrade creates backup; rollback restores 1.0; post-rollback version contains "1.0"

### tier-b-24-run.sh (F-iter3-2)
- **Added after final `claim-session` block:** `timeout 30s argus-ctl acquire-primary --agent-id agent-read-1 2>/dev/null || true`
- **Comment:** `# F-iter3-2 fix: establish primary_lock before primary-touching operation`
- **Expected result:** PASS — primary_lock has agent-read-1; heartbeat updates; ROW_COUNT=3 intact

### tier-b-25-run.sh (F-iter3-2)
- **Added after `claim-session` line:** `timeout 30s argus-ctl acquire-primary --agent-id agent-concurrent 2>/dev/null || true`
- **Comment:** `# F-iter3-2 fix: establish primary_lock before primary-touching operation`
- **Expected result:** PASS — primary_lock has agent-concurrent; concurrent heartbeats update last_heartbeat; ROW_CHECK=1

---

## Cleanup verification

- tier-b-13: preamble `DELETE FROM primary_lock WHERE id=1` clears between runs (no end-cleanup added; preamble-based isolation sufficient)
- tier-b-24: end cleanup lines 82-83 present ✓
- tier-b-25: end cleanup lines 68-69 present ✓
- tier-b-12: preamble `DELETE FROM primary_lock WHERE id=1` covers cleanup ✓

— tier-b-iter-4-test-infra-w1
