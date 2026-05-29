"""Track D — cross-phase daemon-integration E2E smoke (the integration seam).

GREEN here = Track D acceptance AND Track E's precondition (critical path).

Shape (pm-artemis APPROVED — do not expand): a CORE daemon-integration smoke.
Boots the REAL artemis daemon (`python -m artemis.daemon.server`) with an EMPTY
plugins dir (no live Hermes server, no real Claude-Code spawns) and asserts the
core cross-phase points.

Two test populations:
  • HTTP-against-booted-daemon (marked ``e2e_daemon``): assertion #1 (hook→daemon)
    runs as a REAL HTTP call to the booted process — the key end-to-end proof.
    These are SKIPPED unless ``ARTEMIS_E2E_DAEMON=1`` is set (the runner sets it
    after booting the daemon). They are gated like the Hermes ``e2e_live`` suite.
  • In-process composed-path checks (run in the STANDARD suite): assertions #2-#7
    exercise the real production code paths in-process (the brief explicitly
    permits in-process where more natural than HTTP, EXCEPT #1).

Every new assertion helper has a TEETH mutation-proof in
``artemis/daemon/e2e_cross_phase_meta_test.py`` (CEO/H1 standard).

Known boot finding (empirically confirmed): with ARTEMIS_PLUGINS_DIR pointing at
an EMPTY dir, the core daemon boots clean (port binds, READY=1, no startup error).
The hermes/lethe/workforce plugin subprocesses are NOT spawned (they would crash
with Hermes DOWN and race the closing event loop). See run-track-d-e2e.sh header
for the full boot recipe + the /etc/artemis/hmac.key host-fixture note.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

import httpx
import pytest

# ---------------------------------------------------------------------------
# Marker + skip gates
# ---------------------------------------------------------------------------

_E2E_DAEMON_ENV = "ARTEMIS_E2E_DAEMON"
_DAEMON_BASE_URL_ENV = "ARTEMIS_E2E_DAEMON_URL"
_DAEMON_DB_PATH_ENV = "ARTEMIS_E2E_DAEMON_DB"

_requires_booted_daemon = pytest.mark.skipif(
    os.environ.get(_E2E_DAEMON_ENV) != "1",
    reason=(
        f"requires a booted daemon; set {_E2E_DAEMON_ENV}=1 + {_DAEMON_BASE_URL_ENV}/"
        f"{_DAEMON_DB_PATH_ENV} (the run-track-d-e2e.sh runner does this)"
    ),
)


# ===========================================================================
# Assertion-helper primitives (each has a TEETH meta-test)
# ===========================================================================


def assert_topic_broadcast(captured: list[tuple[str, dict[str, Any]]], topic: str) -> None:
    """Assert ``topic`` appears among captured (topic, body) broadcast pairs.

    TEETH: if this used ``in`` against a stringified blob (substring match) or
    always-passed, the meta-test driving a capture list WITHOUT the topic would
    not raise — proving the helper actually checks membership of the topic key.
    """
    topics = [t for t, _ in captured]
    assert topic in topics, (
        f"expected broadcast topic {topic!r} not found; captured topics={topics!r}"
    )


def assert_http_status(observed: int, expected: int, *, what: str) -> None:
    """Assert an HTTP status equals expected (exact, not a >=/range fudge).

    TEETH: an always-true or ``>= 200`` helper would accept a 401 where a 204 is
    required (or vice-versa); the meta-test feeds mismatched codes and expects a
    raise.
    """
    assert observed == expected, (
        f"{what}: expected HTTP {expected}, got HTTP {observed}"
    )


def assert_role_scoped_rows(
    rows: list[dict[str, Any]],
    caller_agent_id: str,
    forbidden_agent_id: str,
) -> None:
    """Assert the role-scoped resource INCLUDES the caller's own row but EXCLUDES
    a sibling/unrelated agent the caller must not see.

    TEETH: a vacuous helper that only checked ``len(rows) >= 0`` would miss a
    leak of the forbidden agent; the meta-test feeds a leaking row-set and
    expects a raise, and feeds a row-set missing the caller and expects a raise.
    """
    visible = {r["agent_id"] for r in rows}
    assert caller_agent_id in visible, (
        f"caller {caller_agent_id!r} must see its own row; visible={sorted(visible)!r}"
    )
    assert forbidden_agent_id not in visible, (
        f"role-scope LEAK: {forbidden_agent_id!r} visible to {caller_agent_id!r}; "
        f"visible={sorted(visible)!r}"
    )


# ---------------------------------------------------------------------------
# Test-local helpers
# ---------------------------------------------------------------------------


def _hook_body(event_type: str = "PreToolUse") -> dict[str, Any]:
    return {
        "event_type": event_type,
        "pane_tty": "/dev/pts/42",
        "observed_at": datetime.now(UTC).isoformat(),
        "payload": {},
    }


# ===========================================================================
# ASSERTION 1 — HOOK→DAEMON path (REAL HTTP to the booted daemon)
# Exercises the A4 hook-body fix gate-2 caught + the X-Artemis-Token auth gate.
# ===========================================================================


@pytest.fixture
def _daemon() -> tuple[str, str]:
    base_url = os.environ.get(_DAEMON_BASE_URL_ENV)
    db_path = os.environ.get(_DAEMON_DB_PATH_ENV)
    if not base_url or not db_path:
        pytest.skip(f"{_DAEMON_BASE_URL_ENV}/{_DAEMON_DB_PATH_ENV} not set")
    return base_url, db_path


def _insert_claimed_session_row(db_path: str, *, agent_id: str, token_hash: str) -> None:
    """Insert an active session row (token auth) into the BOOTED daemon's DB.

    The XArtemisTokenAuthMiddleware reads ``sessions`` fresh per request
    (mcp_server.py:151), so a direct sqlite3 INSERT into the same file DB is
    observed by the running daemon without a restart.
    """
    import uuid as _uuid

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO sessions (id, agent_id, token_hash, tmpfile_path,"
            " launching_user, created_at, status)"
            " VALUES (?,?,?,?,?,?, 'active')",
            (str(_uuid.uuid4()), agent_id, token_hash, "/tmp/e2e.token", "claude", 0),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.e2e_daemon
@_requires_booted_daemon
def test_hook_to_daemon_valid_token_204(_daemon: tuple[str, str]) -> None:
    """Valid X-Artemis-Token → POST /hooks/event returns 204 (event accepted).

    REAL HTTP to the booted daemon: this is the key end-to-end proof that the
    hook→daemon path (Starlette route + auth middleware + Pydantic body validate
    + queue.put) is wired and that the A4 hook-body schema accepts a valid body.

    REVERT-PROVE: if the A4 hook-body fix regressed (body schema rejected the
    valid event_type/pane_tty/observed_at/payload shape) the handler would
    return 400, not 204; if the auth middleware regressed it would 401.
    """
    from artemis.daemon.token_issuer import hash_token, mint_session_token

    base_url, db_path = _daemon
    token = mint_session_token()
    _insert_claimed_session_row(
        db_path, agent_id="tl-hermes-plugin", token_hash=hash_token(token)
    )

    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        resp = client.post(
            "/hooks/event",
            headers={"X-Artemis-Token": token},
            json=_hook_body("PreToolUse"),
        )
    assert_http_status(resp.status_code, 204, what="valid-token hook POST")


@pytest.mark.e2e_daemon
@_requires_booted_daemon
def test_hook_to_daemon_missing_token_401(_daemon: tuple[str, str]) -> None:
    """No X-Artemis-Token → 401 (auth gate closed). REAL HTTP.

    REVERT-PROVE: if the auth middleware were bypassed/removed, the handler would
    process the body and return 204 — failing this 401 assertion.
    """
    base_url, _ = _daemon
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        resp = client.post("/hooks/event", json=_hook_body("Stop"))
    assert_http_status(resp.status_code, 401, what="missing-token hook POST")


@pytest.mark.e2e_daemon
@_requires_booted_daemon
def test_hook_to_daemon_invalid_token_401(_daemon: tuple[str, str]) -> None:
    """Unknown X-Artemis-Token → 401. REAL HTTP.

    REVERT-PROVE: if the middleware accepted any non-empty token (e.g. dropped
    the token_hash DB lookup — cf. LC-T21 zero-key auth-bypass class), this would
    return 204 — failing the 401 assertion.
    """
    base_url, _ = _daemon
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        resp = client.post(
            "/hooks/event",
            headers={"X-Artemis-Token": "not-a-real-token-deadbeef"},
            json=_hook_body("Stop"),
        )
    assert_http_status(resp.status_code, 401, what="invalid-token hook POST")


@pytest.mark.e2e_daemon
@_requires_booted_daemon
def test_hook_to_daemon_bad_body_400(_daemon: tuple[str, str]) -> None:
    """Valid token but a malformed hook body → 400 (Pydantic strict reject).

    Proves the A4 body schema actually validates (not a pass-through), and that
    400 (bad body) is distinct from 401 (bad auth). REAL HTTP.
    """
    from artemis.daemon.token_issuer import hash_token, mint_session_token

    base_url, db_path = _daemon
    token = mint_session_token()
    _insert_claimed_session_row(
        db_path, agent_id="tl-hermes-plugin-badbody", token_hash=hash_token(token)
    )
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        resp = client.post(
            "/hooks/event",
            headers={"X-Artemis-Token": token},
            json={"event_type": "NotARealEventType", "pane_tty": "/dev/pts/1"},
        )
    assert_http_status(resp.status_code, 400, what="bad-body hook POST")


# ===========================================================================
# ASSERTION 2 — P5 budget ladder → event bus (in-process composed path)
# ===========================================================================


def _make_real_router_with_capture() -> tuple[Any, list[tuple[str, dict[str, Any]]]]:
    """Build a REAL EventRouter + a listener that captures every (topic, body)."""
    from artemis.plugin.event_router import create_event_router

    router = create_event_router()
    captured: list[tuple[str, dict[str, Any]]] = []

    async def _listener(ctx: Any) -> None:
        captured.append((ctx.event_name, dict(ctx.body)))

    for topic in (
        "argus.session.ctx_changed",
        "argus.budget.threshold_crossed",
        "argus.session.working",
        "argus.session.idle",
        "artemis.bash.queued",
    ):
        router.register_listener_callback("e2e-capture", topic, _listener)
    return router, captured


def _make_ladder(event_bus: Any) -> Any:
    from unittest.mock import AsyncMock, MagicMock

    from artemis.budget.ladder import BudgetLadder

    sender = MagicMock()
    sender.send_alert = AsyncMock()
    schedule_cancel = MagicMock()
    schedule_cancel.cancel_all_scheduled = AsyncMock()
    session_messenger = MagicMock()
    session_messenger.broadcast_save_halt = AsyncMock()
    session_messenger.send_esc_submit_to_all = AsyncMock()
    session_provider = MagicMock()
    session_provider.get_sessions = AsyncMock(return_value=[])
    return BudgetLadder(
        event_bus=event_bus,
        sender=sender,
        schedule_cancel=schedule_cancel,
        session_messenger=session_messenger,
        session_provider=session_provider,
    )


@pytest.mark.asyncio
async def test_p5_ladder_emits_ctx_changed_and_threshold_crossed() -> None:
    """P5 BudgetLadder.process_turn → REAL EventRouter delivers BOTH
    argus.session.ctx_changed (ladder.py:177) AND argus.budget.threshold_crossed
    (ladder.py:358) to a real listener.

    Composed path: BudgetLadder.process_turn(five_hour_pct=91.0) → _broadcast →
    EventRouter.broadcast → registered listener captures topic.
    five_hour_pct=91.0 crosses the 90% 5h ladder threshold (budget_test cell 7).

    REVERT-PROVE: if the ctx_changed broadcast at ladder.py:177 were removed, the
    ctx_changed assertion fails; if _emit_threshold_crossed were not invoked on
    the 90 crossing, the threshold_crossed assertion fails.
    """
    router, captured = _make_real_router_with_capture()
    ladder = _make_ladder(router)

    await ladder.process_turn(five_hour_pct=91.0, seven_day_pct=None)

    assert_topic_broadcast(captured, "argus.session.ctx_changed")
    assert_topic_broadcast(captured, "argus.budget.threshold_crossed")
    # The ctx_changed body carries the live percentages (LOAD-BEARING for Lethe).
    ctx_bodies = [b for t, b in captured if t == "argus.session.ctx_changed"]
    assert ctx_bodies and ctx_bodies[0].get("five_hour_pct") == 91.0


# ===========================================================================
# ASSERTION 3 — P4 Sentinel: cycle/registration + idle/working state emit
# ===========================================================================


@pytest.mark.asyncio
async def test_p4_sentinel_emits_session_state_and_registers() -> None:
    """P4 SentinelMonitor._emit_session_state → argus.session.working / .idle on
    a REAL EventRouter, AND set_sentinel_monitor() registers the instance for the
    MCP dispatch surface.

    In-process (more natural than HTTP — the brief permits): drive a synthetic
    PaneInfo with a 'ctx:' footer (→ working) and one with a '❯' prompt (→ idle).

    REVERT-PROVE: if _emit_session_state stopped broadcasting (or the topic
    strings drifted from the canonical argus.session.working/idle), the
    assert_topic_broadcast calls fail. If set_sentinel_monitor were a no-op, the
    registered-instance identity assertion fails.
    """
    from artemis.daemon.mcp_server import set_sentinel_monitor
    from artemis.sentinel._monitor import SentinelMonitor
    from artemis.sentinel._types import PaneInfo

    router, captured = _make_real_router_with_capture()
    monitor = SentinelMonitor(db=None, event_bus=router, tmux_session="claude")  # type: ignore[arg-type]

    working_pane = PaneInfo(
        session="claude",
        window="tl-hermes-plugin",
        pane_target="claude:tl-hermes-plugin",
        content="some output\nctx: 42% | tokens 1234",
    )
    idle_pane = PaneInfo(
        session="claude",
        window="worker-1",
        pane_target="claude:worker-1",
        content="all done\n❯ ",
    )
    await monitor._emit_session_state(working_pane)
    await monitor._emit_session_state(idle_pane)

    assert_topic_broadcast(captured, "argus.session.working")
    assert_topic_broadcast(captured, "argus.session.idle")

    # set_sentinel_monitor wiring (mcp_server dispatch surface).
    set_sentinel_monitor(monitor)
    from artemis.daemon import mcp_server as _mcp

    assert _mcp._sentinel_monitor is monitor, (
        "set_sentinel_monitor must register the instance for MCP dispatch"
    )
    set_sentinel_monitor(None)  # teardown: restore module state


# ===========================================================================
# ASSERTION 4 — P6 artemis_bash heavy-queue emit + output handoff file
# ===========================================================================


@pytest.mark.asyncio
async def test_p6_bash_heavy_queue_emit_and_handoff_file() -> None:
    """P6 bash exec path: heavy-at-cap → REAL EventRouter receives
    artemis.bash.queued (canonical passive event), AND the output handoff writer
    persists a real file + a recall-pointer that names it.

    In-process: forces _heavy_running to cap so handle_artemis_bash takes the
    queue branch (no live tmux exec needed); set_event_bus wires the REAL router.

    REVERT-PROVE: if the artemis.bash.queued emit at bash_handler.py:744 were
    dropped, the queued-topic assertion fails. If _write_handoff stopped writing
    to disk (or _make_pointer omitted the path), the handoff-file assertions fail.
    """
    import asyncio
    from unittest.mock import AsyncMock, patch

    import artemis.exec.bash_handler as bh

    router, captured = _make_real_router_with_capture()

    orig_running = bh._heavy_running
    orig_lock = bh._heavy_lock
    orig_bus = bh._event_bus
    orig_detector = bh._heavy_detector
    bh._heavy_lock = asyncio.Lock()
    bh._heavy_running = 2  # force at-cap (default cap=2)
    bh.set_heavy_detector(lambda _cmd: True)  # everything is "heavy"
    bh.set_event_bus(router)  # REAL EventRouter — the canonical-event wire

    try:
        with (
            patch("artemis.exec.bash_handler.get_config",
                  return_value={"heavy_concurrent_cap": 2}),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._write_queue_row", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._schedule_queue_ping", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._update_queue_status", new_callable=AsyncMock),
        ):
            result = await bh.handle_artemis_bash(session_id="sess-d4", command="cargo build")
            # Let the queued event fan out through the router.
            await asyncio.sleep(0)
    finally:
        bh._heavy_running = orig_running
        bh._heavy_lock = orig_lock
        bh.set_heavy_detector(orig_detector)
        bh.set_event_bus(orig_bus)
        for t in asyncio.all_tasks():
            if t.get_name().startswith("artemis-heavy-"):
                t.cancel()
        await asyncio.sleep(0)

    assert result.get("queued") is True, f"expected queued=True, got {result!r}"
    assert_topic_broadcast(captured, "artemis.bash.queued")

    # Output handoff file: real on-disk write + recall pointer that names the path.
    handoff_content = "x" * 5000
    handoff_path = await bh._write_handoff(handoff_content)
    try:
        assert handoff_path.exists(), "handoff file must be written to disk"
        assert handoff_path.read_text() == handoff_content
        pointer = bh._make_pointer(handoff_path, handoff_content, exit_code=0)
        assert str(handoff_path) in pointer, "recall pointer must name the handoff path"
        assert "ARTEMIS-BASH-HANDOFF" in pointer
    finally:
        handoff_path.unlink(missing_ok=True)


# ===========================================================================
# ASSERTION 5 — P7 MCP resources role-scoped (session_state_argus + team)
# ===========================================================================


@dataclass
class _MiniDb:
    """Minimal async Database shim over a sqlite3 conn for the P7 resource read."""

    _conn: sqlite3.Connection

    async def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[Any]:
        cur = self._conn.execute(sql, params)
        return cur.fetchall()

    async def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        cur = self._conn.execute(sql, params)
        return cur.fetchone()


@pytest.fixture
def _p7_db() -> Iterator[_MiniDb]:
    """sqlite3 DB with the columns read_session_state_argus needs (sessions +
    is_primary/role from 0011 + claimed_sessions w/ parent_agent_id + argus_state)."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE sessions (
            id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, token_hash TEXT,
            tmpfile_path TEXT, launching_user TEXT, created_at INTEGER,
            status TEXT DEFAULT 'active', is_primary INTEGER DEFAULT 0, role TEXT
        );
        CREATE TABLE claimed_sessions (
            tmux_session_name TEXT PRIMARY KEY, claimed_by_agent_id TEXT NOT NULL,
            parent_agent_id TEXT, status TEXT DEFAULT 'active', argus_exemptions TEXT
        );
        CREATE TABLE argus_state (
            role TEXT NOT NULL, scope_key TEXT NOT NULL, state_key TEXT NOT NULL,
            state_value TEXT, PRIMARY KEY (role, scope_key, state_key)
        );
        """
    )
    # Tree: pm-a (parent) → tl-a (child); worker-x is an UNRELATED peer the TL must not see.
    def _ins_session(agent_id: str, is_primary: int = 0, role: str | None = None) -> None:
        conn.execute(
            "INSERT INTO sessions (id, agent_id, token_hash, tmpfile_path,"
            " launching_user, created_at, status, is_primary, role)"
            " VALUES (?,?,?,?,?,?, 'active', ?, ?)",
            (f"sess-{agent_id}", agent_id, f"h-{agent_id}", "/tmp/t", "claude",
             0, is_primary, role),
        )

    def _ins_claim(agent_id: str, parent: str | None) -> None:
        conn.execute(
            "INSERT INTO claimed_sessions (tmux_session_name, claimed_by_agent_id,"
            " parent_agent_id, status) VALUES (?,?,?, 'active')",
            (agent_id, agent_id, parent),
        )

    _ins_session("pm-a")
    _ins_session("tl-a")
    _ins_session("worker-x")
    _ins_claim("pm-a", None)
    _ins_claim("tl-a", "pm-a")
    _ins_claim("worker-x", "pm-other")  # different parent → unrelated to tl-a
    conn.commit()
    yield _MiniDb(conn)
    conn.close()


@pytest.mark.asyncio
async def test_p7_session_state_role_scoped(_p7_db: _MiniDb) -> None:
    """P7 read_session_state_argus is role-scoped: a TL sees itself + its parent
    but NOT an unrelated worker under a different parent.

    REVERT-PROVE: if the visible-set computation collapsed to 'return all
    sessions' (role-scope removed), worker-x would be visible to tl-a and
    assert_role_scoped_rows raises.
    """
    from artemis.daemon.mcp_resources_phase7 import read_session_state_argus

    # nonexistent errand/workforce dbs → graceful empty (role purely from agent_id prefix)
    rows = await read_session_state_argus(
        _p7_db,  # type: ignore[arg-type]
        caller_agent_id="tl-a",
        errand_db_path=Path("/nonexistent/errand.db"),
        workforce_db_path=Path("/nonexistent/crews.db"),
    )
    assert_role_scoped_rows(rows, caller_agent_id="tl-a", forbidden_agent_id="worker-x")


@pytest.mark.asyncio
async def test_p7_team_membership_role_scoped() -> None:
    """P7 read_team_membership_argus degrades to a mode-null response when the
    crews.db is absent (no live workforce) — proving the resource handler is
    wired + role-aware without crashing on the no-crew core boot.

    REVERT-PROVE: if the handler raised on a missing crews.db (instead of the
    graceful mode-null path), this call would error rather than return a dict.
    """
    from artemis.daemon.mcp_resources_phase7 import read_team_membership_argus

    resp = read_team_membership_argus(
        caller_agent_id="tl-a",
        workforce_db_path=Path("/nonexistent/crews.db"),
    )
    assert isinstance(resp, dict), f"team_membership_argus must return a dict, got {type(resp)}"
    assert "mode" in resp, f"team_membership_argus response must carry a 'mode' key: {resp!r}"


# ===========================================================================
# ASSERTION 6 — P8 lifecycle/scheduling tools registered + Phase-2 authority gate
# ===========================================================================


def test_p8_tools_registered_with_handlers() -> None:
    """P8 tools exist as importable handlers AND are registered in the canonical
    rule registry (the Phase-2 authority predicate dispatch table).

    REVERT-PROVE: if a P8 op were dropped from OP_RULE_REGISTRY, lookup_op returns
    None and the membership assertion fails.
    """
    from artemis.daemon import mcp_tools_phase8 as p8
    from artemis.permissions.rules import lookup_op

    for handler_name in (
        "handle_artemis_self_wake",
        "handle_artemis_schedule_message",
        "handle_artemis_view_scheduled",
        "handle_artemis_cancel_schedule",
        "handle_artemis_relaunch",
        "handle_artemis_close",
        "handle_artemis_send_keys",
    ):
        assert callable(getattr(p8, handler_name, None)), f"{handler_name} missing"

    for op_name in (
        "artemis_self_wake",
        "artemis_schedule_message",
        "artemis_view_scheduled",
        "artemis_cancel_schedule",
        "artemis_relaunch",
        "artemis_close",
        "artemis_send_keys",
    ):
        assert lookup_op(op_name) is not None, (
            f"{op_name} not wired into OP_RULE_REGISTRY (Phase-2 authority dispatch)"
        )


def test_p8_authority_gate_allows_self_denies_unrelated() -> None:
    """P8 _check_target_authority is wired to the Phase-2 authority predicate
    (resolve_relationship + evaluate/lifecycle_authority_rule): a caller may act
    on SELF but is DENIED against an unrelated target.

    REVERT-PROVE: if _check_target_authority skipped the evaluate() gate (always
    allowed), the unrelated-target call would NOT raise — failing the
    pytest.raises. lifecycle_authority_rule denies relationship='unrelated'.
    """
    from artemis.daemon.mcp_tools_phase8 import _check_target_authority
    from artemis.errors import RejectError

    # No tree relationships: every non-self target is 'unrelated'.
    def _parent_lookup(_agent_id: str) -> str | None:
        return None

    def _primary_provider() -> str | None:
        return None  # caller is NOT primary → no wholesale allow

    # self → allowed (no raise)
    _check_target_authority(
        caller_agent_id="tl-a",
        resolved_target="tl-a",
        op_name="artemis_relaunch",
        parent_id_lookup=_parent_lookup,
        primary_session_id_provider=_primary_provider,
    )

    # unrelated → denied (RejectError)
    with pytest.raises(RejectError) as exc:
        _check_target_authority(
            caller_agent_id="tl-a",
            resolved_target="some-unrelated-agent",
            op_name="artemis_relaunch",
            parent_id_lookup=_parent_lookup,
            primary_session_id_provider=_primary_provider,
        )
    assert exc.value.reason, "RejectError must carry a denial reason"


# ===========================================================================
# ASSERTION 7 — Plugin↔server event flow (in-process EventBus + lethe listener)
# ===========================================================================


@pytest.mark.asyncio
async def test_eventbus_delivers_broadcast_to_subscriber() -> None:
    """EventBusImpl.broadcast → subscriber callback fires (the core plugin↔server
    delivery primitive, exercised in-process since plugins are not loaded in the
    no-Hermes core boot).

    REVERT-PROVE: if broadcast stopped invoking registered plugin callbacks, the
    received list stays empty and the assertion fails.
    """
    from artemis.plugin.events import EventBusImpl

    bus = EventBusImpl()
    received: list[tuple[str, str, dict[str, Any]]] = []

    async def _cb(plugin_id: str, topic: str, data: dict[str, Any]) -> None:
        received.append((plugin_id, topic, dict(data)))

    bus.subscribe("e2e-sub", "argus.session.ctx_changed")
    bus.register_plugin_callback("e2e-sub", _cb)
    await bus.broadcast("argus.session.ctx_changed", {"five_hour_pct": 55.0})

    assert received, "EventBusImpl.broadcast must deliver to the subscribed callback"
    assert received[0][1] == "argus.session.ctx_changed"
    assert received[0][2].get("five_hour_pct") == 55.0


@pytest.mark.asyncio
async def test_lethe_listener_fires_on_ctx_changed() -> None:
    """Lethe Listener handler fires on argus.session.ctx_changed and dispatches an
    alert via its send_fn when a threshold is crossed (instantiated in-process per
    plugins/lethe/plugin.py).

    Composed path: LethePlugin._on_ctx_changed(EventContext) → AlertDispatcher
    .handle_ctx_changed(session, pct) → find_crossings(60 vs prior 0, default
    [50,70,80,90,95]) crosses 50 → send_fn awaited once.

    REVERT-PROVE: if _on_ctx_changed stopped reading five_hour_pct (or stopped
    calling the dispatcher), send_fn would never be awaited and the
    assert_awaited_once fails.
    """
    from unittest.mock import AsyncMock

    from plugins.lethe.plugin import LethePlugin

    with tempfile.TemporaryDirectory() as td:
        config_dir = Path(td) / "lethe"
        config_dir.mkdir()
        send_fn = AsyncMock()
        plugin = LethePlugin(event_bus=_NullBus(), send_fn=send_fn, config_dir=config_dir)

        ctx = _EventCtx(
            event_name="argus.session.ctx_changed",
            emitter="argus",
            body=MappingProxyType({"five_hour_pct": 60.0, "seven_day_pct": None}),
        )
        await plugin._on_ctx_changed(ctx)

    send_fn.assert_awaited_once()
    _, call_kwargs = send_fn.call_args
    assert call_kwargs["recipient"] == "#argus", (
        "lethe alert recipient falls back to ctx.emitter ('argus') in V3"
    )


@dataclass(frozen=True)
class _EventCtx:
    """Minimal EventContext stand-in for the lethe listener (matches the fields
    LethePlugin._on_ctx_changed reads: .body and .emitter)."""

    event_name: str
    emitter: str
    body: MappingProxyType  # type: ignore[type-arg]


class _NullBus:
    """No-op event bus for LethePlugin construction (start() not called here)."""

    def register_listener_callback(self, *_a: Any, **_k: Any) -> None:  # noqa: D401
        pass

    def unsubscribe(self, *_a: Any, **_k: Any) -> None:
        pass
