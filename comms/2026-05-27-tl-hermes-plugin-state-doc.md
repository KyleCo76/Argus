# tl-hermes-plugin — session state-doc (recovery insurance)

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Why now:** orchestrator-daemon went DOWN (RAM-leak window) mid-session; writing this so a fleet-restart disruption is recoverable instantly. **Posture:** AGREED contract done; P-W1 prepped; dispatch BLOCKED on daemon; awaiting pm-artemis disposition.

## DONE this session
- Bootstrap complete; Aletheia claimed (scope pm-artemis, create-sub-entries); V3-pivot memory `v3-pivot-canonical-supersede-tl-hermes-plugin` written.
- **Plugin↔Hermes-server contract AGREED v1.0** (1-round LC-T9 with PM-Hermes) — `comms/2026-05-27-tl-hermes-plugin-server-contract-AGREED.md`, commit **1e6e211**. pm-artemis ACCEPTED + GO'd P-W1..5 dispatch.
- Track-P decomposition (5 workers) — `comms/2026-05-27-tl-hermes-plugin-track-p-decomposition.md`.
- P-W worker launcher `launch-phase-3p-worker.sh` (commit **54c9810**).
- **P-W1 FULLY PREPPED:** key `~/.aletheia/keys/phase-3p-broker-client-w1.key` (minted) + brief `/tmp/phase-3p-broker-client-w1-initial-prompt.txt` (written).

## SHIP-GATE FINDINGS (tracked — address at the full three-review-gate)
- **F1 [P-W2, MEDIUM] `effective_sender` delivery gap:** in `tool_shim.send_message`, after the II.7 ACL gate PASSES, `sender_uuid` is NOT set to `effective_sender` — `broker.send` always delivers as `caller_ctx.agent_id`, while the audit row records `final_effective_sender_at_recipient=effective_sender`. Audit↔delivery inconsistency; breaks send-as-authorized-identity (Kyle item e). Fix = after `permission.allowed`, set `sender_uuid=effective_sender` + test. NOTE: tied to the ACL gate's hardcoded `relationship="unrelated"` (preserved-V2 partial-gate) — resolve `effective_sender` semantics holistically at the ship-gate. Core #60-B trust root (sender=caller_ctx, no caller-spoof) IS correct; non-propagating (P-W4/W5 use the clean seams, not this logic).

## CURRENT STATE — UNPARKED, daemon-less; P-W1/P-W2/P-W3 DONE+VERIFIED; P-W4 next
- **V2 orchestrator-daemon RETIRED FOR GOOD** (Kyle/CEO 2026-05-27 — V3 replaces it; NO restart, NO re-register). Comms = send-keys (L0) + Sentinel permanently. Aletheia UNAFFECTED. Orphaned sidecars harmless. Per `comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md`.
- **Launcher DAEMON-LESS + VALIDATED** (commit 282e277): pre-trust settings.json bypassPermissions (security: ACCEPT-interim per pm-artemis, sandboxing→CEO/V3); plain `claude --model sonnet`; PANE-READY verify; L0 worker comms.
- **P-W1 DONE + INDEPENDENTLY VERIFIED + exited** — `plugins/hermes/hermes_client.py` (broker client + HermesTransport seam + Live LOUD-stub + Fake double + SendState/ReadState enums + result/row models), commit **1c17be7**. I ran pytest 4/4 + ruff + pyright 0err + read module/tests (faithful to AGREED §1; real tests + msg_id revert-prove). P-W2/3/5 import from it.
- **P-W2 DONE+VERIFIED+exited** — `tool_shim.py` restructure: send_message/read_message via broker + routing intercept (resolve_address) + #60-B attribution + dropped V2 message_type/urgency + clean get_broker()/get_resolver_conns() seams (P-W4/W5 follow). commit **b202f06**; pytest 9/9 scoped; ruff/pyright clean. 1 tracked finding F1.
- **P-W3 DONE+VERIFIED+exited** — `internal_send.py` (artemis_hermes_send_internal, NOT session-facing, msg_id passthrough, failure-seam) + `scheduler.py` (0012 schedule/cancel/dequeue_and_deliver; one-shot pending→fired; deterministic pure-fn, NO poll-loop; catch-up; emit seam). commit **5df6bc0**; full plugin pytest 28/28; ruff/pyright clean.

## NEXT ACTIONS
1. **Dispatch P-W4** (kill_agent→process_tree_sigkill no-orphan-PID + spawn vs FROZEN verify_launch; PANE_READY is the daemon-less spawn-verify today, connection_active is V3-future). Edits tool_shim.py → follows P-W2's seam pattern. Verify → exit.
2. **THEN dispatch P-W5** (SEQUENCED after P-W4 — both edit tool_shim.py in the SAME working tree; concurrent edits clobber): 9 internal tools in tool_shim (register_name/deregister_name→resolver, list_agents/audit_query→core, budget→P5 stub, ack→hermes_read, dlq→broker.dlq) + manifest event-names + hermes.* emit call-sites (coordinate names w/ TL-Argus core registry). Verify → exit.
3. **Track-P SHIP-GATE: FULL three-review-gate** (§8 integration tests + spoof/attribution) per pm-artemis — INCLUDING finding F1 (effective_sender). Incremental `-o` commits; L0 reports at milestones.

## SUBSTRATE / OPS
- My sidecar reg LAPSED ("Not registered") — EXPECTED (daemon RAM leak). **L0 send-keys ONLY** for comms (pm-artemis claude:pm-artemis; pm-hermes claude:pm-hermes; workers report to claude:tl-hermes-plugin). **Do NOT re-register my sidecar** (breaks MCP → context loss) — per `comms/2026-05-27-pm-artemis-substrate-directive-L0.md`. Daemon restart is the fleet-wide fix (CEO+Kyle).
- The recurring `#HERMES-WAKE` is the known wake-loop persistence for an already-delivered msg (can't clear while dereg'd) — harmless.

## OUTSTANDING CROSS-LINKS
- **TL-Argus (via pm-artemis):** the `connection_active` precision on `verify_launch` REGISTERED (AGREED §5) — pm-artemis relaying under frozen-iface change-control.
- **PM-Hermes:** §9 fully AGREED; residual [PIN-AT-BUILD] items (correlation token field-placement, solo re-point/re-push) are Hermes-internal, non-blocking for plugin build against §1.

## KEY REFS
AGREED contract (spine) · decomposition · `comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md` · `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` · event-name table · Aletheia `v3-pivot-canonical-supersede-tl-hermes-plugin`.
