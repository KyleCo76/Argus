# Tier D Wave-1 Worker Brief — Daemon Supervisor (§2.1)

**Worker:** `tier-d-w1-daemon-supervisor`
**Class:** sonnet 4.6 PR-A worker (per Kyle directive 22:20Z: sonnet DEFAULT for code-writing workers; cost discipline)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** Kyle directive 22:20Z (PROCEED with Tier D; sonnet default) + CEO #5 §13 STAMP Tier C SETTLED 21:35Z
**Predecessor:** Tier D forward scope handoff (`comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.1)
**Mission:** Implement livetest daemon supervisor. UNBLOCKS 5-scenario ENV cluster (06/08/31/36/37). HIGH priority for V3 button-up.

---

## §0 — Identity + Aletheia bootstrap (LC-T14)

1. **Aletheia bootstrap:** `~/.aletheia/keys/tier-d-w1-daemon-supervisor.key` content → `mcp__aletheia__claim(key=<content>)`. A5 SEALED.
2. **Bootstrap-ack** STATUS_REPORT to pm-argus within 5-10min.
3. **Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-d-w1-daemon-supervisor/`
4. **Fix targets:** primarily `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh` + possibly new supervisor script

---

## §1 — Pre-flight (6 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 **Source files exist:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh`
1.2 **env.sh source verification:** `source /home/claude/Projects/argus-v2-livetest/env.sh && echo "$ORCHESTRATOR_AGENT_ENDPOINT $ORCHESTRATOR_DATA_DIR"` (both should be set)
1.3 **Supervisor options inventory:**
- `systemctl --version > /dev/null 2>&1 && echo "systemd: AVAILABLE"`
- `which supervisorctl > /dev/null 2>&1 && echo "supervisord: AVAILABLE"`
- (always available: bash watchdog loop)
1.4 **Current daemon mechanism:** `pgrep -f orchestrator-daemon && cat /home/claude/Projects/argus-v2-livetest/run/orchestrator-livetest/daemon.pid 2>/dev/null`
1.5 **Tier C iter-5 baseline readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-5-driver-w1/tier-c-iter-5-results.md ]` (for regression validation)
1.6 **Daemon already running OK:** `pgrep -f orchestrator-daemon > /dev/null` (won't break existing daemon)

**Fail-fast:** `tier-d-w1-daemon-supervisor/STAGE-STATE-PRE-FLIGHT-FAIL.md` + Hermes ESCALATION.

---

## §2 — Scope: Daemon supervisor (livetest env)

### §2.1 Problem statement (per Tier D handoff §2.1)
Livetest daemon (`orchestrator-daemon`) currently runs as `... &` background process via `livetest-daemon-start.sh` with NO supervisor. When chaos scenarios kill the daemon (tier-c-06/31/37), it doesn't auto-respawn. Cascade: tier-c-08/36 also FAIL with ENV-LIMIT pattern. 5 scenarios cluster as ENV-cluster.

**Goal:** Add supervisor mechanism so daemon auto-respawns on SIGKILL within ~5-10s.

### §2.2 Approach (investigate + choose; document choice)

**Option A: systemd unit** (preferred if systemd available)
- Create `/etc/systemd/system/orchestrator-livetest.service` (or user unit at `~/.config/systemd/user/`)
- `Restart=on-failure` + `RestartSec=5s`
- Update livetest-daemon-start.sh to use `systemctl --user start orchestrator-livetest`

**Option B: supervisord wrapper** (if systemd unavailable)
- Add livetest daemon to supervisord config
- `autostart=true` + `autorestart=true`
- Similar update to livetest-daemon-start.sh

**Option C: Custom bash watchdog** (last resort if A/B unavailable)
- New script: `livetest-daemon-watchdog.sh`
- While loop: check daemon PID; if dead, restart; sleep 5s
- Run in background; PID-file managed; signal-safe shutdown

**Per LC-T16 brief-authoring discipline:** verify systemd/supervisord availability via pre-flight check 1.3; choose appropriate option based on env.

### §2.3 Implementation requirements
- Daemon auto-respawn within 5-10s after SIGKILL
- Preserve `--data-dir` flag + env var fallback (per PR #46 commit a0d0f35)
- DO NOT modify prod daemon mechanism (livetest-only scope)
- Preserve all safety checks in livetest-daemon-start.sh (PROD_DAEMON_PID guard etc.)
- Document approach in inline script comments

### §2.4 LC-T32 + LC-T34 application (REVERT-PROVE + teardown parity REQUIRED)
Per shared-infrastructure change discipline:
- **Revert-prove:** Disable supervisor; verify tier-c-06 still FAILs (baseline); re-enable; verify tier-c-06 PASSes
- **Teardown parity:** ensure stopping livetest daemon is clean (no orphan supervisor processes); teardown script may need update
- Document in `tier-d-w1-daemon-supervisor/REVERT-PROVE.md`

---

## §3 — Acceptance criteria (forward smoke-PASS)

1. **Manual revert-prove:** kill daemon via SIGKILL; verify auto-respawn within 10s (`pgrep -f orchestrator-daemon` shows new PID)
2. **tier-c-06 re-run:** PASS (daemon survives chaos cleanup)
3. **tier-c-08 re-run:** PASS (downstream of 06; no longer FAILs from daemon-down)
4. **tier-c-31 re-run:** PASS (chaos-daemon-sigkill-mid-claim; daemon auto-respawns)
5. **tier-c-37 re-run:** PASS (chaos-daemon-restart-with-active-claims)
6. **tier-c-36 re-run:** Note — requires sudo; this is §2.2 separate scope; OK to remain FAIL or SKIP

Target: 4 of 5 ENV-cluster scenarios recover (06/08/31/37); tier-c-36 needs §2.2 Wave-2.

---

## §4 — Commit + §13 surface

### §4.1 Commit discipline (PM commit -o flag ALWAYS)
- Use `git commit -o <paths>` (REQUIRED)
- Likely commit to livetest repo (livetest-daemon-start.sh + possibly new supervisor scripts)
- Commit message template:
  ```
  feat(tier-d/w1): livetest daemon supervisor (§2.1)
  
  Approach: <systemd|supervisord|bash watchdog> chosen per pre-flight availability.
  Daemon auto-respawns within 10s after SIGKILL.
  
  Tier C ENV-cluster recovery:
  - tier-c-06: PASS (daemon survives chaos)
  - tier-c-08: PASS (downstream recovered)
  - tier-c-31: PASS (chaos-sigkill-mid-claim)
  - tier-c-37: PASS (chaos-restart-with-claims)
  - tier-c-36: requires §2.2 sudo work; still ENV-LIMIT
  
  Revert-prove evidence: tier-d-w1-daemon-supervisor/REVERT-PROVE.md
  
  Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
  ```

### §4.2 §13 surface to PM-Argus
After commits + revert-prove:
- Write `tier-d-w1-daemon-supervisor/results.md` (per-test results + approach choice + revert-prove evidence)
- STATUS_REPORT to pm-argus: "§2.1 daemon supervisor COMPLETE; <X> of 5 ENV-cluster scenarios recovered; commit <SHA>; revert-prove confirmed."

---

## §5 — Sealed disciplines (ALL banked DOCTRINEs apply per worker-self-applies n=7)

- A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier; no auth-gate changes)
- LC-T22 + EXTENSION (semantic chaos classification; no new chaos scenarios)
- LC-T28 DOCTRINE n=3 (cascade-unmask awareness if supervisor fix reveals other issues)
- **LC-T32 DOCTRINE n=2 (revert-prove REQUIRED for shared-infrastructure changes — daemon supervisor IS shared infrastructure)**
- **LC-T34 candidate (teardown parity — verify supervisor stop is clean)**
- iter-N §13 HYPOTHESES DOCTRINE n=11+ (this brief approach is hypothesis; investigate at fix attempt)
- Worker-self-applies DOCTRINE n=7
- **Sonnet default for code workers (Kyle directive 22:20Z) — THIS BRIEF demonstrates default**
- Sonnet velocity DOCTRINE n=9 (0.10-0.15x; ~1-2hr scope-feel → ~10-20min realistic)
- PM commit -o flag, worker post-§13 explicit-exit
- CC TUI /compact render hang workaround (write state-doc THEN compact; OS-kill+respawn --resume if hang)

---

## §6 — Timeline + budget

**Estimated scope:** ~30-80 LoC (supervisor unit/config + livetest-daemon-start.sh updates + REVERT-PROVE doc)

**Estimated time (per sonnet velocity DOCTRINE n=9; ~0.10-0.15x scope-feel):** ~10-20min wall-clock

**Stall threshold:** 30min without commit progress = STAGE-STATE doc + Hermes ESCALATION.

---

## §7 — References

- Tier D forward scope handoff: `comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.1
- Tier C SETTLED relay: `comms/2026-05-23-pm-argus-tier-c-SETTLED-relay-to-ceo-and-kyle-discord-ack.md`
- Tier C iter-5 driver Phase D (baseline ENV-cluster evidence): `tier-c-iter-5-driver-w1/tier-c-iter-5-results.md`
- livetest-daemon-start.sh: `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh`
- env.sh: `/home/claude/Projects/argus-v2-livetest/env.sh`

---

— pm-argus, 2026-05-23 ~22:30Z (Tier D Wave-1 daemon supervisor brief; sonnet 4.6 per Kyle directive; ~10-20min ETA; unblocks 4 of 5 ENV-cluster scenarios; LC-T32 revert-prove REQUIRED)

🟡 TIER D W1 BRIEF READY — sonnet 4.6 PR-A — daemon supervisor (§2.1) — projected ENV-cluster recovery 4/5 (06/08/31/37) — §2.2 sudo separate (Wave-2)
