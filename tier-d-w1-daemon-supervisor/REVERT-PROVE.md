# Revert-Prove Evidence — Tier D W1 Daemon Supervisor (LC-T32)

**Date:** 2026-05-23
**Worker:** tier-d-w1-daemon-supervisor (sonnet 4.6)
**Doctrine:** LC-T32 n=2 — REVERT-PROVE REQUIRED for shared-infrastructure changes

## Approach Chosen

**Option A: systemd user unit** (`~/.config/systemd/user/orchestrator-livetest.service`)

- `Restart=on-failure` + `RestartSec=5s`
- ExecStart → `livetest-daemon-exec.sh` (sources env.sh, generates CEO token, `exec`s daemon)
- PID file written by exec wrapper before `exec`: `echo "$$" > daemon.pid`
- Shell PID $$ == daemon PID after exec (same process)

## Phase 1: WITH supervisor — verify auto-respawn

| | |
|---|---|
| Pre-kill PID | 2606144 |
| Kill timestamp | 22:31:19Z |
| Respawn PID | 2607869 |
| Respawn latency | **6s** (within 10s requirement) |
| Respawn timestamp | 22:31:25Z |
| Method | SIGKILL (-9) via direct kill |

**Result: ✅ PASS** — daemon auto-respawned in 6s after SIGKILL

## Phase 2: WITHOUT supervisor — verify NO auto-respawn (baseline FAIL)

| | |
|---|---|
| Action | `systemctl --user stop orchestrator-livetest` → direct `&` launch |
| Pre-kill PID | 2608704 |
| Kill timestamp | 22:31:44Z |
| Poll duration | 15s |
| Respawn observed | **NONE** |

**Result: ✅ CONFIRMED** — no respawn without supervisor; this is the ENV-LIMIT baseline that caused tier-c-06/08/31/37 to FAIL in Tier C

## Phase 3: Supervisor RESTORED — verify respawn works again

| | |
|---|---|
| Pre-kill PID | 2610189 |
| Kill timestamp | 22:32:06Z |
| Respawn PID | 2610396 |
| Respawn latency | **6s** |
| Respawn timestamp | 22:32:12Z |

**Result: ✅ PASS** — respawn restored after re-enabling supervisor

## LC-T34 Teardown Parity

- `livetest-daemon-stop.sh` updated to use `systemctl --user stop orchestrator-livetest`
- systemd manages clean shutdown: no orphan supervisor processes
- `livetest-teardown.sh` calls stop.sh → inherits systemctl stop behavior

## Scenario Recovery Results

| Scenario | Pre-fix | Post-fix |
|---|---|---|
| tier-c-06 | FAIL (ENV-LIMIT) | **PASS** |
| tier-c-08 | FAIL (ENV-LIMIT) | **PASS** |
| tier-c-31 | FAIL (ENV-LIMIT) | **PASS** |
| tier-c-37 | FAIL (ENV-LIMIT) | **PASS** |
| tier-c-36 | FAIL (ENV-LIMIT; needs sudo) | FAIL (§2.2 Wave-2 scope) |

## Files Changed

- `~/.config/systemd/user/orchestrator-livetest.service` (NEW)
- `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-exec.sh` (NEW)
- `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh` (MODIFIED: systemctl start)
- `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-stop.sh` (MODIFIED: systemctl stop)
