# Tier D Wave-2 Worker Brief — Teardown Parity Audit (§2.5)

**Worker:** `tier-d-w2-teardown-parity-audit`
**Class:** sonnet 4.6 PR-A worker (Kyle directive 22:20Z: sonnet DEFAULT)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP Tier D W1 + Wave-2 22:35Z
**Predecessor:** Tier D forward scope handoff §2.5; LC-T34 candidate (`feedback_lc_t34_teardown_parity_principle.md`)
**Mission:** Audit ALL livetest harness spawn primitives for teardown parity. Identify + fix any teardown gaps that could cause LC-T32 cross-iter regression class. HIGH priority for V3 button-up.

---

## §0 — Aletheia bootstrap (LC-T14)

1. `~/.aletheia/keys/tier-d-w2-teardown-parity-audit.key` content → `mcp__aletheia__claim(key=<content>)`. A5 SEALED.
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min.
3. Workdir: `/home/claude/Projects/kyle-projects/argus/tier-d-w2-teardown-parity-audit/`

---

## §1 — Pre-flight (5 checks)

1.1 `which sqlite3 grep` + python imports
1.2 Iter-5 fix-queue results readable (LC-T34 origin evidence): `[ -f tier-c-iter-5-fix-queue-w1/fix-queue-results.md ]`
1.3 LC-T34 memory file: `[ -f /home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t34_teardown_parity_principle.md ]`
1.4 Livetest bin dir: `ls /home/claude/Projects/argus-v2-livetest/bin/`
1.5 Stale state baseline: `sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;"` (should be 0 post-iter-5 P9; document if non-zero)

---

## §2 — Audit scope (per LC-T34 DOCTRINE candidate)

**Enumerate ALL livetest spawn primitives:**
- `bin/livetest-multi-spawn.sh` (already verified iter-5 P9; teardown step 3b added)
- `bin/livetest-ceo-launch.sh` (test-CEO spawn)
- `bin/livetest-daemon-start.sh` (now systemd-managed per Wave-1 §2.1; teardown via stop.sh)
- `bin/livetest-multi-coordinator.py` teardown() (verified iter-5; Step 3b parity)
- `bin/chaos-inject.sh` (chaos sidecar kill)
- `bin/cross-pm-api-probe.py` (probe key file creation)
- Any others discovered via `ls bin/ | xargs grep -l "INSERT\|CREATE\|mkdir\|tmux new-window"`

**For EACH spawn primitive, document:**
1. State modifications (DB, files, env, tmux windows, etc.)
2. Corresponding teardown coverage (each mod must be reverted)
3. Gap detection: any modification without revert → LC-T34 violation → fix

**Test parity (per LC-T34 §How to apply §Test pattern):**
- Pre-run baseline: count persistent state objects per category
- Run spawn(N) then teardown(N)
- Post-run: count should return to baseline (parity assertion)
- Document in `tier-d-w2-teardown-parity-audit/PARITY-AUDIT.md`

---

## §3 — Implementation requirements

- Document audit findings in `tier-d-w2-teardown-parity-audit/PARITY-AUDIT.md` (canonical artifact)
- For each gap discovered: implement teardown fix at same layer as spawn (test-script vs argus source vs coordinator)
- LC-T32 revert-prove for each fix touching shared infrastructure
- Sealed-discipline: NEVER log/print key bytes (A5 SEALED throughout)

---

## §4 — Acceptance criteria

- PARITY-AUDIT.md enumerates ALL spawn primitives + state modifications + teardown coverage
- Zero unfixed LC-T34 violations (or documented as "deferred to Tier D §X" with rationale)
- Test parity assertion: pre + post baseline counts equal across at least 3 spawn/teardown cycles
- LC-T32 revert-prove for any shared-infrastructure fix

---

## §5 — Commit + §13 surface

- `git commit -o <paths>` discipline (PM commit -o ALWAYS)
- Single bundled commit for audit + fixes OR separate per fix (worker elects)
- Write `tier-d-w2-teardown-parity-audit/results.md`
- §13 STATUS_REPORT to pm-argus: "§2.5 teardown parity audit COMPLETE; <N> gaps found; <M> fixed; commit(s) <SHA>"

---

## §6 — Sealed disciplines (ALL banked DOCTRINEs apply per worker-self-applies n=7)

A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), LC-T28 DOCTRINE n=3, **LC-T32 DOCTRINE n=2 (revert-prove for shared infrastructure)**, **LC-T34 candidate (THIS BRIEF is direct application; promote to DOCTRINE n=2 if surfaces additional gap evidence)**, iter-N §13 HYPOTHESES DOCTRINE n=11+, worker-self-applies DOCTRINE n=7, sonnet velocity DOCTRINE n=10+ (revised post-Wave-1), PM commit -o flag, worker post-§13 explicit-exit, sonnet default for code workers (Kyle directive).

---

## §7 — Timeline + budget

**Estimated scope:** Audit ~7 spawn primitives + fix 1-3 gaps. ~50-150 LoC total (most in PARITY-AUDIT.md doc).

**Estimated time (sonnet velocity DOCTRINE n=10+):** ~20-40min wall-clock.

**Stall threshold:** 60min without commit progress = STAGE-STATE doc + Hermes ESCALATION.

---

## §8 — References

- Tier D forward scope handoff: `comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.5
- LC-T34 memory: `~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t34_teardown_parity_principle.md`
- LC-T32 memory: `~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t32_fix_queue_introduces_regressions.md`
- Iter-5 fix-queue results (LC-T34 origin): `tier-c-iter-5-fix-queue-w1/fix-queue-results.md` §6 (teardown parity principle articulation)
- Wave-1 results (LC-T34 application reference): `tier-d-w1-daemon-supervisor/results.md` §5

---

— pm-argus, 2026-05-23 ~22:40Z (Tier D Wave-2 §2.5 teardown parity audit; sonnet 4.6 PR-A; ETA ~20-40min)

🟡 TIER D W2 §2.5 BRIEF READY — sonnet 4.6 — teardown parity audit across all livetest spawn primitives — LC-T34 application + promotion path
