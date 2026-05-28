# BRIEF — phase-3h-e2e-harness-w1 (sonnet, one-shot, bounded)

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Parent:** `tl-hermes-plugin` (L0 send-keys to `claude:tl-hermes-plugin`) · **Scope:** #20 Phase-2 e2e HARNESS BUILD — author the pytest-driven harness that runs the AGREED §8 shape-tests against PM-Hermes's live `078ace8` server. Phase-1 build is GREEN+GATE-3 ACCEPTED (24a9026); Phase-2 fires on pm-artemis GO with `HERMES_BROKER_SECRET` + endpoint.

You are a fully bounded sonnet implementation worker. Read this brief, do the work, three-review (TL gate is me), exit cleanly. Comms back via L0 send-keys to `claude:tl-hermes-plugin`. **Do NOT /exit until your TL acknowledges your verified-green ping.**

---

## 0. Read-first (load-bearing context)

| Doc | Path | Why |
|---|---|---|
| **AGREED contract** | `comms/2026-05-27-AGREED-track-p-track-h-step0-contract.md` | The 8 shape-tests + their gating semantics (see §"The 8 shape-tests"). |
| **Plugin-half answer** | `comms/2026-05-27-tl-hermes-plugin-20-step0b-plugin-half-answer.md` | §6 8-tests mapping to plugin routing; per-test plugin-vs-server scope. |
| **Server-half enumeration** | `claude-projects/hermes/comms/2026-05-27-pm-hermes-20-step0b-server-enumeration.md` | The 4 tools + 3 resources wire shapes; §5 shape-test acceptance criteria. |
| **e2e bring-up confirms** | `comms/2026-05-27-pm-artemis-20-e2e-bringup-confirms.md` | port 9876, `HERMES_BROKER_SECRET` env (pm-artemis provides at GO), CC 2.1.153. |
| **Build brief (Phase-1)** | `comms/2026-05-27-tl-hp-20-phase3h-build-w1-brief.md` | What the underlying plugin code wires (your harness drives THAT through to the live server). |
| **TL-verify GREEN report** | `comms/2026-05-27-tl-hp-20-phase3h-build-w1-tl-verify-GREEN.md` | The build state your harness exercises (24a9026 + brick-wall fold). |
| **Brick-wall template** | `claude-projects/hermes/comms/2026-05-28-brick-wall-claude-md-template.md` | Safety mandate for every spawned session (already in `_LiveSpawnSetup`; harness uses it via the spawn-setup seam). |
| **Hermes server src (read-only)** | `claude-projects/hermes/src/hermes/{server.py,tools.py,resources.py,registry.py,wake.py}` | For the wake-push semantics + channel notification format (`notifications/claude/channel`). |

You may READ both projects. You may EDIT only files under `/home/claude/Projects/kyle-projects/argus/plugins/hermes/` (and a new launch script if needed). **DO NOT** edit `argus/permissions/rules.py`, the AGREED contract, PM-Hermes's source, or `argus/exec/session_safety.py`.

---

## 1. The deliverable: a pytest-driven e2e harness

Add `plugins/hermes/e2e_live_test.py` — pytest module with the 8 shape-tests, each decorated `@pytest.mark.e2e_live` (auto-SKIP unless `HERMES_E2E_LIVE=1` env is set). Also register the `e2e_live` marker in the project's pytest config so `pytest -m e2e_live` is a clean filter and pytest doesn't warn-about-unknown-marker (check `pyproject.toml` / `pytest.ini` — add to the existing marker registration if present, else add it).

The harness must:
- Read `HERMES_SERVER_URL` (default `http://127.0.0.1:9876/mcp`) + `HERMES_BROKER_SECRET` from env (the production `get_broker()` already does this; your harness just sets them or relies on pre-set env).
- Use `_LiveSpawnSetup` (the production prod-default — DO NOT inject a fake) to spawn 2 channel-connected CC sessions per scenario; each gets the brick-wall CLAUDE.md + `?ht=T` + channel-wake flag via the production code path.
- Use `HermesBrokerClient` (via `get_broker()`) to send/read/view-inbox/dlq against the LIVE server through `LiveHermesTransport`.
- Observe wake-injection arrival at each spawned CC session by polling `tmux capture-pane -p -t <pane>` for the wake-marker (you must investigate PM-Hermes's channel-patch to know the exact wake-injection format — start at `claude-projects/hermes/src/hermes/wake.py` + `server.py` + the `claude/channel` capability handshake; if format unclear, READ the channel-http-spike artifacts or grep `notifications/claude/channel` in the server source).
- Teardown each spawned session via `get_spawn_primitives().process_tree_sigkill(pane, session_id=...)` + `shutil.rmtree(workdir)` + DELETE row from `claimed_sessions` (LC-T34 teardown-parity). Always-fire teardown in a `finally:` block — leaked sessions across runs pollute the next run.

### 1.1 The 8 shape-tests (one pytest function each)

Each test = a single `@pytest.mark.e2e_live @pytest.mark.asyncio async def test_e2e_…(): ...`. Each test is self-contained (spawn + run + teardown — no cross-test fixture leakage; if a fixture makes sense for the spawn-pair, factor it as `async def _spawn_pair()` helper, NOT a `@pytest.fixture` shared across tests).

| # | Test name | AGREED §8 spec | Assertion (one sentence) |
|---|---|---|---|
| 1 | `test_e2e_msg_id_round_trip` | "send → returned msg_id used verbatim in read + inbox + DLQ; assert NO synthesized id anywhere" | One `broker.send`; same `msg_id` in subsequent `broker.read` + `broker.view_inbox` row (and a dlq probe). |
| 2 | `test_e2e_single_status_one_row` | "wake-push / read / inbox all read+write the SAME row; no second status table" | Send; verify `view_inbox` row + `read` result reference the same canonical fields; `read_state` mutation in `read()` reflects in subsequent `view_inbox`. |
| 3 | **`test_e2e_6msg_no_multi_fire`** | **"6 msgs back-and-forth with ~1-min pauses → wake fires, read/unread correct, NO multi-fire of an already-read msg_id"** | **TRACK-H CRITICAL — see §1.2 detailed design + TEETH revert-prove.** |
| 4 | `test_e2e_spoof` | "non-broker `hermes_message(sender_uuid=<other>)` → RejectError; broker → succeeds; stored attribution == real invoking session" | Send AS another sender_uuid via broker (succeeds); a non-broker `LiveHermesTransport(secret="")` send → expect `RejectError` (transport blank-secret guard + server-side privilege check). |
| 5 | `test_e2e_sse_reconnect` | "register H, open conn C1, reconnect as C2 (same ht) → registry[H]==C2, C1 evicted, wake pushes only to C2" | Spawn session with hermes_id H; `tmux kill-window` on the pane; respawn with the SAME `?ht=T` (force same correlation_token); send to H; assert wake fires at C2 (new pane). |
| 6 | `test_e2e_backpressure_coalescer` | "stall an SSE consumer, fire N sends → ≤1 pending wake for that hermes_id" | Send 5 msgs in rapid succession (no reads in between); assert at most 1 wake-injection visible in the recipient's pane (server-side coalescing). |
| 7 | `test_e2e_ordering` | "concurrent sends to R → inbox `seq` strictly monotonic, no gaps/dupes" | `asyncio.gather(*[broker.send(...) for _ in range(5)])`; `view_inbox(R, state="all")`; assert `seq` strictly monotonic + no duplicates. |
| 8 | `test_e2e_read_state_neutral` | "reading the inbox resource → nothing flips to `read`; only `hermes_read` does" | Send unread; `view_inbox(R, state="unread")` returns the row; another `view_inbox` returns the same `read_state="unread"`; `broker.read(msg_id)` then `view_inbox(R, state="read")` returns the row (flipped). |

### 1.2 Test #3 (TRACK-H CRITICAL) — detailed design + TEETH revert-prove

The 6-msg no-multi-fire test is the **load-bearing V1-bug-elimination proof** the CEO is watching. Design with explicit teeth.

**Scenario:** Spawn `agent_a` + `agent_b` via `_LiveSpawnSetup` (both brick-walled, channel-connected, both registered with the broker via `broker.register(...)` post-spawn so wake delivery is bound). Send 6 alternating messages (`a→b`, `b→a`, `a→b`, `b→a`, `a→b`, `b→a`) with the spec'd ~1-min pause between each. After each send, observe the recipient's pane for the wake-injection of THAT msg_id, then `broker.read(msg_id)` to mark it read, then pause ~1 min and re-observe the pane for any SPURIOUS additional wake-injection of the now-read msg_id (the V1 multi-fire bug).

**Assertions:**
1. Each msg_id appears in the recipient's pane EXACTLY ONCE as a wake-injection (`count(wake_injection per msg_id) == 1`).
2. After `broker.read(msg_id)`, the recipient's pane sees NO subsequent wake-injection for that msg_id (within the 1-min observation window).
3. Per-recipient `seq` from `view_inbox(R, state="read")` is strictly monotonic across the 3 read msgs.
4. After all 6: `view_inbox(a, state="read")` has 3 rows; `view_inbox(b, state="read")` has 3 rows; `view_inbox(*, state="unread")` returns empty.

**Wake-observation primitive:** write a helper `_count_msg_wakes_in_pane(pane: str, msg_id: str) -> int` that captures the pane content (`tmux capture-pane -p -t <pane>`) and counts occurrences of the msg_id (or a more reliable wake-marker — investigate). The exact marker depends on CC 2.1.153's channel-injection format; INVESTIGATE the channel-patch in PM-Hermes's `server.py` + the H6 smoke output (PM-Hermes confirmed H6=5/5 PASS — look for log fragments) to know the precise format. If the format is "the message preview appears as a user turn", search for the message content; if it's a structured `[wake] msg_id=…`, search for that. Document the chosen marker convention in the helper docstring + cite source.

**TEETH (CEO/H1 revert-prove — load-bearing):** in `plugins/hermes/e2e_harness_meta_test.py` (NEW file, NOT marked `e2e_live` — runs in the standard suite to prove the harness has teeth WITHOUT needing the live server):

- `test_meta_count_msg_wakes_counts_correctly` — feed `_count_msg_wakes_in_pane` synthetic pane outputs (one wake → returns 1; two wakes → returns 2; zero → 0). Revert-prove: if the helper always returns 1, this test fails on the 0-wake and 2-wake cases.
- `test_meta_test3_detects_multi_fire` — drive the test-3 assertion-block with a MOCK wake-counter that returns `{msg_id_X: 2}` (a synthesized multi-fire); assert the test-3 assertions raise (so the test would FAIL the e2e if multi-fire occurred). Revert-prove: if the assertions silently swallow ≥2 fires, this test fails.
- `test_meta_test3_detects_message_loss` — mock wake-counter returns `{msg_id_X: 0}` (lost wake); assert test-3 assertions raise.
- `test_meta_test3_detects_out_of_order_seq` — mock `view_inbox` to return rows with non-monotonic seq `[3, 1, 2]`; assert test-3 ordering assertion raises.

These meta-tests PROVE the harness has teeth — they're the "the harness CAN detect the bug" proof CEO TEETH standard demands. They run in your standard pytest run (no env needed) — gate-1 (TL-verify) requires them green AND the 8 e2e tests collected-skipped (auto-skip unless `HERMES_E2E_LIVE=1`).

### 1.3 Run-script + GO-trigger

Add a thin shell wrapper `run-phase-3h-e2e.sh` at the repo root (`/home/claude/Projects/kyle-projects/argus/run-phase-3h-e2e.sh`):
```bash
#!/bin/bash
# Phase-2 e2e live runner. Requires HERMES_BROKER_SECRET in env or as $1.
set -e
SECRET="${1:-${HERMES_BROKER_SECRET:?need HERMES_BROKER_SECRET (arg1 or env)}}"
URL="${HERMES_SERVER_URL:-http://127.0.0.1:9876/mcp}"
export HERMES_BROKER_SECRET="$SECRET" HERMES_SERVER_URL="$URL" HERMES_E2E_LIVE=1
cd /home/claude/Projects/kyle-projects/argus
.venv/bin/python -m pytest plugins/hermes/e2e_live_test.py -v -s --tb=short 2>&1 | tee /tmp/phase-3h-e2e-run.log
echo "Exit: $?"
```

Make it executable (`chmod +x`). Your TL fires this when pm-artemis hands the secret.

---

## 2. Out of scope (explicit)
- **NO** edits to plugin production code (hermes_client.py, tool_shim.py, brick_wall_template.md, manifest, etc. — Phase-1 build is locked at 24a9026). Your harness consumes the production seams; if you find a real production bug, FLAG to TL (do NOT patch).
- **NO** edits to `argus/permissions/rules.py`, the AGREED contract, PM-Hermes source, or `argus/exec/session_safety.py`.
- **NO** live-run execution by the worker — the live run is TL-driven post-GO (you build the harness, TL fires it).
- **NO** persistent-session optimization in LiveHermesTransport (build is locked; per-call is correct).
- **NO** `claude -p` anywhere.
- **NO** new top-level deps — use existing (`pytest`, `pytest-asyncio`, `mcp`, `httpx`, `anyio`).

---

## 3. Tests required (in your standard pytest run)
- `plugins/hermes/e2e_live_test.py` — 8 `@pytest.mark.e2e_live` tests (auto-SKIP without env; verify with `pytest plugins/hermes/e2e_live_test.py --collect-only` they all collect + are reported as skipped).
- `plugins/hermes/e2e_harness_meta_test.py` — 4+ meta-tests proving harness TEETH (all must pass in the standard pytest run, NO live server needed).
- Existing 72/72 plugin pytest MUST stay green — your additions are purely additive (new files; no edits to existing modules).
- ruff + pyright clean on the new files.

---

## 4. Doctrines that apply (cite + comply)

- **CEO/H1 testing-rigor (TEETH)** — every load-bearing assertion's "the harness can DETECT the failure" proof is a meta-test that mutation-fails. Vacuous always-diverges tests REJECTED.
- **born-correct naming** — `test_e2e_*` for live tests, `test_meta_*` for meta-tests; file `e2e_live_test.py` mirrors existing `_test.py` convention.
- **schema-inspection over escalation** (banked) — for wake-injection format / channel-push semantics: READ `claude-projects/hermes/src/hermes/{wake,server}.py` first; only escalate if source is silent.
- **module logger `_log`** (banked) — `_log = logging.getLogger(__name__)`.
- **absolute-path discipline** (banked) — your workdir `/home/claude/Projects/kyle-projects/argus/phase-3h-e2e-harness-w1` is sub-of-repo, NOT a worktree. `cd /home/claude/Projects/kyle-projects/argus && git add <relative-from-root>` before commit.
- **`-o` flag on commit** (banked) — `git commit -o plugins/hermes/e2e_live_test.py plugins/hermes/e2e_harness_meta_test.py run-phase-3h-e2e.sh pyproject.toml -m "…"`.
- **scoped diff for pre-CI** (banked) — `git diff --cached --stat -- plugins/hermes/ run-phase-3h-e2e.sh pyproject.toml`.
- **LC-T34 teardown parity** — every spawn in a `try:` block; teardown in `finally:` (process_tree_sigkill + rmtree + claimed_sessions DELETE). Leaked workdirs across runs = harness pollution. Verify across all 8 e2e tests.
- **post-§13 explicit `exit` discipline** — when your TL acknowledges your reviewed-green ping with explicit "exit", send-keys `exit` then Enter. Do NOT pre-emptively exit; do NOT linger past explicit ack.

---

## 5. Three-review gate

1. **Self-review:** harness-meta tests all green; e2e tests collect + skip cleanly without env; full plugin pytest 72/72 + new meta-tests green; ruff/pyright clean.
2. **TL-verify (tl-hermes-plugin = me):** I will independently re-run + read your diff + verify each meta-test's mutation-failure (the TEETH proofs) + spot-check test #3's assertion logic. **Ping me at:** `#SEND-KEYS claude:tl-hermes-plugin from phase-3h-e2e-harness-w1: HARNESS reviewed-green. <commit-sha> | meta-tests <N>/<N> | e2e collected+skipped | wake-marker: <format>`. ≤300 chars, single line, sleep 1 then Enter.
3. **PM commissioned review:** pm-artemis dispatches (TL forwards).
4. **Consolidation if any** → you or me direct (sub-200-char fixes); then TL fires the live run on GO.

---

## 6. Comms (L0 send-keys — banked discipline)

- **Recipient pane:** `claude:tl-hermes-plugin` ONLY. Do NOT contact pm-artemis, pm-hermes, or any sibling.
- **Format:** `#SEND-KEYS claude:tl-hermes-plugin from phase-3h-e2e-harness-w1: <≤300 chars OR file-pointer>` — single line, no CR.
- **Mechanism:** `tmux send-keys -t claude:tl-hermes-plugin -l "<line>"; sleep 1; tmux send-keys -t claude:tl-hermes-plugin Enter`.
- **Pre-compact discipline (banked):** ctx >70% → write state-doc to `comms/2026-05-27-phase-3h-e2e-harness-w1-state-doc.md` BEFORE asking your TL to /compact you.

---

## 7. Aletheia handoff
Your key: `~/.aletheia/keys/phase-3h-e2e-harness-w1.key` — claim on first action via `mcp__aletheia__claim(key=<contents-of-keyfile>)` (banked: pass the CONTENT, not the path). If MCP unavailable, proceed; Aletheia is non-blocking for this build.

---

## 8. Done-criteria summary

- [ ] `plugins/hermes/e2e_live_test.py` with 8 tests (`@pytest.mark.e2e_live + @pytest.mark.asyncio`), collected + auto-skipped without env.
- [ ] `plugins/hermes/e2e_harness_meta_test.py` with ≥4 meta-tests proving harness TEETH (each mutation-fail revert-proven internally — describe the revert-prove in each test docstring).
- [ ] `run-phase-3h-e2e.sh` at repo root, executable, takes secret as $1 or env.
- [ ] `pyproject.toml` (or pytest.ini): `e2e_live` marker registered (no "unknown marker" warnings).
- [ ] Full plugin pytest 72/72 + meta-tests green; e2e_live tests collected + skipped without env.
- [ ] ruff/pyright clean on new files.
- [ ] Commit on `v3-build` with `-o` scoped to your edits.
- [ ] L0 reviewed-green ping to `claude:tl-hermes-plugin` with commit SHA + meta-test count + wake-marker format.

— tl-hermes-plugin, 2026-05-27
