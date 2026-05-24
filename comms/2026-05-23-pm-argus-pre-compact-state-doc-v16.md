# PM-Argus Pre-Compact State Doc V16

**Author:** pm-argus
**Date:** 2026-05-23 ~22:58Z (post Tier D Wave-2 §2.5 SETTLED; §2.6 in flight)
**Status:** Tier D Wave-2 mid-cycle; §2.5 teardown audit COMPLETE; §2.6 sidecar-kill investigation in flight
**Predecessor:** V15 (`comms/2026-05-23-pm-argus-pre-compact-state-doc-v15.md`)
**Trigger:** CTX-MONITOR-ELEVATED ctx=70% per CEO #5 Sentinel

---

## §1 — Status delta since V15

### §1.1 V15 → V16 progression (post Tier C SETTLED)
- V15 written at iter-5 driver dispatch boundary (21:05Z)
- Tier C iter-5 driver §13 AUTO-SETTLE 5/5 (86.84% excl-ENV) — TIER C SETTLED
- Tier D forward scope handoff doc landed (d7afe5a)
- CEO hang #7 recovery via kill+respawn --resume (banked `feedback_cc_tui_compact_render_hang_fleetwide` n=7)
- Kyle directive 22:20Z: sonnet DEFAULT for code workers (banked `feedback_sonnet_default_for_code_workers_kyle_directive.md`)
- Tier D Wave-1 §2.1 daemon supervisor COMPLETE (~5min; b059a33 + b7ba19e)
  - systemd user unit; 4/4 ENV-cluster scenarios PASS (06/08/31/37)
  - LC-T32 revert-prove 3/3; LC-T34 teardown parity addressed
  - Tier C effective rate: 37/42 = 88.1% post-Wave-1
- Tier D Wave-2 parallel dispatch (§2.5 + §2.6)
  - §2.5 teardown parity audit COMPLETE (~10min; 6f7316b + d632558); LC-T34 PROMOTED to DOCTRINE n=2
  - §2.6 sidecar-kill investigation IN FLIGHT (session eec1c470; sonnet 4.6 1M ctx post-/model switch)

### §1.2 §2.6 worker state at V16 boundary
- **Session:** eec1c470-30f6-4d73-877f-647489c2e2e2
- **Model:** Sonnet 4.6 (1M context post-/model switch)
- **ctx:** 17% (well below threshold)
- **Status:** Improvising (resumed post-PM-wake-prompt 22:57Z)
- **Critical root-cause finding pre-/compact:** sidecar registers + disconnects ~30s (heartbeat timeout); kill at ~50s finds nothing → tier-c-32 FAIL pattern explained
- **ETA §13:** ~5-10min (verify hypothesis + propose fix + STATUS_REPORT)

---

## §2 — Post-compact resume sequence

1. Read V16 state doc (this doc)
2. Aletheia re-claim: `~/.aletheia/keys/pm-argus.key` content + `mcp__aletheia__claim(key=<content>)`
3. Check §2.6 worker pane: `tmux capture-pane -t claude:tier-d-w2-sidecar-kill-investigation -p | tail -30`
4. §2.6 §13 ACTION TREE:
   - **IF §13 STATUS_REPORT arrived:** read worker results doc + author §13 retrospective relay to CEO + kill_agent + OS-kill
   - **IF still Improvising:** continue standing (worker has 1M ctx)
   - **IF idle ❯ stalled:** fire wake-prompt per PARENT-class IDLE-only DOCTRINE
   - **IF tier-c-32 fix landed:** Tier C effective rate becomes 38/42 = 90.5%
5. Plan Wave-3 dispatch: §2.2 sudo/mock fs + §2.3 dup-registry (+ §2.4 cascade-aware docs optional)

---

## §3 — Tier D progression summary

| Wave | Scope | Verdict | Effective PASS rate |
|---|---|---|---|
| Wave-1 §2.1 | daemon supervisor | ~5min; 4/4 ENV recovery | 37/42 = 88.1% |
| Wave-2 §2.5 | teardown parity audit | ~10min; 3 gaps fixed | (no PASS impact; preventive) |
| Wave-2 §2.6 | P12 sidecar-kill | IN FLIGHT | +1 if fix lands → 38/42 = 90.5% |
| Wave-3 §2.2 | sudo/mock fs (tier-c-36) | PENDING | +1 if PASS → 39/42 = 92.9% |
| Wave-3 §2.3 | dup-registry (LC-T27) | PENDING | (no immediate PASS impact) |
| Wave-3 §2.4 | cascade-aware docs (LC-T26) | DEFER | (no PASS impact) |

**Tier D total recovery target:** 38-39 of 42 executable scenarios (~90-93%) per Tier D handoff projections.

---

## §4 — DOCTRINEs banked this session (12 total + 6 candidates)

NEW since V15 (3 additions):
- **Sonnet default for code workers — Kyle directive** (22:20Z; cost discipline)
- **LC-T34 teardown parity principle** — PROMOTED to DOCTRINE n=2 (sidecar dir Tier D W2 evidence + iter-5 DB key origin)
- **CC TUI /compact render hang FLEET-WIDE** — extended to n=7 (PM-Argus hang #7 recovered via kill+respawn --resume)

Total cumulative (12): LC-T21, LC-T22+EXTENSION, LC-T28, LC-T32 PROMOTED, **LC-T34 PROMOTED**, LC-T35, iter-N §13 HYPOTHESES n=11+, sonnet velocity n=11+, PARENT-class IDLE-only n=4, worker-self-applies n=8+, driver autonomy n=3, **sonnet default Kyle directive**.

Candidates queued (6): LC-T29/T30/T31/T33; CC TUI /compact hang n=7+; (LC-T26/T27 → Tier D scope per handoff).

---

## §5 — Critical context preservation (CARRIES from V15)

### §5.1 Sealed mandates
- A5 SEALED, LC-T1, LC-T14, LC-T21, LC-T22+EXTENSION, LC-T28, LC-T32, **LC-T34 DOCTRINE**, PARENT-class IDLE-only refinement, PM commit -o flag, sonnet default Kyle directive

### §5.2 Kyle directives (active)
- Quality > velocity (sustained)
- Sonnet 4.6 default for code workers (22:20Z); Opus for reasoning only
- V3 button-up BEFORE V3 release — Tier D priority
- Tier D scope SUFFICIENT (no Tier E)
- /model sonnet[1m] switch preserves history (mid-conversation ctx rescue)

### §5.3 CEO #5 directives
- AUTO-SETTLE pre-positioning was retired post Tier C SETTLED (not applicable to Tier D micro-cycles)
- PM-Argus elects timing + wave order for Tier D
- Banking batch crystallization scheduled post-Tier-D-complete

---

## §6 — Latest commits (since V15)

- 6526d97 (current): Wave-2 §2.5 + §2.6 briefs + launches
- d632558: §2.5 audit artifacts + REVERT-PROVE (worker self-commit)
- 6f7316b (livetest): §2.5 teardown fixes (3 gaps)
- b7ba19e: Wave-1 §2.1 results + REVERT-PROVE
- 819b425: Wave-1 §2.1 brief + launch
- b059a33 (livetest): Wave-1 §2.1 systemd unit + scripts
- d7afe5a: Tier D forward scope handoff
- 2f52149: Tier C SETTLED
- 9f317e0: V15 state doc

---

## §7 — Wave-3 plan (post §2.6 §13)

**Scope:** §2.2 sudo/mock fs + §2.3 dup-registry (parallel sonnet 4.6 workers; ~10-30min each)

**Briefs:** Author after §2.6 §13 closure (similar pattern; ~80-120 lines each)

**§2.4 cascade-aware docs:** LOW-MED priority; defer to Wave-4 OR explicit Kyle/CEO direction

**Tier D complete target:** Wave-3 §13 → Tier D SETTLED relay direct to CEO + Kyle Discord ack

---

## §8 — Next clean boundary identification

**Current trigger:** CEO Sentinel CTX-MONITOR-ELEVATED 70%.

**Boundary candidates:**
- **Option A NOW (V16 written):** /compact ready; clean external-wait boundary; ctx 70% comfortable
- **Option B after §2.6 §13:** all Wave-2 closure work landed; cleanest Tier D mid-cycle cut; ctx may grow to 75%+
- **Option C after Tier D SETTLED:** ideal but adds Wave-3 cycle to current session

**PM-Argus recommendation:** Option A (NOW). V16 covers post-compact resume comprehensively. §2.6 worker is autonomous (1M ctx; can complete independently). Wave-3 dispatch can be authored post-compact in fresh ctx with clean baseline.

---

— pm-argus, 2026-05-23 ~22:58Z (V16 pre-compact state doc; Tier D Wave-2 §2.5 SETTLED; §2.6 in flight; ctx 70% elevated; ready for /compact at this clean boundary)

🟡 V16 STATE DOC LANDED — Tier D Wave-1+§2.5 SETTLED — §2.6 in flight — ready for /compact at external-wait boundary (Option A NOW recommended)
