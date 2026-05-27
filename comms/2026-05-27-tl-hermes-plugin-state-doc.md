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

- **F2 [P-W4, LOW/integration] spawn/kill production-default is LOUD-stub:** `argus.exec.session_safety` EXISTS (P-W4 imports the real `KillResult`/`LaunchResult`/`ReadinessCheck` — no dup/divergence), but `get_spawn_primitives()` defaults to `_LoudSpawnPrimitives`. Ship-gate: wire the production default to an adapter over `argus.exec.session_safety.{verify_launch,process_tree_sigkill}` once confirmed stable (mirrors the `LiveHermesTransport` Track-H stub). Safe as-is (per brief).

## CURRENT STATE — UNPARKED, daemon-less; P-W1..P-W4 DONE+VERIFIED+exited; P-W5 IN FLIGHT (final)
- **V2 orchestrator-daemon RETIRED FOR GOOD** (Kyle/CEO 2026-05-27 — V3 replaces it; NO restart, NO re-register). Comms = send-keys (L0) + Sentinel permanently. Aletheia UNAFFECTED. Orphaned sidecars harmless. Per `comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md`.
- **Launcher DAEMON-LESS + VALIDATED** (commit 282e277): pre-trust settings.json bypassPermissions (security: ACCEPT-interim per pm-artemis, sandboxing→CEO/V3); plain `claude --model sonnet`; PANE-READY verify; L0 worker comms.
- **P-W1 DONE + INDEPENDENTLY VERIFIED + exited** — `plugins/hermes/hermes_client.py` (broker client + HermesTransport seam + Live LOUD-stub + Fake double + SendState/ReadState enums + result/row models), commit **1c17be7**. I ran pytest 4/4 + ruff + pyright 0err + read module/tests (faithful to AGREED §1; real tests + msg_id revert-prove). P-W2/3/5 import from it.
- **P-W2 DONE+VERIFIED+exited** — `tool_shim.py` restructure: send_message/read_message via broker + routing intercept (resolve_address) + #60-B attribution + dropped V2 message_type/urgency + clean get_broker()/get_resolver_conns() seams (P-W4/W5 follow). commit **b202f06**; pytest 9/9 scoped; ruff/pyright clean. 1 tracked finding F1.
- **P-W3 DONE+VERIFIED+exited** — `internal_send.py` (artemis_hermes_send_internal, NOT session-facing, msg_id passthrough, failure-seam) + `scheduler.py` (0012 schedule/cancel/dequeue_and_deliver; one-shot pending→fired; deterministic pure-fn, NO poll-loop; catch-up; emit seam). commit **5df6bc0**; full plugin pytest 28/28; ruff/pyright clean.

- **P-W4 DONE+VERIFIED+exited** — `tool_shim.spawn` (issue_launch→verify_launch readiness=BOTH/connection_active→register+hermes.spawn.succeeded+argus.session.registered; fail→.failed+launch_failed+sigkill self-clean+teardown-parity rmtree+DELETE row; .succeeded ONLY post-verify) + `kill_agent` (→process_tree_sigkill PA-1, no bare op, emits requested/succeeded/deregistered, KillResult evidence). SpawnPrimitives/SpawnSetup/EmitFn seams; real frozen types imported from argus.exec.session_safety. commit **1557753**; pytest 36/36. No-orphan revert-prove NON-VACUOUS (sigkill_calls populated ONLY by real primitive). 1 tracked note F2.
- **P-W5 IN FLIGHT** (window claude:phase-3p-tools-manifest-events-w5, session 7f30ff2d...): 8 remaining tools (ack→broker.read, dlq→broker.dlq by caller, list_agents→registry, register/deregister→resolver, audit→audit DB, budget→LOUD seam) + manifest event-names (§3 item3) + hermes.message.* emit call-sites. Brief has the CEO/H1 real-code-path revert-prove std baked in.

## NEXT ACTIONS
1. **Await P-W5 L0 report** → INDEPENDENTLY VERIFY (pytest/ruff/pyright + read; CODE-TRACE revert-proves for non-vacuity per CEO/H1 — esp. manifest no-stale-V2-name + emit canonical-names) → exit.
2. **Track-P SHIP-GATE: FULL three-review-gate** (pm-artemis directive): §8 integration tests end-to-end (msg_id round-trip, single-status, spoof/attribution) across all 5 workers' modules + revert-prove non-vacuity (pm-artemis also checks). ADDRESS findings: **F1** effective_sender delivery (+ holistic II.7 relationship semantics), **F2** wire spawn/kill prod-default to argus.exec.session_safety. Then report Track-P COMPLETE to pm-artemis.
3. Incremental `-o` commits on v3-build; L0 reports at milestones.

## SUBSTRATE / OPS
- My sidecar reg LAPSED ("Not registered") — EXPECTED (daemon RAM leak). **L0 send-keys ONLY** for comms (pm-artemis claude:pm-artemis; pm-hermes claude:pm-hermes; workers report to claude:tl-hermes-plugin). **Do NOT re-register my sidecar** (breaks MCP → context loss) — per `comms/2026-05-27-pm-artemis-substrate-directive-L0.md`. Daemon restart is the fleet-wide fix (CEO+Kyle).
- The recurring `#HERMES-WAKE` is the known wake-loop persistence for an already-delivered msg (can't clear while dereg'd) — harmless.

## OUTSTANDING CROSS-LINKS
- **TL-Argus (via pm-artemis):** the `connection_active` precision on `verify_launch` REGISTERED (AGREED §5) — pm-artemis relaying under frozen-iface change-control.
- **PM-Hermes:** §9 fully AGREED; residual [PIN-AT-BUILD] items (correlation token field-placement, solo re-point/re-push) are Hermes-internal, non-blocking for plugin build against §1.

## KEY REFS
AGREED contract (spine) · decomposition · `comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md` · `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` · event-name table · Aletheia `v3-pivot-canonical-supersede-tl-hermes-plugin`.
