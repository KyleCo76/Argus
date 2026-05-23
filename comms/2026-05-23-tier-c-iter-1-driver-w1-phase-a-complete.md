# tier-c-iter-1-driver-w1 — Phase A COMPLETE + Pre-Compact State Doc

**Worker:** tier-c-iter-1-driver-w1
**Date:** 2026-05-23 ~16:00 UTC
**Context:** 78% — pre-compact boundary doc (HIGH ctx)
**Parent:** pm-argus

---

## §0 — Phase A Status: COMPLETE

All 54 scenario scripts authored at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`.
MANIFEST.txt written at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`.
Pre-flight CLEAR doc at `tier-c-iter-1-driver-w1/PHASE-A-PRE-FLIGHT-CLEAR.md`.

---

## §1 — Deliverables summary

| Deliverable | Status | Location |
|---|---|---|
| 54 scenario scripts | COMPLETE | `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*.sh` |
| MANIFEST.txt | COMPLETE | `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt` |
| results/ dir | READY | `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/results/` |
| Pre-flight clear doc | COMPLETE | `tier-c-iter-1-driver-w1/PHASE-A-PRE-FLIGHT-CLEAR.md` |

---

## §2 — Script inventory by category

| Category | Scripts | Expected verdicts |
|---|---|---|
| §2.2 Multi-session | 01-08 (8) | PASS (multi-session spawn + argus-ctl) |
| §2.3 Peer-spawn | 09-12 (4) | PASS (peer-CEO spawn + scope boundary) |
| §2.4 Auth/ACL | 13, 14, 15, 16, 17, 18, 18a (7) | SKIP(13), PASS/SKIP(14,15), PASS(16-18a) |
| §2.5 Supervisor-gap | 19, 20 (2) | PASS if upgrade-plugin works; FAIL if supervisor-gap persists |
| §2.6 Spec deferral | 21, 21a (2) | PASS (STAMP documented) |
| §2.7 Concurrency | 22-30 (9) | PASS (race + parallel ops); 30=SKIP(optional) |
| §2.8 Chaos | 31-40 (10) | PASS/FAIL mix; 36=SKIP(no-sudo); 40=SKIP(optional) |
| §2.9 Cross-PM API | 41-52 (12) | 41-44=PASS/SKIP; 45-50=SKIP(plugin-not-loaded); 51,52=PASS |

---

## §3 — Phase B: Test-CEO disposition (NEXT ACTION)

After compact resume:
1. Check: `tmux has-session -t livetest-ceo`
2. If present + idle: RE-USE; issue iter-1 directive
3. If absent/stale: fresh-spawn via `$LIVETEST_DIR/bin/livetest-ceo-launch.sh`

**Directive to send (≤300 chars):**
```
Tier C iter-1: execute ALL scripts under /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ in MANIFEST.txt order; emit per-scenario JSON verdict; aggregate to tier-c-iter-1-results.json; STATUS_REPORT to pm-argus on completion.
```

---

## §4 — Aletheia state

- Claimed: id=a5be6aa1-10a9-438c-8a3a-e86b7e7f5e4f (entry_scope=pm-argus)
- Bootstrap-ack sent: trace_id=4d661b2a253c4944
- Key: `/home/claude/.aletheia/keys/tier-c-iter-1-driver-w1.key`

---

## §5 — Key design notes for executing worker/CEO

1. **Script path safety**: all scripts verify `LIVETEST_DIR` contains "argus-v2-livetest"
2. **A5 SEALED**: no session_key/break-glass-token bytes captured anywhere
3. **cleanup traps**: all scripts have `trap cleanup EXIT` for DB + coordinator teardown
4. **Chaos scripts**: need to re-verify daemon PID after each daemon-kill scenario (06, 31, 37)
5. **Coordinator teardown**: multi-session scripts call `livetest-multi-coordinator.py teardown`
6. **§2.9 skip cluster**: 45-50 expect SKIP — Argus plugin not loaded in livetest daemon
7. **tier-c-36**: expects SKIP without sudo
8. **tier-c-13**: SKIP — short-TTL key minting not available via CLI

---

## §6 — Expected PASS range

- Executable (non-SKIP): ~40-44 scenarios
- Expected PASS: ~30-35 (target ~30-40 per brief)
- Expected SKIP: ~10-14 (13, 30, 36, 40, 45-50, possibly others)
- Expected FAIL: ~3-5 (19/20 if supervisor-gap; chaos scenarios if daemon issues)

---

— tier-c-iter-1-driver-w1, 2026-05-23 ~16:00Z
🟡 PHASE A COMPLETE — 54 scripts written — PHASE B PENDING — pre-compact state doc
