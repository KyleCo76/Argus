# Tier D W2 Results — Teardown Parity Audit (§2.5)

**Worker:** tier-d-w2-teardown-parity-audit (sonnet 4.6 PR-A)
**Date:** 2026-05-23
**Parent:** pm-argus
**Run window:** ~22:40–22:55Z CDT (~15min wall-clock)

---

## §1 — Verdict Summary

| Gap | Description | Risk | Fix |
|---|---|---|---|
| **GAP-3** (FIXED) | test-ceo sidecar dir not cleaned on teardown | MEDIUM | `livetest-teardown.sh` Step 1.5 |
| **GAP-4** (FIXED) | test-ceo not marked DEAD in orchestrator on teardown | MEDIUM | `livetest-teardown.sh` Step 0 |
| GAP-6 (BONUS) | `.chaos-missing` backup not cleaned with `--reset-data` | VERY LOW | `livetest-teardown.sh` Step 3 bonus |
| GAP-1 (DEFERRED) | `.mcp.json` args not restored after spawn | LOW | Next spawn overwrites; no failure mode |
| GAP-2 (DEFERRED) | Log files accumulate | VERY LOW | Cosmetic; no functional impact |
| GAP-5 (DEFERRED) | `.mcp.json` token not restored | LOW | Next launch overwrites |
| GAP-7 (DEFERRED) | probe-hermes agent registrations not cleaned | LOW | Daemon restart clears |

**7 gaps found. 3 fixed. 4 deferred (all LOW/VERY LOW; documented rationale in PARITY-AUDIT.md).**

---

## §2 — Live Evidence of GAP-3 (LC-T34 in action)

Found at baseline (pre-fix):
```
/home/claude/Projects/argus-v2-livetest/run/orchestrator-livetest/sidecars/test-ceo/
├── pending-messages.json  (2 bytes; 2026-05-22 03:45)  ← stale from pre-Wave-1
└── wake-state.json        (185 bytes; 2026-05-22 03:47) ← stale from pre-Wave-1
```

The sidecar dir persisted from 2026-05-22 through the entire Tier C iteration cycle and Wave-1 work — across multiple teardown cycles — because `livetest-teardown.sh` never cleaned it. This is direct evidence of the LC-T34 pattern.

---

## §3 — Files Changed

| File | Change |
|---|---|
| `/home/claude/Projects/argus-v2-livetest/bin/livetest-teardown.sh` | MODIFIED: Step 0 (mark-dead) + Step 1.5 (sidecar cleanup) + GAP-6 bonus |
| `tier-d-w2-teardown-parity-audit/PARITY-AUDIT.md` | NEW: canonical audit artifact |
| `tier-d-w2-teardown-parity-audit/REVERT-PROVE.md` | NEW: LC-T32 revert-prove evidence |
| `tier-d-w2-teardown-parity-audit/results.md` | NEW: this file |

---

## §4 — Revert-Prove Summary (LC-T32)

| Phase | Action | Result |
|---|---|---|
| Phase 1 (WITHOUT fix) | Create stale test dir; unfixed rm-IPC-only | Dir + state files persist ✅ GAP CONFIRMED |
| Phase 2 (WITH fix) | Create stale test dir; fixed rm-rf | Dir absent ✅ FIX CONFIRMED |
| Phase 3 (REVERT+RESTORE) | Revert → gap re-confirmed → restore | Full cycle proved ✅ |

Proof in `REVERT-PROVE.md`.

---

## §5 — LC-T34 DOCTRINE Promotion

This audit surfaces **n=2** instance of the LC-T34 pattern:
- **n=1:** iter-4→iter-5 root cause — coordinator spawn missed DB key revocation (P9 fix)
- **n=2 (THIS AUDIT):** test-ceo spawn missed sidecar dir cleanup in `livetest-teardown.sh`

**LC-T34 promotes to DOCTRINE-tier at n=2** per brief §6 and forward scope handoff §6.1.

Pattern generalization (doctrine-level):
> Harness spawn that creates directories (sidecar dirs, data dirs, run dirs) MUST have teardown that removes those directories. Launch pre-flight IPC-file cleanup is NOT a substitute for teardown cleanup.

---

## §6 — Parity Assertion Baseline (post-fix)

| State Category | Pre-audit | Post-fix expected |
|---|---|---|
| Active livetest keys in main DB | 0 | 0 (unchanged; no new keys minted) |
| livetest keyfiles | 0 | 0 (unchanged) |
| test-ceo sidecar dir | **EXISTS (stale May-22)** | **CLEANED on next teardown** |
| `.chaos-missing` files | 0 | 0 (cleaned by --reset-data when present) |

---

— tier-d-w2-teardown-parity-audit, 2026-05-23 ~22:55Z CDT
🟢 TIER D W2 §2.5 COMPLETE — 7 gaps found — 3 fixed — 4 deferred — LC-T34 DOCTRINE-tier (n=2) — revert-prove confirmed
