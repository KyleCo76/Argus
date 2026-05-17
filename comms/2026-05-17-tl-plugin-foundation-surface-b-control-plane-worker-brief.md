# Worker Brief — Surface B: Control-Plane RPC (a2 / Phase A.a2)

**Author:** tl-plugin-foundation
**Date:** 2026-05-17
**Status:** DRAFT for PM-Argus review-before-launch-script-author (per interim Argus doctrine)
**Worker identity:** `control-plane-worker` (per PM convention — surface-descriptive, no W-prefix)
**Spawn:** Option α (Hermes `spawn_agent` + PM-Argus-authored launch script with `--model sonnet`)
**Parent:** tl-plugin-foundation
**Wall-clock estimate:** ~3 worker-days (~3 files, ~600 total LOC, 12 message variants, ZMQ-asyncio server)

---

## Surface B in context

Surface B is the WIRE PROTOCOL FOUNDATION for the Argus-plugin control plane. Every plugin sub-process (current and future) talks to the Argus daemon over a per-plugin Unix Domain Socket using JSON-framed messages defined here. Phase F's aggregator subscribes to events emitted via this protocol; Phase B's hook injector contributes via this protocol; Phase H's Workforce dispatches errands via this protocol.

**Not in this worker's scope:**
- The plugin-side client (Phase F's plugin-developer SDK; this worker may write a TINY inline async test client for verification — not committed as a library)
- Actual handler implementations for events / middleware / session ops (stub-out with `not_implemented` responses — only the 4 lifecycle handlers ship with real logic)
- The plugin lifecycle state machine itself (Surface C's worker; this worker injects it via a Protocol)
- The plugin sub-process supervisor (Surface D's worker; this worker doesn't spawn anything)
- argus-ctl admin CLI (Surface E's worker)

---

## 1. Identity + scope

| | |
|---|---|
| **Agent ID** | `control-plane-worker` |
| **Role** | sonnet implementation WORKER (achieved via launch script `--model sonnet`) |
| **Parent** | `tl-plugin-foundation` (you report up to me) |
| **Hermes target for STATUS_REPORTs** | `tl-plugin-foundation` |
| **Working directory** | per PM-Argus convention (likely `/tmp/control-plane-worker/`) |
| **Spawn mechanism** | Option α — PM-Argus authors + executes launch script |

---

## 2. DOCTRINE BLOCK (verbatim — DO NOT paraphrase)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer. PM-Argus's worker launch script passes `--model sonnet` to claude;
you spawn directly on sonnet from turn 1 — no action required from you.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Plugin-Foundation).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Plugin-Foundation;
sub-task boundaries are TL-defined. Mid-flight escalation on non-trivial
findings (scope-drift, unexpected pyright/ruff errors, interface
incompatibility) is REQUIRED — do not silently push past.
```

**Additional doctrine for this brief:**
- LSP-vs-CLI provenance: only escalate on CLI tool failures. LSP-only diagnostics are editor convenience — IGNORE them.
- Hermes message_type for your STATUS_REPORTs: `STATUS_REPORT` (child→parent direction; validator-accepted).
- L0 send-keys discipline: after every Hermes `send_message` to tl-plugin-foundation, follow with `tmux send-keys -t claude:tl-plugin-foundation '#SEND-KEYS <one-line pointer>' Enter` (≤300 chars single-line).

---

## 3. Bootstrap order

1. **This brief in full** (you're reading it).
2. **Plan §Phase-A `<mandatory>` block + the a2 paragraph (sealed):** `docs/plans/designs/argus-plan.md` lines 142–199. Specifically note the sealed message types: lifecycle (REGISTER/HEALTH_CHECK/DRAIN/SHUTDOWN), events (SUBSCRIBE_EVENT/EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER/MIDDLEWARE_INVOKE/MIDDLEWARE_REPLY), tmux session ops (CLAIM_SESSION/SPAWN_TMUX_SESSION/RELEASE_SESSION).
3. **The sealed interface contracts:** `argus/_interfaces.py` — specifically:
   - `ARGUS_CONTROL_SOCK_PATH_TEMPLATE` (the path where you bind the UDS)
   - `ARGUS_CONTROL_SOCK_ENV` (informational — plugin side reads this env var)
4. **The completed Surface A manifest schema** at `argus/plugin/manifest.py` — read for STYLE REFERENCE only (Pydantic v2 Discriminator pattern; ConfigDict; Field constraints). Do not re-implement anything from it; do not import it.
5. **Conductor Review A item 9** (your acceptance gate): `docs/plans/designs/argus-plan.md` lines 219 — "Control-plane ZMQ-over-UDS RPC round-trips REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN for a stub plugin." **Verification interpretation for Surface B alone:** in-process async round-trip (DEALER client in same Python process talking to ROUTER server via asyncio.create_task); full subprocess round-trip is deferred to Surface D's worker (supervisor that actually spawns plugin sub-processes).

**Forbidden reads:** other plan phase sections (B–H); the design doc; Phase F materials. Source of truth is plan §Phase-A + this brief + `_interfaces.py` + Surface A's manifest.py (style only).

---

## 4. Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing the bootstrap order above, BEFORE writing any code:

```
mcp__hermes__send_message(
    target='tl-plugin-foundation',
    message_type='STATUS_REPORT',
    payload='Bootstrap complete: brief absorbed; 12 message types enumerated; _interfaces.py imports identified (ARGUS_CONTROL_SOCK_PATH_TEMPLATE); CR-A item 9 verification approach (in-process DEALER-to-ROUTER async round-trip) understood; beginning implementation.'
)
```

Plus L0 send-keys notify.

---

## 5. Scope — files to author

### 5.1 `argus/plugin/control_plane_messages.py` — Pydantic message envelopes (~200 LOC)

12 variant classes + 2 Discriminator unions (one for requests, one for responses) + a few small helper types.

**Hard constraints (sealed; do not deviate):**
- Pydantic v2 with `Discriminator('type')` tagged unions
- `Field(default_factory=...)` for mutable defaults
- `ConfigDict(strict=True, extra='forbid')` on every variant model
- All 12 sealed message types present (no additions; no renames)

**The 12 sealed message types** (with direction + min field set):

#### Lifecycle (4) — MUST implement real handlers in Surface B

| Type literal | Direction | Min fields | Response type |
|---|---|---|---|
| `REGISTER` | plugin → daemon | `correlation_id: str`, `plugin_name: str` (matches manifest [plugin].name), `pid: int`, `started_at: float` (unix epoch) | `RegisterResponse` |
| `HEALTH_CHECK` | daemon → plugin | `correlation_id: str`, `ts: float` (sender's unix epoch) | `HealthCheckResponse` |
| `DRAIN` | daemon → plugin | `correlation_id: str`, `reason: str \| None`, `grace_seconds: float` | `DrainResponse` |
| `SHUTDOWN` | daemon → plugin | `correlation_id: str`, `reason: str \| None` | `ShutdownResponse` |

#### Events (2) — stub handlers only (events plumbing is Phase F)

| Type literal | Direction | Min fields | Response type |
|---|---|---|---|
| `SUBSCRIBE_EVENT` | plugin → daemon | `correlation_id: str`, `event_topic: str` (regex-like or exact) | `SubscribeEventResponse` (returns `not_implemented` for v1) |
| `EVENT_BROADCAST` | daemon → plugin (fire-and-forget) | `correlation_id: str`, `event_topic: str`, `event_data: dict[str, Any]`, `ts: float` | NO response (oneway) |

#### Middleware (3) — stub handlers only (middleware chain is Phase F)

| Type literal | Direction | Min fields | Response type |
|---|---|---|---|
| `MIDDLEWARE_REGISTER` | plugin → daemon | `correlation_id: str`, `middleware_id: str`, `priority: int`, `capability_filters: list[str]` | `MiddlewareRegisterResponse` (returns `not_implemented` for v1) |
| `MIDDLEWARE_INVOKE` | daemon → plugin | `correlation_id: str`, `middleware_id: str`, `request_ctx: dict[str, Any]` | `MiddlewareInvokeResponse` (returns `not_implemented` for v1) |
| `MIDDLEWARE_REPLY` | plugin → daemon (async reply for MIDDLEWARE_INVOKE) | `correlation_id: str`, `result: dict[str, Any]`, `error: str \| None` | NO response (oneway; correlation_id matches a prior INVOKE) |

#### Session ops (3) — stub handlers only (session manager is TBD)

| Type literal | Direction | Min fields | Response type |
|---|---|---|---|
| `CLAIM_SESSION` | plugin → daemon | `correlation_id: str`, `session_id: str`, `reason: str \| None` | `ClaimSessionResponse` (returns `not_implemented` for v1) |
| `SPAWN_TMUX_SESSION` | plugin → daemon | `correlation_id: str`, `session_template: str`, `parent_id: str \| None` | `SpawnTmuxSessionResponse` (returns `not_implemented` for v1) |
| `RELEASE_SESSION` | plugin → daemon | `correlation_id: str`, `session_id: str`, `reason: str \| None` | `ReleaseSessionResponse` (returns `not_implemented` for v1) |

**Response shape conventions:**

- All responses share: `type: Literal[...]` (e.g., `"REGISTER_RESPONSE"`), `correlation_id: str` (echoes request).
- Real responses include status payload (e.g., `RegisterResponse.registered_at: float`).
- Stub `not_implemented` responses: `error: str = "not_implemented_v1"` field on the response class; no additional payload required.

**Union types:**

```python
# Inbound (daemon receives these from plugins):
PluginToDaemonMessage = Annotated[
    Union[
        RegisterMessage,
        SubscribeEventMessage,
        MiddlewareRegisterMessage,
        MiddlewareReplyMessage,
        ClaimSessionMessage,
        SpawnTmuxSessionMessage,
        ReleaseSessionMessage,
        # plus responses to daemon→plugin requests:
        HealthCheckResponse,
        DrainResponse,
        ShutdownResponse,
        MiddlewareInvokeResponse,
    ],
    Discriminator('type'),
]

# Outbound (daemon sends these to plugins):
DaemonToPluginMessage = Annotated[
    Union[
        HealthCheckMessage,
        DrainMessage,
        ShutdownMessage,
        EventBroadcastMessage,
        MiddlewareInvokeMessage,
        # plus responses to plugin→daemon requests:
        RegisterResponse,
        SubscribeEventResponse,
        MiddlewareRegisterResponse,
        ClaimSessionResponse,
        SpawnTmuxSessionResponse,
        ReleaseSessionResponse,
    ],
    Discriminator('type'),
]
```

DO NOT enumerate sub-message details beyond the field tables above. If a sealed message needs additional fields for plugin-author ergonomics, STOP and escalate — that's Phase F's design space, not yours.

### 5.2 `argus/plugin/control_plane.py` — ZMQ server + dispatcher (~350 LOC)

**Hard constraints:**
- ZMQ asyncio mode (`zmq.asyncio.Context`, `zmq.asyncio.Socket`)
- Socket pattern: **ROUTER** on daemon side (multi-client + identity-tagged for async fan-out)
- Bind path: `ARGUS_CONTROL_SOCK_PATH_TEMPLATE.format(plugin_name=plugin_name)` (you receive `plugin_name` at server construction)
- Parent directory must exist before bind — call `os.makedirs(os.path.dirname(path), exist_ok=True)` first
- JSON-framed messages: send/recv via `socket.send_json` / `socket.recv_json` (UTF-8 encoded JSON)
- Each received message: parse JSON dict → `PluginToDaemonMessage.model_validate(data)` → dispatch by `type`
- Each sent message: `model.model_dump(mode='json')` → `socket.send_json`

**Class structure:**

```python
class ControlPlaneServer:
    def __init__(
        self,
        plugin_name: str,
        lifecycle_handler: LifecycleHandler,  # Protocol injected; Surface C implements
        *,
        sock_path_template: str = ARGUS_CONTROL_SOCK_PATH_TEMPLATE,
    ) -> None: ...

    async def start(self) -> None:
        """Bind UDS, start the dispatch loop as a background asyncio task."""

    async def stop(self) -> None:
        """Close the socket, cancel the dispatch loop, unlink the UDS path."""

    async def send_health_check(self, *, timeout_seconds: float = 5.0) -> HealthCheckResponse:
        """Send HEALTH_CHECK to the plugin; await response within timeout. Raises asyncio.TimeoutError on no reply."""

    async def send_drain(self, *, grace_seconds: float, reason: str | None = None) -> DrainResponse:
        """Send DRAIN; await response within grace_seconds + 1s safety margin."""

    async def send_shutdown(self, *, reason: str | None = None) -> ShutdownResponse:
        """Send SHUTDOWN; await response within 5s."""

    async def broadcast_event(self, event_topic: str, event_data: dict[str, Any]) -> None:
        """Send EVENT_BROADCAST (fire-and-forget; no response awaited)."""

    # Private:
    async def _dispatch_loop(self) -> None:
        """Receive messages indefinitely; parse + dispatch by type."""

    async def _handle(self, msg: PluginToDaemonMessage) -> None:
        """Per-type dispatch — calls into LifecycleHandler for REGISTER; replies with not_implemented for stubbed types."""
```

**`LifecycleHandler` Protocol** (define IN THIS FILE — it's the boundary contract Surface C's state_machine implements):

```python
class LifecycleHandler(Protocol):
    async def on_register(self, plugin_name: str, pid: int, started_at: float) -> None:
        """Called when REGISTER arrives. Surface C's state_machine fires spawning→healthy here."""

    # Health-check / drain / shutdown are sent FROM the daemon TO the plugin —
    # the LifecycleHandler doesn't need an on_drain or on_shutdown method
    # (the daemon initiates these; the plugin responds). The state machine
    # may need to know about drain/shutdown completion later but that's
    # handled via the explicit send_drain/send_shutdown methods returning
    # responses to the caller (e.g., state_machine awaiting drain_response
    # before transitioning draining→dead).
```

**Correlation ID + pending-reply tracking:**

For daemon-initiated request/reply pairs (HEALTH_CHECK, DRAIN, SHUTDOWN, MIDDLEWARE_INVOKE), the server tracks pending replies via an `asyncio.Future` indexed by correlation_id. When the response arrives, the future is resolved. When the timeout expires, the future is cancelled + `asyncio.TimeoutError` raised on the awaiter.

```python
self._pending: dict[str, asyncio.Future[DaemonToPluginMessage]] = {}
```

The `_dispatch_loop` checks if an incoming response message's correlation_id is in `_pending` — if so, resolve the future. Otherwise dispatch as a fresh inbound message.

**Stubbed handlers (8 message types):**

For SUBSCRIBE_EVENT / MIDDLEWARE_REGISTER / MIDDLEWARE_REPLY / CLAIM_SESSION / SPAWN_TMUX_SESSION / RELEASE_SESSION:

- Log at INFO level: `"control_plane: stubbed message type {type} received; not implemented in v1"`
- For request-types (everything except MIDDLEWARE_REPLY which is one-way): return a response with `error="not_implemented_v1"`
- For MIDDLEWARE_REPLY (one-way): just log + ignore

### 5.3 Inline async verification harness (NOT a separate file; runs as a single python -c invocation)

For Conductor Review A item 9 partial verification (in-process DEALER-to-ROUTER round-trip):

```python
import asyncio
import zmq.asyncio
from argus.plugin.control_plane import ControlPlaneServer, LifecycleHandler
from argus.plugin.control_plane_messages import (
    RegisterMessage, HealthCheckMessage, DrainMessage, ShutdownMessage,
    PluginToDaemonMessage, DaemonToPluginMessage,
)

class _StubLifecycle(LifecycleHandler):
    def __init__(self): self.registered = []
    async def on_register(self, plugin_name, pid, started_at):
        self.registered.append((plugin_name, pid, started_at))

async def main():
    handler = _StubLifecycle()
    server = ControlPlaneServer("test-stub", handler)
    await server.start()
    try:
        # In-process DEALER client side:
        ctx = zmq.asyncio.Context.instance()
        client = ctx.socket(zmq.DEALER)
        client.setsockopt(zmq.IDENTITY, b"test-stub-client")
        client.connect(f"ipc://{server._sock_path}")  # access private for verification
        
        # 1. REGISTER (plugin → daemon)
        msg = RegisterMessage(
            type="REGISTER", correlation_id="r1",
            plugin_name="test-stub", pid=12345, started_at=1234567890.0,
        )
        await client.send_json(msg.model_dump(mode="json"))
        # ack response handled internally by server; verify via handler state
        await asyncio.sleep(0.1)
        assert handler.registered == [("test-stub", 12345, 1234567890.0)]
        
        # 2. HEALTH_CHECK (daemon → plugin) — verify via server-initiated send
        # (client must reply manually for round-trip; in verification harness
        # set up a simple recv-and-reply loop on the client side)
        # ... etc for DRAIN + SHUTDOWN
        
        print("PASS: REGISTER + HEALTH_CHECK + DRAIN + SHUTDOWN round-trips OK")
    finally:
        await server.stop()
        client.close()

asyncio.run(main())
```

**This is not a pytest invocation** — it's a single Python expression for the verification artifact (per brief §10 of the Surface A precedent: "you may do a one-shot inline verification with `python -c "..."` — this is NOT a pytest invocation").

The verification harness is run via `python -c` (multi-line via heredoc); the output is captured for inclusion in the completion STATUS_REPORT. The harness file is NOT committed.

### 5.4 New pyproject.toml dep: `pyzmq>=26`

**escalate to tl-plugin-foundation on first run.** PM-Argus owns pyproject.toml; needs to add `pyzmq>=26` to `[project] dependencies` + pip install into `.venv`. Worker should NOT add it.

Note: `pyzmq` is a binary dep (compiles against system libzmq); installation may require system libzmq-dev or similar. Worker should NOT attempt to install — escalate immediately and stand by for PM resolution.

---

## 6. Mid-flight checkpoint STATUS_REPORTs

Event-driven on escalation only:

- **pyzmq dep escalation** (§5.4) — first action after bootstrap-ack, before any code authoring.
- Pyright or ruff surfaces an error you can't resolve in one cycle.
- Any temptation to add or rename one of the 12 sealed message types (escalate; do not deviate).
- Any temptation to invent ZMQ socket patterns other than ROUTER (escalate).
- LSP-vs-CLI discrepancy (note in STATUS_REPORT but do not block).

Plus ONE planned mid-flight checkpoint at "message schema sealed; beginning server implementation" — useful signal for TL orchestration; ~halfway-through marker.

---

## 7. Pre-CI verification — CLI tools only, NOT LSP

```bash
.venv/bin/ruff check argus/
.venv/bin/pyright argus/
git add argus/plugin/control_plane.py argus/plugin/control_plane_messages.py
git diff --cached --stat
```

Acceptable: `ruff check` clean; `pyright` 0 errors/warnings; staged file count matches expected (2 new files in argus/plugin/).

Strategy 1 reminder: NO `pytest`. The inline verification harness (§5.3) is a single `python -c` invocation, NOT a pytest run.

---

## 8. Completion STATUS_REPORT format

Send to `tl-plugin-foundation` via Hermes (STATUS_REPORT) + L0 send-keys follow-up:

```
== Deliverables ==
- argus/plugin/control_plane_messages.py (X lines, 12 request types + N response types + 2 Discriminator unions)
- argus/plugin/control_plane.py (X lines, ControlPlaneServer + LifecycleHandler Protocol + dispatcher)
- pyproject.toml: [pyzmq added by PM at escalation | unchanged]

== Verification (CLI tools only) ==
- ruff check argus/ → PASS
- pyright argus/ → PASS
- git diff --cached --stat → <verbatim output>
- Inline async round-trip (REGISTER + HEALTH_CHECK + DRAIN + SHUTDOWN): PASS (verified via single python -c invocation; output: <verbatim>)

== Design-points coverage ==
- 12 sealed message variants enumerated; Discriminator unions for both directions ✓
- ROUTER server pattern; UDS bind at ARGUS_CONTROL_SOCK_PATH_TEMPLATE; parent dir auto-created ✓
- Per-direction Pydantic v2 strict + extra='forbid' on every variant ✓
- LifecycleHandler Protocol defined; injected at server construction ✓
- Real handlers for 4 lifecycle types; stubs returning not_implemented_v1 for 8 ✓
- Correlation_id + pending-reply tracking via asyncio.Future ✓
- send_health_check / send_drain / send_shutdown / broadcast_event async public methods ✓
- Inline 4-message round-trip verification (in-process DEALER-to-ROUTER) ✓ (CR-A item 9 partial — full subprocess verification deferred to Surface D)

== Stage state ==
[git status --short output for argus/plugin/control_plane*.py]

== Notes / surprises (if any) ==
[non-routine items; otherwise "none"]
```

---

## 9. Escalation conditions

1. **pyzmq dep coordination** (§5.4) — escalate immediately on first run.
2. **Pyright CLI errors you can't resolve.** Do NOT silently `# type: ignore`.
3. **Ruff CLI errors you can't resolve.**
4. **Interface incompatibility** — if `argus/_interfaces.py` imports fail or constants are absent, escalate; do NOT modify `_interfaces.py` yourself.
5. **Message type invention** — if you want to add / rename / reorder the 12 sealed types, STOP and escalate.
6. **ZMQ pattern invention** — if you want a different socket pattern than ROUTER on the server side, STOP and escalate.
7. **In-process round-trip impossibility** — if you find a fundamental reason the in-process DEALER-to-ROUTER pattern can't verify the 4 lifecycle messages, STOP and escalate (Surface D's worker will need to handle subprocess round-trip; we'd defer this verification entirely if necessary).
8. **pyproject.toml modification temptation** — if anything tempts you to edit pyproject.toml beyond pyzmq addition (which PM does), STOP and escalate.

**Escalation routing:** ALWAYS to `tl-plugin-foundation`. NEVER directly to PM-Argus, CEO, or Kyle.

---

## 10. Definition of done

- 2 files staged (`argus/plugin/control_plane_messages.py` + `argus/plugin/control_plane.py`)
- `ruff check` + `pyright` both CLI-clean
- pyzmq added to pyproject.toml (by PM at escalation)
- Inline async round-trip harness PASSES for REGISTER + HEALTH_CHECK + DRAIN + SHUTDOWN (single python -c invocation; output captured in completion STATUS_REPORT)
- Completion STATUS_REPORT delivered per §8

PM-Argus + tl-plugin-foundation then cross-cut review; on PASS, this is **Surface B → CR-A item 9 PARTIAL** (full subprocess round-trip lands when Surface D supervisor ships and we can verify end-to-end).

— tl-plugin-foundation (2026-05-17)
