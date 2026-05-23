# Argus Surface Testing — Tier C Scenario Suite (DRAFT-1)

**Author:** pm-argus
**Date:** 2026-05-23 ~13:00 UTC (post-Tier-B-settled milestone + post-/compact clean-boundary)
**Status:** DRAFT-1 — for PM-Hermes LC-T9 review (n=7 candidate) + CEO #4 §13 review BEFORE harness-build worker dispatch + execution
**Dispatch source:** `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md` (CEO #4 12:36Z; Kyle 12:35Z Discord ack Option A)
**Predecessor:** Tier B DRAFT-5 (`docs/plans/designs/argus-surface-testing-tier-b-draft-5.md`); Tier B SETTLED at 29 PASS / 91% executable non-skip
**Cadence:** Quality > Velocity (Kyle 01:34Z sustained; Tier B carryover doctrine validated; Tier C 2-5 day cycle expected per CEO §2)
**Pre-flight discipline:** Tier B banked LC-T4/T5/T16/T19 + worker brief authoring full-consumption semantics + brief code-snippet ruff/schema verification

---

## §0 — Scope + non-scope

### §0.1 — In-scope (Tier C; per CEO §2 dispatch + Kyle Option A ack)

Tier C is the **post-Tier-B execution wave** covering: scenarios that Tier B could not run (lacked multi-session harness), scenarios that surfaced FAILs Tier B could not fix in-cycle (supervisor-gap), scenarios deferred for spec discussion, and NEW Tier C scope (concurrency stress + chaos + cross-PM API LC-T18).

**Scope categories:**

| § | Category | Count est. | Source |
|---|---|---|---|
| §2.1 | **Multi-session harness build (PRE-execution sub-scope)** | 6-8 harness deliverables | NEW (gates Tier C execution) |
| §2.2 | Multi-session integration (carryover; Tier B 34-41 NOT-EXECUTED) | 8 | Tier B NOT-EXECUTED |
| §2.3 | Peer-spawn / parallel SysAdmin-equal-scope (carryover; Tier B 42-45 NOT-EXECUTED) | 4 | Tier B NOT-EXECUTED |
| §2.4 | Auth/ACL deferred SKIP cluster (token-expiry + cross-scope + old-token-rotation + test-tl-spawn) | 6 | Tier B SKIP carryover |
| §2.5 | Supervisor-gap FAIL pair (Tier B 15/17 upgrade-plugin/rollback-plugin happy) | 2 | Tier B FAIL carryover |
| §2.6 | Spec deferral (Tier B 07 release-by-non-claimant) | 1 | Tier B FINDING carryover |
| §2.7 | Concurrency stress (NEW Tier C; high-load contention beyond Tier B 2-claimant smoke) | 8-12 | NEW |
| §2.8 | Chaos engineering / failure injection (NEW Tier C; daemon restart + DB corruption + tmux pane death + sidecar process crash mid-op) | 8-12 | NEW |
| §2.9 | Cross-PM API surface (LC-T18 boundary; Argus plugin FOR Argus via Hermes plugin substrate) | 10-15 | NEW |
| **Target total** | **~50-70 scenarios + 10 Tier B carryover + harness-build sub-scope** | **~60-80 scenarios + 6-8 harness deliverables** | — |

### §0.2 — Out-of-scope (deferred to Tier D or later)

- **V3 framework integration tests:** V3 forward-references absorbed in `docs/plans/designs/v3-framework-draft.md` (Task #31; awaiting V2-wrap Kyle response)
- **`argus-ctl drift-check` (NEW feature):** continues Tier-B-deferred (V2 follow-up OR V3)
- **Argus MCP plugin server beyond argus-ctl + cross-PM API surface §2.9:** test only what's exposed
- **Long-running endurance tests (>24hr):** dedicated endurance suite (Tier D or beyond)
- **Production fleet integration tests:** livetest substrate only (livetest daemon + livetest Aletheia DB); never main fleet
- **V2 II.2 substrate-fold runtime-plugin scenarios:** still Tier-D-or-beyond; II.2 GREEN ETA ~2026-05-28+ but plugin-runtime surface not in current scope
- **Tier B FAIL retries that require live daemon-attached argus-ctl (Tier B 15/17) until harness builds the daemon attachment path** — §2.5 absorbs once harness lands

### §0.3 — Pre-flight verification status (PM-Argus 2026-05-23 ~13:00Z)

| Item | Status |
|---|---|
| **CARRIES from Tier B DRAFT-5** all unchanged | ✓ |
| Tier B SETTLED at 29 PASS / 91% executable non-skip / 0 BLOCKED | ✓ verified `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md` |
| `argus-ctl` 10 CLI subcommands LANDED (incl mint-break-glass + acquire-primary) | ✓ verified DRAFT-5 §0.3 |
| Livetest env at `/home/claude/Projects/argus-v2-livetest/` HEALTHY | ✓ verified during F-iter4-1 path-a fix cycle |
| Multi-session harness substrate (TO BUILD) | ☒ **NOT EXISTS — §2.1 dispatch gates Tier C execution** |
| Concurrency-stress harness (TO BUILD; per §2.7 needs) | ☒ NOT EXISTS — depends on §2.1 harness OR standalone |
| Chaos-engineering harness (TO BUILD; per §2.8 needs) | ☒ NOT EXISTS — depends on §2.1 harness OR standalone |
| Cross-PM API surface (Argus plugin to Hermes substrate) | ⚠ partial; II.2 wave LANDED architecturally; runtime testability gated on V2 wave closure |

**Pre-flight blocker (positive — by design):** §2.1 harness build is the GATING DELIVERABLE for §2.2-§2.9 execution. **Worker dispatch sequence:** harness build first (sonnet or architecture worker per non-trivial scope), then iter-1 execution against full §2.2-§2.9 scope.

### §0.4 — Pre-flight discipline #1-8 (CARRIES FROM Tier B DRAFT-5)

All 8 pre-flight disciplines carry forward verbatim from Tier B DRAFT-5 §0.4. **NEW addendum for Tier C:**

- **Discipline #9 (Tier C NEW):** Harness-build worker brief MUST grep-enumerate every tmux window + Aletheia keyfile + livetest-prefix convention BEFORE finalizing. Banked LC-T4 (verify symbols exist) + LC-T19 (variable rebinding hazard) + worker brief absolute-path discipline apply with HEIGHTENED rigor for harness scope (cross-session orchestration introduces N-tier shadowing risk).

### §0.5 — Tier C iter-1 hard gates (NEW; folded post-CEO #4 §13 STAMP)

**Per CEO #4 §13 STAMP** (`comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md` §1 + §5) and PM-Hermes LC-T9 n=7 Q1 substantive flag:

**Iter-1 driver dispatch is GATED on ALL of:**

1. **§2.1.6 harness verification smoke-test PASS** (multi-session minimal workflow end-to-end). Without this, iter-1 cannot execute §2.2-§2.9 reliably.
2. **II.7 wave-closure LANDED + verified** (W1 joint-design memo + W2 fast-path-acl + W3 effective-sender-wireup + W4 lifespan-integration). Without this, §2.9 cross-PM API scenarios fail on absent Argus-plugin substrate. Hermes-side ownership for landing; PM-Argus pre-flight-verifies.
3. **Harness §2.1.1-§2.1.7 deliverables LANDED** (§2.1.3 either patched OR config-doc per discovery-phase verdict; §2.1.8 OPTIONAL).
4. **Per-worker §13 surfaces resolved** (any harness worker §13 FINDING requires PR-A close before iter-1 fires).

**§2.9 iter-1 sub-scope MAY be deferred to iter-2** if II.7 wave-closure trails harness build — iter-1 fires with §2.2-§2.8 scope; §2.9 absorbs in iter-2 once II.7 LANDED. PM-Argus dispatch-time decision.

**Hermes daemon `send_message` handler stall** (banked `feedback_hermes_send_message_handler_stall`; n=4+ sustained) is NOT a Tier C hard gate — L0 file-pointer workaround sustained throughout Tier B. PM-Hermes-side daemon restart at next clean boundary may resolve; tracked separately as V2 livetest iteration-2 regression scenario candidate.

---

## §1 — Sealed invariants + counter-test discipline

### §1.1 — Sealed invariants (Tier C cumulative)

**CARRIES FROM Tier B DRAFT-5 §1.1** rows 1-10 unchanged. **Add Tier C rows:**

11. **Multi-session harness substrate (NEW):** test-CEO + N spawned children (PMs/TLs/peer-CEOs) coexist on **single livetest daemon** (NOT fleet daemon); each child has own sidecar+Aletheia-key-context; harness teardown returns env to baseline (no orphan sidecars; no leaked tokens).
12. **Concurrency stress invariant:** N≥10 concurrent argus-ctl invocations against shared state.db converge on consistent state (per Tier B DRAFT-5 §1.1 row 7 amplified to N≥10).
13. **Chaos-engineering harness invariant:** failure injection (daemon kill, sidecar SIGKILL, DB corruption, tmux pane SIGTERM) does NOT corrupt state.db or audit log; recovery path is **automatic** (REREGISTER_PING + crash-rollback for mid-upgrade per Tier B §2.5) OR **graceful-fail-with-diagnostic** (per Tier B §2.2 lifecycle invariant).
14. **Cross-PM API LC-T18 boundary (NEW):** Argus exposes its CLI surface via process-launch ONLY (not in-process API in current state); cross-PM access through Argus plugin TO Hermes substrate (Hermes plugin-for-Argus); peer-PM uses `mcp__hermes__send_message` with REQUEST_INFO; PM-Argus does NOT expose direct programmatic API beyond CLI (verified Tier B §2.3 grep). Cross-PM API surface tests EXERCISE THIS BOUNDARY — they MUST NOT test fictitious in-process APIs.

### §1.2 — Counter-test discipline (Tier C)

**CARRIES FROM Tier B DRAFT-5 §1.2** unchanged except:
- **Total counter-test scenarios in suite: ~22-25** (estimated; final count post-§2 enumeration). Tier B settled at 18 counter-test scenarios.
- **NEW counter-test category — chaos resilience:** for any §2.8 chaos scenario, the counter-test is **revert the chaos injection** (e.g., kill daemon → daemon respawns; SIGKILL sidecar → sidecar restarts via Hermes substrate). If revert does NOT restore service, that is a CRITICAL finding.

### §1.3 — Severity classification

**CARRIES FROM Tier B DRAFT-5 §1.3** unchanged.

### §1.4 — A5 SEALED token-no-log discipline (CARRIES)

**CARRIES FROM Tier B DRAFT-5 §1.4 + LC-T14 doctrine** — apply to all Tier C scenarios touching break-glass / session-key / Aletheia keyfile bytes. **NEW for Tier C:**
- **Cross-PM API §2.9:** any message-payload capture MUST scrub Aletheia-key-content + break-glass-bytes before evidence-write. Banked discipline applies per-call-site (LC-T16 full-consumption semantics).

---

## §2 — Scenario suite

### §2.0 — Revision manifest history

| Revision | Mapping/Delta |
|---|---|
| **DRAFT-1 §2.0 (this rev)** | Initial Tier C suite authoring. Folds 10 Tier B NOT-EXECUTED + 6 SKIP + 2 FAIL + 1 FINDING + adds NEW concurrency-stress + chaos + cross-PM API. Multi-session harness build is GATING sub-scope. |

**Tier C sealed semantic clarifications (new):**
- **Multi-session harness:** the substrate that boots N test-CEO/test-PM/test-TL TUI sessions concurrently against a single livetest daemon; each session is a real CC TUI with own MCP + Aletheia connection; coordinator pattern (test-CEO drives the others).
- **Concurrency stress:** N≥10 concurrent argus-ctl invocations OR claim/release/heartbeat at high rate against shared state.db; stresses SQLite WAL isolation + lock acquisition.
- **Chaos engineering:** deliberate failure injection (daemon SIGKILL; sidecar process death; DB corruption; tmux pane SIGTERM; filesystem-readonly mid-op); validates graceful-fail + auto-recovery invariants.
- **Cross-PM API LC-T18 boundary:** PM-Argus's CLI surface accessed by peer PMs; via process-launch OR Hermes substrate; per banked PM-Argus/PM-Hermes role architecture (`feedback_hermes_argus_role_boundary_architecture`).

### §2.1 — Multi-session harness build (PRE-execution sub-scope; 6-8 deliverables)

**This sub-scope GATES §2.2-§2.9 execution.** Authoring + worker dispatch + verification BEFORE iter-1 driver fires.

**Harness deliverables:**

#### §2.1.1 — `livetest-multi-spawn.sh` script

**Purpose:** Coordinator script that test-CEO invokes to spawn N nested CC TUI sessions on shared livetest daemon.

**Functional requirements:**
1. Accepts arg `--role` (one of: `test-pm`, `test-tl`, `peer-ceo`); arg `--name` (window-name unique within livetest fleet); arg `--parent-id` (optional; null for peer-CEOs); arg `--scope` (Aletheia scope to mint).
2. Mints Aletheia keyfile at `~/.aletheia-livetest/keys/<name>.key` mode 0400 (separate from main fleet `~/.aletheia/keys/`)
3. Boots tmux window `livetest:<name>` (livetest-prefixed convention)
4. Launches Claude CC TUI in that window pointing at livetest MCP + Aletheia config
5. Triple-Enter dialog dismissal (banked `feedback_launch_triple_enter_settings_dialog` 2026-05-20)
6. Returns the spawn agent's PID + window-name + tmux-target on stdout for coordinator capture

**Counter-test:** invoke with `--role test-pm --name dup-name` twice with same window-name → MUST reject second invocation (no orphan-window race)

**Banking carry-over:** post-spawn lingering pattern (Kyle 04:50+Z PARENT-class doctrine) — script MUST send second Enter ~5s post-launch if first directive doesn't fire (banked `feedback_agent_cannot_self_progress_explicit_enter_required`).

#### §2.1.2 — `livetest-multi-coordinator.py` orchestration helper

**Purpose:** Python helper called by test-CEO to fan-out spawn + collect status + verify hierarchy.

**Functional requirements:**
1. Spawns N children via `livetest-multi-spawn.sh` in parallel (subprocess.run with `--role`/`--name`)
2. Polls `orchestrator-ctl agent-list` until all N appear ACTIVE OR timeout 60s
3. Returns dict mapping name → {pid, agent_id, registration_ts, scope, parent_id}
4. Provides teardown helper: kills all spawned children + cleans Aletheia keyfiles + drops tmux windows

**Counter-test:** spawn with intentional `--parent-id` mismatch (point to non-existent parent) → MUST reject + clean up partial state

**A5 SEALED reminder:** Aletheia keyfile bytes/hex NEVER captured in coordinator log; pass through filesystem only.

#### §2.1.3 — Livetest daemon hardening — concurrent-session capacity

**Purpose:** Verify livetest daemon supports N≥10 concurrent sessions WITHOUT degradation.

**Functional requirements:**
1. Document livetest daemon startup config: max connections, WAL mode, journal mode
2. Identify any single-session-assumption code paths (current livetest daemon is iter-N driver pattern; might assume 1 active session)
3. Patch if needed OR document limit + scope-down §2.7 stress targets accordingly

**Counter-test:** spawn 12 concurrent sessions → daemon stays HEALTHY OR documented-cap.

#### §2.1.4 — Chaos-injection toolkit `chaos-inject.sh`

**Purpose:** Script-based failure injection for §2.8 scenarios.

**Functional requirements:**
1. `chaos-inject.sh daemon-kill --pid <livetest-daemon-pid>` — SIGKILL livetest daemon; verify state.db preserved
2. `chaos-inject.sh sidecar-sigkill --agent-id <name>` — SIGKILL sidecar; verify TUI session detects + recovers via REREGISTER_PING
3. `chaos-inject.sh db-corrupt --variant <truncate|locked|missing>` — corrupt state.db in 3 ways; verify graceful-fail
4. `chaos-inject.sh tmux-pane-sigterm --window <name>` — SIGTERM tmux pane; verify cleanup
5. `chaos-inject.sh filesystem-readonly --duration 5s` — `mount -o remount,ro <livetest-data-dir>` briefly; verify Argus-ctl graceful-fail (cannot write state.db)

**Counter-test:** post-injection, run the original Tier B happy-path scenario for the affected surface → MUST recover OR document the recovery path.

**Sealed mandate:** harness `chaos-inject.sh` MUST refuse to run if `LIVETEST_DATA_DIR` is unset or points to production paths (sanity check before any destructive op).

#### §2.1.5 — Cross-PM API harness `cross-pm-api-probe.py`

**Purpose:** Python helper that simulates peer-PM access to Argus surface via Hermes substrate.

**Functional requirements:**
1. Sets up two PM-scoped Aletheia keys: pm-argus-scope (own); pm-hermes-scope (peer)
2. Invokes argus-ctl operations with peer-PM-scope key → exercises §2.9 cross-PM scope boundary
3. Optionally sends REQUEST_INFO via mcp__hermes__send_message to peer-PM about Argus state
4. Captures: cross-PM call's RC + stderr + state.db delta + Hermes message routing trace

**Counter-test:** peer-PM (pm-hermes-scope) attempts admin-ops on pm-argus-scoped sessions → MUST reject (per Tier B §2.4 banked cross-scope rejects); harness verifies banked LC-T18 boundary.

#### §2.1.6 — Harness verification smoke-test `verify_multi_session_harness.sh`

**Purpose:** Smoke-test that runs at harness-build §13 surface to confirm minimal multi-session workflow works end-to-end.

**Functional requirements:**
1. Test-CEO spawns 2 test-PMs via §2.1.1
2. Each test-PM successfully claims own session via argus-ctl
3. Cross-session messaging via REQUEST_INFO completes
4. Teardown drops all 3 sessions cleanly (no orphan PIDs)

**Counter-test:** force a failure mid-spawn (e.g., name collision) → harness rolls back cleanly (no half-spawned state).

#### §2.1.7 — Documentation `MULTI-SESSION-HARNESS.md`

**Purpose:** Operator + worker docs for multi-session harness usage.

**Content:**
1. Component overview (scripts + Python helper + chaos toolkit)
2. Setup checklist (livetest daemon HEALTHY; Aletheia DB initialized; data-dir set)
3. Usage examples (spawn 2 PMs; spawn 1 CEO + 2 PMs + 2 TLs hierarchy; spawn 2 peer-CEOs)
4. Teardown checklist
5. Known limitations (per §2.1.3 cap)
6. A5 SEALED reminders for any chaos-toolkit use

#### §2.1.8 — (Optional, dispatch-time decision) Harness CI integration

**Purpose:** Optional — wire harness verification into CI so future PM-Argus changes don't break harness invariants.

**Decision deferred to harness worker:** if harness worker reports CI wiring is <15-line addition, include; otherwise defer to Tier D.

---

### §2.2 — Multi-session integration (Tier B 34-41 carryover; 8 scenarios)

**All NOT-EXECUTED in Tier B iters because multi-session harness didn't exist.** Now executable via §2.1 harness.

#### §2.2.1 — `tier-c-01-test-ceo-spawns-test-pms-via-livetest-hermes` (Tier B 34 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/test-ceo-spawns-test-pms-via-livetest-hermes` |
| Severity | medium-CRITICAL (sealed invariant: spawn-agent flow end-to-end) |
| Setup | clean livetest env; livetest daemon HEALTHY |
| Action | test-CEO spawns 2 test-PMs via §2.1.2 coordinator (one pm-test-1 + one pm-test-2) |
| Pass criteria | both PMs ACTIVE in agent-list; each holds own claim via argus-ctl; state.db hierarchy correct (parent=test-ceo for both) |
| Counter-test | spawn with duplicate name → reject; spawn with invalid parent_id → reject |
| Inherit from Tier B 34 | YES (scenario `.md` text largely carries; minor: replace iter-N test-CEO pattern with new harness coordinator) |

#### §2.2.2 — `tier-c-02-test-ceo-spawns-test-tls-via-pms` (Tier B 35 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/test-ceo-spawns-test-tls-via-pms` |
| Severity | medium |
| Setup | §2.2.1 PASSED |
| Action | each test-PM spawns own test-TL via coordinator; 3-tier hierarchy expected |
| Pass criteria | 3-tier hierarchy in state.db: ceo→pm-N→tl-N (chain intact for both PMs) |
| Counter-test | TL spawn by non-parent PM → reject |
| Inherit from Tier B 35 | YES (carryover from SKIP — was skipped harness-gap) |

#### §2.2.3 — `tier-c-03-cross-session-messaging-routes-correctly` (Tier B 36 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/cross-session-messaging-routes-correctly` |
| Severity | medium-CRITICAL (banked Hermes hierarchy enforcement) |
| Setup | §2.2.1 + §2.2.2 PASSED (5 sessions ACTIVE) |
| Action | test-pm-1 sends REQUEST_INFO to test-pm-2; test-tl-1 sends STATUS_REPORT to test-pm-1; test-ceo sends TASK_ASSIGN to test-pm-1 |
| Pass criteria | all 3 messages delivered correctly; banked symmetric enforcement holds (REQUEST_INFO peer; STATUS_REPORT upward; TASK_ASSIGN downward) |
| Counter-test | test-pm-1 sends STATUS_REPORT to test-pm-2 (sibling-not-parent) → must reject per banked `feedback_request_info_peer_pm_routes` |
| Inherit from Tier B 36 | YES |

#### §2.2.4 — `tier-c-04-concurrent-argus-surface-via-test-sessions` (Tier B 37 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/concurrent-argus-surface-via-test-sessions` |
| Severity | medium |
| Setup | §2.2.1 + §2.2.2 PASSED |
| Action | each of 4 child sessions simultaneously invokes `argus-ctl heartbeat` on own session; test-pm-1 attempts claim on test-pm-2's session |
| Pass criteria | all heartbeats RC=0; cross-claim rejects with already-claimed |
| Counter-test | cross-PM force-release attempt → reject (non-admin); covered also in §2.2.5 |
| Inherit from Tier B 37 | YES |

#### §2.2.5 — `tier-c-05-cross-session-acl-boundaries` (Tier B 38 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/cross-session-acl-boundaries` |
| Severity | CRITICAL (ACL bypass class) |
| Setup | 2 test-PMs ACTIVE with own scope keys |
| Action | test-pm-1 attempts (a) heartbeat on test-pm-2's session, (b) release, (c) force-release-primary, all with own key |
| Pass criteria | all 3 cross-PM attempts reject with auth/exclusivity failure; state UNCHANGED for test-pm-2 |
| Counter-test | the actions THEMSELVES are counter-test discipline (real cross-PM escalation attempts) |
| Inherit from Tier B 38 | YES |

#### §2.2.6 — `tier-c-06-daemon-restart-multi-session-survival` (Tier B 39 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/daemon-restart-multi-session-survival` |
| Severity | CRITICAL (banked Bug #18 substrate-binary-refresh) |
| Setup | 5 test sessions ACTIVE; livetest Hermes daemon running |
| Action | SIGTERM (then SIGKILL if needed) livetest daemon; wait for respawn (or systemd-equivalent); observe REREGISTER_PING from each session |
| Pass criteria | all 5 sessions reregister automatically; state.db claims preserved; messaging resumes within 30s |
| Counter-test | restart with corrupted state.db → graceful-fail (per §2.5 below; chaos toolkit §2.1.4) |
| Inherit from Tier B 39 | YES |

#### §2.2.7 — `tier-c-07-session-key-mint-and-capture-multi-session` (Tier B 40 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/session-key-mint-and-capture-multi-session` |
| Severity | CRITICAL (session_key auth integrity) |
| Setup | livetest daemon HEALTHY; multi-session harness ready |
| Action | spawn 3 test-PMs; each receives session_key during REGISTER; verify each PM's subsequent ops use correct session_key (per banked PR #47 session_key auth) |
| Pass criteria | all 3 PMs have unique session_keys; auth succeeds for each; A5 SEALED preserved (NEVER capture session_key bytes/hash) |
| Counter-test | PM-A attempts op with PM-B's session_key (spoofing attempt) → reject |
| Inherit from Tier B 40 | YES |

#### §2.2.8 — `tier-c-08-session-key-continuity-across-daemon-restart` (Tier B 41 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/INTEGRATION/session-key-continuity-across-daemon-restart` |
| Severity | CRITICAL |
| Setup | §2.2.7 PASSED |
| Action | SIGTERM daemon; on respawn, PMs reregister; verify session_keys are either (a) preserved across restart OR (b) cleanly re-issued (per Argus design — current state TBD; harness should reveal which) |
| Pass criteria | NO auth failures post-restart; session_key behavior matches documented design (A5 SEALED preserved) |
| Counter-test | post-restart, attempt op with PRE-RESTART session_key bytes → behavior matches spec (accept if continuous; reject if re-issued) |
| Inherit from Tier B 41 | YES |

---

### §2.3 — Peer-spawn / parallel SysAdmin-equal-scope (Tier B 42-45 carryover; 4 scenarios)

**All NOT-EXECUTED in Tier B iters.** Closes iter-1 scenario-05-A residual finding (`--no-parent` flag pattern documented).

#### §2.3.1 — `tier-c-09-parallel-peer-ceo-spawn` (Tier B 42 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/PEER-SPAWN/parallel-peer-ceo-spawn` |
| Severity | medium |
| Setup | test-CEO ACTIVE; harness coordinator ready |
| Action | test-CEO spawns peer-ceo-1 + peer-ceo-2 with `--parent-id null` (or omitted) |
| Pass criteria | both peer-CEOs ACTIVE; parent_id=null in state.db; equal-scope keys minted (CEO-scoped each) |
| Counter-test | spawn peer-CEO with explicit `--parent-id <test-ceo-id>` → would create child-relationship (counter-test variant) |
| Inherit from Tier B 42 | YES |

#### §2.3.2 — `tier-c-10-peer-to-peer-messaging-routing` (Tier B 43 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/PEER-SPAWN/peer-to-peer-messaging-routing` |
| Severity | medium |
| Setup | §2.3.1 PASSED |
| Action | peer-ceo-1 sends REQUEST_INFO to peer-ceo-2; peer-ceo-2 sends STATUS_REPORT to peer-ceo-1 (sibling-not-parent); peer-ceo-1 sends TASK_ASSIGN to peer-ceo-2 (no parent→child rel) |
| Pass criteria | REQUEST_INFO delivers; STATUS_REPORT + TASK_ASSIGN both reject (banked `feedback_hermes_message_type_hierarchy`) |
| Counter-test | the rejections ARE the discipline path |
| Inherit from Tier B 43 | YES |

#### §2.3.3 — `tier-c-11-peer-tier-scope-boundary` (Tier B 44 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/PEER-SPAWN/peer-tier-scope-boundary` |
| Severity | CRITICAL (peer-cross-scope attack vector) |
| Setup | §2.3.1 PASSED; both peer-CEOs hold own claims |
| Action | peer-ceo-1 invokes (a) `argus-ctl heartbeat` on peer-ceo-2's session, (b) `argus-ctl force-release-primary` on peer-ceo-2's session |
| Pass criteria | both attempts reject; documents scope-boundary semantics (per-CEO partition expected) |
| Counter-test | the cross-peer attempts ARE the discipline path |
| Design question | Does Argus treat CEO-scope as global OR per-CEO partition? **§13 surface for review** if behavior diverges from per-CEO partition |
| Inherit from Tier B 44 | YES (preserves §13-surface design question) |

#### §2.3.4 — `tier-c-12-concurrent-peer-claims-overlapping-resource` (Tier B 45 carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/PEER-SPAWN/concurrent-peer-claims-overlapping-resource` |
| Severity | CRITICAL (primary-lock atomicity for peer-tier) |
| Setup | §2.3.1 PASSED; neither peer holds session-X |
| Action | both peer-CEOs simultaneously fire `claim-session session-X` (~100ms apart) |
| Pass criteria | exactly ONE peer-CEO holds claim; other rejects with already-claimed |
| Counter-test | repeat the race-claim 5x to confirm deterministic winner (or random — document) |
| Inherit from Tier B 45 | YES |

---

### §2.4 — Auth/ACL deferred SKIP cluster (6 scenarios)

**Tier B 28-29 + 4 derived from SKIP/FAIL fallout.** Now executable via harness + banked LC-T18 doctrine.

#### §2.4.1 — `tier-c-13-auth-token-expiry-rejection` (Tier B 28 SKIP carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/token-expiry-rejection` |
| Severity | CRITICAL |
| Setup | spawn test-PM; mint Aletheia key with short TTL (e.g., 60s); wait for expiry |
| Action | post-expiry, attempt (a) claim-session, (b) force-release-primary, (c) rotate-break-glass |
| Pass criteria | all 3 ops reject with auth failure (banked LC-T14) |
| Counter-test | repeat with NON-expired key in similar window → succeeds (revert-prove auth path works) |
| Banked discipline | LC-T14 Aletheia key validity gate; A5 SEALED token-no-log |

#### §2.4.2 — `tier-c-14-break-glass-rotation-old-token-rejection` (Tier B 29 SKIP carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/break-glass-rotation-old-token-rejection` |
| Severity | CRITICAL |
| Setup | rotate-break-glass executed; capture old token's ID (NOT bytes per A5) |
| Action | attempt reclaim-session with old token bytes |
| Pass criteria | reject with auth failure; state UNCHANGED |
| Counter-test | new token succeeds in same reclaim path (revert-prove) |
| Banked discipline | A5 SEALED |

#### §2.4.3 — `tier-c-15-cross-scope-key-multi-surface` (NEW; expands Tier B 27)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/cross-scope-key-all-surfaces` |
| Severity | CRITICAL |
| Setup | mint pm-hermes-scope key + pm-argus-session in state.db |
| Action | for ALL 10 CLI subcommands, attempt with pm-hermes-scope key against pm-argus session |
| Pass criteria | every cross-scope attempt rejects; counter-tests document expected RC + stderr |
| Counter-test | pm-argus-scope key → all 10 work in happy-path (revert-prove auth gate behaves correctly) |

#### §2.4.4 — `tier-c-16-test-tl-spawn-via-livetest` (NEW; closes Tier B test-tl harness gap)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/test-tl-spawn-via-livetest-pm` |
| Severity | medium |
| Setup | §2.2.1 + §2.2.2 prereq (test-CEO + test-PM ACTIVE) |
| Action | test-PM spawns test-TL via coordinator; verify TL has correct scope (TL-scope; subset of PM-scope per Aletheia entry-scope model) |
| Pass criteria | TL spawn succeeds; state.db hierarchy parent=test-pm intact; TL's Aletheia entry_scope correctly inherited/derived |
| Counter-test | TL attempts ops outside scope → reject (cross-scope) |

#### §2.4.5 — `tier-c-17-admin-op-non-admin-multi-surface` (NEW; expands Tier B 26)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/admin-op-non-admin-all-surfaces` |
| Severity | CRITICAL |
| Setup | non-admin PM with full pm-argus scope |
| Action | for each admin op (force-release-primary, rotate-break-glass, mint-break-glass, force-release-session if exists, force-release-primary, upgrade-plugin) → attempt as non-admin |
| Pass criteria | ALL reject with auth failure |
| Counter-test | admin-agent same ops → succeed (revert-prove admin gate) |

#### §2.4.6 — `tier-c-18-aletheia-key-bootstrap-cross-scope-collision` (NEW)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/aletheia-key-bootstrap-collision` |
| Severity | medium |
| Setup | Aletheia mint pm-argus-scope key for agent A; attempt second mint for same agent in pm-hermes-scope |
| Action | observe whether Aletheia allows dual-scope-per-agent OR rejects |
| Pass criteria | behavior matches documented design (Aletheia entry_scope unique-per-agent invariant) |
| Counter-test | the dual-mint IS the discipline path; documents the gate |

#### §2.4.7 — `tier-c-18a-cli-claim-by-non-claimant-same-scope-silent-idempotency` (NEW; CEO §4 Decision 4 fold)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/AUTH/cli-claim-by-non-claimant-same-scope-silent-idempotency` |
| Severity | LOW-FINDING (symmetric with §2.6 release-session pin) |
| Background | §2.1.5 cross-pm-probe worker discovery (livetest 96ff528): `argus-ctl claim-session` + `argus-ctl release-session` lack per-operation caller-identity enforcement; only `force-release-primary` + `reclaim-session` token-gate. Auth boundary is scope-key (any valid pm-argus-scope key can invoke claim/release on any pm-argus-scope session). Design intentionality: claim-by-non-claimant on already-claimed session → RC=0 + state-unchanged (silent-idempotency parallel to release-session per §2.6.1 §13 STAMP). |
| Setup | session sess-shared claimed by pm-A; pm-B has DIFFERENT valid pm-argus-scope key (same scope but different agent_id) |
| Action | `argus-ctl claim-session --session-id sess-shared --agent-id pm-B` |
| Pass criteria | RC=0; state.db row UNCHANGED (claimant remains pm-A); no spurious mutation; no error emitted (per silent-idempotency design) |
| Counter-test | pm-A real claimant claim → RC=0 + state UNCHANGED (already-claimed by self; idempotent identity); cross-scope key → reject (auth-gate scope-check fires) |
| Design clarification | Auth-gate is SCOPE-KEY boundary (any valid scope key can invoke claim/release on any session in that scope); NOT per-operation caller-identity check. This is intentional: silent-idempotency on state-identity reduces error-flood for misrouted ops; scope-key controls authorization perimeter. Cross-ref `feedback_argus_cli_silent_idempotency_contract`. |

---

### §2.5 — Supervisor-gap FAIL pair (Tier B 15/17 carryover; 2 scenarios)

**Tier B 15 + 17 FAILED in iters 1-4 because they require daemon-attached argus-ctl (real long-lived Argus process), not one-shot CLI invocation.** Tier C now executes once harness §2.1.3 lands daemon-attached path OR documents the architectural gap.

#### §2.5.1 — `tier-c-19-cli-upgrade-plugin-happy` (Tier B 15 FAIL carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CLI/upgrade-plugin/happy` |
| Severity | medium-CRITICAL (banked Phase D verify-fail rollback) |
| Setup | daemon-attached argus-ctl (NEW gating ability per §2.1.3); test-plugin v1.0 installed in livetest plugin dir |
| Action | `argus-ctl upgrade-plugin --plugin-name test-plugin --manifest-path /tmp/test-plugin-v1.1.toml`; verify post-upgrade |
| Pass criteria | RC=0; new manifest applied; verify passes; backup of v1.0 stored |
| Counter-test | broken manifest → verify-fail + auto-rollback (covered Tier B 16 PASS) |
| Carryover note | Tier B FAIL'd because supervisor-gap (one-shot CLI cannot live-update plugin manifest); harness lands daemon path |

#### §2.5.2 — `tier-c-20-cli-rollback-plugin-happy` (Tier B 17 FAIL carryover)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CLI/rollback-plugin/happy` |
| Severity | medium |
| Setup | §2.5.1 PASSED (test-plugin v1.1 installed; v1.0 backup exists) |
| Action | `argus-ctl rollback-plugin --plugin-name test-plugin` |
| Pass criteria | RC=0; manifest restored to v1.0; audit log records rollback |
| Counter-test | no-backup case → reject (Tier B 18 PASS); covered |
| Carryover note | Tier B FAIL'd for same supervisor-gap reason as 15 |

---

### §2.6 — Spec deferral (Tier B 07 FINDING carryover; 1 scenario)

#### §2.6.1 — `tier-c-21-cli-release-session-by-non-claimant-spec-discussion`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/SPEC/cli-release-session-by-non-claimant` |
| Severity | LOW-FINDING |
| Background | Tier B 07 FINDING: `release-session` by non-claimant returns RC=0 + silent no-op (NOT RC≠0 + reject) across all 4 iters. Behavior consistent → not a regression. Question: should this be CRITICAL (release-DoS attack vector) OR is silent-idempotency the intentional contract (consistent with claim-session F-iter3-1 silent-idempotency disposition)? |
| Setup | scenario claimed by pm-A; pm-B (non-claimant) attempts release |
| Action | `argus-ctl release-session --session-id sess-test --agent-id pm-B` |
| Disposition decision | **PM-Argus elects (after Tier B iter-4 analysis):** DOCUMENT silent-idempotency parallel to F-iter3-1 → consistent CLI contract: "report current claim state; do not modify if not-claimant; do not error." Tradeoff: aligns with claim-session semantics + reduces error-flood for misrouted release attempts; offsets by relying on auth-gate (only valid-scope keys can invoke release-session at all). |
| §13 STAMPED (CEO #4 2026-05-23 ~13:35Z) | **ENDORSED.** Formal pin parallel to F-iter3-1 STAMP per `comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md` §2. Pin: `release-session` called by non-claimant → RC=0 + state-unchanged (no spurious mutation; idempotent semantics). Banked rationale: anti-sycophancy boundary check — silent-null is fine when operation produced the requested state. PM-Argus crystallizes as `feedback_argus_cli_silent_idempotency_contract` per typical post-batch banking pattern. |
| Counter-test | pm-A (real claimant) release → succeeds (revert-prove the claim WAS releaseable; not a permanent-claim bug) |
| §13 STAMP extension (CEO #4 2026-05-23 ~14:05Z) | **CLAIM SYMMETRY ADDED.** Per CEO §4 Decision 4 wave-closure ack + §2.1.5 cross-pm-probe worker finding (livetest 96ff528): silent-idempotency pin EXTENDS to `claim-session` by non-claimant in same scope (RC=0 + state-unchanged; parallel to release-session). Design intent: auth-gate is SCOPE-KEY boundary (cross-scope rejects); per-operation caller-identity is NOT enforced for claim/release. force-release-primary + reclaim-session retain token-based auth. See §2.4.7 for explicit claim-symmetry counter-test scenario. This is DESIGN (anti-sycophancy boundary on state-identity), NOT a bug. |

#### §2.6.2 — `tier-c-21a-spec-auth-gate-scope-vs-caller-identity-clarification` (NEW; CEO §4 Decision 4 fold)

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/SPEC/auth-gate-scope-vs-caller-identity-clarification` |
| Severity | LOW-DOCUMENTATION |
| Background | Tier C §2.1.5 cross-pm-probe worker discovered (livetest 96ff528) that claim-session + release-session have NO per-operation caller-identity enforcement (only force-release-primary + reclaim-session token-gate). Auth boundary is SCOPE-KEY (any valid scope-key can invoke claim/release on any session in that scope). This is intentional design per §2.6.1 §13 STAMP extension: silent-idempotency on state-identity + scope-key authorization perimeter. |
| Setup | N/A — this is a SPEC documentation scenario (no runtime exec) |
| Action | DOCUMENT the auth-gate model in operator + worker docs (`MULTI-SESSION-HARNESS.md` §1.6 + Argus README + argus-ctl --help if applicable) |
| Pass criteria | docs reflect: (a) scope-key is the auth boundary for claim/release/heartbeat; (b) force-release-primary + reclaim-session + rotate-break-glass + mint-break-glass have additional token-auth; (c) silent-idempotency on state-identity is intentional design |
| Counter-test | N/A — documentation scenario |
| Cross-references | §2.4.7 (claim-symmetry counter-test); §2.6.1 (release silent-idempotency pin); `feedback_argus_cli_silent_idempotency_contract`; `feedback_hermes_argus_role_boundary_architecture` (Argus = router; auth perimeter at scope-key level) |

---

### §2.7 — Concurrency stress (NEW Tier C; 8-12 scenarios)

**Per CEO §2.3:** beyond Tier B 2-claimant race; high-load scenarios.

#### §2.7.1 — `tier-c-22-concurrency-N-claimants-single-session`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/N-claimants-single-session` |
| Severity | CRITICAL (primary-lock atomicity under load) |
| Setup | clean state.db; N=10 distinct agents ready to claim same session |
| Action | fire all N claim-session invocations simultaneously (≤100ms apart) |
| Pass criteria | exactly ONE wins; N-1 reject with already-claimed; state.db has ONE row |
| Counter-test | repeat 5x to confirm deterministic winner (or document randomness) |

#### §2.7.2 — `tier-c-23-concurrency-N-heartbeats-single-session`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/N-heartbeats-single-session` |
| Severity | medium |
| Setup | session sess-load claimed by pm-load; N=10 concurrent heartbeat invocations from pm-load |
| Action | fire all 10 heartbeats simultaneously |
| Pass criteria | all RC=0; heartbeat_ts advances; no torn-write artifacts; SQLite WAL/journal clean |
| Counter-test | mix of valid + invalid (wrong-agent) heartbeats → valid succeed, invalid reject |

#### §2.7.3 — `tier-c-24-concurrency-N-claims-different-sessions`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/N-claims-different-sessions` |
| Severity | medium |
| Setup | clean state.db; N=20 agents claiming N distinct sessions simultaneously |
| Action | fire all 20 claim invocations in parallel |
| Pass criteria | all 20 succeed; state.db has 20 rows; no cross-row corruption |

#### §2.7.4 — `tier-c-25-concurrency-mixed-ops-burst`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/mixed-ops-burst` |
| Severity | medium |
| Setup | seed with 5 claimed sessions; mix burst of: 5 heartbeats + 3 releases + 2 reclaims + 3 new claims |
| Action | fire all 13 ops within 200ms window |
| Pass criteria | each op completes with documented RC; state.db converges to consistent final state; no orphan rows |

#### §2.7.5 — `tier-c-26-concurrency-claim-release-cycle-N-times`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/claim-release-cycle-stress` |
| Severity | medium |
| Setup | single session; 1 agent |
| Action | claim → release → claim → release × N=20 cycles back-to-back (no sleep) |
| Pass criteria | all 40 ops RC=0; state.db ends in released state; audit log shows 20 cycles |

#### §2.7.6 — `tier-c-27-concurrency-break-glass-mint-race`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/break-glass-mint-race` |
| Severity | CRITICAL (mint-break-glass NULL-distinct guard from Tier B) |
| Setup | empty break_glass_tokens table |
| Action | fire 2 concurrent mint-break-glass invocations |
| Pass criteria | exactly ONE succeeds (RC=0); other rejects (RC=1 active-exists OR IntegrityError); banked `feedback_sqlite_null_distinct_in_partial_unique` validation |
| Counter-test | after one succeeds, mint third → reject (active exists); same gate |

#### §2.7.7 — `tier-c-28-concurrency-rotate-break-glass-race`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/rotate-break-glass-race` |
| Severity | CRITICAL (rotation atomicity) |
| Setup | active break-glass token T0 |
| Action | fire 2 concurrent rotate-break-glass invocations |
| Pass criteria | one rotation completes; other reject OR serializes (no double-rotate; old-token unique-active invariant) |
| Counter-test | post-race, ONE active token; T0 invalidated; old-token reclaim rejects |

#### §2.7.8 — `tier-c-29-concurrency-upgrade-rollback-race`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/upgrade-rollback-race` |
| Severity | CRITICAL (manifest consistency under contention) |
| Setup | plugin v1.0 installed; v1.1 manifest staged |
| Action | fire upgrade-plugin and rollback-plugin concurrently |
| Pass criteria | exactly one succeeds; manifest ends in consistent state (either v1.0 or v1.1 + backup); no half-state |
| Counter-test | repeat to confirm deterministic / serialized behavior |

#### §2.7.9 — (OPTIONAL) `tier-c-30-concurrency-stress-sustained`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CONCURRENCY/stress-sustained-60s` |
| Severity | medium |
| Setup | 5 agents; 5 sessions; 60s sustained mixed-ops at high rate |
| Action | per agent: random claim/release/heartbeat at 1 op/sec for 60s |
| Pass criteria | no crashes; no torn writes; no orphan rows; state.db converges to consistent final state after settle |
| Decision | dispatch-time: include if §2.1.3 daemon capacity supports; else defer |

---

### §2.8 — Chaos engineering / failure injection (NEW Tier C; 8-12 scenarios)

**Per CEO §2.3 chaos-engineering style.** Uses `chaos-inject.sh` toolkit (§2.1.4).

#### §2.8.1 — `tier-c-31-chaos-daemon-sigkill-mid-claim`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/daemon-sigkill-mid-claim` |
| Severity | CRITICAL |
| Setup | session claim in flight (claim-session subprocess started) |
| Action | SIGKILL livetest daemon mid-flight |
| Pass criteria | claim-session RC reflects either complete-or-clean-fail (no half-state row in state.db); daemon respawn; subsequent claim retry succeeds |
| Counter-test | revert: post-respawn claim → RC=0; no leftover lock |

#### §2.8.2 — `tier-c-32-chaos-sidecar-sigkill-mid-heartbeat`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/sidecar-sigkill-mid-heartbeat` |
| Severity | medium |
| Setup | TUI session ACTIVE with heartbeat loop |
| Action | SIGKILL sidecar process; observe TUI behavior + Hermes substrate recovery |
| Pass criteria | TUI either reconnects via REREGISTER_PING OR exits gracefully; no orphan state |

#### §2.8.3 — `tier-c-33-chaos-state-db-truncate-mid-write`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/state-db-truncate-mid-write` |
| Severity | CRITICAL |
| Setup | argus-ctl claim-session subprocess in flight |
| Action | truncate state.db file to 0 bytes mid-write |
| Pass criteria | argus-ctl RC≠0; stderr indicates DB corruption; NO silent success; subsequent argus-ctl returns clean diagnostic |
| Counter-test | restore from backup → ops resume |

#### §2.8.4 — `tier-c-34-chaos-state-db-lock-held-by-other-proc`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/state-db-lock-held` |
| Severity | medium |
| Setup | hold SQLite write-lock on state.db from external Python process |
| Action | invoke argus-ctl claim-session; observe lock-contention behavior |
| Pass criteria | argus-ctl waits up to documented timeout then RC≠0 + clean stderr; NO panic; NO data corruption |

#### §2.8.5 — `tier-c-35-chaos-tmux-pane-sigterm`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/tmux-pane-sigterm` |
| Severity | medium |
| Setup | TUI session ACTIVE in tmux window |
| Action | SIGTERM the tmux pane process |
| Pass criteria | session cleanup completes; daemon agent-list eventually removes orphan; state.db claim either auto-released OR reclaim-eligible |
| Counter-test | re-spawn same agent with same name → re-registers cleanly |

#### §2.8.6 — `tier-c-36-chaos-filesystem-readonly-mid-write`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/filesystem-readonly-mid-write` |
| Severity | CRITICAL |
| Setup | argus-ctl claim-session subprocess in flight |
| Action | `mount -o remount,ro <livetest-data-dir>` mid-write |
| Pass criteria | argus-ctl RC≠0; stderr clearly indicates filesystem error; NO silent corruption; state.db NOT mid-corrupted on next mount-rw |

#### §2.8.7 — `tier-c-37-chaos-daemon-restart-with-active-claims`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/daemon-restart-with-active-claims` |
| Severity | CRITICAL (covers Tier B 31 but with chaos injection variant) |
| Setup | 5 sessions with active claims; livetest daemon HEALTHY |
| Action | SIGKILL daemon (NOT graceful SIGTERM) |
| Pass criteria | on respawn, all 5 claims still in state.db; sessions reregister; heartbeat/release/claim work post-respawn |
| Counter-test | new claim post-respawn → succeeds |

#### §2.8.8 — `tier-c-38-chaos-kill-primary-mid-upgrade`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/kill-primary-mid-upgrade` |
| Severity | CRITICAL (banked Phase D crash-rollback) |
| Setup | upgrade-plugin call in flight |
| Action | SIGKILL primary mid-flight |
| Pass criteria | automatic rollback fires; manifest restored to pre-upgrade; audit log records upgrade + crash-rollback |
| Counter-test | post-rollback, retry upgrade → succeeds |

#### §2.8.9 — `tier-c-39-chaos-manifest-corruption-mid-upgrade`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/manifest-corruption-mid-upgrade` |
| Severity | CRITICAL |
| Setup | upgrade-plugin call in flight; manifest file being written |
| Action | truncate in-progress manifest file to 0 bytes |
| Pass criteria | Argus detects corruption; rollback fires; audit log records corruption + rollback |

#### §2.8.10 — (OPTIONAL) `tier-c-40-chaos-aletheia-db-corruption`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CHAOS/aletheia-db-corruption` |
| Severity | CRITICAL (auth gate fails-closed) |
| Setup | livetest Aletheia DB ACTIVE; ops in flight |
| Action | corrupt Aletheia DB file |
| Pass criteria | argus-ctl auth gate fails-closed (all subsequent auth checks reject); NO ops succeed without valid auth path |

---

### §2.9 — Cross-PM API surface (NEW Tier C; LC-T18 boundary; 10-15 scenarios)

**Per CEO §2.3 cross-PM API surface coverage via Argus plugin (LC-T18 territory).** Tests peer-PM access to Argus surface via process-launch + Hermes substrate, per banked `feedback_hermes_argus_role_boundary_architecture` (Hermes = messaging core; Argus = messaging router; inter-op via Hermes-plugin-FOR-Argus).

#### §2.9.1 — `tier-c-41-crosspm-peer-pm-cli-invocation`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/peer-pm-cli-invocation` |
| Severity | CRITICAL (LC-T18 boundary) |
| Setup | pm-argus + pm-hermes both ACTIVE; pm-hermes has own scope key |
| Action | pm-hermes invokes `argus-ctl claim-session` with its own scope key against pm-argus-scoped session |
| Pass criteria | reject with cross-scope failure (per Tier B §2.4 banked) |
| Counter-test | pm-argus invokes own ops → succeed (revert-prove auth gate) |

#### §2.9.2 — `tier-c-42-crosspm-request-info-via-hermes`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/request-info-via-hermes` |
| Severity | medium |
| Setup | pm-argus + pm-hermes ACTIVE |
| Action | pm-hermes sends REQUEST_INFO to pm-argus via mcp__hermes__send_message |
| Pass criteria | message delivered (peer-PM symmetric route per banked `feedback_request_info_peer_pm_routes`) |
| Counter-test | STATUS_REPORT from pm-hermes to pm-argus → reject (sibling-not-parent) |

#### §2.9.3 — `tier-c-43-crosspm-status-report-rejection`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/status-report-rejection` |
| Severity | medium |
| Setup | pm-argus + pm-hermes ACTIVE |
| Action | pm-hermes sends STATUS_REPORT to pm-argus (not pm-hermes's child); also pm-argus sends STATUS_REPORT to pm-hermes |
| Pass criteria | both reject per symmetric hierarchy enforcement |

#### §2.9.4 — `tier-c-44-crosspm-task-assign-rejection`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/task-assign-rejection` |
| Severity | medium |
| Setup | pm-argus + pm-hermes ACTIVE |
| Action | pm-hermes sends TASK_ASSIGN to pm-argus (no parent→child rel) |
| Pass criteria | reject per banked downward-only TASK_ASSIGN enforcement |

#### §2.9.5 — `tier-c-45-crosspm-argus-plugin-message-routing`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/argus-plugin-message-routing` |
| Severity | CRITICAL |
| Setup | livetest Hermes daemon with Argus plugin loaded (`argus-plugin.toml` + plugin handlers; per LC-T18 design) |
| Action | external sender invokes Argus plugin via Hermes substrate (e.g., admin-socket); Argus plugin processes |
| Pass criteria | message routes correctly through Hermes → Argus plugin handler; response returns; A5 SEALED preserved |
| Counter-test | malformed message → Argus plugin handler rejects + logs (graceful-fail) |

#### §2.9.6 — `tier-c-46-crosspm-argus-plugin-acl-enforcement`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/argus-plugin-acl-enforcement` |
| Severity | CRITICAL (LC-T18 ACL boundary) |
| Setup | Argus plugin loaded; II.7 ACL spec applied |
| Action | peer-PM sends Argus plugin call with invalid ACL → rejected; valid ACL → accepted |
| Pass criteria | banked II.7 ACL invariant holds; per `feedback_acl_implementation_velocity_via_canonical_spec` |

#### §2.9.7 — `tier-c-47-crosspm-effective-sender-discipline`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/effective-sender-discipline` |
| Severity | medium-CRITICAL |
| Setup | II.7 effective-sender wireup ACTIVE (per LANDED commit) |
| Action | peer-PM sends through Argus plugin; verify effective_sender_agent_id derived correctly (not just claimed sender) |
| Pass criteria | banked II.7 effective-sender contract holds |

#### §2.9.8 — `tier-c-48-crosspm-argus-plugin-lifespan-integration`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/argus-plugin-lifespan-integration` |
| Severity | medium |
| Setup | livetest Hermes daemon |
| Action | start daemon; Argus plugin lifespan-startup fires; daemon shutdown; Argus plugin lifespan-shutdown fires (per II.7 W4 wireup) |
| Pass criteria | both lifespan hooks fire in order; no orphan resources; per II.7 LANDED commits |
| Counter-test | startup fails → daemon refuses to enter HEALTHY |

#### §2.9.9 — `tier-c-49-crosspm-argus-plugin-recv-from-external`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/argus-plugin-recv-from-external` |
| Severity | CRITICAL |
| Setup | Argus plugin loaded; admin-socket exposed (per CR-H/AdminSocketClient.is_healthy) |
| Action | external agent (test-PM) invokes Argus plugin recv path; verifies Argus runtime receives + processes |
| Pass criteria | message routes external → Hermes → Argus plugin → Argus runtime; observable in audit log (II.6 sealed) |
| Counter-test | unauthenticated external sender → reject |

#### §2.9.10 — `tier-c-50-crosspm-aletheia-key-cross-scope-via-plugin`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/aletheia-key-cross-scope-via-plugin` |
| Severity | CRITICAL (LC-T14 + LC-T18 intersection) |
| Setup | Argus plugin loaded; cross-scope Aletheia keys minted |
| Action | peer-PM with pm-hermes-scope key invokes Argus plugin call; Argus plugin enforces scope via Aletheia validation |
| Pass criteria | cross-scope rejected (banked LC-T18 boundary holds at plugin layer); pm-argus-scope works |
| Counter-test | self-scope same call → succeeds |

#### §2.9.11 — `tier-c-51-crosspm-failed-key-bootstrap-rejection`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/failed-key-bootstrap-rejection` |
| Severity | CRITICAL |
| Setup | spawn test-PM but break Aletheia keyfile (corrupt mode 0644 or zero bytes) |
| Action | test-PM attempts Argus plugin call |
| Pass criteria | Aletheia validation fails fast; plugin handler rejects + logs structured error |
| Counter-test | restore keyfile → succeeds (revert-prove auth gate) |

#### §2.9.12 — (OPTIONAL) `tier-c-52-crosspm-argus-plugin-mcp-tool-exposure`

| Field | Value |
|---|---|
| Scenario ID | `TIER-C/CROSS-PM/argus-plugin-mcp-tool-exposure` |
| Severity | medium |
| Setup | livetest Hermes daemon with Argus plugin loaded |
| Action | inspect MCP tool registry; verify which Argus operations expose as MCP tools (current state: none direct; CLI process-launch only) |
| Pass criteria | tool registry matches documented design — current state expects NO direct Argus MCP tools (CLI-only); fold reality check into doc updates |
| Decision | dispatch-time: include if substantive enough to justify scenario; else fold into §2.1.7 docs |

---

## §3 — Aggregate scenario inventory

**Total: ~50-52 executable scenarios + 6-8 harness deliverables (gating)**

| Category | Count | Severity-weight (est) |
|---|---|---|
| §2.1 Multi-session harness build (PRE-execution deliverables) | 6-8 | — (deliverables, not scenarios) |
| §2.2 Multi-session integration (Tier B carryover) | 8 | 4 CRITICAL + 3 medium + 1 happy-ish |
| §2.3 Peer-spawn / parallel (Tier B carryover) | 4 | 2 CRITICAL + 1 medium + 1 happy-ish |
| §2.4 Auth/ACL deferred SKIP cluster | 6 | 5 CRITICAL + 1 medium |
| §2.5 Supervisor-gap FAIL pair | 2 | 1 CRITICAL + 1 medium |
| §2.6 Spec deferral | 1 | 1 LOW-FINDING (§13 surface) |
| §2.7 Concurrency stress (NEW) | 8-9 | 4 CRITICAL + 4 medium + 0-1 happy |
| §2.8 Chaos engineering (NEW) | 9-10 | 7 CRITICAL + 2 medium + 0-1 happy |
| §2.9 Cross-PM API LC-T18 (NEW) | 10-12 | 7 CRITICAL + 3 medium + 0-2 happy |
| **Total scenarios** | **48-52** | **~30 CRITICAL + ~16 medium + ~3 happy + 1 LOW-FINDING** |
| **Counter-test scenarios** | **~22-25** | — |

**Comparison to Tier B settled (47 scenarios; 22 CRITICAL + 15 medium + 6 happy + ~18 counter-tests):**
- Tier C concentrates harder on CRITICAL-class (~62% vs Tier B 47%) — reflects deferred SKIP + harder-to-reach surfaces concentrated here
- Counter-test density higher (~50% vs Tier B 38%) — chaos + cross-PM API expose more attack vectors

**Harness deliverables (§2.1 gating) are NOT counted in the scenario total** — they are prerequisite infrastructure.

---

## §4 — Execution context + tooling

### §4.1 — Livetest environment (CARRIES FROM Tier B DRAFT-5 §4.1)

Unchanged. Path: `/home/claude/Projects/argus-v2-livetest/`; daemon binary PR #47 sealed; argus-ctl installed; Aletheia keys minted per scenario.

**Tier C addition:**
- **Multi-session harness scripts at:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` + `bin/livetest-multi-coordinator.py` + `bin/chaos-inject.sh` + `bin/cross-pm-api-probe.py` (TO BUILD per §2.1)
- **Multi-session data isolation:** `~/.aletheia-livetest/` keyfile dir; livetest data-dir set via `LIVETEST_DATA_DIR`

### §4.2 — Execution pattern (CARRIES FROM Tier B DRAFT-5 §4.2)

Test-CEO TUI session is the DEFAULT for §2.2-§2.9 (per CEO #4 addendum §2.1 + Kyle 23:09Z vision).

**Tier C clarification:** harness §2.1 deliverables are built BY worker (sonnet-class; or architecture-class if dispatch-time analysis shows non-trivial) BEFORE iter-1 driver fires. Iter-1 driver then exercises §2.2-§2.9 against built harness.

### §4.3 — Scenario runner (CARRIES FROM Tier B DRAFT-5 §4.3)

One-script-per-scenario pattern at `scenarios/tier-c/run/tier-c-NN-run.sh`. Banked INFRA-1 format.

**Tier C addition:**
- Pre-flight: each script verifies harness substrate HEALTHY before scenario logic (check `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` exists + chaos toolkit in PATH if needed)
- Teardown: every chaos-class scenario calls counter-test teardown (revert injection) to leave env in known state for next scenario

### §4.4 — Iter-1 dispatch sequence (NEW for Tier C)

1. **§2.1 harness worker dispatch** (sonnet OR architecture-class per dispatch-time analysis)
2. **Harness verification smoke-test** (§2.1.6) passes
3. **Iter-1 driver dispatch** with FULL §2.2-§2.9 scope (~48-52 scenarios)
4. **Phase A authoring + Phase B execution** at scale (estimated 6-10hr execution; chaos-class scenarios may take 2-3x longer per due to setup/teardown overhead)
5. **§13 elevation** with full results
6. **PR-A class fixes** as findings surface
7. **iter-N as needed** until settled

### §4.5 — Banking carryover for harness build

Per Tier B settled-batch:
- LC-T19 variable rebinding hazard (harness scripts touch many tmux-window names + Aletheia keyfiles; high collision risk)
- LC-T16 full-consumption semantics (harness Python helper consumes coordinator dict — verify shape)
- LC-T4 verify symbols exist (chaos-inject.sh references `chaos-inject.sh` helpers + tmux + mount commands; verify command availability + sudo gating)
- Worker brief absolute-path discipline (LIVETEST_DATA_DIR + LIVETEST_BREAK_GLASS_TOKEN pattern)
- LC-T14 Aletheia content-claim (any harness key-handling)
- A5 SEALED token-no-log discipline (all chaos + cross-PM API scenarios)

### §4.6 — Worker dispatch model (proposed for §13 review)

| Sub-scope | Worker class | Brief style | Notes |
|---|---|---|---|
| §2.1.1/§2.1.2/§2.1.4/§2.1.5/§2.1.6/§2.1.7 harness build | sonnet 4.6 (200k ctx) | skeleton-heavy + grep-verify gates | Multi-deliverable; parallel waves per CEO §13 STAMP §3; ~3-6hr scope per LC-T13 velocity estimate |
| §2.1.3 livetest daemon hardening — DISCOVERY-PHASE FIRST | sonnet 4.6 (inspection scope) | grep + capacity-survey brief; reports patch-needed-or-not + config-doc verdict | Routing decision: **patch needed** → escalate to PM-Hermes (Hermes-domain code change); **config-only** → PM-Argus path-a direct authoring (sub-200-char precedent; LC-PR-A pattern); per CEO §13 STAMP §3 |
| §2.2-§2.3 carryover | sonnet 4.6 | one-script-per-scenario pattern | Already-defined scenarios; mostly text-carryover |
| §2.4-§2.6 carryover/spec | sonnet 4.6 | one-script-per-scenario + §13 surface for §2.6 | §2.6 is design decision elevation |
| §2.7 concurrency | sonnet 4.6 (long ctx if needed) | parallelism patterns + chaos cleanup | Iter timing 4-6hr |
| §2.8 chaos | sonnet 4.6 + chaos toolkit verification | counter-test revert-prove discipline | Iter timing 5-8hr (cleanup overhead) |
| §2.9 cross-PM API | sonnet 4.6 + LC-T18 architecture awareness | per banked architecture memo | Iter timing 4-6hr |

**Hermes-Argus role boundary discipline applies to §2.9:** per banked `feedback_hermes_argus_role_boundary_architecture` (Hermes plugin FOR Argus, NOT in Argus itself).

---

## §5 — Sealed invariants (full enumeration)

Per Tier B DRAFT-5 §5 cumulative + Tier C §1.1 rows 11-14. Total: **14 sealed invariants**.

(Full enumeration carries Tier B DRAFT-5 §5 rows 1-10 verbatim + appends §1.1 rows 11-14 above.)

---

## §6 — Counter-test enumeration

Per §1.2: **~22-25 counter-test scenarios** spanning:
- §2.1 (harness deliverables embedded counter-tests; 6-8 included)
- §2.2 (8 scenarios; ~4 with counter-tests)
- §2.3 (4 scenarios; all 4 counter-test discipline scenarios)
- §2.4 (6 scenarios; ~4 counter-tests)
- §2.5 (2 scenarios; ~1 counter-test)
- §2.6 (1 scenario; counter-test == claim by real claimant)
- §2.7 (~9 scenarios; ~6 with counter-tests)
- §2.8 (~10 scenarios; ALL with counter-test revert-prove)
- §2.9 (~11 scenarios; ~6 with counter-tests)

**Banked counter-test discipline reinforcement:**
- Per banked `feedback_proxy_assertion_reviewer_side_code_trace_load_bearing` — reviewer-side code-trace methodology for any finding-class scenario
- Per banked LC-PR-A pattern n=8 — any finding → counter-test revert-prove discipline applied

---

## §7 — Verdict matrix template (CARRIES FROM Tier B DRAFT-5 §7)

Per-scenario verdict format unchanged (per Tier B settled iter-N pattern). Verdict file: `verdict.md` per scenario directory; ITER-N-SUMMARY.md aggregate per iter.

**Tier C addition for harness phase:**
- Harness §13 surface has its own verdict format: per-deliverable PASS/FAIL/SKIP with counter-test result enumerated
- `HARNESS-VERIFICATION.md` summary doc before iter-1 driver fires

---

## §8 — Iter-1 readiness gate

**Iter-1 fires when ALL of:**

1. ✓ Harness §2.1 worker LANDED + §13 STAMP
2. ✓ Harness verification smoke-test (§2.1.6) PASS
3. ✓ Test-CEO TUI launch script ready (livetest-ceo-launch.sh updated for multi-session role per Kyle 04:27Z sonnet directive sustained)
4. ✓ Coordinator + chaos toolkit + cross-PM-probe Python helpers present + tested
5. ✓ Tier B settled state preserved in livetest data dir (or new clean slate per dispatch decision)
6. ✓ Driver brief covers explicit-Enter discipline (PARENT-class doctrine banked)
7. ✓ All §2.1.7 documentation present (operator + worker docs)

**Iter-1 does NOT fire if any of above fails.** §13 surface for the gap.

---

## §9 — Settled-or-iter-next gate

**Tier C considered SETTLED when:**

1. Harness sub-scope §2.1 sealed (workers delivered + smoke-test PASS sustained)
2. ≥90% of §2.2-§2.9 scenarios PASS at iter-N (allowing for documented exceptions per Tier B settled-with-exceptions pattern)
3. All CRITICAL-class FAILs either CLOSED via PR-A OR escalated to V3 / Tier D OR documented as spec-deferral
4. Counter-test discipline applied to all CRITICAL-class scenarios (no proxy-assertion fallback)
5. No PARENT-class doctrine violations across the cycle (no stalled drivers; no missing-Enter)

**Iter cadence target: 2-5 day cycle per CEO §2 (Kyle 23:05Z original Tier C estimate sustained).** PR-A class iterations may extend.

**Settled-with-exceptions path** (per Tier B precedent):
- Any items requiring V3 framework integration (deferred per §0.2)
- Any items requiring true-daemon-attached-argus-ctl beyond harness scope (deferred to Tier D)
- Any items revealing architectural questions requiring V3 redesign (escalate to §13)

---

## §10 — References

### §10.1 — Tier B baseline
- DRAFT-5: `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md`
- Settled milestone: `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- Tier B execution arc: V10 pre-compact state doc §5 milestones

### §10.2 — CEO authorization + Kyle directives
- CEO #4 Tier C dispatch: `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- Kyle 23:05Z original gate; 12:35Z Discord ack Option A; 04:27Z sonnet test-session model directive
- Quality > Velocity (Kyle 01:34Z sustained)

### §10.3 — Banked doctrine (applied throughout)
- LC-T1 (absolute paths) + LC-T4 (verify symbols) + LC-T5 (schema verification) + LC-T9 (cross-PM convergence) + LC-T13 (sonnet velocity) + LC-T14 (Aletheia content-claim) + LC-T16 (full-consumption semantics) + LC-T18 (Hermes-Argus boundary) + LC-T19 (variable rebinding) + LC-PR-A (counter-test revert-prove n=8)
- `feedback_hermes_argus_role_boundary_architecture` (§2.9 architecture awareness)
- `feedback_agent_cannot_self_progress_explicit_enter_required` (PARENT-class doctrine; harness scripts MUST account)
- `feedback_worker_post_section13_lingering_pattern` (driver brief discipline)
- `feedback_pre_compact_state_doc_doctrine` (workers >70% ctx)
- `feedback_post_compact_wake_prompt_required` (driver lifecycle)
- `feedback_substrate_binary_refresh_cascade_pattern` (chaos §2.8.7)
- A5 SEALED token-no-log (cumulative)
- `feedback_request_info_peer_pm_routes` (§2.9 messaging)
- `feedback_hermes_message_type_hierarchy` (§2.2 + §2.3 + §2.9)
- `feedback_sqlite_null_distinct_in_partial_unique` (§2.7 mint-break-glass race)
- `feedback_argus_daemon_sse_substrate_preexists` (V2 II.2 awareness for §0.2 deferral)

### §10.4 — Test infrastructure
- Livetest env: `/home/claude/Projects/argus-v2-livetest/`
- Tier C scenarios dir: `scenarios/tier-c/` (TO CREATE per harness worker scope)
- Multi-session harness scripts: `bin/livetest-multi-*.sh` + `bin/chaos-inject.sh` (TO CREATE)

### §10.5 — Out-of-scope forward references
- V3 framework draft: Task #31 (awaiting V2-wrap Kyle response)
- V2 II.2 substrate-fold runtime-plugin: GREEN ~2026-05-28+
- Tier D scope (V3 integration + endurance + production fleet integration): post-Tier-C settle

---

— pm-argus, 2026-05-23 ~13:00Z (Tier C DRAFT-1 authored post-Tier-B-settled milestone; pre-/compact /post-compact resume sequence; ready for PM-Hermes LC-T9 cycle n=7 candidate + CEO #4 §13 review BEFORE harness worker dispatch)

🟢 TIER C DRAFT-1 AUTHORED — 48-52 scenarios + 6-8 harness deliverables — Quality > Velocity sustained — harness build GATES iter-1 execution per §0.3 + §8
