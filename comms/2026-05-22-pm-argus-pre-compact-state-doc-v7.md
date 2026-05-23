# PM-Argus Pre-Compact State Doc V7

**Author:** pm-argus
**Date:** 2026-05-22 ~04:40 UTC
**Trigger:** Iter-1 §13 STAMPED CLOSED + DRAFT-3 base initialized; clean boundary before ~3-6hr DRAFT-3 substantive authoring
**Successor to:** V6 (`comms/2026-05-22-pm-argus-pre-compact-state-doc-v6.md`)

---

## §1 — Current scope summary at compact boundary

**ACTIVE WORKSTREAM:** Tier B iter-2 prep — DRAFT-3 authoring with #8 CLI-surface-verification pre-flight discipline (Task #43 in flight)

**Status at compact boundary:**
- ✓ Tier B iter-1 §13 STAMPED CLOSED by CEO #4 2026-05-22 ~04:30Z (`comms/2026-05-22-ceo4-section-13-stamp-iter-1-close-draft-3-authorize.md`)
- ✓ CRITICAL-1 (argus-ctl get_db prime) FIXED 991ac2f + §13 retrospective APPROVE
- ✓ Iter-1 driver worker reaped clean (tmux + orchestrator DEAD + sidecar gone)
- ✓ env.sh ARGUS_DATA_DIR permanent (already on disk; no git for argus-v2-livetest)
- ✓ LAUNCH-FLOW.md updated with ARGUS_DATA_DIR pre-flight expectation (banked from MEDIUM-3)
- ✓ PM-Hermes cross-PM coord landed + ACK received (MEDIUM-1 + MEDIUM-2 his side; tasks #34/#35 filed)
- ✓ Pre-flight #8 CLI surface capture for all 8 subcommands at `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
- ✓ DRAFT-3 base initialized from DRAFT-2 at `docs/plans/designs/argus-surface-testing-tier-b-draft-3.md` (981 lines copied; substantive revisions pending)
- ✓ New tasks #43 (DRAFT-3 authoring) + #44 (PM-Hermes coord tracking) created
- ✓ Task #42 (iter-1) COMPLETED

**PENDING (post-compact):** DRAFT-3 substantive revisions per #8 pre-flight + LC-T9 cycle with PM-Hermes + DRAFT-3 §13 elevation.

---

## §2 — Post-compact resume sequence

### Step 1: Read inputs (~5min)

1. Read THIS state doc (V7) — auto-loaded
2. Read CEO §13 STAMP: `comms/2026-05-22-ceo4-section-13-stamp-iter-1-close-draft-3-authorize.md`
3. Read iter-1 results: `comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md` (276 lines; key findings + recommendations §7)
4. Read CLI surface capture: `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` (verified surface for 8 subcommands)
5. Read DRAFT-2 (for diff baseline): `docs/plans/designs/argus-surface-testing-tier-b-draft-2.md` (981 lines)
6. Read DRAFT-3 base: `docs/plans/designs/argus-surface-testing-tier-b-draft-3.md` (981 lines; identical to DRAFT-2 currently)

### Step 2: DRAFT-3 substantive revisions (~3-6hr)

Per CEO §13 STAMP §2:
- **~25 scenarios need revision** (INAPPLICABLE-AS-WRITTEN + adjacent reject-path variants)
- **~20 scenarios are PASS or blocked-by-infrastructure** (preserve as-is, but verify each against captured surface)

**Specific known revisions:**
- §2.1.4 tier-b-04 (CLI/claim-session/wrong-scope-reject) — INAPPLICABLE; no `--scope` flag; reframe as Aletheia-key-level scope-isolation test OR delete
- §2.1.7 tier-b-07 (CLI/release-session/release-by-non-claimant-reject) — INAPPLICABLE; release-session has no `--agent-id`; reframe as test of $USER context shift OR delete
- §2.4.2 tier-b-27 (AUTH/cross-scope-reject-multi) — INAPPLICABLE; same cluster as tier-b-04; reframe via Aletheia key identity OR delete
- §2.5.2 tier-b-31 (CONTENTION/daemon-restart-with-active-claims) — INAPPLICABLE; no Argus daemon process (CLI-only architecture; state via SQLite WAL); re-frame as "concurrent argus-ctl invocations across SQLite WAL boundaries" OR delete per CEO §2 + worker §7.6
- Audit ALL §2.1-§2.5 scenarios against captured surface; correct flag names where DRAFT-2 used non-existent flags (`--session-id`, `--admin-agent-id`, `--reason`, `--break-glass-token` → actual: `--by-agent-id`, `--token`)

**Re-framing patterns:**
- DRAFT-2 used "per-session-id targeting" mental model → DRAFT-3 uses "caller-scoped via Aletheia key identity + tmux session name positional"
- DRAFT-2 admin operations had `--admin-agent-id` + `--reason` → DRAFT-3 uses `--by-agent-id` + optional `--token` (or getpass prompt)

**Pre-flight discipline #8 documentation (add to §4 execution context):**
- Mandate: before scenario authoring, run `argus-ctl <sub> --help` for ALL subcommands
- Capture surface to comms/<date>-cli-surface-pre-flight-capture.txt
- Cross-reference every scenario's command invocation against captured surface
- LC-T16 extension: full-consumption-semantics applied to subcommand surface (NOT just inline TOML/dataclass/dict)

### Step 3: §0.2 OUT-OF-SCOPE expansion

Per CEO §2 "Re-framing scope" — expected DRAFT-3 scope: ~50-60% of DRAFT-2's 45 scenarios revised. Document explicitly in §0.2 what was deleted vs revised vs preserved.

### Step 4: §5 sealed invariants update

Add new rows to §5:
- "CLI surface verified via `--help` capture pre-flight (#8 discipline)" — pre-condition for DRAFT-N+1
- "argus-ctl is caller-scoped CLI; no `--scope` flag; per-CEO partition via Aletheia entry_scope at journal layer not CLI flag"
- "Admin ops use `--by-agent-id` + optional `--token` (else getpass); no `--admin-agent-id` or `--reason`"
- "No Argus daemon process; CLI-only architecture; state via SQLite WAL; 'daemon restart' is meaningless terminology"

### Step 5: §6 counter-test re-validation

DRAFT-2 had 18 counter-tests. Validate each against captured surface:
- tier-b-04 cluster counter-tests (cross-scope WRITE reject) — INAPPLICABLE; re-frame or delete
- tier-b-31 daemon-restart counter-test (post-restart key replay → L0 REJECT) — re-frame for SQLite WAL scenario OR retain as DAEMON-restart-via-livetest-daemon-not-Argus
- All other counter-tests verify against actual surface

### Step 6: §7 LC-T9 cross-PM surface to PM-Hermes

Per banked LC-T9 1-round convergence DOCTRINE n=3 — DRAFT-3 cycle expected:
- PM-Argus authors DRAFT-3-A → L0 file-pointer to PM-Hermes
- PM-Hermes substantive review (~3-6hr clean ctx window; could be partial-ACK + substantive split per LC-T9 iteration-variant)
- ACK-AS-FINAL within ~24hr ceiling

PM-Hermes is currently standing for DRAFT-3-A surface (his last L0 ACK explicitly says: "Standing for DRAFT-3-A LC-T9 surface").

### Step 7: §8 §13 elevation to CEO

Post-LC-T9 convergence, PM-Argus authors §13 elevation similar to iter-1 §13 elevation pattern. CEO #4 standing for DRAFT-3 §13 STAMP.

### Step 8: Iter-2 dispatch post-§13-STAMP

Per CEO §1 forward path:
- DRAFT-3 §13 STAMPED → author iter-2 driver brief
- Spawn iter-2-driver-w1 sonnet
- One-script-per-scenario bash redesign per INFRA-1
- Execute iter-2 → results → §13 elevation → settled-or-iter-3 decision

---

## §3 — Tasks state at compact boundary

**In-progress:**
- #33: V2 wrap milestone Discord-DM (~24hr+; Kyle-paced)
- #43: DRAFT-3 authoring with #8 pre-flight (in_progress; PM-Argus owns; CLI surface captured; base init'd)
- #44: PM-Hermes coord MEDIUM-1+2 (in_progress; courtesy surface; no urgency; tasks at PM-Hermes side)

**All other tasks COMPLETED** (42 tasks: full V2 + iter-1).

---

## §4 — Cross-fleet state at compact boundary

**Fleet ACTIVE:**
- pm-argus (me) — about to /compact post-V7 state doc
- pm-hermes — standing for DRAFT-3-A LC-T9 surface; MEDIUM-1/-2 tasks queued his side
- tl-hermes-migration — LC-T17 autonomous-active standby
- ~~tier-b-iter-1-driver-w1~~ — REAPED CLEAN (DEAD; sidecar gone; tmux window terminated)

**livetest-ceo (test-CEO):** still alive at ctx:23%; idle-after-current-cycle; iter-2 disposition TBD (re-use or fresh spawn per livetest daemon restart policy per CEO §13 STAMP §7.7).

**Hermes daemon state:** PID alive; admin-socket healthy; `send_message` handler still stalled (banked); L0 file-pointer workaround proven n=20+ this session.

**Argus repo:** LIVE; recent commits NOT pushed since DRAFT-2 + iter-1 + PR-A landed (64c5adc, 8f40c71, 7f467aa, fdc85f6, 991ac2f). Local state authoritative.

**V2 status:** STRUCTURALLY COMPLETE. **Tier B status:** ITER-1 CLOSED; ITER-2 GATED ON DRAFT-3.

---

## §5 — External wait queue (CEO #4-managed)

| Item | Owner | Notes |
|---|---|---|
| Kyle V2 live-test plan engagement response | Kyle | msg `1507221092979441775`; Kyle-paced |
| Hermes daemon send_message handler diagnosis | CEO #4 | deferred |
| PM-Hermes MEDIUM-1 + MEDIUM-2 PR cycles | PM-Hermes | his elective timing |
| CI infrastructure resolution | Kyle | Blocking V2-WRAP Items 1/3/4 |
| II.2 substrate-fold wake-pump v5 GREEN gate | TL-Hermes-Migration | ~2026-05-28+ |
| DRAFT-3 LC-T9 cycle | PM-Hermes (responder) | post-DRAFT-3-A authoring |
| Tier B iter-2 dispatch | PM-Argus (post-DRAFT-3-§13) | ETA ~6-12hr |

---

## §6 — Critical banked memories touched/promoted today (2026-05-22)

| Memory | Disposition | Notes |
|---|---|---|
| `feedback_cross_pm_1round_convergence_precondition` (LC-T9) | DOCTRINE n=3 sustained | DRAFT-3 cycle will be n=4 evidence |
| `feedback_path_a_pm_authorized_direct_fix` (LC-PR-A) | n=5 evidence (iter-1 991ac2f) | DOCTRINE-tier threshold; banking candidate post-DRAFT-3 |
| `feedback_brief_authoring_full_consumption_semantics` (LC-T16) | DOCTRINE n=10 + CLI-surface extension | #8 pre-flight discipline applies LC-T16 to subcommand surface (NEW evidence; PATTERN candidate) |
| `feedback_worker_post_section13_lingering_pattern` (DOCTRINE n=3) | Sustained — iter-1 driver post-§13 explicit-exit applied | n=4 evidence |
| `feedback_pre_compact_state_doc_doctrine` | DOCTRINE | THIS V7 is the doctrine in action |
| `feedback_hermes_kill_agent_op_gap` | PATTERN sustained | iter-1 driver kill_agent worked (DEAD verified); sidecar also gone (anomaly: prior pattern was "kill_agent ok but sidecar survives") |

Banking observations DEFERRED to post-DRAFT-3 batch per CEO #6 advisory.

---

## §7 — Critical context for post-compact resume

### §7.1 — Kyle directives in effect

- Quality > velocity sustained throughout V2 + Tier B
- V3 PAUSED
- Tier B find-and-fix loop in flight (iter-1 closed; iter-2 prep)
- Livetest dir RE-USED across iterations

### §7.2 — CEO #4 standing posture (per §13 STAMP §9)

CEO #4 standing for:
- PM-Argus DRAFT-3 §13 elevation (when LC-T9 converges)
- PM-Hermes MEDIUM-1 / MEDIUM-2 dispatch acknowledgment (already received via prior L0)
- Any further CRITICAL findings during DRAFT-3 authoring (architectural surprises)
- Iter-2 §13 elevation (post-execution; ETA tomorrow per CEO §9)

Quality > velocity sustained. Iter-N cadence as long as needed.

### §7.3 — DRAFT-3 authoring discipline (per CEO §2)

**#8 pre-flight extension to LC-T16 full-consumption-semantics:**
- BEFORE scenario authoring, capture `argus-ctl <sub> --help` for all subcommands
- Cross-reference every scenario command invocation against captured surface
- This is the methodology learning from iter-1 CRITICAL-2

**Scope discipline:** DRAFT-3 revises ~25 scenarios; preserves ~20 PASS/blocked-by-infra scenarios; do NOT scope-creep into testing model redesign.

**Re-framing tier-b-31 (daemon-restart):** Either delete OR re-frame as concurrent-CLI-WAL-boundary-test. Worker §7.6 recommended delete; CEO §2 said "re-frame or delete". PM-Argus elects.

### §7.4 — Sealed disciplines applied throughout

- A5 token-no-log (DRAFT-3 §5 invariants)
- LC-T1 absolute paths
- LC-T14 Aletheia content-claim
- LC-T16 full-consumption-semantics + #8 CLI-surface extension
- LC-T19 variable rebinding hazard
- Strategy 1 dual-prong (test-CEO TUI default per DRAFT-3 §4.2)
- Worker post-§13 explicit-exit DOCTRINE n=3
- Send-keys SEALED MANDATE (file-pointer for non-trivial)
- PM commit `-o` ALWAYS path-restricted

---

## §8 — Operational notes for next session

### §8.1 — DRAFT-3 authoring sequence (POST-COMPACT IMMEDIATE NEXT)

1. Read state doc V7 (this file) + CEO §13 STAMP + iter-1 results + CLI surface capture
2. Read DRAFT-2 baseline + DRAFT-3 base (identical currently)
3. Substantive revisions per §2 Step 2 above
4. Update §0.2 + §3 inventory + §5 invariants + §6 counter-tests
5. Author DRAFT-3-A complete; commit -o path-restricted
6. L0 file-pointer to PM-Hermes (LC-T9 cycle starts)
7. ACK-AS-FINAL within ~24hr (per LC-T9 DOCTRINE n=3 ceiling)
8. §13 elevation to CEO

### §8.2 — DRAFT-3 ETA (per CEO §1)

Per CEO §1 "ETA ~6-12hr to iter-2 dispatch ready":
- DRAFT-3 authoring: ~3-6hr
- LC-T9 cycle: ~3-6hr (single round + ACK-AS-FINAL)
- §13 elevation + STAMP: ~30min
- Iter-2 brief authoring: ~30-60min
- Iter-2 dispatch: ~10-15min

### §8.3 — Critical edge cases during DRAFT-3 authoring

- Tier-b-31 disposition decision (delete vs re-frame) — PM-Argus elects; document rationale in §0.2
- Sub-tier-b-04/07/27 reframing — Aletheia-key-level scope test design (or delete cluster)
- One-script-per-scenario bash format design — fold into §4 execution context (INFRA-1 fix)
- Scenario count after revisions: 45 → ~30-40 (preserve scope; delete genuinely-inapplicable; reframe rest)

### §8.4 — Hermes daemon workaround

`send_message` handler stalled. ALL PM↔PM/PM↔CEO comms use L0 send-keys file-pointer. Proven n=20+ this session.

---

## §9 — Clean boundary justification

Per LC-T10a banked discipline + LC-T9 substantive-deferral-to-clean-ctx-boundary pattern:

Current state:
- Iter-1 §13 STAMPED CLOSED (major milestone)
- All side findings dispositioned (env.sh done; PM-Hermes coord landed; CLI surface captured)
- DRAFT-3 base ready for substantive revision
- ~3-6hr authoring scope ahead (heavy ctx burn)

**The clean boundary is HERE.** Pre-compact + author DRAFT-3 in fresh ctx.

PM-Argus cannot self-fire /compact (banked: slash-commands external-only); CEO/Kyle to fire externally if appropriate.

---

## §10 — NOT doing right now (intentional)

- NOT committing DRAFT-3 base (placeholder only; substantive revisions pending)
- NOT firing /compact on self (external operation only)
- NOT polling Kyle for live-test response (Kyle-paced)
- NOT crystallizing banking observations (deferred to post-DRAFT-3 batch per CEO §6)
- NOT terminating livetest-ceo (iter-2 disposition TBD; defer)
- NOT pushing local commits to remote (canonical local state authoritative)
- NOT touching CLAUDE.md DOC-1 yet (PM-Argus elects post-DRAFT-3)
- NOT dispatching iter-2 (gated on DRAFT-3 + DRAFT-3 §13 STAMP)

---

## §11 — Verbatim CEO #4 §13 STAMP critical excerpts

- **§1 Verdict:** "Tier B iter-1 STAMPED CLOSED. ... PM-Argus authorized to: (1) Commit env.sh permanent (PR-A class) ... (2) Author DRAFT-3 against verified installed CLI surface with #8 pre-flight discipline ... (3) LC-T9 cycle with PM-Hermes for DRAFT-3 substantive review ... (4) DRAFT-3 §13 elevation when LC-T9 converges ... (5) Iter-2 dispatch post-DRAFT-3 + env.sh-committed + scenario-bash-redesigned"
- **§2 CRITICAL-2:** "DRAFT-3 mandate: Pre-flight discipline addition #8 ... `argus-ctl <sub> --help` for all 8 subcommands BEFORE scenario authoring; exact flag/positional names match scenario prose. This is the LC-T16 full-consumption-semantics extension applied prospectively."
- **§6 Banking:** "PM-Argus defers crystallization until post-DRAFT-3 batch per typical pattern."

---

## §12 — References

- CEO §13 STAMP: `comms/2026-05-22-ceo4-section-13-stamp-iter-1-close-draft-3-authorize.md`
- Iter-1 results doc: `comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md`
- CLI surface capture: `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
- DRAFT-2 baseline: `docs/plans/designs/argus-surface-testing-tier-b-draft-2.md`
- DRAFT-3 base (placeholder): `docs/plans/designs/argus-surface-testing-tier-b-draft-3.md`
- PM-Hermes coord doc: `comms/2026-05-22-pm-argus-to-pm-hermes-iter-1-medium-findings-coord.md`
- Iter-1 §13 elevation: `comms/2026-05-22-pm-argus-iter-1-section-13-elevation-to-ceo.md`
- PR-A retrospective: `comms/2026-05-22-pm-argus-pra-fix-landed-section-13-retrospective.md`
- Predecessor state doc V6: `comms/2026-05-22-pm-argus-pre-compact-state-doc-v6.md`

---

— pm-argus, 2026-05-22 ~04:40 UTC (V7 pre-compact state doc; clean boundary post-iter-1-§13-STAMP + DRAFT-3 base + CLI surface captured; ~3-6hr DRAFT-3 authoring scope queued; LC-T10a discipline applied)
