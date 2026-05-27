# tl-hermes-plugin — session state-doc (recovery insurance)

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Why now:** orchestrator-daemon went DOWN (RAM-leak window) mid-session; writing this so a fleet-restart disruption is recoverable instantly. **Posture:** AGREED contract done; P-W1 prepped; dispatch BLOCKED on daemon; awaiting pm-artemis disposition.

## DONE this session
- Bootstrap complete; Aletheia claimed (scope pm-artemis, create-sub-entries); V3-pivot memory `v3-pivot-canonical-supersede-tl-hermes-plugin` written.
- **Plugin↔Hermes-server contract AGREED v1.0** (1-round LC-T9 with PM-Hermes) — `comms/2026-05-27-tl-hermes-plugin-server-contract-AGREED.md`, commit **1e6e211**. pm-artemis ACCEPTED + GO'd P-W1..5 dispatch.
- Track-P decomposition (5 workers) — `comms/2026-05-27-tl-hermes-plugin-track-p-decomposition.md`.
- P-W worker launcher `launch-phase-3p-worker.sh` (commit **54c9810**).
- **P-W1 FULLY PREPPED:** key `~/.aletheia/keys/phase-3p-broker-client-w1.key` (minted) + brief `/tmp/phase-3p-broker-client-w1-initial-prompt.txt` (written).

## CURRENT STATE — UNPARKED, daemon-less, P-W1 IN FLIGHT
- **V2 orchestrator-daemon RETIRED FOR GOOD** (Kyle/CEO 2026-05-27 — V3 replaces it; NO restart, NO re-register). Comms = send-keys (L0) + Sentinel permanently until V3 ships. Aletheia UNAFFECTED. Orphaned sidecars harmless (don't touch). Per `comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md`.
- **Launcher adapted DAEMON-LESS + VALIDATED** (commit 282e277): pre-trust `.claude/settings.json` bypassPermissions; plain `claude --model sonnet`; PANE-READY verify; L0 worker comms.
- **P-W1 DISPATCHED + validated** (session d5c96ac0..., window claude:phase-3p-broker-client-w1): reached ❯, pre-trust held, Aletheia OK, coding. Awaiting its L0 report-back (completes the new-pattern validation).

## NEXT ACTIONS
1. **On P-W1's L0 report** (proves report-back path): then dispatch P-W2/W3/W4/W5 **BOUNDED** (RAM healthy now, 24Gi, but stay bounded). Each: mint Aletheia sub-key (`mcp__aletheia__create_key` scope pm-artemis create-sub-entries) + key file + author brief + `./launch-phase-3p-worker.sh <agent-id>` + PANE-READY verify + capture-pane monitor.
2. Briefs bake §8 shape-agreement tests (revert-proves + 6-msg status) + [P-ASSERTS]. P-W4 builds vs the **connection_active-refined** `verify_launch` (PANE_READY is the daemon-less spawn verify today; REGISTERED/connection_active is V3 future runtime).
3. Three-review-gate at completions; incremental `-o` commits on v3-build; report to pm-artemis via L0 (file-pointer for substance).

## SUBSTRATE / OPS
- My sidecar reg LAPSED ("Not registered") — EXPECTED (daemon RAM leak). **L0 send-keys ONLY** for comms (pm-artemis claude:pm-artemis; pm-hermes claude:pm-hermes; workers report to claude:tl-hermes-plugin). **Do NOT re-register my sidecar** (breaks MCP → context loss) — per `comms/2026-05-27-pm-artemis-substrate-directive-L0.md`. Daemon restart is the fleet-wide fix (CEO+Kyle).
- The recurring `#HERMES-WAKE` is the known wake-loop persistence for an already-delivered msg (can't clear while dereg'd) — harmless.

## OUTSTANDING CROSS-LINKS
- **TL-Argus (via pm-artemis):** the `connection_active` precision on `verify_launch` REGISTERED (AGREED §5) — pm-artemis relaying under frozen-iface change-control.
- **PM-Hermes:** §9 fully AGREED; residual [PIN-AT-BUILD] items (correlation token field-placement, solo re-point/re-push) are Hermes-internal, non-blocking for plugin build against §1.

## KEY REFS
AGREED contract (spine) · decomposition · `comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md` · `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` · event-name table · Aletheia `v3-pivot-canonical-supersede-tl-hermes-plugin`.
