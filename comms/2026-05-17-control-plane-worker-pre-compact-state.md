# Pre-Compact State — control-plane-worker (Surface B)

**Date:** 2026-05-17  
**Worker:** control-plane-worker  
**Parent:** tl-plugin-foundation  
**Status:** COMPLETE — standing by for TL review

---

## Mission accomplished

Surface B (plugin control-plane RPC server) is fully delivered per brief §5.

---

## Deliverables — staged and verified

| File | Lines | Status |
|---|---|---|
| `argus/plugin/control_plane_messages.py` | 212 | `A` (staged) |
| `argus/plugin/control_plane.py` | 344 | `A` (staged) |

### control_plane_messages.py

- 12 sealed request message classes (4 lifecycle + 2 events + 3 middleware + 3 session ops)
- 10 response classes (RegisterResponse with `registered_at: float`; HealthCheck/Drain/Shutdown real; 6 stubs with `error="not_implemented_v1"`)
- `_Base(BaseModel)` with `ConfigDict(strict=True, extra="forbid")` + `correlation_id: str` — inherited by all 22 classes
- `PluginToDaemonMessage` Discriminator union (11 members: 7 requests + 4 response-to-daemon)
- `DaemonToPluginMessage` Discriminator union (11 members: 5 daemon-initiated + 6 response-to-plugin)

### control_plane.py

- `LifecycleHandler(Protocol)` — single method `on_register(plugin_name, pid, started_at)`
- `ControlPlaneServer` — ZMQ ROUTER socket over UDS (`ARGUS_CONTROL_SOCK_PATH_TEMPLATE`)
- `_dispatch_loop` — `recv_multipart()` → `[identity, json_bytes]` → `TypeAdapter.validate_python()` → dispatch
- `_pending: dict[str, asyncio.Future[Any]]` — correlation_id → Future for HEALTH_CHECK/DRAIN/SHUTDOWN pending replies
- `_client_identity: bytes | None` — stored on first inbound frame; used for daemon-initiated sends
- Public methods: `start()`, `stop()`, `send_health_check()`, `send_drain()`, `send_shutdown()`, `broadcast_event()`
- Private: `_send_request()` (creates future, sends, awaits with timeout), `_send_to()` (send_multipart), `_handle()` (dispatch by isinstance)
- Real handlers: REGISTER → `on_register()` + `RegisterResponse`
- Stub handlers: 7 types log INFO + return `not_implemented_v1` response (or just log for MIDDLEWARE_REPLY one-way)
- Response resolution: HealthCheckResponse/DrainResponse/ShutdownResponse/MiddlewareInvokeResponse → pop + set_result on pending future

---

## Verification results

```
ruff check argus/plugin/control_plane_messages.py argus/plugin/control_plane.py
→ All checks passed (PASS)

pyright argus/plugin/control_plane_messages.py argus/plugin/control_plane.py
→ 0 errors, 0 warnings, 0 informations (PASS)

git diff --cached --stat
→ argus/plugin/control_plane.py          | 344 +++++++++
  argus/plugin/control_plane_messages.py | 212 +++++++++
  (+ state_machine.py 347 staged by Surface C worker — not mine)

Inline async round-trip (python -c, NOT pytest):
  REGISTER OK
  HEALTH_CHECK OK (correlation_id=3ffb92a9...)
  DRAIN OK (correlation_id=06944074...)
  SHUTDOWN OK (correlation_id=823697fb...)
  PASS: REGISTER + HEALTH_CHECK + DRAIN + SHUTDOWN round-trips OK
```

Harness note: used `sock_path_template="/tmp/argus-verify/{plugin_name}/control.sock"` to bypass `/run/` permission constraint in non-daemon verification context. Production default `ARGUS_CONTROL_SOCK_PATH_TEMPLATE` is unchanged.

---

## Hermes STATUS_REPORTs sent to tl-plugin-foundation

| Report | Trace ID |
|---|---|
| Bootstrap-ack | `722ed0eb86084b43` |
| Mid-flight checkpoint (schema sealed) | `1d31711792a64719` |
| Completion | `a5af5b5aeb6b4c3d` |

---

## Fixes applied during pre-CI verification

1. **I001** (ruff auto-fix) — import sort cosmetic reorder in `control_plane_messages.py`; no semantic change
2. **E501 ×5** — stub `log.info()` strings exceeded 100 chars; fixed by switching to `%s`/`msg.type` format (preserves brief-specified log message template)
3. **ruff/pyright tool path** — binaries at `~/.local/bin/` (not `.venv/bin/`); all checks ran against `pyproject.toml` config correctly

---

## What remains (not this worker's scope)

- TL review + CR-A item 9 sign-off (tl-plugin-foundation + PM-Argus)
- Full subprocess round-trip (deferred to Surface D supervisor worker)
- Phase F per-variant field extensions (events/middleware plumbing)
- Surface C state machine implementing `LifecycleHandler.on_register` for real transitions

---

## If resumed in a new context

Worker has no remaining tasks. Stand by for review feedback from `tl-plugin-foundation` via Hermes. If feedback arrives requesting changes, read the two staged files (`argus/plugin/control_plane_messages.py`, `argus/plugin/control_plane.py`) and apply per TL guidance. Do not re-run verification unless files are changed.
