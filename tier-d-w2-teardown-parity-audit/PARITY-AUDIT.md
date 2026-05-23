# Teardown Parity Audit — Tier D §2.5

**Worker:** tier-d-w2-teardown-parity-audit (sonnet 4.6 PR-A)
**Date:** 2026-05-23
**Doctrine:** LC-T34 — spawn(N) mods = teardown(N) reverts

---

## §1 — Audit Scope

All spawn primitives in `/home/claude/Projects/argus-v2-livetest/bin/`:

| Primitive | Type |
|---|---|
| `livetest-multi-spawn.sh` | Per-agent spawn (called by coordinator) |
| `livetest-ceo-launch.sh` | test-CEO session spawn |
| `livetest-daemon-start.sh` | Daemon spawn (systemd; Wave-1) |
| `livetest-multi-coordinator.py` teardown() | Teardown engine for multi-spawn |
| `livetest-teardown.sh` | Top-level teardown (CEO + daemon) |
| `chaos-inject.sh` | Chaos injection (no persistent DB spawn) |
| `cross-pm-api-probe.py` | Probe key minting |
| `livetest-aletheia-init.sh` | One-time initialization |

---

## §2 — Baseline Counts (pre-audit)

| State Category | Baseline Value | Notes |
|---|---|---|
| Active livetest keys in main aletheia DB | **0** | Clean post-P9 fix |
| livetest keyfiles in `~/.aletheia-livetest/keys/` | **0** | Clean |
| test-ceo sidecar dir | **EXISTS** | `pending-messages.json` + `wake-state.json` from May 22 — **STALE ARTIFACT** |
| `livetest` tmux session | EXISTS (active) | placeholder window |
| `livetest-ceo` tmux session | EXISTS (active) | From Wave-1 scenario run |
| `.chaos-missing` backup files | **0** | Clean |

The **stale test-ceo sidecar dir** (files dated 2026-05-22, pre-Wave-1) is **live evidence** of the LC-T34 gap identified in this audit.

---

## §3 — Spawn Primitive Analysis

### §3.1 — `livetest-multi-spawn.sh` + `livetest-multi-coordinator.py`

**State modifications per spawn:**
1. INSERT row into `~/.aletheia/data/aletheia.db` — `keys` table, `name='livetest-<name>'`
2. Write key file → `~/.aletheia-livetest/keys/<name>.key` (mode 0400)
3. Create sidecar data dir → `$LIVETEST_DIR/run/orchestrator-livetest/sidecars/<name>/`
4. Register agent via orchestrator-ctl (daemon registry; token mint)
5. Update `.mcp.json` hermes entry (args + ORCHESTRATOR_REG_TOKEN)
6. Create tmux window `livetest:<name>`
7. Create log file `$LIVETEST_DIR/logs/<name>.log` via pipe-pane

**Corresponding teardown coverage (coordinator teardown() Steps 1-4):**
| Modification | Teardown | Status |
|---|---|---|
| DB key inserted | Step 3b: `UPDATE keys SET revoked=1` | ✅ COVERED (P9 fix) |
| Key file written | Step 3: `os.remove(~/.aletheia-livetest/keys/<name>.key)` | ✅ COVERED |
| Sidecar dir created | Step 4: `shutil.rmtree(sidecars/<name>)` | ✅ COVERED |
| Agent registered in daemon | Step 1: `orchestrator-ctl agent-status <name> DEAD` | ✅ COVERED |
| `.mcp.json` updated | **NO teardown step** | ⚠️ GAP-1 |
| tmux window created | Step 2: `tmux kill-window -t livetest:<name>` | ✅ COVERED |
| Log file created | **NO teardown step** | ⚠️ GAP-2 |

**Gap assessment:**

**GAP-1: `.mcp.json` hermes args not restored** (LOW risk)
- Token TTL is 60s; next spawn OVERWRITES args completely
- Stale args point to dead sidecar dir — no functional impact
- Current evidence: `.mcp.json` shows `pm-r2-06` from a prior scenario (harmless)
- **Decision: DEFERRED — next spawn rewrites; no cross-iteration failure mode**

**GAP-2: Log files accumulate** (VERY LOW risk — cosmetic)
- 19+ log files from past scenarios observed in `$LIVETEST_DIR/logs/`
- No harness test checks log file count
- **Decision: DEFERRED — cosmetic; no functional failure mode**

---

### §3.2 — `livetest-ceo-launch.sh`

**State modifications per spawn:**
1. Kill orphan hermes-sidecar processes (`pkill -f`)
2. Create sidecar data dir → `$LIVETEST_DIR/run/orchestrator-livetest/sidecars/test-ceo/`
3. Remove stale IPC files (`sidecar.sock`, `sidecar.pid`) — pre-flight cleanup
4. Register `test-ceo` via orchestrator-ctl (agent-status DEAD + spawn)
5. Update `.mcp.json` hermes env: `ORCHESTRATOR_REG_TOKEN`
6. Create tmux session `livetest-ceo`
7. Enable pipe-pane logging → `$LIVETEST_DIR/logs/test-ceo.log`

**Corresponding teardown coverage (`livetest-teardown.sh` pre-fix):**
| Modification | Teardown | Status |
|---|---|---|
| Sidecar IPC files cleaned | NOT cleaned on teardown | ⚠️ GAP-3 |
| Sidecar dir created | **NOT removed on teardown** | ⚠️ **GAP-3 (MEDIUM risk)** |
| test-ceo registered in daemon | **NOT marked DEAD on teardown** | ⚠️ **GAP-4 (MEDIUM risk)** |
| `.mcp.json` token updated | NOT restored | ⚠️ GAP-5 (LOW; same as GAP-1) |
| tmux session `livetest-ceo` | Step 2: `tmux kill-session -t livetest-ceo` | ✅ COVERED |
| Log file created | NOT removed | ⚠️ GAP-2 (same as above) |

**LIVE EVIDENCE of GAP-3:**
```
/home/claude/Projects/argus-v2-livetest/run/orchestrator-livetest/sidecars/test-ceo/
├── pending-messages.json  (2 bytes; 2026-05-22 03:45)
└── wake-state.json        (185 bytes; 2026-05-22 03:47)
```
These files are from **2026-05-22** — prior to Wave-1 — confirming the sidecar dir was NOT cleaned across the iter-5 → Wave-1 transition.

**Gap assessment:**

**GAP-3: test-ceo sidecar dir not cleaned on teardown** (MEDIUM risk)
- Dir persists across teardown cycles; stale IPC/state files accumulate
- Launch pre-flight only removes `sidecar.sock` + `sidecar.pid` (not full dir)
- State files (`pending-messages.json`, `wake-state.json`) from old sessions linger
- Cross-iteration risk: stale state files could confuse hermes-sidecar on re-launch
- **Decision: FIX — add sidecar dir cleanup to `livetest-teardown.sh`**

**GAP-4: test-ceo NOT marked DEAD in orchestrator on teardown** (MEDIUM risk)
- When daemon persists across teardown cycles (systemd supervisor; Wave-1), test-ceo registration lingers
- Next launch pre-flight marks it DEAD (Step 6: `agent-status test-ceo DEAD`) — mitigated
- But if test-ceo is torn down without re-launch, stale registration persists in live daemon
- Cross-iteration risk: stale registration could cause token validation issues
- **Decision: FIX — add orchestrator mark-dead to `livetest-teardown.sh` (before daemon stop)**

**GAP-5: `.mcp.json` token not restored** (LOW risk — same as GAP-1)
- **Decision: DEFERRED — next launch overwrites; no cross-iteration failure mode**

---

### §3.3 — `livetest-daemon-start.sh` + `livetest-daemon-stop.sh` (Wave-1)

**State modifications per spawn:**
1. `systemctl --user start orchestrator-livetest` — service started
2. PID file written → `$LIVETEST_DIR/run/orchestrator-livetest/daemon.pid` (by exec wrapper)
3. Run dir created (idempotent; persistent dir)
4. Logs dir created (idempotent; persistent dir)

**Corresponding teardown coverage (`livetest-daemon-stop.sh`):**
| Modification | Teardown | Status |
|---|---|---|
| systemd service started | `systemctl --user stop orchestrator-livetest` | ✅ COVERED (Wave-1) |
| PID file written | `rm -f $PID_FILE` | ✅ COVERED (Wave-1) |
| Run dir created | NOT removed (permanent dir; idempotent) | ✅ ACCEPTABLE |
| Logs dir created | NOT removed (permanent dir; idempotent) | ✅ ACCEPTABLE |

**PARITY: ✅ CLEAN — Wave-1 already achieved LC-T34 parity for daemon lifecycle.**

---

### §3.4 — `chaos-inject.sh`

No DB rows inserted. Analyzed per subcommand:

| Subcommand | State modifications | Teardown |
|---|---|---|
| `daemon-kill` | SIGKILL daemon PID | systemd auto-respawns (Wave-1) ✅ |
| `sidecar-sigkill` | SIGKILL sidecar PID | No state left; process dies ✅ |
| `db-corrupt truncate` | `: > state.db` (wipes DB) | `--reset-data` removes DB; daemon recreates ✅ |
| `db-corrupt locked` | Background lock process | Lock PID dies with tmux window cascade ✅ |
| `db-corrupt missing` | `mv state.db state.db.chaos-missing` | ⚠️ GAP-6: .chaos-missing not cleaned |
| `tmux-pane-sigterm` | SIGTERM to pane PID | No state left ✅ |
| `filesystem-readonly` | `sudo mount -o remount,ro` | Script sleeps then restores rw ✅ (if not killed) |

**GAP-6: `db-corrupt --variant missing` leaves `.chaos-missing` backup** (VERY LOW risk)
- Backup file accumulates at `state.db.chaos-missing` if not manually cleaned
- `--reset-data` in teardown only removes `state.db`, NOT `.chaos-missing`
- On re-run: `mv state.db → state.db.chaos-missing` OVERWRITES old backup (idempotent)
- No functional failure: scenario verifies daemon creates new DB; recovery works regardless of backup
- Evidence: zero `.chaos-missing` files found (backup overwritten on each run)
- **Decision: DEFERRED — idempotent via overwrite; add cleanup to `--reset-data` section as bonus**

---

### §3.5 — `cross-pm-api-probe.py`

**setup subcommand state modifications:**
1. INSERT 2 keys into `$ALETHEIA_DB_PATH` (livetest DB, NOT main DB)
2. Write 2 key files → `~/.aletheia-livetest/keys/probe-<name>.key`

**probe-hermes subcommand additional modifications:**
3. Spawn 6 agents via orchestrator-ctl (3 pairs: REQUEST_INFO, STATUS_REPORT, TASK_ASSIGN)
4. REGISTER agents via ZMQ — appear in daemon registry

**teardown subcommand coverage:**
| Modification | Teardown | Status |
|---|---|---|
| Keys in livetest DB | `UPDATE keys SET revoked=1` per probe-*.key | ✅ COVERED |
| Key files written | `keyfile.unlink()` for `probe-*.key` | ✅ COVERED |
| Agent registrations (probe-hermes) | **NOT marked DEAD** | ⚠️ GAP-7 |

**GAP-7: probe-hermes agent registrations not cleaned on teardown** (LOW risk)
- 6 ephemeral agent registrations persist in daemon until restart
- Probe agents use random-suffix IDs; no name collision with harness agents
- Daemon restart (stop/start cycle) clears all registrations
- **Decision: DEFERRED — daemon restart clears; probe is operator tool, not automated harness**

---

### §3.6 — `livetest-aletheia-init.sh`

One-time initialization. Copies root key to `$LIVETEST_DIR/data/keys/`. Not a per-run spawn primitive. No LC-T34 applicability (permanent initialization, not iteration state).

---

## §4 — Gap Summary

| Gap | Primitive | Risk | Decision |
|---|---|---|---|
| **GAP-3**: test-ceo sidecar dir not cleaned | `livetest-ceo-launch.sh` / `livetest-teardown.sh` | MEDIUM | **FIX ✅** |
| **GAP-4**: test-ceo NOT marked DEAD on teardown | `livetest-ceo-launch.sh` / `livetest-teardown.sh` | MEDIUM | **FIX ✅** |
| GAP-1: `.mcp.json` args not restored | multi-spawn + CEO launch | LOW | DEFERRED |
| GAP-2: Log files accumulate | multi-spawn + CEO launch | VERY LOW | DEFERRED |
| GAP-5: `.mcp.json` token not restored | CEO launch | LOW | DEFERRED |
| GAP-6: `.chaos-missing` backup not cleaned | chaos-inject | VERY LOW | DEFERRED |
| GAP-7: probe-hermes agent registrations | cross-pm-api-probe | LOW | DEFERRED |

**Fixed: 2 gaps (GAP-3 + GAP-4)**
**Deferred: 5 gaps (all LOW/VERY LOW; documented rationale above)**

---

## §5 — Fix Implementation: `livetest-teardown.sh`

Two additions to achieve LC-T34 parity for `livetest-ceo-launch.sh` spawn:

**Step 0 (new, before daemon stop):** Mark test-ceo DEAD in orchestrator
- Uses `LIVETEST_ADMIN_ENDPOINT` (admin.ipc) — only when socket is present
- Idempotent (|| true): if daemon already stopped, socket absent, step is safely skipped

**Step 1.5 (new, after daemon stop):** Clean test-ceo sidecar dir
- `rm -rf $LIVETEST_DIR/run/orchestrator-livetest/sidecars/test-ceo`
- Idempotent: if dir absent, prints informational message

See `livetest-teardown.sh` for implementation.

---

## §6 — Parity Assertion Test

### Parity assertion method
LC-T34 parity test: pre-run baseline → spawn → teardown → post-run count = baseline.

For GAP-3 (sidecar dir):
- **Pre-run baseline:** sidecar dir absent (or empty after full teardown)
- **spawn(1):** `livetest-ceo-launch.sh` creates `sidecars/test-ceo/` + IPC files
- **teardown(1):** `livetest-teardown.sh` (fixed) removes `sidecars/test-ceo/` entirely
- **Post-run:** sidecar dir absent → parity restored

### Targeted parity verification (revert-prove; see REVERT-PROVE.md)

**Phase 1 (WITHOUT fix):** Simulate sidecar dir creation → run unfixed teardown → dir persists (gap confirmed)
**Phase 2 (WITH fix):** Simulate sidecar dir creation → run fixed teardown → dir absent (gap closed)
**Phase 3 (REVERT then RESTORE):** Temporarily revert fix → simulate → confirm dir persists again → restore fix

See `REVERT-PROVE.md` for detailed evidence.

---

## §7 — LC-T34 Promotion Evidence

This audit surfaces a **second concrete instance** of the LC-T34 pattern:
- LC-T34 n=1: iter-4→iter-5 (coordinator spawn + main DB key; teardown missed key revocation)
- LC-T34 n=2 (THIS AUDIT): test-ceo spawn + sidecar dir; teardown missed dir cleanup

**LC-T34 PROMOTED to DOCTRINE-tier (n=2 as required by brief §6 + forward scope handoff §6.1).**

Pattern generalization: Any harness spawn that creates persistent directories (sidecar dirs, data dirs) MUST have teardown that removes those directories. IPC file cleanup in launch pre-flight is NOT a substitute for teardown cleanup.

---

— tier-d-w2-teardown-parity-audit, 2026-05-23
🟡 PARITY AUDIT COMPLETE — 7 gaps found — 2 fixed (GAP-3 + GAP-4) — 5 deferred — LC-T34 DOCTRINE-tier (n=2)
