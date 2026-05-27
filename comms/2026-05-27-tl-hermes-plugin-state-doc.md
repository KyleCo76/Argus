# tl-hermes-plugin — session state-doc (recovery insurance)

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Why now:** orchestrator-daemon went DOWN (RAM-leak window) mid-session; writing this so a fleet-restart disruption is recoverable instantly. **Posture:** AGREED contract done; P-W1 prepped; dispatch BLOCKED on daemon; awaiting pm-artemis disposition.

## DONE this session
- Bootstrap complete; Aletheia claimed (scope pm-artemis, create-sub-entries); V3-pivot memory `v3-pivot-canonical-supersede-tl-hermes-plugin` written.
- **Plugin↔Hermes-server contract AGREED v1.0** (1-round LC-T9 with PM-Hermes) — `comms/2026-05-27-tl-hermes-plugin-server-contract-AGREED.md`, commit **1e6e211**. pm-artemis ACCEPTED + GO'd P-W1..5 dispatch.
- Track-P decomposition (5 workers) — `comms/2026-05-27-tl-hermes-plugin-track-p-decomposition.md`.
- P-W worker launcher `launch-phase-3p-worker.sh` (commit **54c9810**).
- **P-W1 FULLY PREPPED:** key `~/.aletheia/keys/phase-3p-broker-client-w1.key` (minted) + brief `/tmp/phase-3p-broker-client-w1-initial-prompt.txt` (written).

## CURRENT STATE — UNPARKED, daemon-less, P-W2+P-W3 IN FLIGHT
- **V2 orchestrator-daemon RETIRED FOR GOOD** (Kyle/CEO 2026-05-27 — V3 replaces it; NO restart, NO re-register). Comms = send-keys (L0) + Sentinel permanently. Aletheia UNAFFECTED. Orphaned sidecars harmless. Per `comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md`.
- **Launcher DAEMON-LESS + VALIDATED** (commit 282e277): pre-trust settings.json bypassPermissions (security: ACCEPT-interim per pm-artemis, sandboxing→CEO/V3); plain `claude --model sonnet`; PANE-READY verify; L0 worker comms.
- **P-W1 DONE + INDEPENDENTLY VERIFIED + exited** — `plugins/hermes/hermes_client.py` (broker client + HermesTransport seam + Live LOUD-stub + Fake double + SendState/ReadState enums + result/row models), commit **1c17be7**. I ran pytest 4/4 + ruff + pyright 0err + read module/tests (faithful to AGREED §1; real tests + msg_id revert-prove). P-W2/3/5 import from it.
- **P-W2 IN FLIGHT** (window claude:phase-3p-send-read-routing-w2, session f2191123...): OWNS tool_shim.py restructure — wires send_message/read_message via broker + routing intercept (resolve_address) + sender attribution (caller_ctx.agent_id, #60-B) + drops V2 message_type/urgency.
- **P-W3 IN FLIGHT** (window claude:phase-3p-internal-send-schedule-w3, session ec5de78a...): NEW modules internal_send.py (artemis_hermes_send_internal) + scheduler.py (scheduled_messages 0012 dequeue/deliver/cancel, one-shot, deterministic — no poll-loop). Non-conflicting with tool_shim.

## NEXT ACTIONS
1. **Await P-W2 + P-W3 L0 reports** → INDEPENDENTLY VERIFY each (pytest/ruff/pyright + read module+tests for vacuity/contract-faithfulness) → exit each.
2. **After P-W2 lands** (tool_shim restructure committed): dispatch **P-W4** (kill_agent→process_tree_sigkill + spawn vs FROZEN verify_launch, connection_active-refined; PANE_READY is the daemon-less spawn verify today) + **P-W5** (9 internal tools in tool_shim + manifest event-names + hermes.* emit-wiring — coordinate emit names w/ TL-Argus core registry). Both edit tool_shim → follow P-W2's pattern.
3. **Track-P SHIP-GATE: FULL three-review-gate** (§8 integration tests + spoof/attribution) per pm-artemis. Incremental `-o` commits; L0 reports to pm-artemis at milestones.

## SUBSTRATE / OPS
- My sidecar reg LAPSED ("Not registered") — EXPECTED (daemon RAM leak). **L0 send-keys ONLY** for comms (pm-artemis claude:pm-artemis; pm-hermes claude:pm-hermes; workers report to claude:tl-hermes-plugin). **Do NOT re-register my sidecar** (breaks MCP → context loss) — per `comms/2026-05-27-pm-artemis-substrate-directive-L0.md`. Daemon restart is the fleet-wide fix (CEO+Kyle).
- The recurring `#HERMES-WAKE` is the known wake-loop persistence for an already-delivered msg (can't clear while dereg'd) — harmless.

## OUTSTANDING CROSS-LINKS
- **TL-Argus (via pm-artemis):** the `connection_active` precision on `verify_launch` REGISTERED (AGREED §5) — pm-artemis relaying under frozen-iface change-control.
- **PM-Hermes:** §9 fully AGREED; residual [PIN-AT-BUILD] items (correlation token field-placement, solo re-point/re-push) are Hermes-internal, non-blocking for plugin build against §1.

## KEY REFS
AGREED contract (spine) · decomposition · `comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md` · `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` · event-name table · Aletheia `v3-pivot-canonical-supersede-tl-hermes-plugin`.
