# BRIEF — phase-3h-build-w1 (sonnet, one-shot, bounded)

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Parent:** `tl-hermes-plugin` (L0 send-keys to `claude:tl-hermes-plugin`) · **Scope:** #20 Phase-1 BUILD (per pm-artemis brief `comms/2026-05-27-tl-hp-20-build-then-validate-brief.md`) — wire the 3 plugin-side STUBS to the AGREED contract so Phase-2 e2e can run live against PM-Hermes's shipped Hermes server build `078ace8`.

You are a fully bounded sonnet implementation worker. Read this brief, do the work, three-review (TL gate is me), exit cleanly. Comms back via L0 send-keys to `claude:tl-hermes-plugin`. **Do NOT /exit until your TL acknowledges your verified-green ping.**

---

## 0. Read-first (load-bearing context)

| Doc | Path | Why |
|---|---|---|
| **AGREED contract** | `comms/2026-05-27-AGREED-track-p-track-h-step0-contract.md` | The single source of truth — your wire shapes + the 3 build items + the 5 resolved asks (especially asks 1, 2, 3). |
| **Plugin-half answer** | `comms/2026-05-27-tl-hermes-plugin-20-step0b-plugin-half-answer.md` | §0 BUILD-then-VALIDATE framing; §1 error mapping; §2 broker-secret; §3 ht round-trip; §5 wrapper unwrap. |
| **Server-half enumeration** | `claude-projects/hermes/comms/2026-05-27-pm-hermes-20-step0b-server-enumeration.md` | PM-Hermes's wire shapes for the 4 tools + 3 resources. |
| **Hermes server src (read-only)** | `claude-projects/hermes/src/hermes/{server.py,auth.py,cli.py,tools.py,resources.py}` | Ground truth for the wire — confirm error shapes, header name, transport. |
| **TL brief from pm-artemis** | `comms/2026-05-27-tl-hp-20-build-then-validate-brief.md` | The Phase-1/Phase-2 boundary and your build discipline. |
| **e2e bring-up CONFIRMS** | `comms/2026-05-27-pm-artemis-20-e2e-bringup-confirms.md` | pm-artemis ↔ PM-Hermes 3 confirms: port=**9876**, broker-secret env=**`HERMES_BROKER_SECRET`** (PM-Hermes generates `S` at bring-up + exports to both processes), CC=2.1.153 (PM-Hermes's pre-Phase-2 channel-patch re-smoke — not your concern). **Wire to these exact params.** |

You may READ both projects. You may EDIT only files in `/home/claude/Projects/kyle-projects/argus/plugins/hermes/` and a NEW test file (see §3). **DO NOT** edit `argus/permissions/rules.py` (F1-deeper = CEO §13). **DO NOT** edit the AGREED contract.

---

## 1. The 3 build targets (precise scope)

### 1.1 `LiveHermesTransport` (`plugins/hermes/hermes_client.py:144-192`)
**Currently:** pure LOUD stub — every method raises `RejectError(reason="hermes_transport_not_built")`. **Replace** with the real streamable-HTTP MCP broker client.

- **Constructor:** `LiveHermesTransport(base_url: str, broker_secret: str)`. Validate `broker_secret` is non-empty/non-blank at construction (mirror `BrokerCredential.__post_init__` — blank secret is fail-OPEN-adjacent; raise `RejectError(reason="hermes_broker_secret_blank", ...)`). Store both as private fields.
- **Connection model:** **per-call** (open `streamablehttp_client` → `ClientSession` → `initialize()` → `call_tool`/`read_resource` → close, on every method call). This is the correctness-first, robust choice for localhost e2e — DO NOT add a persistent/cached session in this build (later optimization, not in scope).
- **Imports (verified available — `mcp 1.27.1`):**
  ```python
  from mcp import ClientSession
  from mcp.client.streamable_http import streamablehttp_client
  from mcp.shared.exceptions import McpError
  from pydantic import AnyUrl  # for read_resource(AnyUrl(...))
  ```
- **Header:** `headers={"X-Hermes-Broker": self._broker_secret}` passed into `streamablehttp_client(self._base_url, headers=headers)`.
- **Tool calls** (`hermes_message`, `hermes_read`, `hermes_register`, `hermes_reassign`):
  - `result = await session.call_tool("<name>", arguments={...})` → returns `CallToolResult` with `isError: bool` and `content: list[ContentBlock]` (TextContent has `.text`).
  - On `result.isError`: extract joined text from `content`, raise `RejectError(reason="hermes_tool_error", human_message=<err_text>, correction_hint="server rejected the call; see human_message")`. NEVER silent.
  - On `McpError` (protocol-level — unknown tool, transport): wrap as `RejectError(reason="hermes_protocol_error", human_message=str(exc), ...)`. NEVER silent.
  - On success: parse the result back to the raw `dict` matching the agreed shape. FastMCP returns structured-content; check both `result.structuredContent` (preferred — already a dict) and fall back to JSON-decoding the first TextContent. Validate that the expected keys are present; raise `RejectError(reason="hermes_malformed_result", ...)` if not.
- **Resource reads** (`hermes://inbox/{id}?…`, `hermes://dlq/{sender}?limit=…`):
  - `result = await session.read_resource(AnyUrl(uri))` → returns `ReadResourceResult` with `contents: list[TextResourceContents|BlobResourceContents]`. The first content's `.text` is a JSON string (per server-half §3: "all return a JSON string").
  - `data = json.loads(contents[0].text)` → server returns wrapper `{hermes_id, state, rows, count}` (inbox) / `{sender_hermes_id, rows, count}` (dlq). **Unwrap to bare `list[dict]`** = `data["rows"]` (matches `HermesBrokerClient.view_inbox`/`dlq` consumer expectation — they iterate `raw_rows` and `model_validate` each row).
  - On `McpError`: `RejectError(reason="hermes_protocol_error", …)`.
- **URI construction** (inbox): build the query string deterministically: `state` always present (one of `unread|read|all`), `limit` always present, `before_seq` only if not None. Example: `f"hermes://inbox/{hermes_id}?state={state}&limit={limit}"` (+ `&before_seq={before_seq}` when set).
- **Logging:** module logger `_log` (already present). Log warnings on every error path (reason + redacted endpoint — do NOT log the broker secret or full `ht` tokens; you may log the secret's `len()` for debugging absence, never its value).
- **Reference for the wire shapes** (read-only): `claude-projects/hermes/src/hermes/{tools.py,resources.py}` for the exact handler return shapes; `auth.py::RejectError` is the server-side exception that FastMCP surfaces as `isError=True` with the message text.

### 1.2 `_LiveSpawnSetup` — production-default `SpawnSetup` (`plugins/hermes/tool_shim.py:278-305`)
**Currently:** `_LoudSpawnSetup.issue_launch` raises `RejectError`. **Add** a new class `_LiveSpawnSetup` (mirror the `_SessionSafetyAdapter` naming/structure pattern at `:212-240`) and make it the production default in `get_spawn_setup()` (`:301-305`), with `_LoudSpawnSetup` kept as the fallback (mirroring `get_spawn_primitives()`'s try-import-or-LOUD pattern).

**`_LiveSpawnSetup.issue_launch(agent_id, role, parent_id) -> LaunchSpec` must:**
1. **Generate ONE `T = secrets.token_hex(16)`** (single-token invariant — this same `T` is the `LaunchSpec.correlation_token` AND the `?ht=T` written into `.mcp.json`; `spawn` then passes it to `broker.register(..., T)`; `register == channel ?ht=T` BY CONSTRUCTION).
2. **Allocate `session_id = uuid.uuid4()`** (string form).
3. **Decide `workdir`** — use the established repo-rooted pattern: `Path("/home/claude/Projects/kyle-projects/argus") / str(agent_id)` (matches the daemon-less launcher convention at `launch-phase-3p-worker.sh:25`). The workdir MUST NOT already exist — raise `RejectError(reason="spawn_workdir_collision", ...)` if it does (deterministic teardown failure earlier than `spawn`'s LC-T34 self-clean would catch it).
4. **Decide `pane`** = `f"claude:{agent_id}"` (matches `TMUX_SESSION:TMUX_WINDOW` convention from the launcher; the worker pane convention).
5. **Derive `hermes_id`** = `AgentId(str(agent_id))` (V3: hermes_id IS agent_id — both UUIDs; per AGREED contract there is no separate `hermes_id` minting). If you find ambiguity here, READ `argus/plugin/hermes_name_resolver.py::AgentId` and confirm; if a separate hermes_id generator exists in the resolver, use it and document the call site.
6. **Set up `workdir/.claude/`:** create the dir; write `.claude/settings.json` = `{"permissions": {"defaultMode": "bypassPermissions"}}` (mirrors launcher line 46 — pre-trust pattern, banked doctrine `launch_triple_enter_settings_dialog` / `argus_worker_launch_dialog_dismiss`). Write `.claude/settings.local.json` = `{"claudeMdExcludes": [...]}` mirroring launcher lines 57-65 (the 3 CLAUDE.md excludes).
7. **Write `workdir/.mcp.json`** with the channel-conn:
   ```json
   {"mcpServers": {"hermes": {"type": "http", "url": "<base_url>?ht=<T>"}}}
   ```
   where `<base_url>` is the same `HERMES_SERVER_URL` env (default `http://127.0.0.1:9876/mcp`) used by `get_broker()` (§1.3), and `<T>` is the single token from step 1. Verify the `.mcp.json` shape against current CC docs (use the context7 MCP plugin if needed for `mcp__plugin_context7_context7__query-docs` — query "Claude Code .mcp.json streamable HTTP MCP server format"); the `"type": "http"` shape is the standard CC streamable-HTTP MCP config. The url-with-query-string is fine (no separate `headers` block — `ht` rides the URL by design per `auth.py` spike finding).
8. **Write a minimal `workdir/CLAUDE.md`** (mirror launcher lines 47-56) — keep it minimal; the spawn caller is responsible for sending the kick-off prompt post-`verify_launch`.
9. **Launch:** `tmux new-window -d -t "claude:" -n <agent_id> -c <workdir> "claude --model sonnet --session-id <session_id>"`. Use `subprocess.run` with `check=True`. **Do NOT** send the triple-Enter dialog dismiss from `issue_launch` — that is a `verify_launch` concern (banked doctrine: triple-Enter required when `bypassPermissions` is set; coordinate with TL-Argus's `session_safety.verify_launch` — if `verify_launch` does NOT already send Enter, ADD a brief comment in `issue_launch` flagging the dependency so we surface it to TL-Argus rather than silently fail at Phase-2). Read `argus/exec/session_safety.py::verify_launch` to confirm.
10. **Return** `LaunchSpec(session_id=session_id, pane=pane, workdir=workdir, hermes_id=hermes_id, correlation_token=T)`.

**Subprocess seam for tests:** call `subprocess.run` directly (don't add an extra injection layer — overkill). Tests use `unittest.mock.patch("subprocess.run", ...)` + tmp_path for the workdir. The MCP-config-write should be a real file write into the tmp workdir — assert the JSON content + that `?ht=T` matches `LaunchSpec.correlation_token` (the single-token invariant test).

### 1.3 `get_broker()` rewire (`plugins/hermes/tool_shim.py:70-78`)
**Currently:** `return HermesBrokerClient(LiveHermesTransport())` (no args — the stub takes none).

**Replace with:**
- Read `HERMES_SERVER_URL` env (default `http://127.0.0.1:9876/mcp` — matches the Hermes CLI's `--port 9876` default at `cli.py:266` and `mcp_path: "/mcp"` default at `server.py:420`).
- Read `HERMES_BROKER_SECRET` env. **If absent/blank → raise** `RejectError(reason="hermes_broker_secret_unset", human_message="HERMES_BROKER_SECRET env var must be set to the same secret passed to 'hermes serve --broker-secret'", correction_hint="The launcher must inject the IDENTICAL secret into both 'hermes serve' and the plugin process.")`. **NEVER** silently fall back to a default or to channel mode — the contract (AGREED §"Resolved asks" #2) is explicit: absent secret = silent seam-death is the failure class we are preventing.
- Construct: `HermesBrokerClient(LiveHermesTransport(base_url=url, broker_secret=secret))`.
- Keep the `_broker_override` test-injection path intact at the top of the function.

---

## 2. Out of scope (explicit — do NOT do these)
- **NO** persistent/cached MCP session in `LiveHermesTransport`. Per-call is correct for this build.
- **NO** retry logic in `LiveHermesTransport` (server has its own retry path; plugin failing LOUD is correct per AGREED §"Resolved asks" #1).
- **NO** changes to `HermesBrokerClient`, the `HermesTransport` Protocol, `FakeHermesTransport`, or any of the Result/Row Pydantic models. (Their interfaces are AGREED — the build is BEHIND the seam.)
- **NO** changes to `spawn`, `kill_agent`, `send_message`, `read_message`, or any tool body. (You replace what `get_broker()` / `get_spawn_setup()` RETURN, not the callers.)
- **NO** edits to `argus/permissions/rules.py` (F1-deeper, CEO §13).
- **NO** edits to the AGREED contract doc, the plugin-half answer doc, or PM-Hermes's server code.
- **NO** edits to `argus/exec/session_safety.py` (TL-Argus domain; you READ it for the verify_launch contract, you do not edit).
- **NO** `claude -p` invocations anywhere.
- **NO** new top-level dependencies — use only what's already in `pyproject.toml` (`mcp`, `httpx`, `httpx-sse`, `anyio`, `pydantic` are all you need).
- **DO NOT** re-name `mcp__hermes__*` tool entries.

---

## 3. Tests (build correctness without the live server — per pm-artemis Phase-1 build discipline)

Add tests in `plugins/hermes/live_transport_test.py` (NEW file, follows the `_test.py` suffix convention used by `tool_shim_test.py`, `hermes_client_test.py`, etc. — check what already exists). Target ≥6 tests, each a focused assertion. Use `pytest-asyncio` (already a dep — see existing tests for the `@pytest.mark.asyncio` pattern). **Mock the MCP transport** (mock `streamablehttp_client` to yield in-memory streams, OR mock at the `ClientSession.call_tool`/`read_resource` boundary — pick whichever yields cleaner assertions).

Required tests:
1. **`test_live_transport_constructs_with_header`** — assert `streamablehttp_client` is called with `headers={"X-Hermes-Broker": "<secret>"}`.
2. **`test_live_transport_send_returns_dict`** — mock `call_tool` to return a `CallToolResult(isError=False, structuredContent={"msg_id":"abc","send_state":"ack",...})`; assert `transport_send` returns that dict.
3. **`test_live_transport_send_isError_raises_RejectError`** — mock `call_tool` to return `CallToolResult(isError=True, content=[TextContent(text="some_server_reason")])`; assert `transport_send` raises `RejectError` with the text in `human_message`.
4. **`test_live_transport_view_inbox_unwraps_wrapper`** — mock `read_resource` to return a JSON string `{"hermes_id":"r","state":"unread","rows":[{...},{...}],"count":2}`; assert `transport_view_inbox` returns a bare `list[dict]` of length 2 (the wrapper is unwrapped).
5. **`test_live_transport_broker_secret_blank_rejects_at_construction`** — assert `LiveHermesTransport(base_url="…", broker_secret="")` raises `RejectError(reason="hermes_broker_secret_blank")`.
6. **`test_get_broker_missing_secret_raises_RejectError`** — clear `HERMES_BROKER_SECRET` via `monkeypatch.delenv`; assert `get_broker()` raises `RejectError(reason="hermes_broker_secret_unset")`.
7. **`test_live_spawn_setup_single_token_invariant`** — using `tmp_path` as workdir-root + `unittest.mock.patch("subprocess.run", ...)`, call `_LiveSpawnSetup().issue_launch(agent_id, role, None)`; read the written `.mcp.json`; assert the URL's `ht=` param value EQUALS `LaunchSpec.correlation_token` (the single-token invariant — the silent-no-wake guard). **This is THE load-bearing test for AGREED ask-3.**
8. **`test_live_spawn_setup_writes_pre_trust_settings`** — assert `.claude/settings.json` contains `{"permissions": {"defaultMode": "bypassPermissions"}}` (the pre-trust pattern is preserved).

**Revert-prove discipline (CEO/H1 testing-rigor standard, banked doctrine):** for each test, **the assertion must fail when the production code is reverted to the stub/wrong behavior.** Specifically:
- For test #7 (single-token invariant): if you mutate `_LiveSpawnSetup` to generate two tokens (one for `LaunchSpec.correlation_token`, a different one for `?ht=` in `.mcp.json`), the test MUST fail. Verify this manually before declaring green.
- For test #4 (wrapper unwrap): if you revert `transport_view_inbox` to return `[data]` (the wrapper as-is, not unwrapped), the test MUST fail.
- For test #6 (broker secret unset): if you revert `get_broker()` to silently default to `""`, the test MUST fail.
- **Vacuous always-diverges tests are REJECTED** (CEO/H1 standard) — you must revert-prove each load-bearing assertion exercises the real code path.

**Full plugin pytest must stay green:** the existing 60+ test suite must remain green. Run `cd /home/claude/Projects/kyle-projects/argus && .venv/bin/python -m pytest plugins/hermes/ -x -q` after your changes. Then `ruff check plugins/hermes/` and `pyright plugins/hermes/` (use `ruff` / `pyright` from PATH per banked doctrine `argus_venv_tooling_path_resolution`).

---

## 4. Doctrines that apply (cite + comply)

- **born-correct naming** — `_LiveSpawnSetup` mirrors `_LoudSpawnSetup` and `_SessionSafetyAdapter`.
- **schema-inspection over escalation** (banked `worker_schema_inspection_over_tl_escalation`) — if a shape ambiguity arises, READ `claude-projects/hermes/src/hermes/{tools,resources,auth}.py` for ground truth; decide; document the call site. Only escalate if the source is genuinely silent.
- **module logger `_log`** (banked) — `_log = logging.getLogger(__name__)` is already in both files.
- **absolute-path discipline** (banked `worker_brief_absolute_path_discipline`) — your workdir IS a sub-of-repo (`/home/claude/Projects/kyle-projects/argus/phase-3h-build-w1`), NOT a worktree. When committing, use `cd /home/claude/Projects/kyle-projects/argus && git add <relative-path-from-repo-root>` — not from your workdir. ALL file paths in this brief are absolute (or relative to the repo root) — use them as such.
- **`-o` flag on commit** (banked `pm_commit_always_use_dash_o_flag`) — `git commit -o plugins/hermes/hermes_client.py plugins/hermes/tool_shim.py plugins/hermes/live_transport_test.py -m "…"` so the commit is path-restricted.
- **scoped diff for pre-CI** (banked `worker_brief_scoped_diff_acceptance`) — `git diff --cached --stat -- plugins/hermes/` (not bare `--stat`).
- **LC-T32 cascade-removal vs fix-queue regression** — `get_broker()` and `get_spawn_setup()` are SHARED infrastructure (every tool call goes through `get_broker()`). After your changes, **revert-prove**: confirm that reverting your `get_broker()` change to the old `LiveHermesTransport()` (no-arg stub) makes test #6 fail AND breaks the existing `_broker_override`-based tests (they should NOT break — `_broker_override` test path must remain intact).
- **post-§13 explicit `exit` discipline** — when your TL acknowledges your reviewed-green ping with explicit "exit", send-keys `exit` then Enter. Do NOT pre-emptively exit; do NOT linger past explicit ack.
- **iter-N diagnoses are HYPOTHESES** (banked) — if you hit an unexpected wire mismatch with the server, do NOT treat your first diagnosis as fact; READ the server source, confirm, then act.

---

## 5. Three-review gate (your responsibility through TL-verify)

1. **Self-review:** all tests green (new file + existing 60+/60), ruff/pyright clean, single-token invariant test revert-proven, named-scope behaviour preserved (mock-based correctness — NO live-server run; that's Phase-2).
2. **TL-verify (tl-hermes-plugin = me):** I will independently re-run the suite + read your diff + verify revert-prove non-vacuity + check the single-token invariant by tracing the `?ht=T` through `.mcp.json` → `LaunchSpec.correlation_token` → `broker.register(..., T)`. **Ping me at:** `#SEND-KEYS claude:tl-hermes-plugin from phase-3h-build-w1: BUILD reviewed-green. <commit-sha> | tests <N>/<N> | ruff/pyright clean | single-token revert-proven`. ≤300 chars, single-line, then sleep 1 then Enter.
3. **PM commissioned review:** I forward at TL-verified; pm-artemis commissions an independent reviewer. Any review-found fix → you (or me direct if sub-200-char per banked `path_a_pm_authorized_direct_fix` doctrine).
4. **Consolidation → CEO-final** is the parent's path; not yours.

---

## 6. Comms (L0 send-keys discipline — banked `send_keys_300_char_discipline`)

- **Recipient pane:** `claude:tl-hermes-plugin` ONLY. Do not contact pm-artemis, pm-hermes, or any sibling.
- **Format:** `#SEND-KEYS claude:tl-hermes-plugin from phase-3h-build-w1: <≤300 char message OR file-pointer>` — single line, no CR.
- **Mechanism:** `tmux send-keys -t claude:tl-hermes-plugin -l "<your-line>"; sleep 1; tmux send-keys -t claude:tl-hermes-plugin Enter`.
- **For docs >300 chars:** write a state-doc / brief file in `comms/`, send a file-pointer line.
- **Pre-compact discipline (banked `pre_compact_state_doc_doctrine`):** if your context goes >70%, write a state-doc to `comms/2026-05-27-phase-3h-build-w1-state-doc.md` BEFORE asking your TL to /compact you.

---

## 7. Aletheia handoff (your bootstrap)

Your key: `~/.aletheia/keys/phase-3h-build-w1.key` — claim it on first action via `mcp__aletheia__claim(key=<read-contents-of-keyfile>)` (banked doctrine `aletheia_path_vs_content_claim_mechanism`: pass the CONTENT, not the path). Note: if MCP is unavailable in your session, Aletheia is still alive via CLI — proceed without if blocked, but try MCP first.

---

## 8. Done-criteria summary

- [ ] `LiveHermesTransport` real impl (constructor with secret-validation; per-call streamable-HTTP; X-Hermes-Broker header; 4 tools + 2 resources; isError→RejectError; McpError→RejectError; {rows,count} unwrap).
- [ ] `_LiveSpawnSetup` real impl (single-token `T`; workdir + `.claude/settings.json` pre-trust + `.mcp.json` channel-conn `?ht=T` + tmux new-window + claude launch); `get_spawn_setup()` defaults to it (with `_LoudSpawnSetup` fallback).
- [ ] `get_broker()` reads `HERMES_SERVER_URL` + `HERMES_BROKER_SECRET`; raises LOUD on absent secret.
- [ ] ≥8 new tests in `plugins/hermes/live_transport_test.py`, including the single-token-invariant revert-proven test.
- [ ] Full plugin pytest green (existing 60+/60 + new tests).
- [ ] ruff/pyright clean on `plugins/hermes/`.
- [ ] Commit on `v3-build` with `-o` scoped to `plugins/hermes/hermes_client.py plugins/hermes/tool_shim.py plugins/hermes/live_transport_test.py`.
- [ ] L0 reviewed-green ping to `claude:tl-hermes-plugin` with commit SHA + test counts + revert-prove confirmation.

— tl-hermes-plugin, 2026-05-27
