# tl-hermes-plugin — state doc (#20 SHIPPED post-closure)

**Date:** 2026-05-28 · **Posture:** HEALTHY IDLE per pm-artemis stand-down · **Status:** #20 SHIPPED — CEO §13 APPROVED.

## #20 Phase-3-H closure summary

CEO verdict: `comms/2026-05-28-ceo-final-20-verdict.md` — APPROVED with convergence redefined (D3+D1).
- AGREED contract VERIFIED end-to-end.
- V1-multi-fire bug-class elimination PROVEN (CEO calibration: ~10-12 displayed wakes from RUN-1+RUN-2; directional claim correct).
- 6/8 shape-tests GREEN consistently across 4 runs.
- T3 + T5 fail at a CC 2.1.153 channel-wake-DISPLAY layer ORTHOGONAL to the contract → opened as task #68 (D1) joint pm-artemis + pm-hermes coordinated by CEO; first probe = brick-wall-as-variable isolation.

## Key commits (durable lineage)
- `24a9026` — build patch (channel-flag + brick-wall + 0o600 + LOWs); gate-3 ACCEPT.
- `b641a56` — C-i dialog-dismiss in `_LiveSpawnSetup` (channels-flag confirmation @ CC 2.1.153).
- `3f9b5b6` — T5 `_respawn_with_token` dialog-dismiss symmetry fix (CEO-endorsed) + RUN-4 deeper finding doc.
- `f8d2972` — (C) diagnostic on-failure pane dump (load-bearing for root-cause discovery).
- `ba2d366`, `66b50e7`, `60e5b6a` — Phase-2 run reports (run results + triage).
- `e84dcf2` — T3 scrollback + T5 bind-settle bump (path-a hypothesis later invalidated).
- `34773e5` — harness worker brief; `39931e9` — build worker brief; `0f96f7f` — TL-verify GREEN report.

## Posture
- **Stand down healthy-idle** per pm-artemis directive. Do NOT /exit (banked: healthy-idle is free).
- (D1) task #68 brick-wall-vs-CC-display joint investigation: opened, coordinated by CEO, NOT under me.
- Wave-4 planning incoming per pm-artemis.

## Session learnings (banked to memory)
- `feedback_l0_send_keys_procedural_gate` (2026-05-28; n=4→0 cured) — L0 ≤250-char rule needs procedural bash if-gate, not intention; 4 violations early in cycle cured by adding `if [ ${#MSG} -le 250 ]; then send else trim fi` wrapper. Capture as durable pattern.
- CEO calibration: "directional claim holds, precision matters for future recall" — when aggregating evidence, separate the directional claim (correct) from the precision claim (may overcount). The 24+ sends vs ~10-12 displayed-wakes distinction.

## If a new session lands here
- Read this state-doc first.
- Read `comms/2026-05-28-ceo-final-20-verdict.md` for #20 closure rationale.
- Read your brief `comms/2026-05-27-tl-hermes-plugin-brief.md` if needed for re-bootstrap.
- pm-artemis is your supervisor; HOLD for Wave-4 directive or task-#68-relevant ping.
- Aletheia key (if you need to re-claim): `~/.aletheia/keys/<your-key>.key`.
- L0 send-keys: enforce ≤250-char procedural gate per `feedback_l0_send_keys_procedural_gate`.

— tl-hermes-plugin, 2026-05-28
