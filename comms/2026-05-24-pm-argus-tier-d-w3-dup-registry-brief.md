# Tier D Wave-3 Worker Brief — §2.3 Coordinator Dup-Registry (LC-T27)

**Worker:** `tier-d-w3-dup-registry`
**Class:** sonnet 4.6 PR-A worker (Kyle directive 22:20Z: sonnet DEFAULT for code workers)
**Parent:** pm-argus
**Date:** 2026-05-24
**Authorization:** CEO #5 Wave-3 COMBINED PARALLEL 2026-05-24 ~00:50Z
**Predecessor:** Tier D forward scope handoff §2.3; LC-T27 carryover from iter-3 fix-queue §6.3
**Mission:** Replace implicit tmux-window-name dup-detection in `livetest-multi-coordinator.py` with explicit name registry (in-coordinator dict + LC-T34 teardown integration). Prevents future spawn-collision regressions across daemon restarts.

---

## §0 — Aletheia bootstrap (LC-T14)

1. Read `~/.aletheia/keys/tier-d-w3-dup-registry.key` content + `mcp__aletheia__claim(key=<content>)`. A5 SEALED — never log/print key bytes.
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min.
3. Workdir: `/home/claude/Projects/kyle-projects/argus/tier-d-w3-dup-registry/`

---

## §1 — Pre-flight (5 checks)

1.1 `which python3 sqlite3 grep` + python imports
1.2 Coordinator readable: `[ -f /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py ]`
1.3 LC-T34 teardown parity precedent: `[ -f /home/claude/Projects/argus-v2-livetest/bin/livetest-teardown.sh ]`
1.4 LC-T27 origin (iter-3 fix-queue): `[ -f tier-c-iter-3-fix-queue-w1/fix-queue-results.md ]` (read §6.3)
1.5 Test parity baseline: `sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;"` (should be 0 post-iter-5 P9 + Tier D W2 §2.5)

---

## §2 — Investigation scope (per Tier D handoff §2.3)

### §2.1 Known evidence
- `livetest-multi-coordinator.py` spawn dup-detection relies on tmux-window-name conflict (implicit) rather than explicit name registry
- Brittle across daemon restarts (tmux windows may be cleaned up while DB rows persist OR vice versa)
- LC-T27 banked at iter-3 fix-queue §6.3 as carryover candidate

### §2.2 Implementation hypotheses (per iter-N §13 HYPOTHESES DOCTRINE n=11+)

**H1:** In-coordinator dict (Python set) — simplest
- Coordinator spawn() adds name to set; teardown() removes
- Risk: process-restart loses state; not durable
- Fix: persist set to JSON file under coordinator run dir

**H2:** SQLite table in livetest.db (registry table)
- New table `spawn_registry(name TEXT PRIMARY KEY, spawn_ts INTEGER, status TEXT)`
- Durable across coordinator restarts
- Heavier scope (~30 LoC including migration)

**H3:** Reuse aletheia.db keys table (filter by name LIKE 'livetest-%')
- Already exists + persists; could query before spawn
- Risk: cross-couples coordinator with aletheia schema
- Lower scope but tighter coupling

**Recommendation:** H1 baseline (in-coordinator dict + JSON persist for restart-survival). Upgrade to H2 if H1 insufficient.

### §2.3 Implementation method
1. Read coordinator current dup-detection logic (search for tmux + window-name + spawn collision handling)
2. Identify exact spawn call sites + teardown integration points
3. Apply H1: add `_spawn_registry: set[str]` + JSON persist at `~/run/orchestrator-livetest/spawn-registry.json`
4. Update spawn() to check registry pre-spawn (collision → raise OR auto-rename per existing pattern)
5. Update teardown() Step (post-LC-T34): remove name from registry + clean JSON if empty
6. LC-T34 teardown parity: registry write = registry teardown (parity)
7. Test parity: spawn 3 + teardown → registry empty

---

## §3 — Implementation requirements

- Edit `bin/livetest-multi-coordinator.py` (PR-A direct-commit authority; sonnet)
- New file: `~/run/orchestrator-livetest/spawn-registry.json` (or per-coordinator run dir)
- Teardown integration: `livetest-teardown.sh` Step 1.6 (post-W2 §2.5 sidecar dir cleanup): `rm -f spawn-registry.json` OR rely on coordinator-internal cleanup
- LC-T32 revert-prove: coordinator IS shared infrastructure → revert-prove REQUIRED (Phase 1 with registry; Phase 2 without; Phase 3 restored)
- Sealed-discipline: NEVER log/print key bytes (A5 SEALED throughout — N/A to this scope but maintained)

---

## §4 — Acceptance criteria

- Coordinator has explicit name registry replacing implicit tmux-name dup-detection
- Registry persists across coordinator restart (JSON-on-disk)
- LC-T34 teardown parity: spawn(N) + teardown(N) → registry empty (baseline parity)
- LC-T32 revert-prove 3/3 (with-fix → without-fix → with-fix restored)
- Documentation in `tier-d-w3-dup-registry/RESULTS.md`

---

## §5 — Commit + §13 surface

- `git commit -o <paths>` discipline (PM commit -o flag DOCTRINE)
- Single bundled commit for coordinator change + teardown integration
- Write `tier-d-w3-dup-registry/RESULTS.md`
- §13 STATUS_REPORT to pm-argus: "§2.3 dup-registry IMPLEMENTED via H<#>; LC-T34 parity verified; LC-T32 revert-prove 3/3; commit <SHA>; LC-T27 candidate → promotion candidate."
- Worker post-§13 explicit-exit DOCTRINE: after §13 surface, await PM `exit` send-keys.

---

## §6 — Sealed disciplines (ALL banked DOCTRINEs apply per worker-self-applies n=8+)

A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), LC-T28 DOCTRINE n=3, **LC-T32 DOCTRINE n=2 (revert-prove REQUIRED for shared-infrastructure coordinator change)**, **LC-T34 DOCTRINE n=2 (teardown parity for new registry state)**, **LC-T27 candidate (THIS BRIEF is direct application; promote n=2 on landing)**, iter-N §13 HYPOTHESES DOCTRINE n=11+, worker-self-applies DOCTRINE n=8+, sonnet velocity DOCTRINE n=11+, PM commit -o flag, worker post-§13 explicit-exit, **sonnet default for code workers (Kyle directive)**.

---

## §7 — Timeline + budget

**Estimated scope:** ~30-60 LoC (coordinator edit + teardown integration + RESULTS.md doc)

**Estimated time (sonnet velocity DOCTRINE n=11+):** ~20-40min wall-clock

**Stall threshold:** 60min without commit progress = STAGE-STATE doc + Hermes ESCALATION

---

## §8 — References

- Tier D forward scope handoff: `comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.3
- LC-T27 origin: `tier-c-iter-3-fix-queue-w1/fix-queue-results.md` §6.3
- LC-T34 memory: `~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t34_teardown_parity_principle.md`
- LC-T32 memory: `~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t32_fix_queue_introduces_regressions.md`
- W2 §2.5 audit precedent (teardown-parity pattern): `tier-d-w2-teardown-parity-audit/PARITY-AUDIT.md`
- Coordinator: `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`

---

— pm-argus, 2026-05-24 ~00:55Z (Tier D Wave-3 §2.3 dup-registry; sonnet 4.6 PR-A; ETA ~20-40min; parallel with §2.2)

🟡 TIER D W3 §2.3 BRIEF READY — sonnet 4.6 — coordinator dup-registry + LC-T34 parity + LC-T32 revert-prove — LC-T27 promotion path
