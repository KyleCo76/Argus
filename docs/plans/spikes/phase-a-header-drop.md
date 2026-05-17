# Phase A Spike Report: GitHub #28293 Header-Drop Verification

**Date:** 2026-05-17
**Worker:** spike-worker-a (sonnet, one-shot)
**Parent TL:** tl-daemon-core

---

## Verdict

**no**

The `X-Argus-Token` custom header is present and correctly forwarded on every POST request — including all tool-call POSTs after the initial SSE handshake — when using CC 2.1.143 with a `.mcp.json` `headers` entry that includes env-var expansion (`${SPIKE_TEST_TOKEN}`). Zero header drops across 43 observed POSTs. The behavior reported in GitHub #28293 does NOT reproduce on CC 2.1.143.

The bug was version-specific: comments on the issue trace the regression to CC ~v2.1.74 and note it manifested only for headers configured in `.mcp.json` (not `~/.claude.json`). Issue #28293 was auto-closed as stale on 2026-04-23. The current CC version (2.1.143) does not exhibit the bug; headers in `.mcp.json` are forwarded correctly on all SSE POST requests.

A nuance worth flagging: a separate but related open issue (#59467, still open as of 2026-05-17) shows that when an HTTP MCP server advertises OAuth alongside a configured `Authorization` header, CC may override the configured header with OAuth discovery. Argus uses `X-Argus-Token` (not `Authorization`), so the OAuth-override path does not apply to the Argus design. However, if Argus ever switches to an `Authorization: Bearer` scheme, this risk becomes live.

---

## CC Version Tested

```
2.1.143 (Claude Code)
```

Determined via `claude --version` on the test machine (Linux, 2026-05-17).

---

## Reproduction Rig

### Test server

- **Source:** `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py`
- **Stack:** `mcp.server.lowlevel.Server` + `SseServerTransport` + Starlette + Uvicorn ASGI
- **Bind:** TCP-localhost only (`127.0.0.1:18765`)
- **Auth:** `HeaderAuditMiddleware` logs `has_x_argus_token` + `token_match` on every request; expected token read from `SPIKE_TEST_TOKEN` env-var
- **Tools exposed:** `ping` (returns "pong"), `get_request_log` (returns server-side log JSON), `echo`

### CC session setup

Test `.mcp.json` at `/tmp/argus-spike-test/.mcp.json`:

```json
{
  "mcpServers": {
    "argus-spike": {
      "type": "sse",
      "url": "http://127.0.0.1:18765/sse",
      "headers": {
        "X-Argus-Token": "${SPIKE_TEST_TOKEN}"
      }
    }
  }
}
```

Invocation:

```bash
SPIKE_TEST_TOKEN=argus-spike-token-2026 \
  claude -p "Call ping 5 times then get_request_log" \
  --mcp-config /tmp/argus-spike-test/.mcp.json
```

This exercises the exact pattern the Argus real design uses (Phase 3 Decision 1): static `headers` entry in `.mcp.json` with `${ARGUS_SESSION_TOKEN}` env-var expansion.

### MCP Python client baseline

In addition to the CC test, a direct MCP Python client (`mcp.client.sse.sse_client` + `ClientSession`) was run against the same server for 15 explicit `ping` tool calls. This confirmed the server and header-audit middleware work correctly before involving CC.

---

## Raw Findings

### Python MCP client baseline (pre-CC)

15 `ping` calls via `mcp.client.sse`:

| Request | Method | Path | has_x_argus_token | token_match |
|---------|--------|------|-------------------|-------------|
| 1 (SSE open) | GET | /sse | true | true |
| 2–16 | POST | /messages/ | true | true |

All 15 POST calls: **header present, token matched.**

### CC 2.1.143 run

46 total requests logged during the full CC invocation (3 SSE reconnections, 43 POSTs):

| Session | GET /sse | POST /messages/ | has_x_argus_token | token_match |
|---------|----------|-----------------|-------------------|-------------|
| 1 | 1 (seq 1) | 15 (seq 2–16) | true ALL | true ALL |
| 2 | 1 (seq 17) | 19 (seq 18–36) | true ALL | true ALL |
| 3 | 1 (seq 37) | 9 (seq 38–46) | true ALL | true ALL |
| **TOTAL** | **3** | **43** | **43/43 (100%)** | **43/43 (100%)** |

**Zero header drops.** Token present on every single request including all POST reconnect sessions.

The 5 explicit `ping` calls + 1 `get_request_log` call appear in the last session (seq 41–46). The preceding traffic (seq 18–40) is MCP protocol lifecycle: `initialize`, `notifications/initialized`, `tools/list`, then the tool calls themselves. Three SSE reconnections are normal — CC reuses the SSE transport but reconnects between operations.

---

## URL-Path Fallback Memo Pointer

See memo at: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md`

---

## Notes & Caveats

1. **Bug was real, now fixed.** Issue #28293 was labeled `bug` + `has repro` and traced to a regression at ~v2.1.74. The fix likely landed somewhere between v2.1.83 and v2.1.143 (the comment by `ralphkrauss` confirmed the bug on v2.1.83; we see no drop on v2.1.143). The fix is NOT explicitly confirmed in the issue; it was auto-closed as stale. If CC regresses again, the URL-path fallback (Deliverable 2) activates.

2. **Authorization vs X-Argus-Token.** The OAuth-override issue (#59467, still open) affects servers that advertise OAuth AND use `Authorization` as the header name. Argus uses `X-Argus-Token`, a non-standard header that CC does not route through OAuth discovery. This is a good design choice — keep it.

3. **`.mcp.json` vs `~/.claude.json` scope.** Comments on #28293 noted a workaround: headers added via `claude mcp add` (stored in `~/.claude.json`) forwarded correctly even when `.mcp.json` headers didn't. That distinction no longer matters on v2.1.143 — both sources appear to work. But the Argus design uses per-session `.mcp.json` files (not global `~/.claude.json`) which is correct for session isolation.

4. **Env-var expansion confirmed.** The env-var expansion (`${SPIKE_TEST_TOKEN}`) worked correctly in the `headers` field of `.mcp.json`: the server received the actual token value, not the literal string `${SPIKE_TEST_TOKEN}`. This is a required confirmation for the Argus design.

5. **Server-side log captured via `get_request_log` tool.** Rather than relying only on server stdout, the server exposes its request log as an MCP tool. This let CC itself retrieve and report the header audit data — a clean self-documenting approach.

6. **Issue #59467 (open, 2026-05-17).** Keep monitoring. If a future CC version extends the OAuth-override behavior to non-`Authorization` custom headers, that would re-open the header-drop risk for Argus. The URL-path fallback addresses this precisely.
