# Tier D W1 Results — Daemon Supervisor (§2.1)

**Worker:** tier-d-w1-daemon-supervisor (sonnet 4.6 PR-A)
**Date:** 2026-05-23
**Parent:** pm-argus
**Run window:** ~22:29–22:34Z CDT (~5min wall-clock)

---

## §1 — Verdict Summary

| Scenario | Pre-fix | Post-fix | Notes |
|---|---|---|---|
| tier-c-06 | FAIL (ENV-LIMIT) | **PASS** | daemon_kill_rc=0 respawn_ok=1 |
| tier-c-08 | FAIL (ENV-LIMIT) | **PASS** | daemon_kill_rc=0 respawn_ok=1 claims_preserved=YES |
| tier-c-31 | FAIL (ENV-LIMIT) | **PASS** | claim_rc=0 half_state=0 respawn_ok=1 retry_rc=0 |
| tier-c-37 | FAIL (ENV-LIMIT) | **PASS** | pre=5 post=5 respawn_ok=1 new_claim_rc=0 |
| tier-c-36 | FAIL (ENV-LIMIT) | FAIL | requires sudo; §2.2 Wave-2 scope |

**Target: 4/5 ENV-cluster recovered. Actual: 4/4 (06/08/31/37 all PASS). ✅**

---

## §2 — Approach

**Chosen:** Option A — systemd user unit

`~/.config/systemd/user/orchestrator-livetest.service` with:
- `Restart=on-failure` + `RestartSec=5s`
- ExecStart → new `livetest-daemon-exec.sh` exec wrapper

**Why Option A over C (bash watchdog):**
- systemd user session confirmed active via `systemctl --user status`
- systemd is the most robust + no custom watchdog lifecycle code
- Clean teardown via `systemctl --user stop` (LC-T34 parity)

---

## §3 — Files Changed

| File | Change |
|---|---|
| `~/.config/systemd/user/orchestrator-livetest.service` | NEW: supervisor unit |
| `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-exec.sh` | NEW: exec wrapper |
| `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh` | MODIFIED: systemctl start |
| `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-stop.sh` | MODIFIED: systemctl stop |

---

## §4 — Revert-Prove Summary (LC-T32)

| Phase | Action | Result |
|---|---|---|
| Phase 1 (WITH supervisor) | SIGKILL daemon | Respawn in 6s ✅ |
| Phase 2 (WITHOUT supervisor) | SIGKILL direct-launched daemon | No respawn in 15s ✅ (baseline FAIL confirmed) |
| Phase 3 (RESTORED supervisor) | SIGKILL daemon | Respawn in 6s ✅ |

Full evidence: `tier-d-w1-daemon-supervisor/REVERT-PROVE.md`

---

## §5 — LC-T34 Teardown Parity

- `livetest-daemon-stop.sh` updated: `systemctl --user stop orchestrator-livetest`
- Stops the service AND the supervised daemon in one operation
- No orphan supervisor processes
- `livetest-teardown.sh` unchanged (calls stop.sh; inherits systemctl behavior)

---

## §6 — Service Status at §13 Surface

```
● orchestrator-livetest.service
   Active: active (running)
   RestartSec=5s, Restart=on-failure
   PID file: /home/claude/Projects/argus-v2-livetest/run/orchestrator-livetest/daemon.pid
```

---

— tier-d-w1-daemon-supervisor, 2026-05-23 ~22:34Z CDT
🟢 TIER D W1 COMPLETE — 4/4 ENV-cluster PASS (06/08/31/37) — systemd user supervisor active — revert-prove confirmed
