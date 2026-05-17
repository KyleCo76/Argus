# W3: MCP-over-HTTP Server + X-Argus-Token Middleware Worker Brief (Argus Phase A.a1 — Option α)

**From:** tl-daemon-core
**To:** sonnet worker W3 (Option α; PM-Argus-launched via parameterized launch script)
**Date:** 2026-05-17
**Mission:** Implement Argus daemon's MCP-over-HTTP server layer. Single file: `argus/daemon/mcp_server.py`. Wraps `mcp.server.lowlevel.Server` (NOT FastMCP — Phase 2 Q1 sealed) in Starlette + Uvicorn ASGI. TCP-localhost bind only. Per-request X-Argus-Token validation middleware: sha256-compare against W1's `sessions.token_hash`; X-Argus-Agent-Id bound from `sessions.agent_id` (registry-authoritative; NEVER trusted from request header alone); unauthenticated → explicit MCP error response.

**Critical context:** W1 (storage + token issuance + Database Protocol + sessions table) has COMPLETED + landed concrete code. W2 (process supervisor) has COMPLETED. You're the third substantive Option α a1-build worker; brief skeleton + Option α routing + cost-doctrine + meta-finding patterns are all mature. After your completion, only W4 (daemon entry + sd_notify) remains for a1 surface coverage. Your work satisfies Conductor Review A item 2 (lowlevel.Server NOT FastMCP + auth-reject path) and is the validation-middle of CR-A item 3 (env-var expansion end-to-end).

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet WORKER (Option α — own session, own Hermes sidecar, own agent identity) |
| **Spawn mechanism** | `mcp__hermes__spawn_agent` + PM-Argus-authored launch script (`--model sonnet` flag; double-Enter dialog-dismiss patched per Argus interim doctrine) |
| **Parent TL** | `tl-daemon-core` |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (sender=your-agent-id, target=tl-daemon-core; routing works since sender ≠ target) |
| **Lifecycle** | Single-day. Bootstrap → scope work → final completion. (No mid-flight surface checkpoint required; cohesive single-file scope.) |

---

## 1. Worker dispatch doctrine (HARD RULE — verbatim, inviolable)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Daemon-Core).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Daemon-Core; sub-task
boundaries are TL-defined.
```

The above is your INVIOLABLE operating frame.

---

## 2. Model + spawn mechanism (no action required)

You're spawned on **Sonnet 4.6** via the launch script's `--model sonnet` flag (Argus interim doctrine: workers spawn directly on sonnet from turn 1; TLs/PMs default to Opus per cost-control invariant). No action required — model is set at session-init. Verify via `/model` if curious (you'll see `Sonnet ✔` selected); otherwise proceed.

Spawn mechanism: **Option α** (`mcp__hermes__spawn_agent` + PM-Argus-authored + executed launch script per the finalized PM-spawn / TL-orchestrate division).

---

## 3. Bootstrap order

1. Read this brief in full.
2. Read plan §Phase-A: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` lines **142–199**. The `<mandatory>` block at 159–165 is sealed; the a1 structural prose at 167–169 specifically describes the MCP-over-HTTP layer you're building.
3. Read interface sketch §Surface 2: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` — Database Protocol is what you'll use for token-validation lookups.
4. Read dispatch plan §W3: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` — your role + position in the critical path (W1 → **W3** → W4).
5. **Read W1's actual db code (sealed concrete):** `/home/claude/Projects/kyle-projects/argus/argus/db/__init__.py` (Database class with `execute`/`fetch_one`/`fetch_all`/`transaction`; `get_db()` singleton accessor) + `/home/claude/Projects/kyle-projects/argus/argus/db/migrations/0001_core_initial.sql` (sessions table DDL — you need the exact column shape for the validation query).
6. **Read W1's token_issuer:** `/home/claude/Projects/kyle-projects/argus/argus/daemon/token_issuer.py` — `hash_token(plaintext: str) -> str` is the sha256 hex helper your middleware imports for validation-side hashing.
7. **Read encoded Protocols:** `/home/claude/Projects/kyle-projects/argus/argus/_interfaces.py` — your middleware imports `Database` from here for type annotations (`from argus._interfaces import Database`). W1's concrete code already uses this pattern.
8. **Read the Phase A spike server (known-working lowlevel.Server reference):** `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py` — minimal working `mcp.server.lowlevel.Server` + `SseServerTransport` + Starlette + Uvicorn pattern. Reference the structural pattern (route mounting + middleware chain + lowlevel.Server initialization) but DO NOT copy wholesale — your scope is production-shaped, not spike-shaped. The spike worker self-attributed as "spike-worker-a" in line 5 of `docs/plans/spikes/phase-a-header-drop.md`; that file is the spike report.
9. **Read URL-path fallback memo (informational):** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` — your middleware is the natural place where URL-path mode would activate (token-in-URL-path instead of header). Per memo §Activation: v1 default is `always-header` mode; URL-path is dormant. Design your code so adding URL-path mode in v2 is a config-knob extension, NOT a structural rework (e.g., factor token extraction into a single function that could switch source by config; don't hardwire `request.headers["x-argus-token"]` deep inside the validation logic).

### Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing brief + reference materials, BEFORE beginning scope work, send Hermes STATUS_REPORT to `tl-daemon-core`. Suggested payload:

```
[STATUS_REPORT] W3 (mcp_server + middleware) bootstrap complete.
- Sender: <your-agent-id>
- Target: tl-daemon-core
- Model: Sonnet 4.6 (set via launch script `--model sonnet` flag; verified via `/model`)
- Brief + plan §phase-A (142–199) + interface sketch §Surface 2 + dispatch plan §W3 + W1 db code (db/__init__.py + sessions DDL) + token_issuer.py + _interfaces.py + spike_server.py + url-path-fallback.md absorbed
- Beginning scope: argus/daemon/mcp_server.py
- Sealed inputs accepted (lowlevel.Server NOT FastMCP; XArgusTokenAuthMiddleware; X-Argus-Agent-Id from registry not header; TCP-localhost bind; sha256 token validation against sessions.token_hash)
- Will STATUS_REPORT at final completion (no mid-flight surface checkpoint; cohesive single-file scope)
```

Send via: `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`. If Hermes MCP tools aren't visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

---

## 4. Scope (1 file)

### File: `argus/daemon/mcp_server.py`

**Public API surface (worker designs internal structure; this brief specifies the contract):**

#### Top-level factory function

```python
async def create_mcp_server(daemon_port: int = 8765) -> Starlette:
    """Returns the Starlette ASGI app with mcp.server.lowlevel.Server wired in.

    The caller (W4's argus/daemon/server.py at startup) passes the returned
    Starlette app to uvicorn.run(..., host='127.0.0.1', port=daemon_port).
    """
```

#### Middleware: `XArgusTokenAuthMiddleware`

A Starlette `BaseHTTPMiddleware` subclass (or pure ASGI middleware if you prefer that pattern; worker chooses based on the cleanest fit with the Starlette+SSE plumbing).

Per-request behavior:

1. Extract `X-Argus-Token` header from incoming request.
2. If header missing: respond HTTP 401 + JSON-RPC error body:
   ```json
   {"jsonrpc": "2.0", "error": {"code": -32001, "message": "Unauthenticated: missing X-Argus-Token"}, "id": null}
   ```
3. Compute `hash_token(presented_token)` (import: `from argus.daemon.token_issuer import hash_token`).
4. Query: `await db.fetch_one("SELECT agent_id FROM sessions WHERE token_hash = ? AND status = 'active'", (computed_hash,))`.
5. If row is None: respond HTTP 401 + JSON-RPC error body:
   ```json
   {"jsonrpc": "2.0", "error": {"code": -32001, "message": "Unauthenticated: invalid X-Argus-Token"}, "id": null}
   ```
6. On match: set `request.state.argus_agent_id = row["agent_id"]` (registry-bound identity); continue middleware chain (call next handler).
7. **X-Argus-Agent-Id from request header is IGNORED.** Any value the client sends in `X-Argus-Agent-Id` is untrusted noise; the authoritative agent_id is the registry lookup. This is the inviolable identity-binding security boundary.

The error body shape above is a suggestion based on MCP JSON-RPC conventions; if the SSE transport layer requires a different shape, document the choice in your completion report.

#### MCP server setup (`mcp.server.lowlevel.Server`)

Create a `Server("argus")` instance. Per plan §Phase-A `<mandatory>`: NOT FastMCP — Argus needs `experimental_capabilities` access (the `notifications/claude/channel` extension). The spike server shows the lowlevel API pattern in working form.

For W3 scope: the server's tool-list can be **empty** (`@server.list_tools()` returning `[]` or omitted). Tools are subsequent-phase work (a2/W4+); W3 sets up the auth + transport plumbing without business-logic tools.

#### Route mounting (Starlette)

Per spike_server.py pattern (production-adapted):

- `Route("/sse", endpoint=handle_sse_get)` for SSE handshake GET
- `Mount("/messages/", app=sse_transport.handle_post_message)` for POST messages
- Apply `XArgusTokenAuthMiddleware` as middleware that wraps ALL routes (typically `app.add_middleware(XArgusTokenAuthMiddleware)` or equivalent)

#### TCP-localhost bind

Worker's `create_mcp_server()` returns the Starlette app; the caller (W4) runs uvicorn with `host="127.0.0.1"`. Worker should NOT include any binding configuration that allows non-loopback (`0.0.0.0`, public interfaces) — security boundary. Document in module docstring that the app is intended for TCP-localhost binding only.

#### Database access

Use `from argus.db import get_db` for the singleton accessor. Worker's middleware calls `db = await get_db()` (no args) and expects the singleton to already be initialized by W4's startup code. For type annotations, use `from argus._interfaces import Database` (the Protocol — already encoded; W1's concrete `Database` class satisfies it structurally).

#### Module exports

- `create_mcp_server` — the factory function (called from W4's `server.py`)
- `XArgusTokenAuthMiddleware` — the middleware class (exportable for downstream tests if useful)

No `__main__` block. This is a library module imported by W4.

---

## 5. Sealed inviolables for W3 (from plan §Phase-A `<mandatory>` + Phase 3 Decision 1)

- **`mcp.server.lowlevel.Server` (NOT FastMCP).** Phase 2 Q1 sealed; Argus needs `experimental_capabilities` access. If you reach for FastMCP for any convenience reason, STOP and STATUS_REPORT.
- **TCP-localhost bind only.** `host="127.0.0.1"`. No `0.0.0.0`. No external-binding configuration.
- **X-Argus-Agent-Id from registry, NEVER from header.** Middleware sets `request.state.argus_agent_id` from the sessions lookup; any header value is ignored. Identity-binding security boundary.
- **Token validation = hash-only.** `hash_token(presented_plaintext)` compared against `sessions.token_hash` (sha256 hex). Plaintext NEVER stored in SQLite (W1's invariant); validation flow respects this.
- **Unauthenticated → explicit MCP error.** HTTP 401 + JSON-RPC error body. NOT a generic 500 or bare 401 with empty body. Conductor Review A item 2 verifies the reject path explicitly.
- **Use W1's `Database` Protocol + `get_db()` singleton.** Do NOT add new database access patterns or imports outside `argus.db`.
- **No tool implementations.** Server tool-list can be empty for W3.

---

## 6. Mid-flight Hermes STATUS_REPORTs

W3 sends TWO Hermes STATUS_REPORTs to `tl-daemon-core`:

### (a) Bootstrap-ack (§3 above)
After absorbing brief + reference materials, before any scope work.

### (b) Completion (final report — §8 below)
After `argus/daemon/mcp_server.py` is complete + pyright-clean + ruff-clean + git-staged.

(No mid-flight surface checkpoint — cohesive single-file scope. If you hit unexpected complexity warranting a checkpoint, ESCALATE per §9.)

### Hermes wake hygiene (banked operational note)

Wake notifications may re-fire on stale wake_ids — the same wake_id can arrive multiple times for an already-serviced message. Don't loop on spurious wake echoes. To verify actual inbox state when in doubt: `cat /run/hermes/<your-agent-id>/pending-messages.json` — empty `[]` means inbox truly empty regardless of wake count. Idempotent-safe `read_message` attempts on stale wake_ids return `not found or already read`; harmless.

---

## 7. Pre-CI verification (per Strategy 1 — CLI tools only, NOT LSP)

After implementation:

- `ruff check /home/claude/Projects/kyle-projects/argus/argus/daemon/mcp_server.py` — expect clean
- `pyright /home/claude/Projects/kyle-projects/argus/argus/daemon/mcp_server.py` (CLI; NOT LSP/editor diagnostics) — expect 0 errors / 0 warnings / 0 informations

**Meta-note on CLI vs LSP pyright** (banked from earlier dispatches): Claude Code's harness-level LSP pyright is more aggressive than CI-run CLI pyright. CLI defaults `reportUnusedParameter=none`, etc.; LSP flags additional hints. **CI uses CLI, not LSP** — LSP-only diagnostics are editor convenience, NOT CI failures. Do NOT escalate on LSP-only signals; escalate only on CLI failures.

The project's `pyproject.toml` has `[tool.pyright] venvPath="." venv=".venv"` configured — CLI pyright resolves third-party imports (mcp, starlette, uvicorn) via the venv. If you see `Import "X" could not be resolved` from the harness LSP, verify with CLI pyright first; the LSP doesn't see the project config.

Then:

- `git -C /home/claude/Projects/kyle-projects/argus add argus/daemon/mcp_server.py`
- `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — expect 1 file changed

**Git stat semantics note** (banked): for newly-staged files (status `A`), the stat line count is whole-file insertion count, not delta. To verify your actual edit landed, grep/inspect the staged blob — don't rely on stat line counts for new files.

**DO NOT run pytest.** Not "targeted single test." Not "smoke check." Strategy 1 inviolable.

---

## 8. Completion STATUS_REPORT format (Hermes → tl-daemon-core)

```
[STATUS_REPORT] W3 (mcp_server + middleware) COMPLETE.
- Sender: <your-agent-id>
- Target: tl-daemon-core

═══ DELIVERABLE (staged, NOT committed) ═══
- argus/daemon/mcp_server.py: <N> lines

═══ INTERFACE CONFORMANCE ═══
- mcp.server.lowlevel.Server (NOT FastMCP); experimental_capabilities surface available
- Starlette + Uvicorn ASGI; TCP-localhost bind (127.0.0.1) only
- XArgusTokenAuthMiddleware applied to all routes
- X-Argus-Token sha256-validated against W1 sessions.token_hash
- X-Argus-Agent-Id bound from sessions.agent_id (registry-authoritative; header IGNORED)
- Unauthenticated requests → HTTP 401 + JSON-RPC MCP error body

═══ DESIGN CHOICES ═══
- Middleware pattern: <BaseHTTPMiddleware | pure ASGI | other> — <rationale>
- MCP error body shape: <quote the exact JSON-RPC error response>
- lowlevel.Server tool-list: <empty for W3 | stub | other>
- Route mounting: <list the routes wired>
- Token extraction factored for URL-path future-mode? <yes — single function | no — inline; rationale>

═══ PRE-CI VERIFICATION ═══
- ruff check: clean | <error excerpt if not>
- pyright CLI: clean | <error excerpt if not>
- git diff --cached --stat: <file with line count>

═══ NOTES / CAVEATS ═══
- <any design decisions; surprises; type-fixes discovered (e.g., W2's Coroutine vs Awaitable type-fix kind of thing)>
- <any LSP-only false-positives encountered and correctly not-escalated>

═══ STAGE STATE ═══
- Staged: <list>
- Modified but NOT staged: <list>
- Untracked: <list>
```

---

## 9. Escalation conditions (Option α — encouraged mid-flight escalation per CEO direction)

CEO's memorialized framing: *"the cleanup worker's escalation discipline (4 options + recommendation when scope-drift hit) is exactly the operational value Option α was supposed to enable."*

STOP work and STATUS_REPORT to `tl-daemon-core` if:

- **Scope drift:** if the work needs >1 file (e.g., a separate middleware module turns out cleaner), or if the spike's lowlevel.Server pattern doesn't translate cleanly to production shape.
- **Sealed inviolable conflict:** if any §5 item seems wrong in practice (e.g., `experimental_capabilities` setup requires a different shape than the spike suggests).
- **Database Protocol mismatch:** if W1's concrete `Database` doesn't behave as the Protocol contracts (highly unlikely — both validated cleanly).
- **SSE transport quirks:** if `SseServerTransport`'s ASGI integration with middleware is non-trivial (e.g., middleware doesn't intercept SSE POST messages the way it intercepts regular HTTP).
- **MCP error body shape:** if the JSON-RPC error response shape conflicts with what the SSE transport expects or what MCP spec requires (suggest exact shape options in escalation).
- **Unexpected CLI pyright errors** beyond targeted resolution (LSP-only signals are NOT escalation triggers — see §7 meta-note).
- **Hermes routing issue:** if you can't reach Hermes from your sidecar (fallback per cleanup-worker pattern: tmux send-keys to `claude:tl-daemon-core`).
- **Any environmental issue** you can't quickly resolve.

When escalating: 2–4 specific options + your recommendation. Don't just describe the problem; propose paths forward. Cleanup-worker dispatch (`comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md`) is the gold-standard template.

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core`.

---

— tl-daemon-core (2026-05-17)
