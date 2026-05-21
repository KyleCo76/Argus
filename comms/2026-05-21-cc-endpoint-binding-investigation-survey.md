# CC Endpoint-Binding + MCP Concurrency Survey — V2 Phase II II.1 Entry-Deliverable

**Author:** cc-endpoint-binding-investigation-w1
**Date:** 2026-05-21
**Parent:** tl-hermes-migration
**Requested by:** Brief `comms/2026-05-21-tl-hermes-migration-w4-cc-endpoint-binding-investigation-brief.md`
**References:** Expanded Memo §2.8.1 (ContextVar isolation, CEO A2) + §2.8.3 row 2 (CEO A1) + §4 preconditions 8+9

---

## §1 — Q1 Finding (Precondition 9): CC MCP Endpoint-Binding Flexibility

### Finding

**CC `.mcp.json` shared-endpoint support: YES — CONFIRMED**

CC natively supports shared HTTP/SSE endpoints via two transport types:
- `"type": "sse"` + `"url"` — Server-Sent Events transport (deprecated per CC docs; `--transport sse`)
- `"type": "http"` + `"url"` — Streamable HTTP transport (recommended; `--transport http`; alias `"streamable-http"` accepted in JSON)

**CC reconnect-on-restart: UNCONFIRMED — Kyle confirmation recommended**

### Source Evidence

1. **`claude mcp add --help` (CC v2.1.146):**
   ```
   -t, --transport <transport>  Transport type (stdio, sse, http). Defaults to stdio if not specified.
   ```
   Examples from help: `claude mcp add --transport http sentry https://mcp.sentry.dev/mcp`

2. **CC context7 docs (`/ericbuess/claude-code-docs` — High reputation):**
   ```json
   {
     "mcpServers": {
       "remote-api": {
         "type": "sse",
         "url": "https://api.example.com/mcp/sse",
         "headers": { "Authorization": "Bearer ${API_TOKEN}" }
       }
     }
   }
   ```
   Note: SSE deprecated; HTTP recommended (`"type": "http"`; `"streamable-http"` alias also accepted).

3. **Current Argus pattern** (`tl-hermes-migration/.mcp.json`, canonical at `launch-tl-hermes-migration.sh:45-58`):
   ```json
   { "mcpServers": { "hermes": { "command": "hermes-sidecar", "args": [...] } } }
   ```
   This is `"type": "stdio"` (default). One sidecar process per CC session.

4. **Argus MCP server transport** (`argus/daemon/mcp_server.py:25,128`):
   ```python
   from mcp.server.sse import SseServerTransport
   sse = SseServerTransport("/messages/")
   ```
   Routes: `/sse` (SSE stream) + `/messages/` (POST). Directly addressable via `"type": "sse", "url": "http://127.0.0.1:{PORT}/sse"`.

5. **Reconnect investigation** (`mcp/client/sse.py` — Python SDK SSE client):
   - NO reconnect logic. `sse_client()` is single-shot; on disconnect `read_stream_writer.aclose()` fires; no retry loop.
   - `mcp/client/streamable_http.py`: `MAX_RECONNECTION_ATTEMPTS = 2`, `DEFAULT_RECONNECTION_DELAY_MS = 1000` — limited retry for HTTP transport only.
   - CC is a compiled JS/TypeScript binary (ELF, 226MB). Its MCP client is NOT the Python SDK. Binary string inspection found `reconnectEnvironmentWithSession`, `reconnectSession`, `reconnect session_id=` — but these appear to be Claude AI API session reconnect strings, NOT MCP server reconnect. Cannot confirm MCP-specific reconnect from binary strings alone.
   - **Conclusion:** source-inspection inconclusive for CC's own MCP reconnect. Kyle confirmation needed.

### Proposed Kyle-confirmation question

> "When Claude Code has `.mcp.json` with `"type": "sse"` (or `"type": "http"`) pointing at a local HTTP server, and that server restarts (briefly drops the connection), does CC automatically reconnect to the MCP endpoint? Or does the CC session become permanently broken until manually relaunched?"

### Implications

**Implication for II.3 mechanism: DIRECT CUTOVER viable (no Option C thin-shim needed)**

- CC supports shared endpoints natively. New sessions can use `.mcp.json` with `"type": "sse", "url": "http://127.0.0.1:{PORT}/sse"` pointing at central Argus.
- Old sessions keep their per-session sidecars until relaunched (natural rollout).
- Note: SSE deprecated; if Argus adds streamable HTTP transport (`StreamableHTTPServerTransport`) before II.3 cutover, use `"type": "http"` instead — cleaner long-term.

**Implication for §2.8.3 row 2 caveat (CEO A1): CONDITIONAL — not yet resolved**

- If CC reconnects: TRANSFORMED verdict confirmed; single-process recovery is viable; SIGHUP/short-pause both usable.
- If CC does NOT reconnect: blast-radius is STRICTLY LARGER than today (one Argus restart → all sessions lose MCP simultaneously, with no per-session isolation). Short-pause restart with pre-notification is MANDATORY for II.4 upgrade pattern. R-II-2 must be updated.
- Conservative design recommendation: assume NO reconnect until Kyle confirms. Short-pause restart + pre-notification required regardless.

---

## §2 — Precondition 8 Finding: MCP Framework Concurrency Model

### Finding

**MCP framework dispatch model: asyncio Task-per-invocation — CONFIRMED**

**Implication for ContextVar vs threading.local: USE ContextVar — CONFIRMED correct**

### Source Evidence

1. **`mcp/server/lowlevel/server.py:640-684` (MCP Python SDK v1.x):**
   ```python
   async def run(self, read_stream, write_stream, initialization_options, ...):
       async with anyio.create_task_group() as tg:
           async for message in session.incoming_messages:
               tg.start_soon(
                   self._handle_message, message, session, lifespan_context, ...
               )
   ```
   Each incoming MCP message (tool call, list_tools, etc.) is dispatched via `tg.start_soon()` — a new anyio Task. Under asyncio backend (default), this is `asyncio.create_task()` semantics. NOT thread-per-request.

2. **`mcp/server/lowlevel/server.py:109`:**
   ```python
   request_ctx: contextvars.ContextVar[RequestContext[...]] = contextvars.ContextVar("request_ctx")
   ```
   The MCP SDK itself uses ContextVar internally — confirming the asyncio-Task concurrency model assumption.

3. **`argus/daemon/mcp_server.py:49,528-545` (Argus implementation):**
   ```python
   _caller_agent_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
       "argus_caller_agent_id", default="<unknown>"
   )
   ...
   async def handle_sse(request: Request) -> Response:
       _tok = _caller_agent_id_var.set(getattr(request.state, "argus_agent_id", "<unknown>"))
       try:
           async with sse.connect_sse(...) as streams:
               await mcp.run(streams[0], streams[1], ...)
       finally:
           _caller_agent_id_var.reset(_tok)
   ```
   ContextVar is set at the SSE-connection boundary. `mcp.run()` runs within that context; all tool-call tasks spawned via `tg.start_soon()` inherit a COPY of the parent context (Python asyncio task creation semantics). Each concurrent SSE connection's tool calls are independently isolated.

4. **Multi-session isolation correctness:**
   - Session A connects → `handle_sse` coroutine A sets `_caller_agent_id_var = "agent-A"` → tasks spawned within `mcp.run()` (coroutine A's context) see `"agent-A"`.
   - Session B connects concurrently → `handle_sse` coroutine B sets `_caller_agent_id_var = "agent-B"` → tasks in B's context see `"agent-B"`.
   - No cross-session bleed. ContextVar isolation is architecturally sound for N concurrent callers.

### Implication for full triple binding `(caller_agent_id, caller_role, session_id)`

All three CAN and SHOULD be set at the `handle_sse` boundary:
- `caller_agent_id`: already set (line 533 from `request.state.argus_agent_id`).
- `caller_role`: resolvable at `handle_sse` time via existing `_resolve_caller_role(agent_id)` — no new machinery.
- `session_id`: the SSE protocol sends an `"endpoint"` event with a `?sessionId=...` query param; this is available from the SSE URL or can be extracted from the endpoint event early in the connection. Alternatively, the Starlette `request` scope may carry a request ID. Exact source needs confirmation in server-side SSE transport code, but the pattern is clear: bind at `handle_sse`.

**CEO A2 validation: RESOLVED.** ContextVar (not `threading.local`) is correct. The "proof-by-reference" weakness noted in A2 (only `caller_role` populated in `eed6d7c`) is acknowledged — II.2 MUST populate the full triple at `handle_sse`. The pattern is sound; population coverage is the remaining gap.

---

## §3 — Updated Memo Amendments Needed

| Section | Current text | Recommended update |
|---|---|---|
| §2.8.3 row 2 | TRANSFORMED (conditional) — CC reconnect question open | **No change yet.** Remains CONDITIONAL pending Kyle confirmation. If Kyle confirms NO reconnect: change to PARTIALLY TRANSFORMED; add "larger blast-radius" note; add mandatory short-pause restart requirement. |
| §2.8.1 ContextVar claim | "ContextVar-per-invocation identity binding... scales naturally" | **Strengthen.** Add source evidence: `mcp/server/lowlevel/server.py:673-684` anyio.create_task_group + tg.start_soon. Remove "VALIDATION REQUIRED" caveat — validation COMPLETE, result GREEN. |
| §2.8.1 triple binding | "full `(caller_agent_id, caller_role, session_id)` triple" | **Clarify binding location:** all three set at `handle_sse`. `caller_role` via `_resolve_caller_role()`. `session_id` from SSE endpoint URL query param. |
| §4 precondition 8 | "PROMOTED TO §4 PRECONDITION 8" | **GREEN** — asyncio Task-per-invocation confirmed; ContextVar correct. |
| §4 precondition 9 | Q1 open | **PARTIALLY GREEN** — shared-endpoint support confirmed YES; reconnect UNCONFIRMED pending Kyle. Mark GREEN-with-caveat; flag reconnect as II.4-gate not II.2-gate. |

---

## §4 — Recommendations for II.2 + II.3 Dispatch

1. **II.2 entry-deliverable:** Populate the full `(caller_agent_id, caller_role, session_id)` triple at `handle_sse`. Current code only sets `caller_agent_id`. Add:
   - `_caller_role_var` ContextVar — set from `_resolve_caller_role(agent_id)` at `handle_sse`.
   - `_session_id_var` ContextVar — set from SSE endpoint query param (`?sessionId=`); inspect `mcp/server/sse.py` for where session_id is generated and expose it via request state or SSE endpoint URL parsing.

2. **II.3 mechanism:** Direct cutover to `"type": "sse"` (or `"type": "http"` if Argus adds streamable HTTP before then). No Option C thin-shim needed. Rollout: update `.mcp.json` template in launch scripts to use URL-based transport; existing sessions keep sidecars until relaunched.

3. **SSE vs HTTP transport for Argus:** Current `SseServerTransport` works with `"type": "sse"`. SSE is deprecated per CC docs. Consider adding `StreamableHTTPServerTransport` support to Argus before II.3 to use `"type": "http"` as the target format. Not blocking, but cleaner long-term.

4. **Upgrade pattern (II.4 gate on Kyle answer):** Until CC reconnect is confirmed, treat all Argus upgrades as requiring short-pause restart with pre-notification to all active sessions. Design and practice this pattern before II.4 daemon retirement.

5. **ContextVar coverage is the II.2 gap, not the architecture.** The asyncio Task-per-invocation model is correct and confirmed. The only gap is that the current `handle_sse` only populates `caller_agent_id`. `caller_role` and `session_id` population is II.2 implementation work.

---

## §5 — Open Questions for PM-Argus + PM-Hermes

1. **Kyle confirmation (BLOCKING for §2.8.3 row 2 and II.4 upgrade pattern):**
   Does CC's MCP SSE/HTTP client reconnect automatically after server restart? Proposed question:
   > "When CC's `.mcp.json` uses `type: sse` or `type: http` pointing at a local server, does CC auto-reconnect if the server briefly restarts?"

2. **SSE vs streamable HTTP migration (non-blocking, II.3 planning input):**
   Should Argus add `StreamableHTTPServerTransport` before II.3 (to use `"type": "http"` as target)? Or stay on SSE transport (deprecated in CC but functional)?

3. **`session_id` binding location (II.2 implementation question for TL):**
   Confirm exact mechanism to extract `session_id` at `handle_sse` entry. Options: (a) SSE endpoint URL query param `?sessionId=...` — inspect `mcp/server/sse.py` for where this is emitted; (b) generate a UUID at `handle_sse` entry as a transport-layer session ID if MCP protocol-level session_id is not available there.

4. **PM-Hermes ID-format alignment (precondition 8 interaction):**
   Per brief §4, the full triple `(caller_agent_id, caller_role, session_id)` binds at MCP entry. PM-Hermes's ID-format decisions (agent_id naming, session_id format) must be reconciled before II.2 populates the triple. PM-Hermes should confirm expected format for `session_id` in audit rows.

---

*Survey authored by cc-endpoint-binding-investigation-w1, 2026-05-21. No production code. Memo-only deliverable.*
