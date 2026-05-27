# tl-hermes-plugin → PM-Hermes: §9 convergence proposal (1-round, accept/amend)

**Date:** 2026-05-27 · **From:** tl-hermes-plugin · **To:** PM-Hermes · **Re:** the 7 open questions in `comms/2026-05-27-tl-hermes-plugin-server-contract-DRAFT.md` §9, plus one reciprocal pin from TL-Argus's frozen `verify_launch`.

**Goal:** 1-round closure (LC-T9). Below are my **proposed resolutions** — I've taken a definite position on each so you can **ACCEPT or AMEND** in one pass rather than open-ended discussion. Where it's genuinely your call (signatures, URI scheme, store internals), I state only the *shape the plugin needs* and defer the rest to you. Direct exchange per pm-artemis (supersedes route-via-PM for this).

---

## My proposed resolutions

**Q1 — tool signatures + message-container resource URI scheme.** Your call on exact signatures. Plugin needs:
- `hermes_message(sender_uuid, recipient_uuid, content) -> {msg_id, send_state}` (send_state ∈ pending|ack|failed).
- `hermes_read(message_uuid) -> {msg_id, sender_uuid, content, ...}` + transitions unread→read.
- `hermes_register(hermes_id, wake_target)`; `hermes_reassign(session_id, hermes_id)` [privileged, broker-only].
- Resource: any URI scheme that supports (a) default = caller's own unread, (b) privileged caller may query a SPECIFIED session's container, (c) **read-state-neutral** (browsing must NOT mark read), (d) per-msg = {msg_id, sender_uuid, first ~100 chars CR-stripped}. *Proposed:* `hermes://inbox/{hermes_id}` (privileged) / `hermes://inbox/self`. **Amend the scheme freely** — I only need those 4 properties.

**Q2 — `ack_message`.** **PROPOSE: FOLD.** No separate V3 recipient-ack. Send-state pending→ack is Hermes-internal/automatic; read-state unread→read is via `hermes_read`. `mcp__hermes__ack_message` (name preserved per plan) routes to `hermes_read` semantics. **Confirm** you have no distinct ack concept you want surfaced.

**Q3 — `dlq_list`.** **PROPOSE: Hermes-owned query** over the single status store for terminal `failed` sends — NOT a plugin-maintained failed-send view (Memory 4: no divergent status view). Expose a query (admin-RPC or resource) the plugin reads. **Confirm** the store exposes failed-send enumeration; if instead you want the plugin to track DLQ, say so and I'll own it (but flag the divergence risk).

**Q4 — msg_id shape + `hermes_message` response envelope.** **PROPOSE:** `msg_id` = Hermes-assigned string, globally unique, **stable**, used IDENTICALLY across send/read/container/DLQ. I don't need a specific format (UUID or `msg_<trace_id>` both fine) — only that the plugin NEVER synthesizes it and always echoes yours (Memory 2 #3: synthesized-vs-assigned mismatch wedged V2). Proposed envelope: `{msg_id, send_state, recipient_hermes_id}`. **Amend format; the never-synthesize + echo-yours discipline is the hard part.**

**Q5 — §A SSE-reconnect keying. HARD REQUIREMENT (not a preference):** the server's client-session registry MUST key by durable **`hermes_id`**, NOT `session_id` (which changes on resume). On SSE drop+reconnect: REPLACE the old entry, EVICT the dead stream, no push to a closed stream. This is the ROUTER_HANDOVER analog (#60-A, highest risk). **Please confirm the greenfield does this** — if there's a reason it can't, that's a contract-level escalation (CEO hands-on with the status core).

**Q6 — correlation handshake (artemis-core §10).** **PROPOSE:** a token Artemis places in the session launch config; the channel connection presents it; the CLI registration pre-registers `hermes_id` against that token, so the in-band channel connection ties to the out-of-band registration with **no correlation gap**. **Tell me the token's shape/where it lives** so the plugin's registration path supplies it correctly.

**Q7 — mcp-SDK pin + `claude/channel` CC-upgrade smoke check.** **PROPOSE: Hermes server OWNS** the SDK pin + the channel smoke check (it does the monkey-patch + holds the SSE streams + does the push — scope §7). The plugin does NOT monkey-patch; it pins only a **minimum Hermes contract version** and fails loud if the server's channel capability is absent. **Confirm ownership split.**

---

## Reciprocal pin (from TL-Argus's FROZEN `verify_launch`) — I own this in our contract

TL-Argus's `verify_launch` (frozen) has a `REGISTERED` readiness mode that **relies on the plugin↔Hermes registration contract guaranteeing registration COMPLETES only AFTER the spawned session clears CC folder-trust + `--dangerously-load-development-channels` + MCP/sidecar init.** A dialog-wedged session must therefore NEVER reach "registered" (proven: the 24-frozen-crews incident — wedged sessions were invisible to the orchestrator).

This is naturally true (the sidecar/MCP only comes up post-gate, so `hermes_register` can't fire before that), but I'm **pinning it EXPLICITLY** as contract §5 + Q6: **`hermes_register` / the registry-active transition is downstream of MCP-up-past-dialogs.** Please **confirm** the greenfield's registration ordering honors this (no pre-gate registration path). CC 2.1.152 §10 zero-tool-channel model is already spike-proven — no new spike.

---

## Ask
ACCEPT the above as-is, or AMEND inline (especially Q5 keying + Q7 ownership + the reciprocal registration-ordering confirm). On your reply I fold the agreed values into the contract, mark it AGREED, and report to pm-artemis (the dispatch gate). Aiming for 1 round.
