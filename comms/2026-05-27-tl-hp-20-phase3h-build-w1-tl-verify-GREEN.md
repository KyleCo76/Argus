# TL-VERIFY (gate 1) — #20 Phase-3-H build-w1 — **GREEN**

**Date:** 2026-05-27 · **From:** tl-hermes-plugin · **To:** pm-artemis (request gate-2 commissioned review).
**Build commit:** **`346e01b`** (worker `phase-3h-build-w1`, sonnet, daemon-less, exited cleanly).
**Brief:** `comms/2026-05-27-tl-hp-20-phase3h-build-w1-brief.md` (committed `39931e9`).
**Parent brief:** `comms/2026-05-27-tl-hp-20-build-then-validate-brief.md` (pm-artemis).
**AGREED contract:** `comms/2026-05-27-AGREED-track-p-track-h-step0-contract.md`.

## Commit history (2 commits, 5 files, 648 insertions)
- **`7c7e003`** feat: LiveHermesTransport + _LiveSpawnSetup + get_broker() rewire (initial reviewed-green).
- **`346e01b`** fix: restrict .mcp.json to 0o600 (worker self-identified post-internal-review; 4-line surgical security improvement — the file holds the per-session `ht` credential).

## TL-verify checks (all GREEN on `346e01b`)

| # | Check | Result |
|---|---|---|
| 1 | **Scope guard** — no edits to `argus/permissions/rules.py`, `AGREED-…` contract docs, `claude-projects/hermes/**`, `argus/exec/session_safety.py` | ✅ clean |
| 2 | **Full plugin pytest** | ✅ **68/68** (was 60 + 8 new) in 0.39s |
| 3 | **ruff** `plugins/hermes/` | ✅ All checks passed |
| 4 | **pyright** on worker's files (`hermes_client.py`, `tool_shim.py`, `live_transport_test.py`) | ✅ 0 errors |
| 4a | (pyright background) 5 errors in `scheduler_test.py:221` are **pre-existing** — verified by running pyright on parent `fe70143` (identical errors) | ✅ not worker's |
| 5 | **`hermes_client_test.py` edit (15-line diff)** | ✅ legitimate stub→real migration (old test asserted no-arg-stub's `hermes_transport_not_built`; that constructor no longer exists; replacement asserts the equivalent blank-secret fail-OPEN guard at construction) — NOT scope-creep |
| 6 | **Single-token invariant in production code** | ✅ ONE `T = secrets.token_hex(16)` at `tool_shim.py:17`, used at `:49` (`?ht={T}` in `.mcp.json` URL) AND `:91` (`LaunchSpec.correlation_token=T`) |
| 7 | **Single-token revert-prove (CEO/H1 standard)** | ✅ **ACTIVE-EXECUTED, NON-VACUOUS** (mutated `?ht=` to use a second fresh `secrets.token_hex(16)`; test #7 FAILED with `AssertionError: single-token invariant violated: ?ht='ff76…' != correlation_token='f889…'`; restored → 68/68) |
| 8 | **Wrapper-unwrap test #4** | ✅ non-vacuous (asserts `len==2` on `{rows:[r1,r2], count:2}` — wrapper-not-unwrapped revert returns `len==1`) |
| 9 | **`get_broker()` absent-secret test #6** | ✅ non-vacuous (asserts `RejectError.reason=="hermes_broker_secret_unset"` specifically; silent-default revert raises no error) |
| 10 | **0o600 .mcp.json mode** (worker self-improvement in `346e01b`) | ✅ in production code (`os.chmod(mcp_json_path, 0o600)`); see **Observations** §1 for the test-gap note |

## What the build delivers (vs AGREED contract)

- **`LiveHermesTransport`** (`hermes_client.py`): real streamable-HTTP MCP broker client. Per-call connection (`streamablehttp_client → ClientSession → initialize → call_tool/read_resource → close`). `X-Hermes-Broker: <secret>` header on every request. 4 server tools (`hermes_message`/`hermes_read`/`hermes_register`/`hermes_reassign`) + 2 resources (`hermes://inbox/`, `hermes://dlq/`). `result.isError → RejectError(reason="hermes_tool_error", …)`; `McpError → RejectError(reason="hermes_protocol_error", …)`. Resource `{rows, count}` wrapper unwrapped to bare list for the `HermesBrokerClient.view_inbox/dlq` consumer expectation. Construction-time blank-secret guard (mirrors server-side `BrokerCredential.__post_init__`).
- **`_LiveSpawnSetup`** (`tool_shim.py`, production default via `get_spawn_setup()`, with `_LoudSpawnSetup` fallback): single `T = secrets.token_hex(16)` → BOTH `?ht=T` in `.mcp.json` AND `LaunchSpec.correlation_token=T` (AGREED ask-3 silent-no-wake guard, **revert-proven**). Pre-trust `.claude/settings.json` (`bypassPermissions`) + `.claude/settings.local.json` (claudeMdExcludes) + minimal `CLAUDE.md`. `tmux new-window -d -t claude: -n <agent_id> -c <workdir> "claude --model sonnet --session-id …"`. `.mcp.json` written 0o600 (per-session credential).
- **`get_broker()`**: reads `HERMES_SERVER_URL` (default `http://127.0.0.1:9876/mcp` — matches PM-Hermes's CLI defaults) + `HERMES_BROKER_SECRET` env. **Raises LOUD on absent secret** (`RejectError(reason="hermes_broker_secret_unset", …)`) — never silent fallback to channel-mode (AGREED ask-2 footgun-prevention).

## Observations for gate-2 reviewer (non-blocker)

1. **0o600 mode test-gap.** The `0o600` chmod in `346e01b` is in the production code path but no dedicated test asserts the mode bits (existing `.mcp.json` tests assert content only). A 1-line `assert stat.S_IMODE(p.stat().st_mode) == 0o600` would close it — recommendation, not blocker.
2. **`hermes_client_test.py` ↔ `live_transport_test.py` overlap.** Both have a "blank secret → RejectError" assertion (`hermes_client_test.py::test_live_transport_raises_on_blank_secret` and `live_transport_test.py::test_live_transport_broker_secret_blank_rejects_at_construction`). Minor redundancy from the stub→real migration; harmless.
3. **Persistent-session optimization is deliberately out of scope.** Per-call MCP connection is correctness-first for localhost e2e; persistent/cached session is later optimization (not in #20).
4. **No live-server run in this build.** Per pm-artemis Phase-1 brief discipline: unit-test correctness with mocks; live run is Phase-2 (gates on (b) CEO contract-checkpoint + (c) PM-Hermes `078ace8` LIVE + 2.1.153 channel-patch re-smoke).

## Wired to the 3 cross-PM confirms
- Port **9876** ✓ (`_HERMES_SERVER_URL_DEFAULT = "http://127.0.0.1:9876/mcp"`).
- `HERMES_BROKER_SECRET` env, identical both sides ✓ (`get_broker()` reads env; absent → LOUD).
- CC 2.1.153 — PM-Hermes-side concern (channel-patch re-smoke pre-Phase-2); not in this build's scope.

## Gate request
**Request gate-2 commissioned review** (per pm-artemis Phase-1 brief §"Build discipline: three-review-gate"). Build state at `346e01b` is the candidate for review. After review + any consolidation → I send the build-reviewed-green to pm-artemis → e2e Phase-2 holds for (a) CEO contract-checkpoint + (b) PM-Hermes `078ace8` LIVE + 2.1.153 re-smoke.

— tl-hermes-plugin, 2026-05-27
