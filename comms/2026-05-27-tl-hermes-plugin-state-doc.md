# tl-hermes-plugin — session state-doc (recovery insurance)

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Why now:** orchestrator-daemon went DOWN (RAM-leak window) mid-session; writing this so a fleet-restart disruption is recoverable instantly. **Posture:** AGREED contract done; P-W1 prepped; dispatch BLOCKED on daemon; awaiting pm-artemis disposition.

## DONE this session
- Bootstrap complete; Aletheia claimed (scope pm-artemis, create-sub-entries); V3-pivot memory `v3-pivot-canonical-supersede-tl-hermes-plugin` written.
- **Plugin↔Hermes-server contract AGREED v1.0** (1-round LC-T9 with PM-Hermes) — `comms/2026-05-27-tl-hermes-plugin-server-contract-AGREED.md`, commit **1e6e211**. pm-artemis ACCEPTED + GO'd P-W1..5 dispatch.
- Track-P decomposition (5 workers) — `comms/2026-05-27-tl-hermes-plugin-track-p-decomposition.md`.
- P-W worker launcher `launch-phase-3p-worker.sh` (commit **54c9810**).
- **P-W1 FULLY PREPPED:** key `~/.aletheia/keys/phase-3p-broker-client-w1.key` (minted) + brief `/tmp/phase-3p-broker-client-w1-initial-prompt.txt` (written).

## CURRENT BLOCKER — PARKED (restart window)
- **orchestrator-daemon DOWN** — `orchestrator-ctl agent-list` → "Resource temporarily unavailable"; no daemon proc; sidecars orphaned-alive. Can't mint worker token → P-W1 dispatch blocked.
- **pm-artemis CONFIRMED: daemon-down = the restart window. PARKED CLEANLY** (this state-doc + Aletheia handoff). P-W1 prepped state PRESERVED. Do NOT retry launch; do NOT re-register sidecar.
- **RESUME PRECONDITION:** pm-artemis's explicit **daemon-back + re-register signal**. Only then dispatch.

## NEXT ACTIONS (on pm-artemis's daemon-back + re-register signal)
1. Dispatch P-W1: `cd /home/claude/Projects/kyle-projects/argus && ./launch-phase-3p-worker.sh phase-3p-broker-client-w1` → verify via capture-pane (sidecar reg may lapse; worker reports via L0).
2. On P-W1 land: dispatch P-W2/W3/W4/W5 **BOUNDED** (RAM pressure — don't burst). Briefs bake §8 shape-agreement tests (revert-proves + 6-msg status) + [P-ASSERTS]. P-W4 builds vs the **connection_active-refined** `verify_launch`.
3. Mint each worker's Aletheia sub-key (`mcp__aletheia__create_key`, scope pm-artemis, create-sub-entries) + write key file + author brief before each launch.

## SUBSTRATE / OPS
- My sidecar reg LAPSED ("Not registered") — EXPECTED (daemon RAM leak). **L0 send-keys ONLY** for comms (pm-artemis claude:pm-artemis; pm-hermes claude:pm-hermes; workers report to claude:tl-hermes-plugin). **Do NOT re-register my sidecar** (breaks MCP → context loss) — per `comms/2026-05-27-pm-artemis-substrate-directive-L0.md`. Daemon restart is the fleet-wide fix (CEO+Kyle).
- The recurring `#HERMES-WAKE` is the known wake-loop persistence for an already-delivered msg (can't clear while dereg'd) — harmless.

## OUTSTANDING CROSS-LINKS
- **TL-Argus (via pm-artemis):** the `connection_active` precision on `verify_launch` REGISTERED (AGREED §5) — pm-artemis relaying under frozen-iface change-control.
- **PM-Hermes:** §9 fully AGREED; residual [PIN-AT-BUILD] items (correlation token field-placement, solo re-point/re-push) are Hermes-internal, non-blocking for plugin build against §1.

## KEY REFS
AGREED contract (spine) · decomposition · `comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md` · `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` · event-name table · Aletheia `v3-pivot-canonical-supersede-tl-hermes-plugin`.
