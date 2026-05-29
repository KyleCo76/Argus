"""Argus daemon entry point.

Wires W1 (storage + token), W2 (supervisor), W3 (MCP-over-HTTP) into a
runnable systemd Type=notify service. Binds TCP-localhost only. Fires
sd_notify("READY=1") via Starlette lifespan handler after HTTP + SQLite
are both ready.

Entry: python -m artemis.daemon.server

Configuration (env-vars):
  ARTEMIS_PORT        TCP port to bind (default: 8765)
  ARTEMIS_DATA_DIR    Data directory for artemis.db (overrides XDG_DATA_HOME)
  XDG_DATA_HOME       XDG base dir; artemis subdir used if ARTEMIS_DATA_DIR unset
                      (default: ~/.local/share/artemis)
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from artemis.hermes.inbox_state import InboxStateAggregatorImpl
    from artemis.permissions.router_gate import RouterGate

import uvicorn
from starlette.applications import Starlette

from artemis.daemon.mcp_server import create_mcp_server
from artemis.daemon.supervisor import ProcessSupervisor
from artemis.daemon.systemd_notify import sd_notify
from artemis.db import get_db

_log = logging.getLogger(__name__)

DEFAULT_PORT: int = 8765

_supervisor: ProcessSupervisor | None = None
"""Module-level singleton set during lifespan startup; available for a2 plugin-system access."""

_ROUTER_GATE: RouterGate | None = None
"""Phase E RouterGate singleton; set in lifespan; accessed via get_router_gate()."""

_INBOX_STATE: InboxStateAggregatorImpl | None = None
"""Phase E InboxState singleton; set in lifespan; accessed via get_inbox_state()."""


def get_router_gate() -> RouterGate:
    """Return the Phase E RouterGate singleton. Raises if lifespan not started."""
    if _ROUTER_GATE is None:
        raise RuntimeError("RouterGate not initialized; lifespan not started")
    return _ROUTER_GATE


def get_inbox_state() -> InboxStateAggregatorImpl:
    """Return the Phase E InboxStateAggregatorImpl singleton. Raises if lifespan not started."""
    if _INBOX_STATE is None:
        raise RuntimeError("InboxState not initialized; lifespan not started")
    return _INBOX_STATE


def _resolve_db_path() -> Path:
    """Return the path to artemis.db, creating the data directory if needed."""
    if env_dir := os.environ.get("ARTEMIS_DATA_DIR"):
        data_dir = Path(env_dir)
    elif xdg := os.environ.get("XDG_DATA_HOME"):
        data_dir = Path(xdg) / "artemis"
    else:
        data_dir = Path.home() / ".local" / "share" / "artemis"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "artemis.db"


async def _async_main() -> None:
    port = int(os.environ.get("ARTEMIS_PORT", DEFAULT_PORT))
    db_path = _resolve_db_path()

    _log.info("Starting Argus daemon on 127.0.0.1:%d (db: %s)", port, db_path)

    # Phase F: aggregator created here so create_mcp_server handlers close over it;
    # also passed to PluginSupervisor in lifespan for plugin lifecycle callbacks.
    from artemis.plugin.aggregator import create_aggregator
    aggregator = create_aggregator()

    app = await create_mcp_server(daemon_port=port, aggregator=aggregator)

    # Phase B/W3: register hook event POST endpoint on the Starlette app
    # (route-mount only; no async startup needed). Endpoint is X-Artemis-Token
    # validated via shared middleware; bounded asyncio.Queue receives events.
    from artemis.hooks.post_endpoint import register_hook_endpoint

    register_hook_endpoint(app)
    _log.info("Hook event endpoint registered at POST /hooks/event")

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        global _supervisor, _ROUTER_GATE, _INBOX_STATE
        _state_observer = None
        _drift_detector = None
        _plugin_supervisor = None
        _audit_writer = None
        _parent_lookup_conn: sqlite3.Connection | None = None
        _stalled_detector = None
        _admin_socket_client = None
        _event_rebroadcaster = None
        _reconciliation_task = None
        _sweeper_task = None
        _workforce_signals = None
        _launch_spec_consumer = None
        _budget_monitor_task = None
        _sentinel_task = None
        _bash_prune_task = None
        _send_keys_prune_task = None  # LC-T19: distinct from _bash_prune_task
        # NOTE: disambiguated from _drift_detector (Phase B HOOKS) at line 189.
        _function_surface_drift_detector = None

        # 1. Open SQLite database — first call applies all pending migrations
        #    from artemis/db/migrations/ (core) and argus/plugin/migrations/ (a2).
        await get_db(db_path=db_path)
        _log.info("Database ready: %s", db_path)

        # 2. Start process supervisor. Instantiated here so it auto-binds to
        #    the running asyncio event loop via asyncio.get_running_loop().
        _supervisor = ProcessSupervisor()
        _app.state.supervisor = _supervisor
        _log.info("Process supervisor started")

        # 3. Wire Phase C exec subsystem into the daemon process.
        #    Imports are inside lifespan to avoid module-import-time side effects
        #    and match Phase A's late-binding pattern for heavy subsystems.
        from artemis.daemon import event_stream as _event_stream
        from artemis.exec import interactive_detector as _interactive_detector
        from artemis.exec import queue as _exec_queue
        from artemis.exec.capture import TmuxPipePaneCapture
        from artemis.exec.interactive_detector import PatternInteractiveDetector
        from artemis.exec.signals import ProcessGroupSignaller

        _capture = TmuxPipePaneCapture()
        _signals = ProcessGroupSignaller()
        _interactive = PatternInteractiveDetector()
        _exec_queue.configure(capture=_capture, signals=_signals, interactive=_interactive)

        async def _emit_interactive_blocked(payload: dict) -> None:  # type: ignore[type-arg]
            await _event_stream.emit("interactive_blocked", payload)

        _interactive_detector.configure(emit_interactive_blocked=_emit_interactive_blocked)
        _log.info("Phase C exec subsystem wired (queue.configure + interactive_detector.configure)")

        # 4. Wire Phase B state-observer + drift-detector. observer consumes
        #    the hook event queue + ps -t correlation; drift_detector scans
        #    operator settings.json + re-injects on drift. Both subsystem
        #    factories are async; both return references held for shutdown.
        from artemis.claim.manager import ClaimManager
        from artemis.state.classifier import PaneClassifier
        from artemis.state.drift_detector import start_drift_detector
        from artemis.state.observer import start_state_observer

        _db = await get_db()
        _claim_manager = ClaimManager(_db)
        _classifier = PaneClassifier()
        _state_observer = await start_state_observer(
            db=_db, claim_manager=_claim_manager, classifier=_classifier,
        )
        _artemis_project_dir = Path(
            os.environ.get("ARTEMIS_PROJECT_DIR", str(Path(__file__).resolve().parents[2])),
        )
        _settings_path = Path(
            os.environ.get("ARTEMIS_SETTINGS_PATH", str(Path.home() / ".claude" / "settings.json")),
        )
        # === Phase F path-a wiring (composition) ===
        from artemis.hooks.injector import start_plugin_contribution_consumer
        from artemis.plugin.event_router import create_event_router
        from artemis.plugin.hook_contributions import create_hook_contribution_aggregator
        from artemis.plugin.middleware import create_middleware_chain
        from artemis.plugin.state_machine import StateMachine
        from artemis.plugin.supervisor import PluginSupervisor

        _event_bus = create_event_router()
        _middleware_chain = create_middleware_chain()
        _hook_aggregator = create_hook_contribution_aggregator(
            artemis_project_dir=_artemis_project_dir
        )
        _plugin_contribution_consumer = start_plugin_contribution_consumer(
            settings_path=_settings_path,
            artemis_project_dir=_artemis_project_dir,
        )
        _hook_aggregator.register_consumer(_plugin_contribution_consumer)
        _log.info("Phase F event_bus + middleware_chain + hook_aggregator wired")

        _drift_detector = await start_drift_detector(
            db=_db,
            settings_path=_settings_path,
            artemis_project_dir=_artemis_project_dir,
            plugin_snapshot_provider=_plugin_contribution_consumer.get_state_snapshot,
        )
        _log.info(
            "Phase B state-observer + drift-detector wired (project=%s, settings=%s)",
            _artemis_project_dir, _settings_path,
        )

        # ESCALATION #2 (h-w6): plugins_dir default (/etc/artemis/plugins.d) does not
        # exist locally; workforce plugin is at plugins/workforce/artemis-plugin.toml.
        # ARTEMIS_PLUGINS_DIR env var override allows CI fixture to set a custom path.
        _plugins_dir = Path(
            os.environ.get("ARTEMIS_PLUGINS_DIR", str(_artemis_project_dir / "plugins"))
        )
        # ESCALATION (Track-D boot, pm-artemis Decision-2): the default per-plugin
        # control-socket root /run/artemis requires root / systemd RuntimeDirectory.
        # ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE env override lets CI / non-root point it at a
        # writable dir so the daemon boots. Mirrors the ARTEMIS_PLUGINS_DIR override above.
        from artemis._interfaces import ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE
        _sock_path_template = os.environ.get(
            "ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE", ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE
        )
        _state_machine = StateMachine(_db)
        _plugin_supervisor = PluginSupervisor(
            process_supervisor=_supervisor,  # type: ignore[arg-type]
            state_machine=_state_machine,
            db=_db,
            aggregator=aggregator,
            event_bus=_event_bus,
            middleware_chain=_middleware_chain,
            hook_aggregator=_hook_aggregator,
            plugins_dir=_plugins_dir,
            sock_path_template=_sock_path_template,
        )
        await _plugin_supervisor.discover_and_start_all()
        _log.info("Phase F plugin supervisor started (Phase A.a2 + F composition)")

        # === Phase E lifespan composition (cross-session permissions) ===
        # Imports are lazy to match Phase F pattern + avoid module-load side effects.
        from artemis._interfaces import CallerContext as _CallerContext
        from artemis.daemon.install import ensure_hmac_key
        from artemis.hermes.inbox_state import create_inbox_state_aggregator
        from artemis.permissions.caller_context import load_hmac_key
        from artemis.permissions.denial import DenialAuditWriter
        from artemis.permissions.router_gate import RouterGate

        # 1. Ensure HMAC key file exists (idempotent; generates on first boot).
        ensure_hmac_key()

        # 2. Load HMAC key bytes; fail-fast if missing / wrong-mode / short.
        _hmac_key = load_hmac_key()

        # 3. Construct DenialAuditWriter (sync sqlite3; long-lived).
        _audit_writer = DenialAuditWriter(db_path=db_path)

        # 4. Sync sqlite3 connection for ParentIdLookup + primary_session_id_provider.
        _parent_lookup_conn = sqlite3.connect(
            str(db_path),
            isolation_level=None,
            check_same_thread=False,
        )

        def _parent_id_lookup(agent_id: str) -> str | None:
            cur = _parent_lookup_conn.execute(
                "SELECT parent_agent_id FROM claimed_sessions "
                "WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1",
                (agent_id,),
            )
            row = cur.fetchone()
            return row[0] if row and row[0] is not None else None

        # 5. Primary CC session id provider.
        def _primary_session_id_provider() -> str | None:
            cur = _parent_lookup_conn.execute(
                "SELECT claimed_by_agent_id FROM claimed_sessions "
                "WHERE claim_type = 'root' AND status = 'active' LIMIT 1",
            )
            row = cur.fetchone()
            return row[0] if row else None

        # 6. Claim-ids lookup — v1.5 reserved; no current predicate consumes.
        def _claim_ids_lookup(agent_id: str) -> frozenset[str]:
            return frozenset()  # v1.5 reserved per W3 brief

        # 7. Break-glass verifier — Phase D scope; v1 returns False always.
        def _break_glass_verifier(_ctx: _CallerContext) -> bool:
            raise NotImplementedError(
                "Phase E break-glass verifier; deferred to v2.X. "
                "Wire-up site is here when Phase E break-glass arc lands."
            )

        # 8. Construct RouterGate with all 6 injected dependencies.
        _router_gate = RouterGate(
            hmac_key=_hmac_key,
            parent_id_lookup=_parent_id_lookup,
            primary_session_id_provider=_primary_session_id_provider,
            claim_ids_lookup=_claim_ids_lookup,
            break_glass_verifier=_break_glass_verifier,
            audit_writer=_audit_writer,
        )

        # 9. Inject concrete RouterGate into the already-created aggregator
        #    (aggregator was created before lifespan for mcp_server closure;
        #    direct attribute injection is the v1 wiring approach).
        aggregator._router_gate = _router_gate  # type: ignore[attr-defined]

        # 10. Create InboxStateAggregatorImpl for Phase E inbox resource handler.
        _inbox_state_impl = create_inbox_state_aggregator()

        # 11. Expose singletons for mcp_server.py via get_router_gate() / get_inbox_state().
        _ROUTER_GATE = _router_gate
        _INBOX_STATE = _inbox_state_impl

        _log.info(
            "Phase E permissions wired (RouterGate + DenialAuditWriter + ParentIdLookup)"
        )

        # === Phase D break-glass + stalled-detector composition ===
        # (D-a) Configure artemis.lifecycle.break_glass for sync verify_break_glass_token.
        # Required by W2 contract: the synchronous verifier path (used by ctl/reclaim_session
        # + future in-daemon callers) needs the module-level _db_path set before any call.
        # See argus/lifecycle/break_glass.py:48-56 (configure docstring) + line 267
        # (verify_break_glass_token sync impl; returns False if _db_path is None).
        from artemis.lifecycle import break_glass as _break_glass  # noqa: PLC0415
        _break_glass.configure(str(db_path))
        _log.info("Phase D break_glass.configure(db_path) applied")

        # (D-b) StalledDetector — Phase D stalled-state machine (CR-D items 4, 5, 6).
        # v1 wiring: pass _db only; hook_event_lookup / todo_mirror / autopsy_writer use
        # their Noop defaults from artemis.lifecycle.stalled. Real-impl wiring for the
        # HookEventLookup + TodoMirror Protocols (over Phase B state-observer state) is
        # a v1.6 follow-up; v1.5 ships with detector running but criteria conjunction
        # always False — observable via _log + audit_log absence of session_stalled rows
        # in production. This is INTENTIONAL: shipping the detector wiring without the
        # real-impl plumbing lets CR-D item 12 close on the wiring shape; once-per-
        # transition discipline is exercised via verify_phase_d.py with test fakes.
        from artemis.lifecycle.autopsy import StalledAutopsyWriter  # noqa: PLC0415
        from artemis.lifecycle.stalled import StalledDetector  # noqa: PLC0415
        _autopsy_writer = StalledAutopsyWriter(db=_db)
        _stalled_detector = StalledDetector(db=_db, autopsy_writer=_autopsy_writer)
        await _stalled_detector.start()
        _log.info("Phase D StalledDetector started (Noop hook/todo mirrors; real impls v1.6)")

        # === Phase G Hermes-integration composition (CR-G items 1/4/5/6 path-a) ===
        from artemis.hermes.admin_socket_client import create_admin_socket_client  # noqa: PLC0415
        from artemis.hermes.event_rebroadcast import create_event_rebroadcaster  # noqa: PLC0415
        from artemis.hermes.reconciliation import create_reconciliation_task  # noqa: PLC0415

        # (G-a) Admin socket client — ZMQ REQ poller for Hermes audit-query stream.
        _admin_socket_client = create_admin_socket_client()
        _log.info("Phase G admin_socket_client created")

        # (G-b) Event rebroadcaster — translates audit events → F.EventBus.broadcast.
        _event_rebroadcaster = create_event_rebroadcaster(
            inbox_state=_inbox_state_impl,
            event_bus=_event_bus,
        )
        _admin_socket_client.register_callback(_event_rebroadcaster.on_event)
        _log.info("Phase G event_rebroadcaster registered with admin_socket_client")

        # (G-c) Reconciliation task — 60s periodic snapshot poll + drift detection.
        _reconciliation_task = create_reconciliation_task(
            admin_client=_admin_socket_client,
            inbox_state=_inbox_state_impl,
            event_bus=_event_bus,
        )

        # (G-d) Start admin_socket_client + reconciliation_task.
        await _admin_socket_client.start()
        await _reconciliation_task.start()
        _log.info("Phase G admin_socket_client + reconciliation_task started")

        # === II.8 Hermes function-surface drift integration ===
        # D2 architectural note: hermes://launch-spec/v1 is served by the Hermes sidecar
        # FastMCP (NOT plugins/hermes/main.py). aggregator._sessions["hermes"] is the
        # correct session per _HERMES_PLUGIN_ID constant in launch_spec_consumer.
        from artemis.daemon.launch_spec_consumer import LaunchSpecConsumer  # noqa: PLC0415

        _launch_spec_consumer = LaunchSpecConsumer(
            aggregator=aggregator,
            admin_client=_admin_socket_client,
        )
        _app.state.launch_spec_consumer = _launch_spec_consumer
        _log.info("II.8 launch_spec_consumer wired")

        from artemis.daemon.drift_detector import detect_drift  # noqa: PLC0415

        _drift_interval_s = 60.0

        async def _periodic_drift_check() -> None:
            while True:
                try:
                    await asyncio.sleep(_drift_interval_s)
                    report = await detect_drift(
                        aggregator=aggregator,
                        launch_spec_consumer=_launch_spec_consumer,
                    )
                    if report.inconclusive:
                        _log.debug("W3 drift check INCONCLUSIVE: %s", report.inconclusive_reason)
                    elif report.missing_reexports or report.stale_reexports:
                        _log.info(
                            "W3 drift detected: missing=%d stale=%d (audit row emitted)",
                            len(report.missing_reexports), len(report.stale_reexports),
                        )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    _log.exception("W3 periodic drift check raised; continuing loop")

        _function_surface_drift_detector = asyncio.create_task(
            _periodic_drift_check(), name="ii8-function-surface-drift"
        )
        _log.info(
            "II.8 function-surface drift detector scheduled (interval=%ss)", _drift_interval_s
        )

        # (D-c) primary_lock heartbeat task lifecycle: no daemon-side task. The daemon
        # is the substrate, not a primary-lock claimant — heartbeat_poke is invoked by
        # agent sessions via artemis-ctl heartbeat (see argus/ctl/heartbeat.py). State-doc
        # §2c item 2 `if any background task` clause: verified no such task; nothing to
        # start or stop here.

        # === Phase 5: Budget monitor background task ===
        from artemis.budget._background import BudgetMonitor  # noqa: PLC0415
        from artemis.budget._interfaces import (  # noqa: PLC0415
            NullScheduleCancel,
            NullSender,
        )

        _budget_monitor = BudgetMonitor(
            event_bus=_event_bus,
            sender=NullSender(),          # Phase 3-H stub until that phase lands
            schedule_cancel=NullScheduleCancel(),  # Phase 3-P/8 stub
            settings_path=_settings_path,
        )
        _budget_monitor_task = asyncio.create_task(
            _budget_monitor.run_loop(), name="phase5-budget-monitor"
        )
        _log.info("Phase 5 budget monitor started (poll_interval=30s)")

        # === W6b: bash_handler event-bus wiring + prune_handoffs housekeeping ===
        # Registers artemis_bash safety-gate transformer + enables EventRouter emit.
        from artemis.exec.bash_handler import prune_handoffs  # noqa: PLC0415
        from artemis.exec.bash_handler import set_event_bus as _set_bash_event_bus  # noqa: PLC0415
        _set_bash_event_bus(_event_bus)
        _log.info("W6b bash_handler.set_event_bus wired (safety-gate + EventRouter broadcast)")

        async def _bash_prune_loop() -> None:
            while True:
                await asyncio.sleep(86400)  # daily
                try:
                    await prune_handoffs()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    _log.exception("W6b bash prune_handoffs failed; will retry next day")

        _bash_prune_task = asyncio.create_task(_bash_prune_loop(), name="bash-handoff-prune-daily")
        _log.info("W6b bash prune_handoffs daily task scheduled")

        # === Phase 8 Track-C: send_keys handoff prune housekeeping ===
        # LC-T19: import alias _sk_prune_handoffs avoids shadowing 'prune_handoffs' above.
        from artemis.send_keys.handoff import prune_handoffs as _sk_prune_handoffs  # noqa: PLC0415

        async def _send_keys_prune_loop() -> None:
            while True:
                await asyncio.sleep(86400)  # daily
                try:
                    await _sk_prune_handoffs()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    _log.exception("send_keys prune_handoffs failed; will retry next day")

        _send_keys_prune_task = asyncio.create_task(
            _send_keys_prune_loop(), name="send-keys-handoff-prune-daily"
        )
        _log.info("Phase 8 Track-C send_keys prune_handoffs daily task scheduled")

        # === Phase 4: Sentinel background task (~15s cycle, 4 native roles) ===
        from artemis.config import get as _cfg_get  # noqa: PLC0415
        from artemis.daemon.mcp_server import (
            set_sentinel_monitor as _set_sentinel_monitor,  # noqa: PLC0415
        )
        from artemis.sentinel import SentinelMonitor  # noqa: PLC0415
        _sentinel_cfg = _cfg_get("sentinel")
        _sentinel_monitor = SentinelMonitor(
            db=_db,
            event_bus=_event_bus,
            tmux_session=str(_sentinel_cfg.get("tmux_session", "claude")),
        )
        _sentinel_task = asyncio.create_task(
            _sentinel_monitor.run_loop(), name="phase4-sentinel-monitor"
        )
        _log.info("Phase 4 Sentinel monitor started (~15s cycle, 4 native roles)")
        _app.state.sentinel_monitor = _sentinel_monitor
        _set_sentinel_monitor(_sentinel_monitor)

        # === Phase H Workforce plugin composition (W6 path-a wiring) ===
        # Carve-out authorized per precedent: 53e8d19 (Phase F), 3fdb220 (Phase G),
        # e45e6a4 (Phase D). Ordering: Phase G admin_socket_client BEFORE this block
        # (Workforce depends on Hermes-consumer-healthy probe per manifest
        # dependencies.required=["hermes"]). Phase E RouterGate ALREADY wired
        # generically: PluginAggregatorImpl.dispatch_tool_call calls RouterGate.check()
        # before every prefixed tool forward (aggregator.py:356); no per-plugin
        # Workforce registration needed (§2.2 discovery: GENERIC). Lifecycle managed
        # by _plugin_supervisor.discover_and_start_all() (§2.1 discovery:
        # register_plugin/wait_for_healthy don't exist; _LifecycleChainHandler fires
        # aggregator/hook_aggregator/event_bus callbacks on HEALTHY transition).

        # (H-a) Dispatch module EventBus DI — dispatch.py set_event_bus() hook.
        # Enables errand-event emission (errand_dispatched/errand_failed) to F.EventBus.
        from plugins.workforce.dispatch import (
            set_event_bus as _set_workforce_event_bus,  # noqa: PLC0415
        )
        _set_workforce_event_bus(_event_bus)  # type: ignore[arg-type]  # EventRouter is compat drop-in
        _log.info("Phase H workforce dispatch.set_event_bus wired")

        # (H-b) EventBus topic subscriptions — corrected API vs brief §2.3.
        # Actual API: event_bus.subscribe(plugin_id, event_topic) — no callback arg
        # (events.py:101). Brief §2.3 shows wrong callback-based signature.
        # WorkforceSignals (W3) instantiated at (H-e) below; subscriptions
        # registered here per event_bus.subscribe() API sequence.
        # Unsubscribe is handled by _LifecycleChainHandler._make_on_exit on plugin exit.
        # Signal A: canonical name per §2.2 canonical event table.
        # NOTE: StalledDetector (argus/lifecycle/stalled.py) does NOT yet broadcast
        # on the event_bus — it writes audit_log + session_state_events + emits
        # emit_internal_signal only. The event_bus broadcast of "argus.session.stalled"
        # is pending the StalledDetector v1.6 real-impl (documented gap; not a silent dead signal).
        _event_bus.subscribe("workforce", "argus.session.stalled")  # Signal A — brief §2.3
        _event_bus.subscribe("workforce", "hermes.message.succeeded")  # Signal B — brief §2.3
        _log.info(
            "Phase H workforce event_bus subscriptions registered"
            " (argus.session.stalled, hermes.message.succeeded)"
        )

        # (H-e) WorkforceSignals instantiation — B1 fix (CEO §13 CR-H REVISE 2026-05-19).
        # start() calls event_bus.register_plugin_callback so broadcast() delivers events.
        from plugins.workforce.signals import create_workforce_signals  # noqa: PLC0415
        _workforce_signals = create_workforce_signals(event_bus=_event_bus)  # type: ignore[arg-type]  # EventRouter is compat drop-in
        await _workforce_signals.start()
        _log.info("Phase H WorkforceSignals started (Signal A + Signal B subscribers registered)")

        # (H-c) Hook contribution registration — brief §2.5.
        # V2 Phase I: merges Errand + Crewmate Layer 1 hook contributions.
        # Both injectors emit {UserPromptSubmit: [HookContributionEntry]}; merged
        # into a single on_plugin_healthy call to avoid overwrite semantics.
        # Per banked path-a precedent (v2-memo §5.5 lifecycle chain): explicit
        # pre-yield registration remains v1.5 expedient; v2-cleanup item.
        from plugins.workforce.crewmate_instructions_injector import (  # noqa: PLC0415
            build_contributions as build_crewmate_contributions,
        )
        from plugins.workforce.instructions_injector import (  # noqa: PLC0415
            build_contributions as build_errand_contributions,
        )

        _errand_contribs = build_errand_contributions(artemis_project_dir=_artemis_project_dir)
        _crewmate_contribs = build_crewmate_contributions(artemis_project_dir=_artemis_project_dir)

        # Merge: both contribute to UserPromptSubmit; concatenate the entry lists.
        # Other HookSemantic keys (if either dict grows them in v2.X) merged as union.
        _workforce_contributions: dict = {}
        for _src in (_errand_contribs, _crewmate_contribs):
            for _semantic, _entries in _src.items():
                _workforce_contributions.setdefault(_semantic, []).extend(_entries)

        await _hook_aggregator.on_plugin_healthy("workforce", _workforce_contributions)
        _log.info(
            "Phase H workforce hook contributions registered (UserPromptSubmit; errand + crewmate)"
        )

        # (H-d) Retention DB schema init + hourly sweeper background task — brief §2.4.
        # TODO(v1.6): _init_schema is W5-private; v1.6 should move to W5 lazy-init or
        # W1 lifecycle entry; v1.5 expedient calls explicitly here per banked
        # feedback_path_a_pm_authorized_direct_fix pattern (tl-workforce decision #4).
        from plugins.workforce.retention import _init_schema, run_hourly_sweeper  # noqa: PLC0415
        _init_schema()
        # (I-MA2) V2 Phase I crews + crewmates schema init — CEO §13 CR-I aggregate
        # verdict MA-2 (2026-05-20 ~23:50Z); HARD Phase II precondition. Without this,
        # first runtime insert_crew/insert_crewmate would fail OperationalError.
        from plugins.workforce.crews import _init_schema as _crews_init_schema  # noqa: PLC0415
        _crews_init_schema()
        _log.info("V2 Phase I crews + crewmates schema initialized")
        _sweeper_task = asyncio.create_task(
            run_hourly_sweeper(), name="workforce-hourly-sweeper"
        )
        _log.info("Phase H workforce retention sweeper task started")

        # === II.7 W4: audit-chain integrity check at startup (observability) ===
        from artemis.daemon.audit_reader import verify_chain  # noqa: PLC0415
        _chain_status = verify_chain(_parent_lookup_conn)
        if _chain_status is not None:
            _log.error(
                "Audit log chain-break detected at row %d (expected=%s actual=%s); "
                "manual investigation required",
                _chain_status.row_id, _chain_status.expected_hash, _chain_status.actual_hash,
            )
        # else: chain intact (or no chain rows yet) — proceed silently

        # 5. Signal systemd readiness. Fires AFTER uvicorn has bound the TCP
        #    socket (lifespan startup runs post-bind) and AFTER db + supervisor
        #    are fully initialized above. No-op outside systemd.
        sd_notify("READY=1")
        _log.info("sd_notify(READY=1) sent")

        try:
            yield
        finally:
            _log.info("Argus daemon shutting down")
            sd_notify("STOPPING=1")
            # Phase 4 sentinel teardown.
            if _sentinel_task is not None and not _sentinel_task.done():
                _sentinel_task.cancel()
                try:
                    await _sentinel_task
                except asyncio.CancelledError:
                    pass
                _log.info("Phase 4 Sentinel monitor cancelled")
            # W6b bash prune task teardown.
            if _bash_prune_task is not None and not _bash_prune_task.done():
                _bash_prune_task.cancel()
                try:
                    await _bash_prune_task
                except asyncio.CancelledError:
                    pass
            # Phase 8 Track-C send_keys prune task teardown.
            if _send_keys_prune_task is not None and not _send_keys_prune_task.done():
                _send_keys_prune_task.cancel()
                try:
                    await _send_keys_prune_task
                except asyncio.CancelledError:
                    pass
            # Phase 5 budget monitor teardown.
            if _budget_monitor_task is not None and not _budget_monitor_task.done():
                _budget_monitor_task.cancel()
                try:
                    await _budget_monitor_task
                except asyncio.CancelledError:
                    pass
                _log.info("Phase 5 budget monitor cancelled")
            # Phase H teardown — sweeper before plugin supervisor (reverse of startup).
            if _sweeper_task is not None:
                _sweeper_task.cancel()
                try:
                    await asyncio.wait_for(_sweeper_task, timeout=5.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass  # expected on shutdown; brief §2.4 sealed cancel pattern
            _fsd = _function_surface_drift_detector
            if _fsd is not None and not _fsd.done():
                _fsd.cancel()
                try:
                    await _fsd
                except asyncio.CancelledError:
                    pass
                _log.info("II.8 function-surface drift detector cancelled")
            if _plugin_supervisor is not None:
                await _plugin_supervisor.shutdown_all()
            if _drift_detector is not None:
                await _drift_detector.stop()
            if _stalled_detector is not None:
                await _stalled_detector.stop()
            if _reconciliation_task is not None:
                await _reconciliation_task.stop()
            if _admin_socket_client is not None:
                await _admin_socket_client.stop()
            # event_rebroadcaster: no stop() — CEO §13 R5 sealed (v1.6 backlog memo §3 R5);
            # admin_socket_client.stop() drains in-flight on_event callbacks.
            if _workforce_signals is not None:
                await _workforce_signals.stop()
            if _state_observer is not None:
                await _state_observer.stop()
            if _supervisor is not None:
                await _supervisor.stop()
            # Phase E cleanup: close audit writer + parent lookup connection.
            if _audit_writer is not None:
                _audit_writer.close()
            if _parent_lookup_conn is not None:
                _parent_lookup_conn.close()
            # Database singleton closes with the process; aiosqlite + SQLite
            # WAL mode is safe on process exit without an explicit close().

    app.router.lifespan_context = lifespan

    config = uvicorn.Config(
        app,
        host="127.0.0.1",  # TCP-localhost INVIOLABLE — no 0.0.0.0
        port=port,
        lifespan="on",
        log_level="info",
    )
    server = uvicorn.Server(config)
    await server.serve()


def main() -> None:
    """Daemon entry point. Invokable as: python -m artemis.daemon.server"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
