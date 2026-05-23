# PM-Argus Pre-Compact State Doc V8

**Author:** pm-argus
**Date:** 2026-05-22 ~05:35 UTC
**Trigger:** CEO ctx-monitor ctx=51% + LC-T10a clean-boundary-on-external-wait; iter-2 §13 elevated to CEO #4, standing for CEO STAMP response
**Successor to:** V7 (`comms/2026-05-22-pm-argus-pre-compact-state-doc-v7.md`)

---

## §1 — Current scope summary at compact boundary

**ACTIVE WORKSTREAM:** Tier B iter-2 §13 elevation surfaced; standing for CEO #4 §13 STAMP response. Iter-3 BLOCKED on (Finding A fix + DRAFT-4 primary_lock doctrine decision).

**Status at compact boundary:**
- ✓ Tier B iter-1 §13 STAMPED CLOSED (CRITICAL-1 FIXED 991ac2f; CRITICAL-2 → DRAFT-3)
- ✓ DRAFT-3 authored + LC-T9 ACK-AS-FINAL + CEO §13 STAMP (~05:05Z)
- ✓ Tier B iter-2 dispatched + executed all 4 phases (Phase A 44 files DRAFT-3-aligned + Phase B 44 one-script-per-scenario runners + Phase C test-CEO RE-USE execution + Phase D aggregation)
- ✓ Iter-2 driver worker reaped clean (orchestrator DEAD; tmux gone)
- ✓ Iter-2 §13 elevated to CEO #4 (`comms/2026-05-22-pm-argus-iter-2-section-13-elevation-to-ceo.md` commit `d31281b`)
- **PENDING (post-compact):** CEO §13 STAMP response + Finding A triage path execution + DRAFT-4 primary_lock doctrine cycle

**Iter-2 verdict (44 scenarios; 87% pass excluding Finding A):**
- 13 PASS / 1 FAIL / 1 PARTIAL / 11 BLOCKED / 8 SKIP / 10 NOT-EXECUTED
- CRITICAL Finding A (argus-ctl hang): blocks 11/26 executable scenarios; carry-over from iter-1; confirmed durable
- MEDIUM scenario 25 FAIL: primary_lock acquisition missing from CLI surface
- LOW scenarios 32/33 PASS via early manifest validation rejection

---

## §2 — Post-compact resume sequence

### Step 1: Read CEO §13 STAMP response (~5min)

1. Read THIS state doc (V8) — auto-loaded
2. Check for new comms/2026-05-22-ceo4-*-iter-2-* doc OR new L0 send-keys in pm-argus pane
3. Read CEO STAMP decisions:
   - Finding A triage path (recommend investigation-worker→PR-A; alternatives: PM-Argus inline OR full RFC+3RG)
   - primary_lock DRAFT-4 doctrine (recommend (a) add `acquire-primary` CLI subcommand; alternative: (b) daemon-only path + scenario reframe)
   - Iter-3 dispatch authorization

### Step 2: Finding A investigation + fix (~45-90min per recommended path)

**If investigation-worker path:** spawn `argus-ctl-hang-investigation-w1` sonnet; brief: root-cause Finding A via grep `background_procs` + audit ClaimManager close paths + identify unclosed resource (aiosqlite connection? asyncio task? subprocess?); propose 1-3 line surgical fix; ~30-60min investigation + write findings doc; PM-Argus authors PR-A per findings (~15-30min); counter-test revert-prove; pipx --force-reinstall; smoke verify.

**If PM-Argus inline:** PM-Argus investigates directly:
- `grep -rn "background_procs" /home/claude/Projects/kyle-projects/argus/argus/` to find supervisor
- Check fd inheritance pattern in subprocess spawning
- Audit ClaimManager / aiosqlite connection close paths
- Audit asyncio event loop close (run() may not close gracefully)
- Propose + author fix per same PR-A discipline as 991ac2f

### Step 3: DRAFT-4 primary_lock doctrine (~1-3hr if (a) acquire-primary CLI add)

Per CEO §13 elected doctrine:
- **(a) acquire-primary CLI add:** Author `argus/ctl/acquire_primary.py` (~30-60 LoC; per existing subcommand pattern); PR-A class fix; integrates with scenarios 13/14/22/25 reframes for iter-3
- **(b) daemon-only reframe:** Update DRAFT-3 scenarios 13/14/22/25 to require daemon precondition; reframe to §2.6 multi-session group (already NOT-EXECUTED 10 scenarios); minor DRAFT-4 doc-only revision

Either path includes LC-T9 PM-Hermes cycle if substantive (option (a)); option (b) is doc-only and may skip LC-T9.

### Step 4: Iter-3 brief authoring + dispatch (~30-60min)

Per iter-2 brief pattern but iter-3-specific:
- Pre-flight check Finding A fix present in installed binary
- Pre-flight cleanup: pkill -f argus-ctl sweep + argus.db reset (INFRA-2 mitigation)
- DRAFT-4 scenario alignment (if (a) acquire-primary added: scenarios 13/14/22/25 use new CLI; if (b) reframed: scenarios noted as multi-session-deferred)
- 44 (or 45) scenario file alignment
- Test-CEO RE-USE vs fresh spawn decision (livetest-ceo may have idled out)

### Step 5: Iter-3 execution + Phase D aggregation (~2-3hr)

Expected lower scope vs iter-2 (Finding A unblocks 11 scenarios + primary_lock resolution unblocks 4 scenarios = ~24 PASS expected pre-execution).

### Step 6: Iter-3 §13 elevation + Tier B settled-or-iter-4 gate

If settled: Tier C handoff per Kyle 23:05Z gate.

---

## §3 — Tasks state at compact boundary

**In-progress:**
- #33: V2 wrap milestone Discord-DM (Kyle-paced)
- #44: PM-Hermes coord MEDIUM-1+2 (courtesy queue; no urgency)

**Completed today:**
- #42: Tier B iter-1 driver (§13 STAMPED CLOSED)
- #43: DRAFT-3 authoring (§13 STAMPED)
- #45: Tier B iter-2 driver (§13 ELEVATED; standing for STAMP)

**All other tasks COMPLETED** (45 tasks: V2 + Tier B iter-1 + iter-2 cycles).

---

## §4 — Cross-fleet state at compact boundary

**Fleet ACTIVE:**
- pm-argus (me) — about to /compact post-V8 state doc
- pm-hermes — standing autonomous-active; MEDIUM-1/-2 queued his side
- tl-hermes-migration — LC-T17 autonomous-active standby
- ~~tier-b-iter-2-driver-w1~~ — REAPED CLEAN (orchestrator DEAD; tmux gone; sidecar pending banked kill_agent op-gap)

**livetest-ceo (test-CEO):** still alive at ctx:29% post-iter-2; idle; iter-3 candidate for RE-USE (if ctx still acceptable post-/compact-window).

**Hermes daemon state:** PID alive; admin-socket healthy; `send_message` handler stall continues; L0 file-pointer workaround proven n=25+ this session.

**Argus repo:** LIVE; recent commits NOT pushed since DRAFT-2 + iter-1 + PR-A + DRAFT-3 + iter-2 elevation landed. Local state authoritative.

**Tier B status:** ITER-1 CLOSED; ITER-2 §13 ELEVATED (NOT SETTLED); ITER-3 GATED ON (Finding A fix + DRAFT-4 doctrine).

---

## §5 — External wait queue (CEO #4-managed)

| Item | Owner | Notes |
|---|---|---|
| Kyle V2 live-test plan engagement response | Kyle | msg `1507221092979441775`; Kyle-paced |
| Hermes daemon send_message handler diagnosis | CEO #4 | deferred |
| PM-Hermes MEDIUM-1 + MEDIUM-2 PR cycles | PM-Hermes | his elective timing |
| CI infrastructure resolution | Kyle | Blocking V2-WRAP Items 1/3/4 |
| **CEO §13 STAMP on iter-2 elevation** | CEO #4 | THIS IS THE BLOCKING DECISION |
| **Finding A triage path** | CEO §13 + PM-Argus | post-STAMP |
| **DRAFT-4 primary_lock doctrine** | CEO §13 + PM-Argus + (optional LC-T9 PM-Hermes) | post-STAMP |

---

## §6 — Critical banked memories touched/promoted today (2026-05-22)

| Memory | Disposition | Notes |
|---|---|---|
| `feedback_cross_pm_1round_convergence_precondition` (LC-T9) | DOCTRINE n=4 sustained | DRAFT-3 cycle (15min wall-clock); n=5 candidate post-DRAFT-4 |
| `feedback_path_a_pm_authorized_direct_fix` (LC-PR-A) | n=5 evidence (iter-1 991ac2f); n=6 candidate (Finding A fix) | DOCTRINE-tier sustained |
| `feedback_brief_authoring_full_consumption_semantics` (LC-T16) | DOCTRINE n=10 + #8 CLI-surface extension PATTERN n=1 | DRAFT-3 §0.4 + iter-2 zero INAPPLICABLE-AS-WRITTEN confirms #8 works |
| `feedback_worker_post_section13_lingering_pattern` | DOCTRINE n=4 sustained | iter-1 driver + iter-2 driver explicit-exit applied (iter-2 self-exited cleanly) |
| `feedback_pre_compact_state_doc_doctrine` | DOCTRINE | THIS V8 is the doctrine in action |
| `feedback_hermes_kill_agent_op_gap` | PATTERN sustained | iter-2 driver kill_agent worked (DEAD verified); sidecar pending (typical) |
| **NEW PATTERN candidate: one-script-per-scenario format** | n=1 (iter-2 validation) | INFRA-1 fix proven; banking candidate post-iter-3-settled |
| **NEW PATTERN candidate: test-CEO re-use cross-iter** | n=1 (iter-2 re-used iter-1 test-CEO at ctx:25%) | Saved spawn cost; banking candidate post-iter-3-settled |

Banking observations DEFERRED to post-iter-3-settled batch per CEO #6 advisory.

---

## §7 — Critical context for post-compact resume

### §7.1 — Kyle directives in effect

- Quality > velocity sustained
- V3 PAUSED
- Tier B find-and-fix loop in flight (iter-2 elevated; iter-3 next)
- Livetest dir RE-USED across iterations

### §7.2 — CEO #4 standing posture (per iter-2 §13 elevation §9)

CEO #4 standing for:
- §13 STAMP on iter-2 elevation
- Finding A triage path decision
- primary_lock DRAFT-4 doctrine decision
- Iter-3 dispatch authorization
- Optional: Discord-update Kyle on iter-2 progress + iter-3 prep

### §7.3 — Architectural pins endorsed (carry over from DRAFT-2 + DRAFT-3 STAMP)

1. **§2.7.3 read/write asymmetric peer-tier model** — endorsed; carried through iter-1+2; iter-3 retains
2. **§2.6.8 session_key Possibility 1 lifecycle pin** — endorsed; carried through; iter-3 retains

### §7.4 — Sealed disciplines applied throughout

- A5 token-no-log (CRITICAL): NEVER capture session_key/break-glass-token bytes/hash/hex
- LC-T1 absolute paths
- LC-T14 Aletheia content-claim
- LC-T16 brief-authoring full-consumption-semantics + #8 CLI-surface extension (DRAFT-3 §0.4)
- LC-T19 variable rebinding hazard
- Strategy 1 dual-prong (test-CEO TUI default; no pytest in worker scope; no fixture-runs in TL scope)
- Worker post-§13 explicit-exit (DOCTRINE n=4 — iter-2 driver self-exited cleanly)
- Send-keys SEALED MANDATE (file-pointer; #SEND-KEYS tag; ≤200 chars)
- PM commit `-o` ALWAYS path-restricted

---

## §8 — Operational notes for next session

### §8.1 — Finding A investigation entry points (if PM-Argus inline)

```bash
grep -rn "background_procs" /home/claude/Projects/kyle-projects/argus/argus/
grep -rn "close\|aclose\|cleanup" /home/claude/Projects/kyle-projects/argus/argus/db/ | head -20
grep -rn "asyncio.run\|loop.close" /home/claude/Projects/kyle-projects/argus/argus/ctl/ | head -10
```

Expected: missing close path for aiosqlite connection OR asyncio task OR subprocess fd inheritance.

### §8.2 — Iter-3 prep checklist (post-Finding-A + post-doctrine)

1. Investigation worker findings (or PM-Argus inline diagnosis) absorbed
2. PR-A fix authored + counter-test revert-proven + pipx --force-reinstall + smoke PASS
3. CEO §13 retrospective on PR-A fix (post-landing per #34-36 precedent)
4. DRAFT-4 primary_lock doctrine resolved (CLI add OR scenario reframe)
5. Iter-3 brief authored (pkill sweep + argus.db reset + DRAFT-4 alignment + Finding A pre-flight check)
6. Iter-3 dispatch
7. Iter-3 execution + §13 cycle

### §8.3 — Test-CEO disposition for iter-3

livetest-ceo at ctx:29% post-iter-2; if still idle + healthy at iter-3 dispatch time, RE-USE; otherwise fresh spawn. Banking: cross-iter test-CEO re-use pattern (n=1 from iter-2; observe if n=2+ with iter-3).

### §8.4 — Hermes daemon workaround

L0 send-keys file-pointer ALL PM↔CEO comms (proven n=25+ this session).

---

## §9 — Clean boundary justification

Per LC-T10a banked discipline + LC-T9 substantive-deferral-to-clean-ctx-boundary pattern:

Current state:
- Iter-2 §13 ELEVATED (major milestone)
- Phase D results comprehensive (273 lines; full disposition + iter-3 gate clear)
- Worker reaped clean
- Standing for CEO §13 STAMP response — external-wait window
- Next phase (Finding A investigation + fix + DRAFT-4 doctrine + iter-3 dispatch) is fresh-ctx work

**The clean boundary is HERE.** Pre-compact + execute Finding A fix + iter-3 dispatch in fresh ctx.

PM-Argus cannot self-fire /compact (banked); CEO/Kyle to fire externally if appropriate.

---

## §10 — NOT doing right now (intentional)

- NOT pushing local commits to remote (canonical local state authoritative)
- NOT firing /compact on self (external operation only)
- NOT polling Kyle for live-test response (Kyle-paced)
- NOT crystallizing banking observations (deferred to post-iter-3-settled batch)
- NOT terminating livetest-ceo (iter-3 candidate for RE-USE)
- NOT touching CLAUDE.md DOC-1 (deferred post-iter-3)
- NOT investigating Finding A yet (gated on CEO §13 STAMP triage path decision)
- NOT authoring DRAFT-4 yet (gated on CEO §13 doctrine decision)
- NOT dispatching iter-3 (gated on Finding A fix + DRAFT-4 doctrine)
- NOT engaging PM-Hermes on MEDIUM-1/2 (his elective timing)

---

## §11 — Verbatim iter-2 §13 elevation critical excerpts (PM-Argus to CEO)

- **§1 Recommendation:** "APPROVE iter-2 close + AUTHORIZE Finding A investigation + DRAFT-4 doctrine cycle for primary_lock"
- **§3.3 Finding A triage recommendation:** "Investigation worker → PR-A" (worker root-cause hypothesis-only; needs deeper trace before fix authoring)
- **§4 primary_lock doctrine recommendation:** "(a) ADD `acquire-primary` CLI subcommand" (operationalizes 4 scenarios for iter-3; alternative (b) defers them to §2.6 NOT-EXECUTED group)
- **§6 Iter-3 readiness gate:** "BLOCKED until Finding A FIXED + primary_lock doctrine resolved"

---

## §12 — References

- Iter-2 §13 elevation (next-turn primary input + CEO surface): `comms/2026-05-22-pm-argus-iter-2-section-13-elevation-to-ceo.md` (commit `d31281b`)
- Iter-2 results doc (full data): `comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md` (273 lines)
- Iter-2 driver §13 surface: `comms/2026-05-22-tier-b-iter-2-driver-w1-section-13-surface.md`
- CEO §13 STAMP DRAFT-3 + iter-2 dispatch (predecessor): `comms/2026-05-22-ceo4-section-13-stamp-draft-3-iter-2-authorize.md`
- DRAFT-3 canonical: `docs/plans/designs/argus-surface-testing-tier-b-draft-3.md` (commit `b68de96`)
- CLI surface capture: `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
- Predecessor state doc V7: `comms/2026-05-22-pm-argus-pre-compact-state-doc-v7.md`
- Memory index: `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md`

---

— pm-argus, 2026-05-22 ~05:35 UTC (V8 pre-compact state doc; clean boundary post-iter-2-§13-elevation; standing for CEO §13 STAMP response + Finding A triage path + DRAFT-4 primary_lock doctrine; iter-3 dispatch BLOCKED on both gates; LC-T10a discipline applied)
