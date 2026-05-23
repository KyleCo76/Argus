# Tier D Wave-2 Worker Brief — P12 Sidecar-Kill Investigation (§2.6)

**Worker:** `tier-d-w2-sidecar-kill-investigation`
**Class:** sonnet 4.6 PR-A worker (Kyle directive 22:20Z: sonnet DEFAULT)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP Tier D W1 + Wave-2 22:35Z
**Predecessor:** Tier D forward scope handoff §2.6; tier-c-32 iter-5 residual FAIL (kill_rc=1 orphan_post=1)
**Mission:** Investigate + fix tier-c-32 sidecar-kill mechanism. P12 (iter-N §13 HYPOTHESES vindication: iter-4 P10 inference WRONG; sidecar-kill failure at different layer than prefix-guard).

---

## §0 — Aletheia bootstrap (LC-T14)

1. `~/.aletheia/keys/tier-d-w2-sidecar-kill-investigation.key` content → `mcp__aletheia__claim(key=<content>)`. A5 SEALED.
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min.
3. Workdir: `/home/claude/Projects/kyle-projects/argus/tier-d-w2-sidecar-kill-investigation/`

---

## §1 — Pre-flight (5 checks)

1.1 `which pgrep grep tmux`
1.2 tier-c-32 script readable: `[ -f /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh ]`
1.3 chaos-inject.sh readable: `[ -f /home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh ]`
1.4 Iter-5 driver Phase D readable (tier-c-32 evidence): `[ -f tier-c-iter-5-driver-w1/tier-c-iter-5-results.md ]`
1.5 Daemon healthy (Wave-1 systemd supervisor): `systemctl --user status orchestrator-livetest > /dev/null 2>&1 && echo "supervisor active"`

---

## §2 — Investigation scope (per Tier D handoff §2.6)

### §2.1 Known evidence (iter-5 driver §6 OBS):
- Iter-5: tier-c-32 still FAIL with `kill_rc=1 orphan_post=1`
- P7 (iter-4) addressed prefix-guard layer (livetest-* prefix requirement); confirmed correct
- P10 (iter-4) inference: "self-fixed by P9" → WRONG; iter-5 confirmed still FAIL
- Sidecar SPAWN works (agent boots successfully); KILL mechanism fails

### §2.2 Investigation hypotheses (per iter-N §13 HYPOTHESES DOCTRINE n=11+ — all are hypotheses; investigate)

**H1:** Sidecar PID lookup gets stale PID
- Read chaos-inject.sh sidecar kill operation
- Run tier-c-32 manually; observe PID resolution
- Check timing race between spawn ack + heartbeat + chaos kill

**H2:** SIGKILL requires different privileges
- Check process ownership (uid match between killer + target)
- Verify kill signal correctly sent

**H3:** Cleanup expects PID in different location
- Compare sidecar PID-file location vs kill-script-expected location
- Document any mismatch

**H4 (NEW):** Sidecar restart by daemon (systemd lifecycle)
- Since Wave-1 added systemd supervisor for daemon, daemon may auto-restart spawned sidecars too
- Verify: does daemon control sidecar lifecycle? If yes, single-SIGKILL won't stop sidecar (daemon respawns)
- Fix: stop daemon first (or use SIGSTOP/SIGTERM cascade) to prevent respawn

### §2.3 Discovery method
1. Read tier-c-32 script + chaos-inject.sh
2. Run scenario in clean isolation (fresh livetest-* agent + observe full flow)
3. Apply each hypothesis test:
   - H1: check PID resolution at kill time
   - H2: check uid + signal delivery
   - H3: check PID-file paths
   - H4: check sidecar respawn behavior post-kill
4. Identify root cause + propose fix
5. LC-T28 awareness: cascade resolution may unmask additional issues

---

## §3 — Implementation

After root cause identified:
- Fix at appropriate layer (test-script OR chaos-inject.sh OR sidecar lifecycle)
- LC-T32 revert-prove if fix touches shared infrastructure (chaos-inject.sh IS shared)
- Document fix + revert-prove in `tier-d-w2-sidecar-kill-investigation/RESULTS.md`

---

## §4 — Acceptance criteria

- tier-c-32 PASS with `kill_rc=0 orphan_post=0` (sidecar killed AND no orphan)
- Forward smoke-PASS: re-run tier-c-32 post-fix
- LC-T32 revert-prove if shared-infrastructure fix

---

## §5 — Commit + §13 surface

- `git commit -o <paths>` discipline
- Likely commit to livetest repo (chaos-inject.sh OR tier-c-32 script)
- Write `tier-d-w2-sidecar-kill-investigation/RESULTS.md`
- §13 STATUS_REPORT to pm-argus: "§2.6 P12 sidecar-kill ROOT CAUSE: <hypothesis H#> CONFIRMED; fix landed at <layer>; commit <SHA>; tier-c-32 PASS."

---

## §6 — Sealed disciplines

A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), **LC-T28 DOCTRINE n=3 (this investigation may unmask further layer issues)**, **LC-T32 DOCTRINE n=2 (revert-prove if shared infrastructure)**, LC-T34 candidate, **iter-N §13 HYPOTHESES DOCTRINE n=11+ (P10 inference proves doctrine; this investigation IS doctrine application)**, worker-self-applies DOCTRINE n=7, sonnet velocity DOCTRINE n=10+, PM commit -o flag, worker post-§13 explicit-exit, sonnet default Kyle directive.

---

## §7 — Timeline + budget

**Estimated scope:** investigation + ~10-30 LoC fix at appropriate layer

**Estimated time (sonnet velocity DOCTRINE n=10+):** ~15-30min wall-clock

**Stall threshold:** 60min without commit progress = STAGE-STATE doc + Hermes ESCALATION

---

## §8 — References

- Tier D forward scope handoff: `comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.6
- Iter-5 driver Phase D (tier-c-32 evidence): `tier-c-iter-5-driver-w1/tier-c-iter-5-results.md`
- tier-c-32 script: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh`
- chaos-inject.sh: `/home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh`
- Wave-1 results (systemd context for H4): `tier-d-w1-daemon-supervisor/results.md`

---

— pm-argus, 2026-05-23 ~22:40Z (Tier D Wave-2 §2.6 P12 sidecar-kill investigation; sonnet 4.6 PR-A; ETA ~15-30min)

🟡 TIER D W2 §2.6 BRIEF READY — sonnet 4.6 — P12 investigation (4 hypotheses) + fix at correct layer — tier-c-32 PASS target
