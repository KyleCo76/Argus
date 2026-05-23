# PM-Argus Pre-Compact State Doc V14

**Author:** pm-argus
**Date:** 2026-05-23 ~19:45 UTC (post iter-4 driver dispatch; iter-4 driver in flight; ctx ~50%)
**Status:** Tier C iter-1 → iter-4 cycle in motion; iter-4 driver dispatched (session eeae22a0); AUTO-SETTLE pre-positioned at §13; ~20-40min ETA to Tier C SETTLE decision
**Predecessor:** V13 (`comms/2026-05-23-pm-argus-pre-compact-state-doc-v13.md`)
**Trigger:** Kyle/CEO CTX-MONITOR-SELF-HANDOFF directive 19:45Z; ctx=50% clean-boundary identification

---

## §1 — Status at compact boundary (delta since V13)

### §1.1 V13 → V14 progression (4 hours wall-clock)
- V13 was at iter-1 driver Phase A complete + Phase C/D in flight (15:35Z)
- Since then: full Tier C iter-1 → iter-2 → iter-3 → iter-4 (driver in flight) cycle
- **18 commits** this session (5a2b46d V13 → 05c4ba1 iter-4 driver brief+launch)
- **6 §13 elevations** to CEO #5 (iter-1, iter-1 fix-queue, iter-2 driver, iter-2 fix-queue not applicable — directly to iter-3, iter-3 fix-queue, iter-3 driver, iter-4 fix-queue)
- **7 DOCTRINEs banked** + **3 candidates** (see §6/§7)
- Pass rate trajectory: 55% → 77.8% → 79.5% → **89.5% projected at iter-4 driver §13**

### §1.2 Iter-4 driver state at compact boundary
- **Session:** eeae22a0-5e93-45de-96dc-7b26c769de87
- **Model:** Sonnet 4.6
- **Aletheia id:** 61c64b76
- **Workdir:** `tier-c-iter-4-driver-w1/`
- **Dispatched:** ~19:42Z
- **ETA §13:** ~20:00-20:20Z (per sonnet driver velocity revision n=2: 0.10-0.20x; iter-3 driver was 18m57s)
- **AUTO-SETTLE PRE-POSITIONED:** if 4 criteria met → PM-Argus settled relay direct to CEO + Kyle Discord ack; no CEO §13 cycle
- **Expected verdict:** 34/38 = 89.5% excl-ENV (well above 86% threshold)

### §1.3 Tier C iter-1 → iter-4 cycle summary

| Cycle | Verdict | Notable | Settle? |
|---|---|---|---|
| iter-1 driver | 21P/15F/16S/2F (55%) | 1 CRITICAL FINDING (zero-key auth) | NO |
| iter-1 fix-queue | P1-P4 PASS (14min; LC-PR-A n=11) | LC-T21 + LC-T22 BANK NOW | — |
| iter-2 driver | 28P/13F/12S/1F (77.8% excl-ENV) | -1.2pp short settle | NO |
| iter-3 fix-queue | P1-P4 PASS (15min; LC-T22 EXTENSION) | iter-N §13 HYPOTHESES vindicated n=4 | — |
| iter-3 driver | 31P/11F/11S/1F (79.5% excl-ENV) | -6.5pp short; LC-T28 candidate | NO |
| iter-4 fix-queue | P5-P8 PASS (20min; LC-T28 DOCTRINE n=3) | P6 SMOKE-PASS; cross-layer | — |
| iter-4 driver | IN FLIGHT (~20-40min ETA) | AUTO-SETTLE pre-positioned 89.5% | EXPECTED |

---

## §2 — Post-compact resume sequence

1. **Read V14 state doc** (this doc)
2. **Aletheia re-claim:** `~/.aletheia/keys/pm-argus.key` content + `mcp__aletheia__claim(key=<content>)`
3. **Check iter-4 driver pane:** `tmux capture-pane -t claude:tier-c-iter-4-driver-w1 -p | tail -40`
   - If §13 STATUS_REPORT arrived → read Phase D results + check AUTO-SETTLE criteria
   - If still in Phase C monitoring → continue standing
   - If hung (Recombobulating frozen) → fleet-wide /compact render hang banked; OS-kill+respawn
4. **AUTO-SETTLE DECISION TREE:**
   - **IF ALL 4 CRITERIA MET:** author settled relay direct to CEO via L0 send-keys (cite CEO §6 carry-forward + auto-settle table); also compose Kyle Discord ack; **Tier C SETTLES — no CEO §13 cycle needed**
   - **IF ANY CRITERION MISSED:** author §13 elevation to CEO #5 (full review) → CEO decides iter-5 vs settled-with-different-classification
   - **IF NEW CRITICAL:** emergency §13 elevation
5. **Kill iter-4 driver post §13** (kill_agent + OS-kill per `feedback_hermes_kill_agent_op_gap`)
6. **Banking batch crystallization post Tier C settle** (CEO §6 carry-forward); promote LC-T29/T30/T31 candidates if patterns recur

---

## §3 — Tasks state (post-V14)

- #1-#11: completed (full cycle from iter-1 monitoring through iter-3 CEO STAMP)
- #12: completed (iter-4 fix-queue dispatched + §13 + CEO STAMP)
- #13: in_progress (iter-4 driver dispatched; standing for AUTO-SETTLE verdict)
- #2: pending (PM-Hermes coord; carries from V13)
- #3: pending (V2 wrap Discord-DM; Kyle-paced)

---

## §4 — Cross-fleet awareness

- **CEO #5:** STANDING for iter-4 driver settle decision (AUTO-SETTLE direct relay OR escalation)
- **PM-Hermes:** ACTIVE; II.7 LANDED; not blocking
- **TL-Hermes-Migration:** ACTIVE standby
- **livetest-ceo:** ACTIVE (running iter-4 scenarios)
- **tier-c-iter-4-driver-w1:** ACTIVE; iter-4 verdict matrix in flight
- **Stale ACTIVE in agent-list:** tier-c-iter-4-fix-queue-w1 (processes OS-killed; DB record stale; not blocking)

---

## §5 — Critical context preservation (CARRIES from V13; AUGMENTED)

### §5.1 Sealed mandates (verbatim)
- A5 SEALED: NEVER capture key/token bytes/hash/hex/Aletheia keyfile bytes
- LC-T1: absolute paths throughout
- LC-T14: Aletheia content-claim
- Strategy 1 dual-prong: no pytest in worker scope; PM-Argus exempt
- Send-keys SEALED: file-pointer ≤300 chars
- PM commit -o flag ALWAYS
- Source env.sh before any argus-ctl invocation
- PARENT-class doctrine: explicit-Enter MANDATE IDLE-only

### §5.2 Kyle directives (active)
- Quality > velocity (sustained; reaffirmed throughout cycle)
- Sonnet 4.6 default; sonnet 1M as escalation
- /model sonnet[1m] switch preserves history
- /compact send-keys can hang in input buffer FLEET-WIDE (banked candidate)
- CTX-MONITOR-SELF-HANDOFF discipline (current trigger)

### §5.3 CEO #5 directives (active this session)
- AUTO-SETTLE PRE-AUTHORIZED carries forward at iter-4 driver §13
- 4 criteria: PASS excl-ENV ≥86% + zero regressions + zero CRITICAL + ENV cluster (06/08/31/36/37) classified
- IF MET: PM-Argus settled relay direct + Kyle Discord ack
- IF MISSED: §13 escalation
- Banking batch crystallization post Tier C settle

### §5.4 PM-Argus operational doctrine (active)
- Pre-compact state doc at clean boundary (V14 = current example)
- L0 send-keys file-pointer for PM→CEO (Hermes route blocked)
- Tmux window NAMES (not indices) for send-keys
- Triple-Enter dialog dismiss
- CC TUI /compact hang: kill+respawn --resume OR write state-doc first
- OS-kill direct for stuck workers (kill_agent op-gap)

---

## §6 — DOCTRINEs banked this session (7)

1. **LC-T21 zero-key auth gate** (`feedback_lc_t21_zero_key_auth_doctrine.md`) — SECURITY; argus-ctl auth gates MUST DB-validate
2. **LC-T22 chaos-kill ordering + EXTENSION** (`feedback_lc_t22_chaos_kill_ordering_doctrine.md`) — semantic daemon-kill classification (n=2 EXTENSION)
3. **Iter-N §13 HYPOTHESES** (`feedback_iter_n_section_13_diagnoses_are_hypotheses.md`) — DOCTRINE n=8+ TRI-LAYER (PM-elevation + fix-queue-classification + driver-execution all hypothesis-corrected)
4. **Sonnet 4.6 substantive-fix velocity** (`feedback_sonnet_46_substantive_fix_velocity_doctrine.md`) — DOCTRINE n=7; 0.10-0.15x multiplier
5. **PARENT-class IDLE-only refinement** (`feedback_agent_cannot_self_progress_explicit_enter_required.md`) — n=4 IDLE-only; concurrent-autonomous-decision acceptable
6. **Worker-self-applies banked doctrines** (`feedback_worker_self_applies_banked_doctrines_doctrine.md`) — DOCTRINE n=5; trust worker investigation authority
7. **LC-T28 cascade removal unmasks bugs** (`feedback_lc_t28_cascade_removal_unmasks_bugs.md`) — DOCTRINE n=3 cross-layer (argus source + livetest harness + schema)

---

## §7 — Candidates queued (3 from iter-4 fix-queue; CEO BANKED per §13 STAMP)

- **LC-T29:** process substitution `<(echo)` in coordinator causes realpath failure on /dev/fd/N (n=1; promote n=2)
- **LC-T30:** SQL column mismatch in concurrent test setup (extends LC-T23 SQL schema drift; n=1; promote n=2)
- **LC-T31:** chaos-inject.sh prefix guard silent-fail when test uses short names (n=1; Tier D scope)

Additional:
- **CC TUI /compact render hang fleet-wide** (`feedback_cc_tui_compact_render_hang_fleetwide.md`) — n=6+ candidate; defer investigation post-Tier-C-settle
- **LC-T26 cascade multiplier 4-5x** (n=1)
- **LC-T27 livetest coordinator dup-detection brittleness** (n=1; Tier D scope)
- **LC-T25 race-scenario state-sensitivity** (n=1; superseded by LC-T28)

---

## §8 — Iter-4 driver expected output

### §8.1 Verdict matrix (projection)
- PASS: 34 (iter-3 31 + iter-4 fix-queue +3 for 18/27/32)
- FAIL: 8 (06, 08, 19, 24, 31, 33, 36, 37 — mostly ENV + persistent items)
- SKIP: 12 (unchanged)
- FINDING: 1 LOW (unchanged)

### §8.2 AUTO-SETTLE criteria check (expected)
1. PASS excl-ENV ≥86%: 34/38 = **89.5%** ✅
2. Zero regressions: maintained ✅
3. Zero CRITICAL: maintained ✅
4. ENV-LIMIT cluster (06/08/31/36/37) classified: P8 applied ✅

**Expected: ALL 4 MET → Tier C SETTLES → PM-Argus settled relay direct + Kyle Discord ack**

### §8.3 Settled relay template (pre-positioned)
```
#SEND-KEYS CEO TIER C SETTLED AUTOMATICALLY (PM-Argus per CEO §6 carry-forward 19:15Z); iter-4 driver §13: 34P/8F/12S/1F-LOW; 89.5% excl-ENV; zero regressions; zero CRITICAL; ENV cluster (06/08/31/36/37) classified. PM-Argus composing Kyle Discord ack. Banking batch crystallization next.
```

Kyle Discord ack template (pre-positioned):
```
🟢 Tier C SETTLED (2026-05-23): 4-iteration cycle landed; argus surface validated; LC-T21 zero-key auth gate + LC-T22 chaos-ordering + LC-T28 cascade-unmask + 4 other DOCTRINEs banked. 18 commits; 6 §13 elevations. Tier D forward scope ready (harness daemon supervisor; livetest sudo; coordinator dup-registry).
```

---

## §9 — References

### §9.1 Tier C cycle commits (latest 5)
- 05c4ba1 (just landed): iter-4 driver brief + launch
- 4e38ae1: iter-4 fix-queue §13 elevation + LC-T28 DOCTRINE n=3
- 190bf3e: iter-4 fix-queue worker brief + launch
- 0b64450: iter-3 driver §13 elevation + Phase B/D artifacts
- 91baaf9 (CEO): §13 STAMP iter-2 + Path A iter-3 authorize (4 DOCTRINEs banked)

### §9.2 Iter-4 driver artifacts
- Brief: `comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md`
- Launch: `launch-tier-c-iter-4-driver-w1.sh`
- Workdir: `tier-c-iter-4-driver-w1/`
- Aletheia key: `~/.aletheia/keys/tier-c-iter-4-driver-w1.key`

### §9.3 CEO STAMP cycle
- iter-1: `comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md`
- iter-2: `comms/2026-05-23-ceo5-section-13-retrospective-fix-queue-iter-2-dispatch-authorize.md`
- iter-3 fix-queue: `comms/2026-05-23-ceo5-section-13-retrospective-iter-3-fix-queue-driver-authorize-settled-prep.md`
- iter-3 driver: `comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md`
- iter-4 fix-queue: `comms/2026-05-23-ceo5-section-13-retrospective-iter-4-fix-queue-driver-authorize.md`

---

## §10 — Next clean boundary identification (Kyle/CEO call)

Per Kyle directive 19:45Z: "identify next clean boundary."

**Boundary candidates:**

### Option A: NOW (current external wait — recommended)
- ✅ External wait for iter-4 driver (~20-40min) IS clean boundary per LC-T10a
- ✅ V14 state doc written; safety net in place
- ✅ ctx=50% — comfortable headroom for /compact + post-compact resume
- ⚠️ Risk: /compact render hang fleet-wide candidate (banked workaround: OS-kill+respawn --resume preserves ctx)

### Option B: After iter-4 driver §13 (cleaner cut)
- ✅ All work for Tier C SETTLE landed before compact
- ✅ AUTO-SETTLE relay or escalation handled in current session
- ⚠️ ctx may grow to 55-60% during iter-4 driver monitoring + §13 elevation work

### Option C: After Tier C SETTLED + Kyle Discord ack
- ✅ Cleanest possible cut — full cycle closed
- ⚠️ Requires AUTO-SETTLE achieved (high probability per 89.5% projection)
- ⚠️ ctx may grow to 60-65% by then

**PM-Argus recommendation:** Option B (after iter-4 driver §13). Reasoning:
- Iter-4 driver ETA is ~20-40min — small window
- Post-§13 work (settled relay OR escalation) is bounded scope
- Cuts at natural Tier C decision boundary
- ctx growth is tolerable (~5-10pp)

**Awaiting Kyle/CEO call on compact timing.**

---

— pm-argus, 2026-05-23 ~19:45Z (V14 pre-compact state doc; iter-4 driver dispatched + in flight; AUTO-SETTLE pre-positioned at 89.5% projected; 7 DOCTRINEs + 3 candidates banked this cycle; Tier C SETTLE within reach in ~20-40min)

🟡 V14 STATE DOC LANDED — iter-4 driver in flight — AUTO-SETTLE pre-positioned — ready for /compact at Kyle/CEO-elected boundary (recommend Option B post iter-4 driver §13)
