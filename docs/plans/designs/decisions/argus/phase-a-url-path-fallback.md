# URL-Path Identity Fallback Design

**Document type:** Design memo (insurance, not contingency)
**Date:** 2026-05-17
**Author:** spike-worker-a (Phase A spike, tl-daemon-core dispatch)
**Status:** Ready for activation — dormant in v1 (always-header default)

---

## Context

The Phase A spike (see `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/phase-a-header-drop.md`) found that CC 2.1.143 does NOT drop `X-Argus-Token` headers on POST requests after the initial SSE handshake. GitHub issue #28293 is not reproducible on the current CC version.

However, the bug was real (confirmed at CC ~v2.1.74–v2.1.83) and CC is a dependency outside Argus's control. A future CC version could regress header forwarding behavior, which would break the core identity model. This memo designs a URL-path-based identity fallback (`/api/<token>/...`) that can be activated as a configuration switch without rewriting Argus's auth logic.

This is **insurance, not a contingency.** The header-based path remains the v1 sealed default.

---

## Design Point 1: Routing Shape

### URL structure

When URL-path mode is active, every MCP endpoint moves under a token-scoped prefix:

```
/api/<session-token>/mcp/sse      — SSE stream endpoint
/api/<session-token>/mcp/messages/  — POST endpoint for client→server messages
```

The `<session-token>` is the same plaintext token Argus already mints at session launch and delivers via `ARGUS_SESSION_TOKEN` env-var. No new secret; same token, different delivery channel.

### URL parsing and token extraction

A Starlette `Route` with a path parameter captures the token:

```python
Route("/api/{session_token}/mcp/sse", endpoint=handle_sse),
Mount("/api/{session_token}/mcp/messages/", app=sse_transport.handle_post_message),
```

The `session_token` path parameter is extracted from `request.path_params["session_token"]` in middleware (see Design Point 2).

### Validation flow

Identical to the header-based flow; only the source changes:

1. Extract `session_token` from URL path.
2. Compute `sha256(session_token)`.
3. Query SQLite: `SELECT id FROM sessions WHERE token_hash = ? AND status = 'active'`.
4. Accept on match; reject with HTTP 401 on mismatch or missing token.

The SQLite schema (`sessions` table) and token-issuance code (`argus/daemon/token_issuer.py`) are **unchanged** — they already store hashes; they don't care how the plaintext arrived.

### Path-tail routing

All MCP endpoints sit under `/api/<token>/mcp/...`. The path tail after extraction is still `/mcp/sse` or `/mcp/messages/`, which maps to the same handlers as the header-based variant. No downstream routing changes needed.

---

## Design Point 2: Middleware Adaptation

### Current (sealed) header middleware

The `X-Argus-Token` middleware extracts the token from the `X-Argus-Token` request header on every incoming request.

### Dual-source resolution

When URL-path mode is enabled, the middleware must accept the token from either source. The resolution strategy:

**Recommendation: header-preferred with config knob.**

```
if argus.token_source == "header":
    token = request.headers.get("x-argus-token")
elif argus.token_source == "path":
    token = request.path_params.get("session_token")
else:  # "auto" — header first, path fallback (NOT recommended for v1; see below)
    token = request.headers.get("x-argus-token") or request.path_params.get("session_token")
```

**Rationale for `"header"` as the config knob default (not `"auto"`):**

- `"auto"` creates an ambiguity attack surface: a client that sends both a header token AND a URL-path token could be probing for validation short-circuits. Forcing a single authoritative source removes the ambiguity.
- The activation model (Design Point 5) makes `"auto"` unnecessary for v1 — the operator explicitly chooses the mode per deployment; there is no mixed environment.
- `"auto"` is the right choice for a migration window (v1→v2 transition), but that can be added to v2 when needed.

**Config knob:** daemon config key `argus.token_source` (type: `"header" | "path"`; default: `"header"`).

The middleware reads this once at startup (not per-request) since it's a static deployment property.

---

## Design Point 3: `.mcp.json` Regeneration

### Current (sealed) per-session `.mcp.json` pattern (header mode)

```json
{
  "mcpServers": {
    "argus": {
      "type": "sse",
      "url": "http://localhost:<port>/sse",
      "headers": {
        "X-Argus-Token": "${ARGUS_SESSION_TOKEN}"
      }
    }
  }
}
```

The `headers.X-Argus-Token` value uses CC's env-var expansion — the daemon sets `ARGUS_SESSION_TOKEN` in the session's environment; CC expands the variable at MCP-connect time.

### URL-path mode: what changes

```json
{
  "mcpServers": {
    "argus": {
      "type": "sse",
      "url": "http://localhost:<port>/api/${ARGUS_SESSION_TOKEN}/mcp/sse"
    }
  }
}
```

The `headers` field is removed entirely. The token is embedded in the URL.

### Critical verification: does CC expand env-vars in the `url` field?

**Finding from issue research:** There is no explicit confirmation in the CC documentation or issue tracker that env-var expansion applies to the `url` field. The issue #52619 ("MCP docs omit remote-header env-var expansion coverage for SSE/WebSocket") is open as of 2026-05-17, confirming docs gap.

**Evidence for:** The CC behavior for `headers` field env-var expansion is confirmed working (this spike). The expansion mechanism is likely applied to all string values in the `.mcp.json` config at parse time, not selectively to `headers`. However, this is not verified.

**Evidence against / uncertainty:** If URL expansion is done at a different code path than header expansion, the `url` field might receive literal string treatment.

**Consequence if `url` expansion does NOT work:** The `.mcp.json` regenerator cannot use `${ARGUS_SESSION_TOKEN}` in the URL. It must bake the plaintext token directly into the URL at session-launch time:

```json
{
  "mcpServers": {
    "argus": {
      "type": "sse",
      "url": "http://localhost:8765/api/abc123-actual-token-value/mcp/sse"
    }
  }
}
```

This is operationally equivalent — the regenerator already knows the plaintext token at session-launch time (it just minted it). Baking it into the URL is safe because the `.mcp.json` file is already written to a per-session tmpfile readable only by the launching user (same security model as the `ARGUS_SESSION_TOKEN` env-var approach).

**Recommendation:** The `.mcp.json` regenerator should be written to support **both** approaches:
- Try URL with env-var placeholder first (if CC version is known to support it).
- Fall back to baking the token value directly if URL env-var expansion is unconfirmed for the deployed CC version.

This is a minor implementation decision in `token_issuer.py` / the session-launch code. The daemon config can expose `argus.url_token_expansion = "envvar" | "baked"` (default: `"baked"` until confirmed).

### What the regenerator does differently in URL-path mode

When `argus.token_source == "path"`:
1. Omit the `headers` field from the generated `.mcp.json`.
2. Include the token in the `url` field (either as `${ARGUS_SESSION_TOKEN}` or baked value).
3. The `ARGUS_SESSION_TOKEN` env-var can still be set in the session environment for other uses (e.g., ctl commands); it just isn't the auth delivery channel anymore.

---

## Design Point 4: v2 `headersHelper` Migration Orthogonality

### Summary: URL-path mode and `headersHelper` are orthogonal.

**`headersHelper` (v2 plan):** A JS/TS callback in the `.mcp.json` that CC invokes to generate headers dynamically per-request. This enables token rotation: the helper fetches a fresh token from the daemon each time CC makes a request, rather than using the static env-var value baked at session launch.

**Why URL-path mode does NOT block v2 `headersHelper` adoption:**

1. The `headersHelper` operates at the CC client side — it generates headers before CC sends each POST. URL-path mode operates at the server side — it reads the token from the URL path instead of headers. They live in different layers.

2. If Argus v2 adopts `headersHelper`, it returns to **header-based identity** (with dynamic rotation), making the URL-path fallback irrelevant again. The URL-path code path stays dormant.

3. The dual-source middleware (Design Point 2) means the server can handle both simultaneously during any migration window. No server-side code removal is needed when switching modes.

4. The only v2 consideration: if `headersHelper` is enabled, ensure the helper callback sends `X-Argus-Token` (not `Authorization: Bearer`) to avoid the OAuth-override risk documented in issue #59467.

**Non-orthogonality edge case:** If URL-path mode is active AND `headersHelper` sends a header token, the middleware (with `token_source = "path"`) ignores the header and reads from the URL. This is benign but could be confusing. The config knob resolves this explicitly: switching `token_source` back to `"header"` is the v2 migration path.

**Conclusion:** v1 URL-path mode is a fully reversible fallback. v2's `headersHelper` adoption is a config-knob switch plus a `.mcp.json` regeneration change. No structural rework needed.

---

## Design Point 5: Activation Triggers

### Three modes

**(a) always-header** — current sealed default. URL-path code path compiled in, never called. `argus.token_source = "header"`.

**(b) always-url-path** — failsafe mode. Activated by operator when deployed CC version is known to exhibit header-drop behavior. `argus.token_source = "path"`. All new sessions get URL-path `.mcp.json`; existing sessions that used header mode must be relaunched.

**(c) auto-fallback** — header attempted first; on observed drop pattern for a specific session, escalate to URL-path for that session. Requires per-session state tracking in SQLite, a detection heuristic (e.g., N consecutive auth failures with valid token hash in DB), and live session relaunch with a new `.mcp.json`. Most operationally complex.

### Recommendation: **(a) always-header** for v1, with **(b) always-url-path** as the manual operator switch.

**Rationale:**

- **(a)** is what we have. The spike confirmed it works on CC 2.1.143. Don't change what works.
- **(b)** is the right activation model if a CC regression is observed: the operator sets `argus.token_source = "path"` in daemon config, restarts, and all new sessions use URL-path auth. This is a ~1 minute operational response to a CC regression.
- **(c)** is operationally attractive but introduces complexity disproportionate to the v1 threat model. Auto-fallback requires distinguishing "header dropped by CC" from "token expired" from "session misconfiguration," which are all auth failures at the server layer. False positives could trigger unnecessary session relaunches. Defer to v2 if the auto-fallback is ever needed.

### Activation procedure for (b)

1. Observe header-drop behavior (e.g., auth failures in Argus audit log with valid token hashes).
2. Set `argus.token_source = "path"` in daemon config.
3. Restart Argus daemon (`systemctl --user restart argus`).
4. All new sessions launched after restart will receive URL-path `.mcp.json`.
5. Existing sessions with old header-mode `.mcp.json` must be relaunched by the session lifecycle manager (or manually).

### Monitoring recommendation

Add a metric/log counter: `auth_failures_with_valid_hash` — counts cases where the token lookup would succeed for the presented hash, but no token was presented. This is the signature of a header-drop event. Alert threshold: >3 in a 60-second window → page / escalate to Argus supervisor.

---

## Implementation Checklist (for v1 activation)

These items need to be implemented when switching from dormant to active. All are confined to `argus/daemon/`:

- [ ] `server.py`: Add `/api/{session_token}/mcp/sse` and `/api/{session_token}/mcp/messages/` routes (alongside existing `/sse` and `/messages/` routes).
- [ ] `server.py` middleware: Read `argus.token_source` config; branch token extraction accordingly.
- [ ] `token_issuer.py`: Add `generate_mcp_json_url_path_mode(token, port)` alongside existing `generate_mcp_json_header_mode(port)`.
- [ ] Daemon config: Add `token_source: "header" | "path"` key (default: `"header"`).
- [ ] Audit log: Add `token_source` field to session record so audit trail shows which mode was active.

Estimated scope: ~150 lines of implementation across 3 files. No schema changes needed (token_hash storage is mode-agnostic).

---

## Open Questions (for future reader)

1. **Does CC expand env-vars in the `url` field?** Not confirmed. Safe default: bake the token into the URL at session-launch time. Track issue #52619 for official docs clarification.

2. **Does CC 2.1.143+ apply any URL normalization that could mangle a token in the path?** Unknown. Token values from Argus's `token_issuer.py` should be URL-safe by design (hex or base64url encoding recommended; avoid `+`, `/`, `=` characters).

3. **Does the OAuth-override issue (#59467) affect non-`Authorization` headers?** Currently limited to `Authorization`. Monitor if CC extends this behavior.
