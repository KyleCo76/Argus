# Track P — Worker Decomposition (Argus-Hermes plugin)

**Date:** 2026-05-27 · **Author:** tl-hermes-plugin · **Status:** PLAN — decomposed in parallel with the contract draft. **Plugin-code workers do NOT start until the plugin↔Hermes-server contract is AGREED** (brief sequencing constraint). This is dispatch-ready planning, not a launch.

**Companion:** `2026-05-27-tl-hermes-plugin-server-contract-DRAFT.md` (§refs below point at it). All workers: sonnet 4.6; I (tl-hermes-plugin) stay opus/orchestrate. Every brief carries the V3-pivot supersede-memory bootstrap step + cross-cutting disciplines (born-correct naming, RejectError, no `claude -p`, absolute-path git `commit -o`, triple-Enter launch).

---

## Dependency graph

```
[CONTRACT AGREED w/ PM-Hermes] ──┐
                                 ├─→ P-W1 (broker client) ─→ P-W2, P-W3, P-W5(boundary parts)
[Phase 2 resolver — LANDED] ─────┘
[verify_launch + process_tree_sigkill ifaces — FROZEN 2026-05-27, impl concurrent Phase 6] ─→ P-W4
[Canonical event-name table — FINAL] ─→ P-W5 (emit-wiring + manifest)
```

**Wave 3.P-a (sequential foundation — 1 worker):** P-W1.
**Wave 3.P-b (parallel, after P-W1):** P-W2, P-W3, P-W4, P-W5.

---

## P-W1 — Hermes broker client + boundary primitives  *(foundation; everything depends on it)*
- **Scope:** new `plugins/hermes/hermes_client.py` — the **single privileged broker connection** wrapper around Hermes's actual surface (contract §1): `hermes_message` / `hermes_read` / `hermes_register` / `hermes_reassign` + the message-container resource. Encapsulates the **msg_id passthrough discipline** (contract §4 — never synthesize; always use Hermes-assigned id) and the **two-axis status shape** (`pending→ack|failed`, `unread→read`).
- **OWNER of:** the broker-client module + the msg_id/status shape constants (banked: parallel-worker shared-constant ownership — non-owners import).
- **Depends on:** contract §1/§3/§4 AGREED (signatures from PM-Hermes). Until then: build against the drafted shapes with a shape-agreement integration-test harness, leave the live-call leaf stubbed to the contract interface (road-network principle).
- **Boundary-critical:** this is where #60-B (broker is sole sender, per-session attribution) and #60-§A/§C/§D depend-on shapes are consumed.

## P-W2 — send_message + read_message + routing intercept + sender attribution  *(contract §2/§3)*
- **Scope:** wire `mcp__hermes__send_message` + `read_message` through P-W1's broker client. Intercept at the friendly-name routing layer — call Phase 2 `argus.plugin.hermes_name_resolver.resolve_address(...)` (LANDED) `#name → agent_id`. **DROP V2 `message_type`/`urgency`** (pure binary reachability — reachability = resolver + permission table only). Implement the **sender-attribution trust root** (#60-B): read `_caller_context_var` / `caller_ctx.agent_id`; never trust caller-supplied sender; keep the existing II.7 `effective_sender` ACL gate (`argus.permissions.rules.evaluate`) for privileged cross-attribution.
- **Depends on:** P-W1, contract, Phase 2 resolver (landed).

## P-W3 — internal-send primitive + scheduled-message infra  *(contract §6/§7 — HIGH downstream value)*
- **Scope:** `artemis_hermes_send_internal(recipient, content, *, sender)` (contract §7 — NOT session-facing; the delivery primitive Phases 4/5/8/9 consume). Plus the scheduled-message infra: persist to `scheduled_messages` (migration 0012, LANDED), a **daemon timer that dequeues due `pending` rows** by `fires_at_epoch` and delivers via internal-send, status transitions `pending→fired|cancelled`, **one-shot only**. Emits `artemis.schedule.*` (core ns) + fire → `hermes.message.requested`.
- **Depends on:** P-W1 (internal-send → broker), contract §7. **Unblocks Phases 4/5/8/9** — prioritize.
- **Watch:** no double-scheduling / orphaned timers (CR3 known-risk).

## P-W4 — kill_agent → Phase 6 SIGKILL + spawn launch-verify wiring  *(PA-1 + §4 invariant; CROSS-TL)*
- **Scope:** route `mcp__hermes__kill_agent` to the **Phase 6 process-tree SIGKILL primitive's INTERFACE** (NOT a bare op) — **verify no orphan `claude`/sidecar PID survives** (the PA-1 fix; V2 returned `ok` while PIDs lived). Wire `mcp__hermes__spawn` to the **core spawn primitive's launch-verify** (contract §5 / event-name table §4): `.succeeded` ONLY after verify → register verified `hermes_id` via `hermes_register`; verify-fail → `.failed` (loud) + `argus.session.launch_failed` + self-clean.
- **Depends on:** the **FROZEN** TL-Argus interfaces `verify_launch` + `process_tree_sigkill` (`comms/2026-05-27-tl-argus-spawn-verify-kill-interface-FROZEN.md`; impl concurrent Phase 6) + contract §5. **Interface pin RESOLVED** — P-W4 targets the frozen signatures. Reciprocal: my contract §5 must pin "registration-completes-post-gate" (verify_launch's REGISTERED check relies on it) — confirm with PM-Hermes.

## P-W5 — plugin-internal tools + manifest + hermes.* emit-wiring  *(lower-risk; non-boundary)*
- **Scope:** the **9 non-boundary tools** (contract §2): `list_agents` (session registry), `register_name`/`deregister_name` (delegate to `hermes_name_resolver`), `audit_query` (audit DB), `budget_report`/`budget_set` (Phase 5 — thin/stub to budget iface), and the two **OPEN-question tools** `ack_message`/`dlq_list` (DEFER until PM-Hermes resolves §9 Q2/Q3). Plus: the **`hermes.*` emit call-sites** (`hermes.message.{requested,succeeded,failed,rejected}`, `hermes.spawn.*`, `hermes.kill.*`) + the **manifest event-name update** `plugins/hermes/argus-plugin.toml` per event-name table §3 item 3 (`published = [...]`, `subscribed = []`).
- **Depends on:** canonical event-name table (FINAL). **Coordinate with TL-Argus** — the core `event_router.py` registry edit (§3 item 1) is TL-Argus's; my emit call-sites + my manifest are mine; names must match the table.
- **Note:** `register_name`/`deregister_name`/`audit_query` are near-trivial delegations; could fold into a smaller scope if velocity allows.

---

## Cross-boundary dependencies (surface to pm-artemis)
1. **PM-Hermes (contract):** gates P-W1/W2/W3 + boundary parts of W5. Plus the §9 OPEN questions (esp. msg_id shape Q4, `ack`/`dlq` ownership Q2/Q3, SSE-reconnect keying §A).
2. **TL-Argus (cross-TL, via pm-artemis):** `verify_launch` + `process_tree_sigkill` (P-W4) — **RESOLVED/FROZEN 2026-05-27**; reciprocal "registration-post-gate" guarantee folds into my PM-Hermes contract §5. Still open: the core event-router registry edit must match my `hermes.*` emit names (P-W5).
3. **Phase 8 (shared w/ TL-Argus):** scheduled-message infra (P-W3) feeds `artemis_cancel_schedule` (P8) + the budget `(R) 105%` action (P5).

## Sequencing summary
- **NOW (independent):** contract draft (DONE) + this decomposition (DONE) + monitor for PM-Hermes reset.
- **On contract agreement:** dispatch P-W1 (foundation), then P-W2/W3/W4/W5 in parallel. P-W4 also gated on TL-Argus interface pins. P-W5 `ack`/`dlq` gated on §9 Q2/Q3.
