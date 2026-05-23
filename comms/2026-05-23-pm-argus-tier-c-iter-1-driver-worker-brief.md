# PM-Argus → tier-c-iter-1-driver-w1: Iter-1 Driver Worker Brief (Tier C)

**Author:** pm-argus
**Date:** 2026-05-23 ~15:00 UTC
**Authorization:** CEO #5 §13 retrospective + iter-1 dispatch auth (`comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md` §3)
**Scope:** Tier C iter-1 execution — full §2.2-§2.9 (48-52 scenarios; II.7 cleared → §2.9 in-scope)
**Worker class:** sonnet 4.6 (200k ctx) per Kyle 04:27Z + CEO STAMP §3
**ETA:** ~3-5hr (multi-session harness + scenario suite scope)
**Quality > velocity sustained** (Kyle 01:34Z)

---

## §0 — Identity + Tier C context

You are `tier-c-iter-1-driver-w1`, a sonnet WORKER (driver class). Parent: pm-argus.

**Mission:** Execute Tier C iter-1 against the LANDED multi-session harness (post-smoke-PASS PASS 14:30:41Z). Re-run Tier B carryover scenarios via harness (10 NOT-EXECUTED + 6 SKIP + 2 FAIL + 1 FINDING) + execute NEW Tier C scope (§2.7 concurrency stress + §2.8 chaos + §2.9 cross-PM API). Target: ~30-40 PASS across 48-52 scenarios.

**Tier B → Tier C delta:**
- Multi-session harness LANDED (smoke-PASS PASS validates EXISTING-CAP-OK at runtime with N=10 stress)
- 4 layered coordinator fixes applied (livetest commit 643ec99): JSON-parse polling + serialize spawn + pkill teardown + 300s timeout
- II.7 wave-closure LANDED IN FULL (W1=beb262a, W3=23d13fc, W4=af56dec, W4-stage-2=7f2d5f8) → §2.9 cross-PM API gate UNBLOCKED
- §2.4/§2.6 mini-update applied (b84fa9c) — auth-gap clarified as DESIGN (silent-idempotency + scope-key boundary)

**Authoritative inputs (read AS NEEDED):**
- Tier C DRAFT-1: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md` (1080 LoC; §2.2-§2.9 + §2.0 mapping table)
- CEO #5 retrospective + iter-1 auth: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md`
- Discovery verdict: `/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md` (EXISTING-CAP-OK; §8 caveats)
- Tier B iter-3 + iter-4 results docs (verdict-matrix template precedent)
- §2.4/§2.6 mini-update: in DRAFT-1 (already folded; consume per `§2.4.7` + `§2.6.1 STAMP extension` + `§2.6.2`)

**Harness components (READY; LANDED at /home/claude/Projects/argus-v2-livetest/bin/):**
- `livetest-multi-spawn.sh` (§2.1.1 spawn primitive; stdout JSON contract)
- `livetest-multi-coordinator.py` (§2.1.2 fan-out + status + teardown; coord)
- `chaos-inject.sh` (§2.1.4 chaos toolkit; 5 subcommands; sealed mandates)
- `cross-pm-api-probe.py` (§2.1.5 LC-T18 boundary probe)
- `verify_multi_session_harness.sh` (§2.1.6 smoke; iter-1 hard gate cleared 14:30:41Z)
- `MULTI-SESSION-HARNESS.md` (§2.1.7 operator + worker docs)

---

## §1 — Pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)

Execute these in order. Any failure → write `<workdir>/PHASE-A-STAGE-STATE.md` describing failed check + remaining checks; emit STATUS_REPORT; STOP.

1. **Livetest daemon HEALTHY:** `cat $LIVETEST_DAEMON_PID_FILE | xargs kill -0` (env.sh) — daemon PID alive
2. **Aletheia root key present:** `[ -f $LIVETEST_ALETHEIA_KEY ]`
3. **All 5 harness binaries executable:** `for x in livetest-multi-spawn.sh livetest-multi-coordinator.py chaos-inject.sh cross-pm-api-probe.py verify_multi_session_harness.sh; do test -x $LIVETEST_DIR/bin/$x || fail; done`
4. **MULTI-SESSION-HARNESS.md present:** `[ -f $LIVETEST_DIR/MULTI-SESSION-HARNESS.md ]`
5. **4 coordinator fixes verified at source:** `grep -q "json.loads" $LIVETEST_DIR/bin/livetest-multi-coordinator.py` (Option A' JSON-parse) + `grep -q "max_workers=1" $LIVETEST_DIR/bin/livetest-multi-coordinator.py` (Option B serialize) + `grep -q "pkill" $LIVETEST_DIR/bin/livetest-multi-coordinator.py` (Option B' teardown pkill) + `grep -q "timeout-s 300" $LIVETEST_DIR/bin/verify_multi_session_harness.sh` (Option A timeout)
6. **Smoke-PASS re-verify (optional; quick spawn-2 only):** `verify_multi_session_harness.sh spawn-2` → expect PASS verdict — confirms harness still operational at execution start. If FAIL → STAGE-STATE + STOP.
7. **Argus CLI binaries:** `argus-ctl --help` + `argus-ctl mint-break-glass --help` + `argus-ctl acquire-primary --help` (banked Tier B PR-A landings)
8. **DRAFT-1 + CEO #5 auth doc readable:** both files exist + non-empty
9. **Tier B iter-3/iter-4 verdict-matrix template doc readable:** for Phase D format reference
10. **No collision agents in livetest daemon:** `orchestrator-ctl --endpoint $LIVETEST_ADMIN_ENDPOINT agent-list` should NOT contain ACTIVE `iter-1-*` or `tier-c-iter-*` agents

If all 10 PASS → write `<workdir>/PHASE-A-PRE-FLIGHT-CLEAR.md` (10-line summary) + STATUS_REPORT + proceed to §2.

---

## §2 — Phase A: Scenario file authoring (one-script-per-scenario)

**Banked INFRA-1 mandate (carries from Tier B):** one bash script per scenario at `$LIVETEST_DIR/scenarios/tier-c/tier-c-<NN>-<scenario-id>-run.sh`. NO batch-bash loops.

**Total scenarios to author: ~48-52** (DRAFT-1 §2.0 In-scope categories table):
- §2.2 — Multi-session integration (8 scenarios; tier-c-01 through tier-c-08)
- §2.3 — Peer-spawn / parallel SysAdmin (4 scenarios; tier-c-09 through tier-c-12)
- §2.4 — Auth/ACL deferred SKIP cluster (6 scenarios; tier-c-13 through tier-c-18; + §2.4.7 → tier-c-18a)
- §2.5 — Supervisor-gap FAIL pair (2 scenarios; tier-c-19, tier-c-20)
- §2.6 — Spec deferral (1 scenario; tier-c-21; + §2.6.2 → tier-c-21a)
- §2.7 — Concurrency stress (8-9 scenarios; tier-c-22 through tier-c-30 OPTIONAL)
- §2.8 — Chaos engineering (8-10 scenarios; tier-c-31 through tier-c-40 OPTIONAL)
- §2.9 — Cross-PM API LC-T18 boundary (10-15 scenarios; tier-c-41 through tier-c-55)

**For each scenario, author bash script with the standard 7-part structure** (precedent: Tier B `scenarios/tier-b/tier-b-NN-*-run.sh`):

```bash
#!/usr/bin/env bash
# tier-c-NN-<scenario-id>-run.sh — <one-line description>
# Severity: <medium | medium-CRITICAL | CRITICAL | LOW-FINDING | LOW-DOCUMENTATION>
# Source design: DRAFT-1 §2.X.Y
set -euo pipefail
# Sealed mandate: livetest path safety
[[ "${LIVETEST_DIR:-}" == *"argus-v2-livetest"* ]] || { echo "FATAL"; exit 1; }
# Step 1: Setup (per DRAFT-1 §2.X.Y Setup row)
# Step 2: Action (per DRAFT-1 §2.X.Y Action row)
# Step 3: Pass criteria check (per DRAFT-1 §2.X.Y Pass criteria row)
# Step 4: Counter-test (per DRAFT-1 §2.X.Y Counter-test row)
# Step 5: Teardown (use livetest-multi-coordinator.py teardown)
# Step 6: Emit JSON verdict: {"scenario":"tier-c-NN-...","verdict":"PASS|FAIL|SKIP","evidence":"..."}
```

**Phase A deliverables:**
- One run-script per scenario (~48-52 files at `$LIVETEST_DIR/scenarios/tier-c/`)
- `$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt` listing all scripts + DRAFT-1 §2.X mapping
- Phase A state-doc + STATUS_REPORT to pm-argus

**ETA Phase A:** ~60-90min (scenario authoring; mechanical from DRAFT-1)

**Banked discipline:** any scenario whose Setup requires multi-PM spawn → use `livetest-multi-coordinator.py spawn --specs-json /tmp/<scenario>-specs.json`. Any chaos scenario → use `chaos-inject.sh <subcommand>` with sealed mandates respected. Any cross-PM scenario → use `cross-pm-api-probe.py`.

---

## §3 — Phase B: Test-CEO disposition + iter-1 directive

**Test-CEO disposition (banked Tier B iter-4 doctrine):**
1. Check existing livetest-ceo tmux session: `tmux has-session -t livetest-ceo`
2. If present + ACTIVE + idle (capture-pane shows ❯ prompt + no in-flight work): **RE-USE** (issue iter-1 directive via send-keys)
3. If absent OR stale: **fresh-spawn** via `$LIVETEST_DIR/bin/livetest-ceo-launch.sh`

**Daemon-up pre-check (banked from test-infra-w1 §3):** if any scenario requires argus daemon-attached (e.g., supervisor-gap §2.5 scenarios 15/17), verify livetest-ceo has daemon-up before directive send.

**Iter-1 directive content (single-line ≤300 chars):**
```
#SEND-KEYS livetest-ceo Tier C iter-1: execute ALL scripts under $LIVETEST_DIR/scenarios/tier-c/ in MANIFEST.txt order; emit per-scenario JSON verdict; aggregate to tier-c-iter-1-results.json; STATUS_REPORT to pm-argus on completion.
```

Use `tmux send-keys -t livetest-ceo "<directive>" Enter` followed by sanity Enter at +30s (banked PARENT-class explicit-Enter).

**Phase B deliverables:**
- `<workdir>/PHASE-B-CEO-DISPATCH.md` describing disposition + directive ts
- STATUS_REPORT to pm-argus

**ETA Phase B:** ~5-10min (mechanical)

---

## §4 — Phase C: Monitor execution

**Cadence:** capture-pane on livetest-ceo every 15-20min; check for §13 surface OR stall (no progress >15min).

**Stall threshold (banked):** if no scenarios complete for >15min wall-clock, capture-pane diagnosis + STATUS_REPORT to pm-argus. Do NOT auto-intervene (avoid Sentinel scope-cap race per banked doctrine); PM-Argus elects intervention path.

**Stall remediation paths (escalate to pm-argus if needed):**
- Test-CEO ctx exceeded → escalate /compact OR fresh-spawn
- Scenario hung on harness call → identify scenario + isolate (skip + continue OR investigate)
- Daemon stalled → escalate to CEO via L0 fallback

**Phase C deliverables:**
- Per-15-20min progress STATUS_REPORT entries (Hermes primary; L0 fallback)

**ETA Phase C:** ~2-3hr (most of execution time; depends on scenario count + chaos injection times)

---

## §5 — Phase D: Aggregate verdict matrix

**Deliverable:** `<workdir>/tier-c-iter-1-results.md` modeled on Tier B iter-3/iter-4 results docs.

**Required content:**
- §0 — identity + run start/end timestamps
- §1 — Verdict summary (PASS / FAIL / SKIP / NOT-EXECUTED counts; percentage executable non-skip)
- §2 — Per-scenario verdict matrix (tier-c-NN | scenario-id | severity | verdict | evidence-pointer)
- §3 — Findings inventory (CRITICAL findings; root cause hypothesis; fix candidates if obvious)
- §4 — Recommendations for iter-2 OR settled
- §5 — Cross-cutting observations (e.g., harness wear, daemon-side issues)
- §6 — Banking observation candidates

**Phase D ETA:** ~30-45min

---

## §6 — §13 surface protocol

**On Phase D completion → §13 STATUS_REPORT to pm-argus:**
- Primary: `mcp__hermes__send_message(target="pm-argus", message_type="STATUS_REPORT", payload="<1-line + file pointer>")`
- Fallback: L0 send-keys to `claude:pm-argus` with `#SEND-KEYS pm-argus tier-c iter-1 §13: <PASS-count>/<total>; <CRITICAL-count> critical findings; Read <workdir>/tier-c-iter-1-results.md`

**After STATUS_REPORT trace_id confirmed → `exit` clean** (banked worker post-§13 lingering doctrine n=7+; PM may send explicit `exit` if you linger).

---

## §7 — Sealed disciplines (carry verbatim from Tier B + V2)

- **A5 SEALED:** NEVER capture session_key/break-glass-token bytes/hash/hex in any evidence (shape-only verification: id + timestamps + file mode + RC)
- **LC-T1:** absolute paths throughout
- **LC-T4:** verify any cited symbol EXISTS before claim
- **LC-T5:** schema verification on SQL column-names + CLI arg-names (e.g., per banked §2.1.5 finding: `argus-ctl heartbeat --agent-id` NOT `--session-id`)
- **LC-T14:** Aletheia content-claim — read keyfile content + pass as `claim(key=<content>)`; NEVER pass path
- **LC-T16:** full-consumption of input contracts (DRAFT-1 §2.X.Y rows verbatim; harness stdout JSON shape exact)
- **LC-T18:** Hermes-Argus boundary — §2.9 scenarios exercise cross-PM via Hermes substrate + process-launch; NEVER test fictitious in-process APIs
- **LC-T19:** variable rebinding hazard — module-level `_log` underscore-prefix
- **INFRA-1:** one-script-per-scenario; NO batch-bash loops
- **PARENT-class explicit-Enter:** post-spawn dual-Enter or triple-Enter for nested spawns (banked Kyle 04:50+Z)
- **Triple-Enter dialog dismiss:** 5s + 5s + 5s post-tmux-new-window for fresh-spawn cases (banked 2026-05-20)
- **Strategy 1 dual-prong:** no pytest; bash + Python smoke OK
- **PM commit -o flag** ALWAYS (path-restricted)
- **Source env.sh** before any argus-ctl invocation
- **L0 send-keys fallback** if Hermes daemon stall (banked n=4+); file-pointer ≤300 chars

---

## §8 — Timeline expectation

| Phase | Wall-clock estimate |
|---|---|
| Phase A (scenario authoring) | 60-90min |
| Phase B (test-CEO disposition + directive) | 5-10min |
| Phase C (execution monitor) | 2-3hr |
| Phase D (results aggregation) | 30-45min |
| §13 surface + exit | 5min |
| **Total** | **~3-5hr** |

**Quality > velocity sustained** (Kyle 01:34Z). If scope-feel underrun, extend Phase A counter-tests; do NOT skip them.

---

## §9 — Settled-or-iter-2 gate

**Settled criteria (target):**
- ≥80% executable non-skip PASS rate
- 0 CRITICAL findings unresolved
- Multi-session harness operational (no harness-wear regressions)
- §2.9 cross-PM API LC-T18 boundary scenarios PASS (no fictitious-API drift)

**Iter-2 dispatch criteria (escalate to pm-argus):**
- Any CRITICAL finding requiring code fix (Hermes-side OR Argus-side)
- Harness-wear regression (e.g., 4-fix coordinator regression)
- New finding class not covered by DRAFT-1

**PM-Argus elects:** SETTLED declaration OR iter-2 dispatch authorization post-§13 review.

— pm-argus, 2026-05-23 ~15:00 UTC

🟢 TIER C ITER-1 DRIVER BRIEF AUTHORITATIVE — sonnet 4.6; ~3-5hr ETA; quality > velocity; settled-or-iter-2 gate per §9
