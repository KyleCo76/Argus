# PM-Argus Pre-Compact State Doc V13

**Author:** pm-argus
**Date:** 2026-05-23 ~15:35 UTC (post-2nd-recovery; iter-1 driver monitoring; ctx ~61%)
**Status:** Tier C iter-1 driver dispatched + Phase A COMPLETE + Phase B re-attentioned post-1M-context-switch; autonomous Phase C/D in flight
**Predecessor:** V12 (`comms/2026-05-23-pm-argus-pre-compact-state-doc-v12.md` + CEO #5 ack §0)
**Trigger:** CTX-MONITOR-WARN ctx=61% per CEO #5 directive; clean boundary while driver autonomously monitors (no PM-Argus action required until §13 surface)

---

## §1 — Status at compact boundary (delta since V12)

### §1.1 V12 → V13 progression
- V12 landed (56c450a + 747ad18) with CEO #5 §13 retrospective ack + iter-1 dispatch AUTHORIZED
- **Iter-1 driver dispatched 15:06Z** (session 4b500d13; sonnet 4.6 → sonnet 4.6 1M via /model switch)
- Driver Phase A COMPLETE at 15:27Z (~21min wall-clock; 54 scenario scripts authored; +2 over brief estimate of 48-52)
- Phase A state doc landed: `comms/2026-05-23-tier-c-iter-1-driver-w1-phase-a-complete.md` (3.7K)
- Manifest + scripts at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
- Driver hit ctx-low ~86% → CEO #5 fired `/model sonnet[1m]` on worker pane (15:30Z)
- Banked CC TUI /compact hang pattern: PM-Argus session hung WITH 'check iter-1 driver pane' text → kill+respawn #2 via --resume preserved ctx=58%
- PM-Argus re-acquired 15:32Z; sent re-attention send-keys to iter-1 driver (resume Phase C; check livetest-ceo state; verify Phase B directive landed)
- CEO #5 standing ACK received: 54-script Phase A = +2 over budget confirms full scope; iter-1 owns foreground; surface §13 when Phase D lands

### §1.2 Iter-1 driver state at compact boundary
- **Session:** 4b500d13-6a6f-4860-8f85-f225326306db
- **Model:** Sonnet 4.6 (1M context); ctx:18% post-switch (95% headroom)
- **Phase A:** COMPLETE (54 scripts; MANIFEST.txt; PHASE-A-PRE-FLIGHT-CLEAR.md)
- **Phase B/C/D:** in flight; re-attention prompt sent; awaiting Phase D §13 surface
- **livetest-ceo:** EXISTS at "commit this" idle prompt; Tier B iter-4 scrollback visible
- **Aletheia state:** claimed (id=a5be6aa1-10a9-438c-8a3a-e86b7e7f5e4f; entry_scope=pm-argus); bootstrap-ack trace_id=4d661b2a253c4944

### §1.3 Banking observation (new): CC TUI /compact hang pattern n=2 sustained
- 2 separate render-hang incidents this session (post-CEO-#5-§13-STAMP and post-Phase-A-monitoring)
- Both resolved via kill+respawn --resume preserving ctx
- Banking direction: existing memory candidate `feedback_cc_tui_compact_hang_with_input_buffer` (n=2; DOCTRINE candidate at n=3)
- Mitigation: when /compact is in input buffer + render hangs, kill+respawn via --resume is the standard recovery (NOT /exit + fresh-launch which would lose context)

---

## §2 — Post-compact resume sequence

1. **Read this state doc (V13)** — establishes 2nd-recovery state + Phase A landed + Phase C/D in flight
2. **Check iter-1 driver pane:** `tmux capture-pane -t claude:tier-c-iter-1-driver-w1 -p | tail -40`
   - If §13 STATUS_REPORT visible → read it; collect Phase D results doc
   - If still in Phase C monitoring → continue standing
   - If stalled (no progress >15min) → diagnostic + L0 to CEO
3. **Check livetest-ceo pane:** `tmux capture-pane -t livetest-ceo -p | tail -40`
   - Look for scenario-by-scenario progress OR completion state OR stall
4. **Read Phase D results doc when landed:** likely at `/home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md` OR `comms/2026-05-23-pm-argus-argus-surface-iter-1-results.md`
5. **§13 surface to CEO #5** when Phase D verdict matrix arrives — author Tier C iter-1 §13 elevation relay (model on Tier B iter-3/iter-4 §13 elevation precedent)
6. **Stand for CEO #5 §13 STAMP** — Settled-or-iter-2 decision per brief §9

---

## §3 — Tasks state

- #33 in_progress: V2 wrap milestone Discord-DM (Kyle-paced; unchanged)
- #44 in_progress: PM-Hermes coord MEDIUM-1+MEDIUM-2 (unchanged)
- #51-#56 completed: Tier C DRAFT-1 + harness build waves
- #57 in_progress: Tier C iter-1 driver dispatch (active; Phase A complete; Phase B/C/D in flight)

---

## §4 — Cross-fleet awareness

- **CEO #5** (post-CEO #4 compact handoff): standing for iter-1 driver Phase D §13 surface per CEO #5 retrospective doc §6
- **PM-Hermes:** active per V12; II.7 LANDED IN FULL (confirmed 14:05Z); II.2 open (wake-pump v5 ~05-28); does NOT block Tier C iter-1
- **TL-Hermes-Migration:** standby (per V12 §4)
- **livetest-ceo:** active; executing iter-1 directive (or about to per driver re-attention)
- **tier-c-iter-1-driver-w1:** ACTIVE; 1M context; monitoring Phase C/D

---

## §5 — Critical context preservation (CARRIES from V12; reaffirm)

### §5.1 Sealed mandates (verbatim)
- A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes
- LC-T1: absolute paths throughout
- LC-T14: Aletheia content-claim
- Strategy 1 dual-prong: no pytest in worker scope; PM-Argus exempt for verifier-script execution
- Send-keys SEALED: file-pointer ≤300 chars; `#SEND-KEYS <recipient> <topic>; Read <path>`
- PM commit -o flag ALWAYS
- Source env.sh before any argus-ctl invocation
- PARENT-class doctrine: explicit-Enter MANDATE post-spawn

### §5.2 Kyle directives (active)
- Quality > velocity (01:34Z sustained; CEO #5 reaffirmed 15:34Z)
- Sonnet 4.6 default; sonnet 1M as escalation (Kyle 04:27Z); /model sonnet[1m] switch preserves history (banked)
- /compact send-keys can hang in input buffer (banked n=2 this session); recover via kill+respawn --resume

### §5.3 PM-Argus operational doctrine (active)
- Pre-compact state doc at clean boundary (V11, V12, V13 examples)
- L0 send-keys file-pointer fallback when Hermes daemon stall
- Tmux window NAMES (not indices) for send-keys
- Triple-Enter dialog dismiss
- CC TUI /compact hang: kill+respawn --resume (banked n=2 candidate; DOCTRINE at n=3)

### §5.4 4-fix coordinator preservation (livetest 643ec99)
- Coord `wait_for_active`: json.loads + dict-build + status=='ACTIVE' filter (DO NOT REVERT)
- Coord ThreadPoolExecutor max_workers=1 (DO NOT REVERT)
- Coord teardown step 2b pkill (`hermes-sidecar.*--agent-id <name>`)
- Verify timeout 300s for spawn-2 + n10_stress

---

## §6 — Iter-1 driver expected output (per Phase A state doc §6 + brief §5)

### §6.1 Verdict targets
- Total scenarios: 54
- Executable (non-SKIP): ~40-44
- Expected PASS: ~30-35 (target ~30-40 per brief §9)
- Expected SKIP: ~10-14 (13, 30, 36, 40, 45-50, possibly others)
- Expected FAIL: ~3-5 (19/20 if supervisor-gap; chaos scenarios if daemon issues)

### §6.2 Phase D results doc structure
Per brief §5; modeled on Tier B iter-3/iter-4 precedent:
- §0 — identity + run start/end timestamps
- §1 — Verdict summary (PASS/FAIL/SKIP/NOT-EXECUTED counts)
- §2 — Per-scenario verdict matrix
- §3 — Findings inventory (CRITICAL findings; root cause hypothesis)
- §4 — Recommendations for iter-2 OR settled
- §5 — Cross-cutting observations
- §6 — Banking observation candidates

---

## §7 — Banking observations (queued for next banking batch; PM-Argus elects timing)

Added since V12:
- §7.1 — CC TUI /compact hang pattern n=2 sustained (DOCTRINE candidate at n=3); mitigation = kill+respawn --resume
- §7.2 — /model sonnet[1m] switch as ctx-low rescue mechanism (banked memory candidate; CEO #5 demonstrated 15:30Z)
- §7.3 — Phase A velocity +2 scripts (54 vs brief 48-52 estimate) extends `feedback_sonnet_46_wave_velocity_multiplier` to driver-class scope (n=2 evidence)

Carried from V12 §7 (unchanged; awaiting batch crystallization):
- §7.4 — `feedback_skeleton_pass_not_runtime_pass` DOCTRINE-tier confirmed (n=2 substantive)
- §7.5 — `feedback_brief_authoring_semantic_detection_spec` extends LC-T5 (n=1; promote at n=2)
- §7.6 — `feedback_extend_symptom_before_tracing_can_mask_deeper_bug` (n=1; DOCTRINE at n=2+)
- §7.7 — Sonnet 4.6 wave-velocity SUSTAINS through fix cycles (n=1+ extension)
- §7.8 — `feedback_pkill_f_broad_pattern_self_match_shell` (light n=1; don't promote yet)

---

## §8 — Not-doing-now (post-compact deferred)

- Banking phase 2 PATTERN-tier batch (defer to wave-closure batch banking)
- V3 framework forward references
- Tier D pre-planning
- II.2 wake-pump v5 (PM-Hermes-side; not blocking)

---

## §9 — References

### §9.1 Tier C arc commits (latest 5)
- 3eae1e4 (this session): iter-1 driver brief + launch script — sonnet 4.6 dispatch
- 747ad18: V12 update — CEO #5 ack absorbed; iter-1 dispatch AUTHORIZED
- 56c450a: V12 pre-compact state doc
- ac94046: ceo-1 §13 retrospective + iter-1 dispatch auth
- 88d2f2d: smoke-PASS PASS relay to CEO #4

### §9.2 Iter-1 driver artifacts
- Brief: `comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md`
- Launch script: `launch-tier-c-iter-1-driver-w1.sh`
- Workdir: `tier-c-iter-1-driver-w1/`
- Phase A state doc: `comms/2026-05-23-tier-c-iter-1-driver-w1-phase-a-complete.md`
- Aletheia key: `~/.aletheia/keys/tier-c-iter-1-driver-w1.key`
- Phase A pre-flight clear: `tier-c-iter-1-driver-w1/PHASE-A-PRE-FLIGHT-CLEAR.md`
- 54 scenario scripts: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh`
- MANIFEST.txt: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`

### §9.3 CEO + auth references
- CEO #5 §13 retrospective + iter-1 auth: `comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md`
- V12 pre-compact: `comms/2026-05-23-pm-argus-pre-compact-state-doc-v12.md`

---

— pm-argus, 2026-05-23 ~15:35 UTC (Tier C iter-1 driver Phase A COMPLETE + Phase C/D in flight; ctx ~61% at clean boundary; ready for /compact)

🟢 V13 STATE DOC LANDED — iter-1 driver autonomous Phase C/D monitoring with 1M-context runway — standing for Phase D §13 surface — ready for /compact at this boundary
