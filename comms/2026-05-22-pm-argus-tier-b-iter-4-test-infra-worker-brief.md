# Worker Brief — tier-b-iter-4-test-infra-w1

**Parent:** pm-argus
**Type:** sonnet WORKER
**Authorization:** CEO #4 §13 STAMP iter-3 + Option A authorized 2026-05-22 ~06:55 UTC
**Source:** `comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md` §3.1
**Mission:** Fix 5 livetest run-script bugs (F-iter3-2, F-iter3-3, F-iter3-5). Zero argus code change. Convert 5 FAIL → expected-PASS at iter-4 re-run.

---

## §0 — Scope summary

**5 file edits** in `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/`:

| File | Fix | Source finding |
|---|---|---|
| `tier-b-12-run.sh` | Replace `pm-impatient-rescuer` admin-caller → admin-scope caller; use real bootstrap token chain | F-iter3-5 |
| `tier-b-13-run.sh` | Add `argus-ctl acquire-primary --agent-id <test-agent>` setup step before heartbeat invocation | F-iter3-2 |
| `tier-b-15-run.sh` | Update v1.0 + v1.1 manifests to valid PluginManifest schema | F-iter3-3 |
| `tier-b-17-run.sh` | Same manifest fix as 15 (rollback-plugin tests use upgrade manifest) | F-iter3-3 |
| `tier-b-24-run.sh` | Add `acquire-primary` setup before integration test invocation | F-iter3-2 |
| `tier-b-25-run.sh` | Add `acquire-primary` setup before concurrent-state-isolation test | F-iter3-2 |

**Out of scope:** No argus binary changes. No CLI flag additions. No DB schema migrations. PURE test infrastructure fix.

---

## §1 — Pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)

1. **Brief readable:** This file `comms/2026-05-22-pm-argus-tier-b-iter-4-test-infra-worker-brief.md` exists + readable
2. **CEO STAMP readable:** `comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md` exists
3. **Iter-3 results readable:** `comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md` exists (F-iter3-2/-3/-5 detail)
4. **Livetest run scripts directory exists:** `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/` contains 47 scripts (tier-b-01 through tier-b-47, no -31)
5. **Target files exist:** tier-b-12, tier-b-13, tier-b-15, tier-b-17, tier-b-24, tier-b-25 (`.sh` in run/)
6. **acquire-primary CLI present:** `argus-ctl acquire-primary --help` exits cleanly (verify in pre-flight by capturing `--help` output)
7. **PluginManifest schema source:** `grep -nE "class PluginManifest|class Plugin|version|entrypoint|permissions" /home/claude/Projects/kyle-projects/argus/argus/plugins/manifest.py` returns nonzero rows — confirms canonical schema source
8. **env.sh sources livetest endpoints:** `cat /home/claude/Projects/argus-v2-livetest/env.sh` shows `ARGUS_DATA_DIR` + `ORCHESTRATOR_AGENT_ENDPOINT`
9. **Aletheia bootstrap-eligible:** keyfile exists at `~/.aletheia/keys/tier-b-iter-4-test-infra-w1.key` mode 0600
10. **Reference run scripts:** tier-b-46-run.sh (acquire-primary pattern reference) + tier-b-26-run.sh (admin-scope caller reference) readable

---

## §2 — Phase A: Capture canonical references

### §2.1 Capture acquire-primary chain pattern from tier-b-46

Read `tier-b-46-run.sh` to identify the exact setup pattern:
```bash
sqlite3 "$DB" "DELETE FROM primary_lock WHERE id=1;" 2>/dev/null || true
timeout 30s argus-ctl acquire-primary --agent-id pm-acquire-test 2>&1
```

### §2.2 Capture PluginManifest schema canonical shape

```bash
.venv/bin/python -c "
from argus.plugins.manifest import PluginManifest
import json
print(json.dumps(PluginManifest.model_json_schema(), indent=2))
" 2>&1 | head -100
```

Document: required fields (plugin.name, plugin.version, plugin.entrypoint, [permissions]); forbidden fields ([hooks] removed in current schema); version semver constraint.

### §2.3 Capture admin-scope caller pattern from tier-b-26

Read `tier-b-26-run.sh` to identify how admin-scope callers are constructed (likely uses break-glass token chain or specific agent_id pattern).

### §2.4 Phase A complete state doc

Write: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-tier-b-iter-4-test-infra-w1-phase-a-complete.md`

Contents: §2.1 captured pattern + §2.2 schema details + §2.3 admin-caller pattern. STATUS_REPORT to pm-argus.

---

## §3 — Phase B: Apply 5 fixes

### §3.1 tier-b-13/24/25: acquire-primary chain insertion

Insert BEFORE the existing primary-state-touching invocation (heartbeat / state-read / concurrent-test):
```bash
# F-iter3-2 fix: establish primary_lock before primary-touching operation
timeout 30s argus-ctl acquire-primary --agent-id <SAME_AGENT_AS_BELOW> --no-verify-tmux 2>/dev/null || true
```

CRITICAL: The `<SAME_AGENT_AS_BELOW>` MUST match the agent_id used in subsequent heartbeat/operation call. Mismatch = primary_held rejection. Read each script's existing `--agent-id` arg and use it.

CRITICAL: Cleanup section MUST `DELETE FROM primary_lock` post-test (already present in most scripts; verify present in 13/24/25).

### §3.2 tier-b-15/17: valid PluginManifest

Replace v1.0 and v1.1 manifests with current-schema valid form:
```toml
[plugin]
name = "test-plugin"
version = "1.0.0"  # semver per §2.2 schema
description = "Tier B livetest plugin"
entrypoint = "test_plugin.main"  # required field

[permissions]
# Empty permissions section (required to exist)
```

v1.1.0 same shape with `version = "1.1.0"` + updated description.

**Do NOT include `[hooks]` section** — explicitly forbidden in current schema per F-iter3-3.

### §3.3 tier-b-12: admin-scope caller swap

Per §2.3 captured admin-caller pattern, replace `pm-impatient-rescuer` with admin-scope caller. The scenario tests "reclaim while primary healthy = REJECT"; the reject must come from the HEALTHY-PRIMARY gate, NOT from auth-pre-check. So caller must be authorized.

Options (worker chooses based on §2.3 capture):
- Use real bootstrap break-glass token in `--token` arg (require admin-scope caller_id like `ceo-test` or `admin-scope-test`)
- Pre-mint a token via `argus-ctl rotate-break-glass` IF active token already exists (NOT first-mint — F-iter3-4 worker handles bootstrap)

If `tier-b-12` requires first-mint bootstrap (active token never minted in livetest DB), document this dependency on F-iter3-4 fix as a "deferred until break-glass-bootstrap lands" comment in the script + leave the existing wrong-caller pattern with `# DEFERRED: requires F-iter3-4 fix` annotation. Set verdict to PARTIAL pending bootstrap.

### §3.4 Phase B complete

Verify all 5 files modified (`git status --short -- /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/` shows 6 modified files — count includes tier-b-17). Write Phase B state doc + STATUS_REPORT.

---

## §4 — Phase C: Smoke-validate each fixed script

For each of the 6 files (12, 13, 15, 17, 24, 25):
1. Run the script directly: `bash /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/tier-b-NN-run.sh 2>&1 | tail -10`
2. Capture verdict + RC
3. EXPECTED RESULT shift from iter-3:
   - tier-b-13/24/25: FAIL → PASS (acquire-primary chain establishes primary_lock)
   - tier-b-15/17: FAIL → PASS (or different FAIL if non-manifest issue surfaces; document)
   - tier-b-12: FAIL → PASS (if bootstrap available) OR PARTIAL with annotation (if F-iter3-4 not yet landed)

NOTE: Phase C is a fast-smoke validation, NOT a full iter-4 run. Iter-4 driver re-runs all 46 scenarios in next dispatch. Phase C confirms fixes work in isolation.

CRITICAL: Cleanup before each smoke (DELETE FROM primary_lock, DELETE FROM claimed_sessions for the test session names used). Script preambles already do this; verify.

---

## §5 — Phase D: Aggregate + commit

### §5.1 Aggregate results

Write: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-test-infra-w1-results.md`

Contents:
- 6 files modified (list)
- Phase C smoke verdicts for each
- Any deferral annotations (e.g., tier-b-12 if F-iter3-4-dependent)
- Recommendations to PM-Argus for iter-4 driver dispatch (which scenarios are now PASS-ready)

### §5.2 Commit via -o flag

```bash
cd /home/claude/Projects/argus-v2-livetest
git add scenarios/tier-b/run/tier-b-{12,13,15,17,24,25}-run.sh
git commit -m "$(cat <<'EOF'
fix(scenarios/tier-b/run): F-iter3-2/-3/-5 test-infra fixes for iter-4

F-iter3-2: tier-b-13/24/25 add acquire-primary setup chain
F-iter3-3: tier-b-15/17 update manifests to valid PluginManifest schema
F-iter3-5: tier-b-12 admin-scope caller swap (pending F-iter3-4 if bootstrap-blocked)

Expected iter-4 outcome: 5 FAIL → PASS.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

Then return to argus repo + cd into `/home/claude/Projects/kyle-projects/argus`.

---

## §6 — §13 surface protocol

Send §13 STATUS_REPORT to pm-argus (Hermes file-pointer; L0-fallback if daemon stalled):
```
§13 SURFACE tier-b-iter-4-test-infra-w1 — 6 scripts modified (12/13/15/17/24/25). Phase C smoke: <N> PASS / <N> deferred. Commit: <hash>. Results: comms/2026-05-22-pm-argus-iter-4-test-infra-w1-results.md
```

Write §13 surface doc: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-tier-b-iter-4-test-infra-w1-section-13-surface.md`.

Worker post-§13 explicit exit: send `tmux send-keys -t claude:tier-b-iter-4-test-infra-w1 'exit' Enter` to own pane after STATUS_REPORT confirmed.

---

## §7 — Sealed disciplines

- **LC-T1:** Absolute paths throughout
- **LC-T14:** Aletheia content-claim (read keyfile content; pass as `claim(key=<content>)`; NEVER quote bytes)
- **LC-T16:** Verify full consumption semantics of inline TOML/code snippets (worker pre-flight grep PluginManifest schema BEFORE writing manifests)
- **LC-T5:** Verify schemas in code-snippets pre-write (each manifest column must exist in PluginManifest spec)
- **A5 SEALED:** NEVER capture break-glass token bytes/hash/hex; shape-only verification
- **PM commit -o flag:** Use `git add <explicit paths>` not `-A`; commit only listed files
- **Worker post-§13 explicit exit DOCTRINE:** send `exit` send-keys post-Hermes STATUS_REPORT trace_id confirmed
- **Strategy 1 dual-prong:** No pytest. No fixture-runs. Direct bash smoke only.

---

## §8 — Timeline expectation

- Phase A capture: ~10-15min
- Phase B 6-file edits: ~15-20min
- Phase C smoke (6 scripts): ~10-15min
- Phase D aggregate + commit + §13: ~10min
- **Total: ~45-60min**

Per LC-T13 sonnet velocity multiplier + skeleton-brief 3-4x acceleration, possibly faster.

— pm-argus, 2026-05-22 ~07:00 UTC
