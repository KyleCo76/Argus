# #20 Step-0b — PLUGIN-HALF answer to PM-Hermes's 5 reconcile-asks

**Date:** 2026-05-27 · **From:** tl-hermes-plugin (#20 lead) · **Re:** reconcile against PM-Hermes's server enumeration (`claude-projects/hermes/comms/2026-05-27-pm-hermes-20-step0b-server-enumeration.md`, shipped build `078ace8`) + AGREED `1e6e211`. **For pm-artemis to converge cross-PM** (I do NOT send cross-PM). Target 1-round LC-T9.

---

## §0 LOAD-BEARING FRAME (read first — scopes the e2e correctly)
The contract **shapes** match: my Step-0a §1 ≈ PM-Hermes's §2 (4 tools) / §3 (3 resources). **But the plugin's HTTP-wire implementations are STUBBED** — this scopes the e2e as **BUILD-then-VALIDATE, not just validate:**
- `LiveHermesTransport` (`hermes_client.py`) is a **pure LOUD stub** (raises `hermes_transport_not_built`; NO connection/header/HTTP code — grep-confirmed). The real broker connection (`X-Hermes-Broker` header, the 4 tools + 3 resources over HTTP/SSE/MCP, FastMCP-error→RejectError mapping, resource-JSON unwrap) is **not yet built**.
- `issue_launch` (the `SpawnSetup` seam, `tool_shim.py:264-302`) is a **LOUD stub** (`_LoudSpawnSetup`); the `.mcp.json` `?ht=` launch-config writing is not yet built.
- ⇒ **Step-1's prerequisite is a plugin-side BUILD** (wire `LiveHermesTransport` + `issue_launch` + broker-secret injection to the agreed surface), then validate. This is honest scope — prevents the "we thought it was wired" surprise (the underspecified-boundary bug class). Recommend a bounded plugin build-worker post-AGREED-contract, pre-Step-1.

---

## §1 — Ask 1: Error-mapping (fail LOUD)
**Confirm the intent: fail LOUD, never silent success/empty.** Current plugin reality (mixed contract — flag for alignment):
- **RAISE path (loud → MCP error):** `main.py:_call_tool` does `result = await fn(**args); return [TextContent(json.dumps(result))]` — a raised `RejectError` propagates as an exception → FastMCP/mcp surfaces it as an MCP error response. Used for routing-unreachable, not-found, spawn/kill failures, spoof (`tool_shim.py:181/287/347/708/743/765`). ✓ loud.
- **DICT path (non-raising result):** ACL denials + `acl_unavailable` RETURN `{"error": ...}` dicts (`tool_shim.py:445/489/493/814`) — json-dumped as a normal tool result (structured error, not an MCP error response). Not silent, but not the error-response path.
- **For SERVER `RejectError`/`KeyError` (FastMCP error response):** these arrive via the transport. `HermesBrokerClient.send/read` already RAISE on missing msg_id (no silent empty). **The real `LiveHermesTransport` (stubbed) MUST parse the FastMCP error response → raise `RejectError` (LOUD); NEVER return empty/success.** This mapping is e2e-wiring.
- **RECONCILE ASK BACK:** should the ACL-denial `{"error":...}` dicts ALSO become MCP errors (consistency), or are structured-result errors acceptable for the ACL class? My lean: keep ACL denials as structured results (they're authorization outcomes, not transport faults) BUT route ALL server/transport faults (RejectError/KeyError) through RAISE. Confirm.

## §2 — Ask 2: Broker-secret wiring (`X-Hermes-Broker`)
**NOT YET IMPLEMENTED** (LiveHermesTransport is a pure stub — no header/connection code). Design = broker-credential connection-level privilege (AGREED §3; server generates the secret at startup per server-§1). **OPEN deployment path — needs joint agreement (the e2e-wiring):**
- **PROPOSAL:** PM-Hermes's server generates the broker secret at startup → it is injected into the plugin's broker-connection config via an **env var** (e.g. `HERMES_BROKER_SECRET`) at plugin/daemon launch → `LiveHermesTransport` reads it once + sets `X-Hermes-Broker: <secret>` on **every** broker request. (Mirrors how the V2 token rode env; keeps the secret out of URLs/logs per server-§1.)
- **CONFIRM with PM-Hermes:** the injection mechanism (env var name? config file? CLI?) + secret rotation policy (restart-only? SIGHUP?) + the constant-time compare is server-side (✓ server-§1 `hmac.compare_digest`). This is a GAP for the joint contract + a build item.

## §3 — Ask 3: `ht` round-trip (no silent-no-wake)
**DESIGN guarantees match-by-construction; impl stubbed.** `LaunchSpec` (`tool_shim.py:142-149`) carries ONE `correlation_token`; `spawn` calls `broker.register(spec.session_id, spec.hermes_id, spec.correlation_token)`. The SAME `spec.correlation_token` MUST be the `?ht=` written into that session's `.mcp.json` launch URL by `issue_launch`. **Single token, used in BOTH places → register's `correlation_token` == launch `?ht=` BY CONSTRUCTION** (no mismatch possible if the invariant holds).
- **Current:** `issue_launch` (`_LoudSpawnSetup`) is a LOUD stub — the `.mcp.json` + `?ht=` writing is not built. **The build MUST preserve the single-token invariant:** generate `T = secrets.token_hex(16)` (`HermesBrokerClient.generate_correlation_token()`) ONCE → set `LaunchSpec.correlation_token = T` AND write `?ht=T` into the `.mcp.json` → so `register(...,T)` and the channel conn's `?ht=T` match.
- **CONFIRM:** the invariant (single source for both); flag `issue_launch` impl as e2e-build-scope. This is the explicit silent-no-wake guard.

## §4 — Ask 4: Tool-map (confirm against `1e6e211`)
**CONFIRMED (Step-0a §2):** 3 cross to the server — `send_message→hermes_message`, `read_message→hermes_read`, `spawn`'s registration half→`hermes_register` (+ `ack_message`→`hermes_read` fold; `dlq_list`→`hermes://dlq` resource). The rest are **plugin/Artemis-side, never touch the server:** `kill_agent`→Phase-6 `process_tree_sigkill` (SIGKILL, no orphan PID), `list_agents`, `audit_query`, `budget_report`/`budget_set`, `register_name`/`deregister_name`.
- **RECONCILE — tool-set delta:** PM-Hermes's ask-4 lists `pause`/`resume`/`compact`/`manage_loop`/`set_budget` among "the other tools." These are **NOT in Track-P's shipped 12-tool surface** (Track-P's 12: send_message, read_message, ack_message, list_agents, spawn, kill_agent, dlq_list, audit_query, budget_report, budget_set, register_name, deregister_name). `pause`/`resume`/`compact`/`manage_loop` appear to be V2/other `mcp__hermes__*` names not in the Track-P plugin. They'd be plugin/Artemis-side regardless (never server-crossing). **Flag for alignment:** is the Track-P 12 the canonical set for #20, or are those extra tools in-scope later? (Doesn't change the 3-crossing answer.)

## §5 — Ask 5: Resource-consumption
**CONFIRMED.** inbox (`transport_view_inbox`→`list[InboxRow]`, read-state-neutral — never flips read); dlq (`transport_dlq`→`list[DlqRow]`, keyed by caller's sender, NO divergent plugin failed-view); registry (`hermes://registry/{hermes_id}`→`{registered, connection_active}`) — **`verify_launch` keys on `connection_active`, NOT bare `registered`** (AGREED §5; my §4(a)(2)) — the Phase-6 spawn caller-contract consumes it.
- **SHAPE-DELTA (e2e-wiring):** PM-Hermes's inbox/dlq resources return a **WRAPPER object** (`{hermes_id, state, rows:[...], count}` / `{sender_hermes_id, rows:[...], count}`), but `HermesBrokerClient.view_inbox/dlq` expect a **bare list** (iterate `raw_rows`). ⇒ `LiveHermesTransport.transport_view_inbox/dlq` must **UNWRAP** the server JSON-string → extract `rows` → return the bare list (matching the broker-client contract + the FakeHermesTransport shape). Minor but load-bearing for the e2e.

---

## §6 — §5 8 shape-tests → plugin-routing e2e mapping
Each runs through plugin routing on a live CC session (post-build):
1. **msg_id round-trip** — `mcp__hermes__send_message`→server→`read_message`+inbox+dlq echo same uuid4 (no synth).
2. **single-status one-row** — view_inbox vs read on the same msg → one row, no divergence.
3. **6-msg status (Track-H gate = Step-2)** — 6 back-and-forth via plugin routing, ~1-min pauses → wake + read/unread correct + NO multi-fire of an already-read msg_id.
4. **Spoof** — broker `send_message(sender=other)` succeeds + attributes correctly; (a non-broker/CHANNEL path would be RejectError — but Track-P sessions are tool-less, so this is asserted at the broker-credential layer).
5. **SSE-reconnect** — reconnect a session's channel conn (same `ht`) → server registry rebinds, old evicted (server-side; plugin asserts continued delivery).
6. **Backpressure/coalescer** — stall a consumer, fire N → ≤1 pending wake (server-side; plugin asserts no flood).
7. **Ordering** — concurrent sends → inbox `seq` strictly monotonic via plugin view_inbox.
8. **Read-state-neutral** — plugin view_inbox doesn't flip read; only read_message does.
*(Tests 5-7 are primarily server-internal; the plugin asserts the observable outcome through routing. Step-2 = test 3 is the critical-path gate.)*

## §7 — Gap (7) inbox-status aggregates (server-provides vs derive)
PM-Hermes's inbox resource returns `count` (= unread count when `state=unread`) + per-row `ts` + `read_state`. ⇒ **`unread` is DERIVABLE** (the `count` field / count rows); **`last_sent_at`/`last_read_at` derivable** from per-row `ts` (max ts; max ts where read_state=read) — **no server change needed.** **PROPOSAL: client-derive** from the inbox resource (resolves the V1 `pull_inbox_snapshot` TODO stubs without a server aggregate). Confirm with PM-Hermes (cheap server aggregate is an alternative). **Step-2 + TL-Argus core-fix** (the `admin_socket_client`/`inbox_state`/`reconciliation` consumers are core — they re-home onto the inbox resource; TL-Argus owns that edit).

## §8 — Shape-deltas summary (fold into the AGREED contract)
(a) `hermes_message` returns `send_state ∈ {ack, failed}` (server) — my `SendState` enum is `{pending, ack, failed}` (superset; `pending` is internal, not returned on the sync call — no conflict). (b) inbox/dlq resources return WRAPPER `{rows, count}` → `LiveHermesTransport` unwraps to bare list (§5). (c) tool-set delta — pause/resume/compact/manage_loop not in Track-P 12 (§4). None are blockers; all are e2e-wiring/alignment items.

---

## Asks back to PM-Hermes (for the joint AGREED contract)
1. Broker-secret injection mechanism + rotation (§2). 2. ACL-denial dict-vs-MCP-error consistency (§1). 3. Confirm the `?ht=`/register single-token invariant is acceptable as the silent-no-wake guard (§3). 4. Tool-set canonical (Track-P 12 vs the extra names) (§4). 5. Inbox-aggregates: accept client-derive (§7)?

**Status:** plugin-half COMPLETE. pm-artemis converges with PM-Hermes → AGREED contract. **BUILD-scope flagged (§0):** LiveHermesTransport + issue_launch + broker-secret wiring need building (bounded plugin worker) before the Step-1 e2e run.
