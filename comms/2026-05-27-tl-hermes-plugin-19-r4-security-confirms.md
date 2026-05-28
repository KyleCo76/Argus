# TL-HP #19 R4 — two security confirms (CEO R4)

**Date:** 2026-05-27 · **From:** tl-hermes-plugin · **Re:** #19 build brief item (5). Both CONFIRMED — no gap surfaced.

## (i) `mcp_server.py:783` `"<unknown>"` auth-fallback — CONFIRMED, no gap
`XArgusTokenAuthMiddleware.dispatch()` (`argus/daemon/mcp_server.py:145-161`) rejects with **HTTP 401 BEFORE `call_next`** when the `X-Argus-Token` is missing (`:148`) or invalid/inactive (`:156`). Only a valid token sets `request.state.argus_agent_id` from the **registry lookup result** (`:160`) — the client's `X-Argus-Agent-Id` header is explicitly **ignored** (`:158`, identity bound from the registry only). Registered app-wide (`add_middleware`, `:819`; `BaseHTTPMiddleware` → runs on every request before the handler). ⇒ `handle_sse` (`:783`) only ever runs post-auth with a real, registry-authoritative `agent_id`; the `getattr(request.state, "argus_agent_id", "<unknown>")` fallback (`:788`) is **defensive-only and unreachable in the real flow** → `"<unknown>"` can never become a real `sender_uuid`.

## (ii) `tool_shim.py:459` `hmac_signature=""` Phase-E stub — CONFIRMED fine for Track-P
The `CallerContext` (`tool_shim.py:454-460`) is built **entirely server-side** from the trusted, auth-resolved `caller_ctx` (`session_id`/`role`/`agent_id` from `_caller_context_var`, set by `handle_sse` from the auth-bound identity) + static fields, and is consumed **in-process** by `evaluate(request)` (`:472`). It **never crosses a trust boundary** (not serialized, not sent cross-process) → there is no surface to forge/inject it → the empty `hmac_signature` is not a vulnerability in Track-P. **FLAG (Phase-E):** Phase-E MUST enforce the hmac IF that `CallerContext` ever crosses a trust boundary (e.g., serialized + passed to another process/service that must verify it wasn't forged).

**Verdict:** both confirms clean; no gaps. (For CEO-final #64.)
