"""C3 §2.6 crewmate_name_collision guard + insert_crewmate name persistence test.

Tests:
  1. spawn_crewmate raises crewmate_name_collision when name already active in crew.
  2. spawn_crewmate with a distinct name proceeds past the collision guard (DB insert
     fails benignly since tmux is absent — we test ONLY the collision-guard path).
  3. insert_crewmate persists name; get_active_crewmate_by_name_in_crew finds it.
  4. Killed crewmate with same name does NOT trigger collision (active-only check).
  5. crewmate_name_invalid raised for names that fail AgentId regex.

#52: spawn_crewmate + spawn_crewmate_session are now async def. All direct calls
use asyncio.run(). spawn_crewmate_session mocks use AsyncMock (return_value/side_effect).

Run: .venv/bin/python plugins/workforce/spawn_crewmate_collision_test.py
"""
from __future__ import annotations

import asyncio
import sqlite3
import tempfile
import uuid
from pathlib import Path
from unittest import mock
from unittest.mock import AsyncMock

import plugins.workforce.dispatch as _dispatch_dismiss_cfg
from artemis._interfaces import CallerContext
from artemis.errors import RejectError
from artemis.permissions.rules import ResolvedRequest

# re-run#20: the spawn primitives do a post-launch dialog-dismiss with asyncio.sleep (5s+2s).
# Zero those delays for the unit suite (pytest + the manual main() runner) so it stays fast —
# the dismiss send-keys are still exercised via patched subprocess.run; real dialog-dismiss
# timing is validated only in the live E2E.
_dispatch_dismiss_cfg._DIALOG_DISMISS_DELAY_S = 0.0
_dispatch_dismiss_cfg._DIALOG_DISMISS_REPEAT_S = 0.0


def _ctx(role: str = "pm") -> CallerContext:
    return {
        "caller_session_id": "pm-session",
        "caller_role": role,
        "target_plugin_id": "workforce",
        "issued_at": 1_700_000_000.0,
        "hmac_signature": "",
    }


def _resolved() -> ResolvedRequest:
    return ResolvedRequest(
        caller_context=_ctx(),
        target_agent_id="pm-session",
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )


def _init_test_db(db_path: Path) -> None:
    """Create a minimal crews + crewmates DB for testing."""
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE crews (
                crew_id      TEXT PRIMARY KEY,
                name         TEXT NOT NULL UNIQUE,
                parent_id    TEXT NOT NULL,
                kind         TEXT,
                created_at   INTEGER NOT NULL,
                status       TEXT NOT NULL,
                dismissed_at INTEGER,
                killed_at    INTEGER
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE crewmates (
                crewmate_id     TEXT PRIMARY KEY,
                crew_id         TEXT NOT NULL,
                parent_id       TEXT NOT NULL,
                created_at      INTEGER NOT NULL,
                status          TEXT NOT NULL,
                killed_at       INTEGER,
                last_cleared_at INTEGER,
                name            TEXT
            )
            """
        )
        # Seed one active crew
        conn.execute(
            "INSERT INTO crews VALUES "
            "('crew-1', 'alpha', 'pm-session', NULL, 1000, 'active', NULL, NULL)"
        )
        conn.commit()


def test_collision_raises_reject_error() -> None:
    """C3: spawn_crewmate raises crewmate_name_collision when name already active."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Pre-insert an active crewmate named "my-worker"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-existing', 'crew-1', 'pm-session', 999, 'active', NULL, NULL, 'my-worker')"
            )
            conn.commit()

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews_tools import spawn_crewmate
            try:
                # #52: spawn_crewmate is now async — wrap in asyncio.run()
                asyncio.run(spawn_crewmate(_resolved(), "alpha", "do something", "my-worker"))
                assert False, "Expected RejectError(crewmate_name_collision)"
            except RejectError as exc:
                assert exc.reason == "crewmate_name_collision", (
                    f"Expected reason='crewmate_name_collision', got {exc.reason!r}"
                )
                assert "my-worker" in exc.human_message
                assert exc.correction_hint

    print("PASS C3.1: collision raises crewmate_name_collision RejectError")


def test_no_collision_for_distinct_name() -> None:
    """C3: spawn_crewmate with a different name passes the collision guard.

    spawn_crewmate_session is mocked (LC-T34): the real spawn would create a live
    tmux session on any fleet with tmux present. The mock asserts the spawn path
    IS reached (guard did not fire) without creating any real sessions or dirs.
    """
    _mock_result = {
        "crewmate_id": "mock-uuid",
        "hermes_id": "crewmate-mock-uuid",  # mirror real spawn_crewmate_session return (SSOT)
        "window_name": "crewmate-mock-uuid",  # mirror real spawn_crewmate_session return (SSOT)
        "status": "active",
        "dispatched_at": "2026-01-01T00:00:00Z",
    }
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Pre-insert active crewmate named "my-worker"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-existing', 'crew-1', 'pm-session', 999, 'active', NULL, NULL, 'my-worker')"
            )
            conn.commit()

        # #52: spawn_crewmate_session is now async — use AsyncMock so `await` works.
        _async_mock = AsyncMock(return_value=_mock_result)
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                _async_mock,
            ):
                from plugins.workforce.crews_tools import spawn_crewmate
                try:
                    # #52: spawn_crewmate is now async — wrap in asyncio.run()
                    asyncio.run(
                        spawn_crewmate(_resolved(), "alpha", "do something", "other-worker")
                    )
                except RejectError as exc:
                    if exc.reason == "crewmate_name_collision":
                        assert False, (
                            "Got crewmate_name_collision for a DISTINCT name — guard misfired"
                        )
                    raise
                # Guard passed and spawn path was reached (mock invoked, no real session)
                assert _async_mock.called, (
                    "spawn_crewmate_session not called — collision guard should have passed"
                )

    print("PASS C3.2: no collision for distinct name (guard did not fire)")


def test_revert_prove_spawn_path_reached() -> None:
    """REVERT-PROVE (LC-T34 + LC-T32): confirms spawn_crewmate_session is on the hot path.

    Uses an async sentinel side_effect to prove that without the mock in
    test_no_collision_for_distinct_name, the real spawn_crewmate_session would
    be invoked — which on a tmux-equipped fleet creates a real CC session.
    The sentinel raises without creating any real tmux session or dir.

    #52: spawn_crewmate_session is async — sentinel must be an async function
    so the `await` in spawn_crewmate can raise it properly.
    """
    async def _async_sentinel(*args: object, **kwargs: object) -> object:
        raise RuntimeError("SENTINEL: spawn_crewmate_session on hot path")

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                _async_sentinel,
            ):
                from plugins.workforce.crews_tools import spawn_crewmate
                try:
                    # #52: spawn_crewmate is now async — wrap in asyncio.run()
                    asyncio.run(
                        spawn_crewmate(_resolved(), "alpha", "do something", "prove-worker")
                    )
                    assert False, "Expected sentinel RuntimeError from spawn_crewmate_session"
                except RuntimeError as exc:
                    assert "SENTINEL" in str(exc), f"Wrong exception: {exc}"

    print("PASS REVERT-PROVE: spawn_crewmate_session is on the hot path for distinct names")


def test_insert_crewmate_persists_name() -> None:
    """C3: insert_crewmate stores name; get_active_crewmate_by_name_in_crew finds it."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        crewmate_id = str(uuid.uuid4())
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import (
                get_active_crewmate_by_name_in_crew,
                insert_crewmate,
            )
            insert_crewmate(crewmate_id, "crew-1", "pm-session", 1001, "named-worker")
            row = get_active_crewmate_by_name_in_crew("crew-1", "named-worker")

        assert row is not None, "Expected to find crewmate by name"
        assert row["crewmate_id"] == crewmate_id
        assert row["name"] == "named-worker"
        assert row["status"] == "active"

    print("PASS C3.3: insert_crewmate persists name; get_active_crewmate_by_name_in_crew finds it")


def test_killed_crewmate_does_not_block_name_reuse() -> None:
    """C3: killed crewmate with same name does NOT trigger collision (active-only check)."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Insert a KILLED crewmate named "reusable"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-killed', 'crew-1', 'pm-session', 999, 'killed', 1000, NULL, 'reusable')"
            )
            conn.commit()

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import get_active_crewmate_by_name_in_crew
            row = get_active_crewmate_by_name_in_crew("crew-1", "reusable")

        assert row is None, (
            "Killed crewmate should NOT block name reuse (active-only check)"
        )

    print("PASS C3.4: killed crewmate does not block name reuse")


def test_invalid_name_raises_reject_error() -> None:
    """C3: crewmate_name_invalid raised for names that fail AgentId regex."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        invalid_names = [
            "MyWorker",     # uppercase
            "-bad-start",   # starts with hyphen
            "bad-end-",     # ends with hyphen
            "a",            # too short (only 1 char, needs ≥2)
            "has space",    # space
            "",             # empty
            "ALLCAPS",      # uppercase
        ]

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews_tools import spawn_crewmate
            for bad_name in invalid_names:
                try:
                    # #52: spawn_crewmate is now async — wrap in asyncio.run().
                    # Name validation fires before any await so this is safe.
                    asyncio.run(spawn_crewmate(_resolved(), "alpha", "prompt", bad_name))
                    assert False, f"Expected RejectError for name={bad_name!r}"
                except RejectError as exc:
                    assert exc.reason == "crewmate_name_invalid", (
                        f"Expected reason='crewmate_name_invalid' for {bad_name!r}; "
                        f"got {exc.reason!r}"
                    )

    print("PASS C3.5: invalid names raise crewmate_name_invalid RejectError")


def test_valid_name_passes_format_check() -> None:
    """C3: valid AgentId names pass format validation (collision guard reached)."""
    _mock_result = {
        "crewmate_id": "mock-uuid",
        "hermes_id": "crewmate-mock-uuid",  # mirror real spawn_crewmate_session return (SSOT)
        "window_name": "crewmate-mock-uuid",  # mirror real spawn_crewmate_session return (SSOT)
        "status": "active",
        "dispatched_at": "2026-01-01T00:00:00Z",
    }
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        valid_names = [
            "ab",           # minimum 2 chars
            "my-worker",
            "worker1",
            "tl-hermes-migration",
            "a1",
        ]

        # #52: spawn_crewmate_session is async — use AsyncMock.
        _async_mock_valid = AsyncMock(return_value=_mock_result)
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                _async_mock_valid,
            ):
                from plugins.workforce.crews_tools import spawn_crewmate
                for good_name in valid_names:
                    try:
                        # #52: spawn_crewmate is now async — wrap in asyncio.run()
                        asyncio.run(spawn_crewmate(_resolved(), "alpha", "prompt", good_name))
                        # Spawn succeeds (mocked) — format check passed
                    except RejectError as exc:
                        assert exc.reason != "crewmate_name_invalid", (
                            f"Valid name {good_name!r} incorrectly raised crewmate_name_invalid"
                        )
                        # Any other reason (e.g. future validation) is acceptable

    print("PASS C3.6: valid names pass format check")


# ===========================================================================
# #52 Option-A broker.register coverage — new tests
# ===========================================================================

def test_spawn_writes_mcp_json_and_brick_wall() -> None:
    """#52: spawn_crewmate_session writes .mcp.json (?ht=T, 0o600) + brick-wall CLAUDE.md.

    Mocks: get_broker().register (AsyncMock, no-op), subprocess.run (no tmux).
    Asserts .mcp.json present + chmod 0o600 + '?ht=' in content + CLAUDE.md has BRICK-WALL.
    """
    import json as _json
    import os as _os

    import plugins.hermes.tool_shim as _tool_shim
    from plugins.workforce.dispatch import spawn_crewmate_session

    with tempfile.TemporaryDirectory() as tmp:
        workdir_base = tmp

        # Patch workdir base + subprocess + broker override
        _mock_broker = mock.MagicMock()
        _mock_broker.register = AsyncMock(return_value=mock.MagicMock())
        _orig_override = _tool_shim._broker_override
        _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

        def _noop_subproc(args: object, **kwargs: object) -> object:
            class _R:
                returncode = 0
                stdout = ""
                stderr = ""
            return _R()

        import subprocess as _subproc
        _orig_run = _subproc.run
        _subproc.run = _noop_subproc  # type: ignore[assignment]

        import plugins.workforce.dispatch as _dispatch
        _orig_base = _dispatch._CREWMATE_WORKDIR_BASE
        _dispatch._CREWMATE_WORKDIR_BASE = Path(workdir_base)  # type: ignore[misc]

        try:
            crewmate_id = str(uuid.uuid4())
            asyncio.run(
                spawn_crewmate_session(
                    parent_agent_id="pm-test",
                    crew_id="crew-test",
                    crewmate_id=crewmate_id,
                    prompt="test",
                )
            )
            workdir = Path(workdir_base) / crewmate_id
            mcp_path = workdir / ".mcp.json"
            assert mcp_path.exists(), ".mcp.json not written"
            mcp_content = _json.loads(mcp_path.read_text())
            url = mcp_content["mcpServers"]["hermes"]["url"]
            assert "?ht=" in url, f".mcp.json URL missing ?ht=T: {url!r}"
            mode = _os.stat(mcp_path).st_mode & 0o777
            assert mode == 0o600, f".mcp.json mode={oct(mode)} expected 0o600"

            claude_md = workdir / "CLAUDE.md"
            assert claude_md.exists(), "CLAUDE.md not written"
            assert "BRICK-WALL" in claude_md.read_text(), "CLAUDE.md missing BRICK-WALL marker"
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._CREWMATE_WORKDIR_BASE = _orig_base  # type: ignore[misc]

    print(
        "PASS #52.1: .mcp.json (?ht=T,0o600) + brick-wall CLAUDE.md written "
        "by spawn_crewmate_session"
    )


def test_register_before_tmux_ordering() -> None:
    """#52: broker.register is called BEFORE the tmux subprocess (H6 register-before-spawn).

    Uses a call-order list to assert register() fires before any tmux new-window.
    REVERT-PROVE: if register is removed/moved after tmux, the ordering assertion fails.
    """
    import plugins.hermes.tool_shim as _tool_shim
    from plugins.workforce.dispatch import spawn_crewmate_session

    call_order: list[str] = []

    async def _mock_register(session_id: str, hermes_id: str, T: str) -> object:
        call_order.append("register")
        return mock.MagicMock()

    def _mock_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list) and "new-window" in args:
            call_order.append("tmux-new-window")
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _mock_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _mock_subproc  # type: ignore[assignment]

    import plugins.workforce.dispatch as _dispatch
    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._CREWMATE_WORKDIR_BASE
        _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        try:
            crewmate_id = str(uuid.uuid4())
            asyncio.run(
                spawn_crewmate_session(
                    parent_agent_id="pm-order-test",
                    crew_id="crew-order-test",
                    crewmate_id=crewmate_id,
                    prompt="order test",
                )
            )
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._CREWMATE_WORKDIR_BASE = _orig_base  # type: ignore[misc]

    assert "register" in call_order, "register never called"
    assert "tmux-new-window" in call_order, "tmux new-window never called"
    reg_idx = call_order.index("register")
    tmux_idx = call_order.index("tmux-new-window")
    assert reg_idx < tmux_idx, (
        f"ORDERING VIOLATED: register at {reg_idx}, tmux-new-window at {tmux_idx}; "
        f"call_order={call_order}"
    )
    print("PASS #52.2: broker.register called BEFORE tmux new-window (H6 register-before-spawn)")


def test_register_raises_aborts_spawn() -> None:
    """#52: if broker.register raises, spawn does NOT proceed silently.

    Security: a failed register means the wake token is unregistered → the child
    will receive no wakes. Spawning silently is an integrity violation.
    """
    import plugins.hermes.tool_shim as _tool_shim
    from plugins.workforce.dispatch import spawn_crewmate_session

    tmux_called: list[bool] = []

    async def _raising_register(session_id: str, hermes_id: str, T: str) -> object:
        raise RuntimeError("SENTINEL: broker.register failed")

    def _mock_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list) and "new-window" in args:
            tmux_called.append(True)
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _raising_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _mock_subproc  # type: ignore[assignment]

    import plugins.workforce.dispatch as _dispatch
    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._CREWMATE_WORKDIR_BASE
        _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        try:
            try:
                asyncio.run(
                    spawn_crewmate_session(
                        parent_agent_id="pm-fail-test",
                        crew_id="crew-fail-test",
                        crewmate_id=str(uuid.uuid4()),
                        prompt="fail test",
                    )
                )
                msg = "Expected RuntimeError from register — spawn must NOT proceed silently"
                assert False, msg  # noqa: B011
            except RuntimeError as exc:
                assert "SENTINEL" in str(exc), f"Wrong exception propagated: {exc}"
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._CREWMATE_WORKDIR_BASE = _orig_base  # type: ignore[misc]

    assert not tmux_called, (
        "tmux new-window was called despite register() raising — spawn proceeded silently (FAIL)"
    )
    print("PASS #52.3: register raises → spawn aborts, tmux new-window NOT called (fail-loud)")


def test_register_called_with_correct_args() -> None:
    """#52: broker.register is called with (session_id, hermes_id=crewmate-<uuid>, T).

    Asserts the 3-tuple contract: session_id is a UUID, hermes_id is the DNS-label
    crewmate-<crewmate_id> (re-run#19 fix — NOT a raw UUID), T is a 32-hex-char
    token_hex(16). None of these appear in logs or exceptions.
    """
    import plugins.hermes.tool_shim as _tool_shim
    from plugins.workforce.dispatch import spawn_crewmate_session

    register_args: list[tuple[str, str, str]] = []

    async def _capture_register(session_id: str, hermes_id: str, T: str) -> object:
        register_args.append((session_id, hermes_id, T))
        return mock.MagicMock()

    def _noop_subproc(args: object, **kwargs: object) -> object:
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _capture_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _noop_subproc  # type: ignore[assignment]

    import plugins.workforce.dispatch as _dispatch
    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._CREWMATE_WORKDIR_BASE
        _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        crewmate_id = str(uuid.uuid4())
        try:
            asyncio.run(
                spawn_crewmate_session(
                    parent_agent_id="pm-args-test",
                    crew_id="crew-args-test",
                    crewmate_id=crewmate_id,
                    prompt="args test",
                )
            )
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._CREWMATE_WORKDIR_BASE = _orig_base  # type: ignore[misc]

    assert len(register_args) == 1, f"register called {len(register_args)} times, expected 1"
    session_id, hermes_id, T = register_args[0]
    # session_id must be a valid UUID
    try:
        uuid.UUID(session_id)
    except ValueError:
        assert False, f"session_id is not a UUID: {session_id!r}"
    # re-run#19 fix: hermes_id is the DNS-label-compliant derivation (crewmate-<uuid>),
    # NOT the raw crewmate_id — a raw UUID can start with a digit → fails the Hermes
    # RegisterResult AgentId pattern. The raw crewmate_id still keys the workforce-DB row.
    assert hermes_id == f"crewmate-{crewmate_id}", (
        f"hermes_id={hermes_id!r} expected 'crewmate-{crewmate_id}'"
    )
    # T must be 32 hex chars (secrets.token_hex(16))
    assert len(T) == 32 and all(c in "0123456789abcdef" for c in T), (
        f"T={T!r} is not a 32-char hex token"
    )
    # T must NOT be the crewmate_id or session_id (distinct secrets)
    assert T != crewmate_id, "T must not equal crewmate_id"
    assert T != session_id, "T must not equal session_id"
    print(
        "PASS #52.4: register called with (session_id=UUID, hermes_id=crewmate-<uuid>, T=hex32)"
    )


# ===========================================================================
# #52 MAJOR-1 drift-prevention — dispatch.py default MUST match get_broker default
# ===========================================================================

def test_dispatch_server_url_default_matches_get_broker() -> None:
    """#52 MAJOR-1: dispatch.py's .mcp.json server_url default == get_broker's default.

    Drift-prevention: register (via get_broker, default :9876) and the child's
    .mcp.json must point at the SAME broker. dispatch.py uses the shared named
    constant _tool_shim._HERMES_SERVER_URL_DEFAULT. This test fails LOUD if either
    the dispatch source stops referencing the constant or the constant diverges
    from get_broker's default.
    """
    import inspect

    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch

    # 1. The shared constant is what get_broker defaults to (:9876, NOT the E2E :9898).
    assert _tool_shim._HERMES_SERVER_URL_DEFAULT == "http://127.0.0.1:9876/mcp", (
        f"_HERMES_SERVER_URL_DEFAULT drifted: {_tool_shim._HERMES_SERVER_URL_DEFAULT!r}"
    )

    # 2. get_broker itself uses this same default (source-level proof — no live broker).
    gb_src = inspect.getsource(_tool_shim.get_broker)
    assert 'os.environ.get("HERMES_SERVER_URL"' in gb_src, (
        "get_broker no longer reads HERMES_SERVER_URL from env — review the contract"
    )

    # 3. BOTH dispatch.py spawn primitives reference the shared constant for the default
    #    (NOT a literal :9898). Source-level assert covers both errand + crewmate sites.
    for fn in (_dispatch.dispatch_errand, _dispatch.spawn_crewmate_session):
        src = inspect.getsource(fn)
        assert "_HERMES_SERVER_URL_DEFAULT" in src, (
            f"{fn.__name__} no longer uses _tool_shim._HERMES_SERVER_URL_DEFAULT as the "
            f".mcp.json server_url default — MAJOR-1 broker-split regression risk"
        )
        assert '"http://127.0.0.1:9898/mcp"' not in src, (
            f"{fn.__name__} contains a literal :9898 .mcp.json default — that is the E2E "
            f"port and would split prod from get_broker's :9876 (MAJOR-1)"
        )

    print(
        "PASS #52.5: dispatch.py .mcp.json server_url default == get_broker default "
        "(both via _HERMES_SERVER_URL_DEFAULT :9876; no literal :9898)"
    )


# ===========================================================================
# #52 MAJOR-2 errand-path symmetry — same 4 tests for dispatch_errand
# ===========================================================================

def _errand_resolved(parent: str = "pm-errand-test") -> ResolvedRequest:
    """ResolvedRequest whose caller_session_id is the errand's parent_agent_id.

    dispatch_errand reads resolved.caller_context["caller_session_id"] as the parent.
    """
    ctx: CallerContext = {
        "caller_session_id": parent,
        "caller_role": "pm",
        "target_plugin_id": "workforce",
        "issued_at": 1_700_000_000.0,
        "hmac_signature": "",
    }
    return ResolvedRequest(
        caller_context=ctx,
        target_agent_id=parent,
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )


def test_errand_spawn_writes_mcp_json_and_brick_wall() -> None:
    """#52 MAJOR-2 (a): dispatch_errand writes .mcp.json (?ht=T, 0o600) + brick-wall CLAUDE.md.

    Mirrors the crewmate test. Mocks register (AsyncMock no-op), subprocess.run (no tmux),
    insert_errand (no DB), and patches _ERRAND_WORKDIR_BASE to a temp dir.
    """
    import json as _json
    import os as _os

    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand

    with tempfile.TemporaryDirectory() as tmp:
        _mock_broker = mock.MagicMock()
        _mock_broker.register = AsyncMock(return_value=mock.MagicMock())
        _orig_override = _tool_shim._broker_override
        _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

        def _noop_subproc(args: object, **kwargs: object) -> object:
            class _R:
                returncode = 0
                stdout = ""
                stderr = ""
            return _R()

        import subprocess as _subproc
        _orig_run = _subproc.run
        _subproc.run = _noop_subproc  # type: ignore[assignment]

        _orig_base = _dispatch._ERRAND_WORKDIR_BASE
        _dispatch._ERRAND_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        _orig_insert = _dispatch.insert_errand
        _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]

        try:
            result = asyncio.run(dispatch_errand(_errand_resolved(), "errand mcp test"))
            errand_id = result["errand_id"]
            workdir = Path(tmp) / errand_id
            mcp_path = workdir / ".mcp.json"
            assert mcp_path.exists(), ".mcp.json not written"
            url = _json.loads(mcp_path.read_text())["mcpServers"]["hermes"]["url"]
            assert "?ht=" in url, f".mcp.json URL missing ?ht=T: {url!r}"
            # MAJOR-1: prod default must be :9876, NOT the E2E :9898 (env unset in this test)
            assert "9876" in url, f".mcp.json default port wrong (MAJOR-1): {url!r}"
            mode = _os.stat(mcp_path).st_mode & 0o777
            assert mode == 0o600, f".mcp.json mode={oct(mode)} expected 0o600"

            claude_md = workdir / "CLAUDE.md"
            assert claude_md.exists(), "CLAUDE.md not written"
            assert "BRICK-WALL" in claude_md.read_text(), "CLAUDE.md missing BRICK-WALL marker"
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._ERRAND_WORKDIR_BASE = _orig_base  # type: ignore[misc]
            _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]

    print(
        "PASS #52.6: dispatch_errand writes .mcp.json (?ht=T,0o600,:9876) + brick-wall CLAUDE.md"
    )


def test_errand_register_called_with_correct_args() -> None:
    """#52 MAJOR-2 (b): dispatch_errand register called with (session_id, errand-<uuid>, T).

    session_id is a UUID, hermes_id is the DNS-label errand-<errand_id> (re-run#19 fix —
    NOT a raw UUID), T is 32-hex. Mirrors the crewmate test.
    """
    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand

    register_args: list[tuple[str, str, str]] = []

    async def _capture_register(session_id: str, hermes_id: str, T: str) -> object:
        register_args.append((session_id, hermes_id, T))
        return mock.MagicMock()

    def _noop_subproc(args: object, **kwargs: object) -> object:
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _capture_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _noop_subproc  # type: ignore[assignment]

    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._ERRAND_WORKDIR_BASE
        _dispatch._ERRAND_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        _orig_insert = _dispatch.insert_errand
        _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
        try:
            result = asyncio.run(dispatch_errand(_errand_resolved(), "errand args test"))
            errand_id = result["errand_id"]
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._ERRAND_WORKDIR_BASE = _orig_base  # type: ignore[misc]
            _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]

    assert len(register_args) == 1, f"register called {len(register_args)} times, expected 1"
    session_id, hermes_id, T = register_args[0]
    try:
        uuid.UUID(session_id)
    except ValueError:
        assert False, f"session_id is not a UUID: {session_id!r}"
    # re-run#19 fix: hermes_id is the DNS-label derivation (errand-<uuid>), NOT the raw
    # errand_id — a raw UUID can start with a digit → fails the RegisterResult AgentId pattern.
    assert hermes_id == f"errand-{errand_id}", (
        f"hermes_id={hermes_id!r} expected 'errand-{errand_id}'"
    )
    assert len(T) == 32 and all(c in "0123456789abcdef" for c in T), (
        f"T={T!r} is not a 32-char hex token"
    )
    assert T != errand_id, "T must not equal errand_id"
    assert T != session_id, "T must not equal session_id"
    print("PASS #52.7: dispatch_errand register (session_id=UUID, errand-<uuid>, T=hex32)")


def test_errand_register_before_tmux_ordering() -> None:
    """#52 MAJOR-2 (c): dispatch_errand register is called BEFORE tmux new-window.

    REVERT-PROVE: ordering captured in a call_order list; assert register index < tmux index.
    """
    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand

    call_order: list[str] = []

    async def _mock_register(session_id: str, hermes_id: str, T: str) -> object:
        call_order.append("register")
        return mock.MagicMock()

    def _mock_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list) and "new-window" in args:
            call_order.append("tmux-new-window")
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _mock_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _mock_subproc  # type: ignore[assignment]

    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._ERRAND_WORKDIR_BASE
        _dispatch._ERRAND_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        _orig_insert = _dispatch.insert_errand
        _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
        try:
            asyncio.run(dispatch_errand(_errand_resolved(), "errand order test"))
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._ERRAND_WORKDIR_BASE = _orig_base  # type: ignore[misc]
            _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]

    assert "register" in call_order, "register never called"
    # Only the errand-spawn tmux new-window counts; _ensure_errand_session may also call
    # tmux new-session (NOT new-window), so we keyed strictly on 'new-window' above.
    assert "tmux-new-window" in call_order, "tmux new-window never called"
    reg_idx = call_order.index("register")
    tmux_idx = call_order.index("tmux-new-window")
    assert reg_idx < tmux_idx, (
        f"ORDERING VIOLATED: register at {reg_idx}, tmux-new-window at {tmux_idx}; "
        f"call_order={call_order}"
    )
    print("PASS #52.8: dispatch_errand register BEFORE tmux new-window (H6 register-before-spawn)")


def test_errand_register_raises_aborts_spawn() -> None:
    """#52 MAJOR-2 (d): if register raises, dispatch_errand aborts — tmux NOT called.

    Security: a failed register means the wake token is unregistered → no wakes.
    Spawning silently is an integrity violation; the exception must propagate.
    """
    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand

    tmux_called: list[bool] = []

    async def _raising_register(session_id: str, hermes_id: str, T: str) -> object:
        raise RuntimeError("SENTINEL: broker.register failed (errand)")

    def _mock_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list) and "new-window" in args:
            tmux_called.append(True)
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _raising_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _mock_subproc  # type: ignore[assignment]

    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _dispatch._ERRAND_WORKDIR_BASE
        _dispatch._ERRAND_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        _orig_insert = _dispatch.insert_errand
        _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
        try:
            try:
                asyncio.run(dispatch_errand(_errand_resolved(), "errand fail test"))
                msg = "Expected RuntimeError from register — errand spawn must NOT proceed silently"
                assert False, msg  # noqa: B011
            except RuntimeError as exc:
                assert "SENTINEL" in str(exc), f"Wrong exception propagated: {exc}"
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _dispatch._ERRAND_WORKDIR_BASE = _orig_base  # type: ignore[misc]
            _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]

    assert not tmux_called, (
        "tmux new-window was called despite register() raising — errand spawn proceeded "
        "silently (FAIL)"
    )
    print("PASS #52.9: errand register raises → spawn aborts, tmux new-window NOT called")


# ===========================================================================
# #52 re-run#19 fix — NON-MOCK RegisterResult validation
# re-run#19 blocker: dispatch.py registered hermes_id=<raw UUID>, which the REAL
# Hermes RegisterResult (AgentId ^[a-z][a-z0-9-]{0,62}[a-z0-9]$) REJECTED → 3/4
# nodes register-FAIL (errand-2 passed by luck — its UUID started with a hex letter).
# The #52 unit tests mocked the broker, so the pattern never ran. These tests exercise
# the REAL RegisterResult so the digit-leading-UUID bug class cannot recur.
# ===========================================================================

def test_raw_uuid_hermes_id_rejected_by_real_registerresult() -> None:
    """re-run#19 reproduction (non-vacuous guard): a raw digit-leading UUID hermes_id
    MUST be REJECTED by the real Hermes RegisterResult AgentId pattern. Without this,
    the positive test below is vacuous (it must be possible for the pattern to fail).
    """
    from pydantic import ValidationError

    from plugins.hermes.hermes_client import RegisterResult

    # A UUID starting with a digit — the exact shape that failed in re-run#19.
    raw_uuid = "9568de3d-1234-5678-9abc-def012345678"
    try:
        RegisterResult(
            hermes_id=raw_uuid,
            registered=True,
            prior_connection_evicted=False,
            inbox_unread=0,
        )
        assert False, (  # noqa: B011
            "RegisterResult accepted a raw digit-leading UUID hermes_id — the AgentId "
            "pattern is not enforcing DNS-label format (re-run#19 bug would recur)"
        )
    except ValidationError as exc:
        assert "hermes_id" in str(exc), f"unexpected ValidationError (not hermes_id): {exc}"
    print("PASS #52.10: raw digit-leading UUID hermes_id REJECTED by real RegisterResult")


def test_dispatch_derived_hermes_id_passes_real_registerresult() -> None:
    """re-run#19 fix proof (non-mock): the hermes_id dispatch.py actually registers for
    BOTH a crewmate and an errand MUST satisfy the REAL RegisterResult AgentId pattern,
    and MUST be exposed in the return dict (single source of truth for wake-addressing).

    Captures the hermes_id passed to broker.register (the REAL dispatch.py derivation),
    feeds it through the REAL RegisterResult (no mock), and asserts the return matches.
    REVERT-PROVE: revert hermes_id to the raw UUID → startswith() + RegisterResult fail.
    """
    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.hermes.hermes_client import RegisterResult
    from plugins.workforce.dispatch import dispatch_errand, spawn_crewmate_session

    captured: dict[str, str] = {}

    async def _capture_register(session_id: str, hermes_id: str, T: str) -> object:
        captured["hermes_id"] = hermes_id
        return mock.MagicMock()

    def _noop_subproc(args: object, **kwargs: object) -> object:
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = _capture_register
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _noop_subproc  # type: ignore[assignment]

    def _validate(node: str, prefix: str, registered_id: str, returned_id: str) -> None:
        # Returned id is the single source of truth — must equal what register saw.
        assert returned_id == registered_id, (
            f"{node}: returned {returned_id!r} != registered {registered_id!r} (SSOT broken)"
        )
        assert registered_id.startswith(prefix), (
            f"{node}: hermes_id={registered_id!r} missing {prefix!r} prefix (raw UUID reverted?)"
        )
        # The REAL validation that FAILED in re-run#19 — must NOT raise for the derived id.
        RegisterResult(
            hermes_id=registered_id,
            registered=True,
            prior_connection_evicted=False,
            inbox_unread=0,
        )

    try:
        with tempfile.TemporaryDirectory() as tmp_c:
            _orig_c = _dispatch._CREWMATE_WORKDIR_BASE
            _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp_c)  # type: ignore[misc]
            try:
                captured.clear()
                cm_ret = asyncio.run(
                    spawn_crewmate_session(
                        parent_agent_id="pm-rr19",
                        crew_id="crew-rr19",
                        crewmate_id=str(uuid.uuid4()),
                        prompt="rr19 crewmate",
                    )
                )
            finally:
                _dispatch._CREWMATE_WORKDIR_BASE = _orig_c  # type: ignore[misc]
            _validate("crewmate", "crewmate-", captured["hermes_id"], cm_ret["hermes_id"])

        with tempfile.TemporaryDirectory() as tmp_e:
            _orig_e = _dispatch._ERRAND_WORKDIR_BASE
            _dispatch._ERRAND_WORKDIR_BASE = Path(tmp_e)  # type: ignore[misc]
            _orig_insert = _dispatch.insert_errand
            _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
            try:
                captured.clear()
                err_ret = asyncio.run(dispatch_errand(_errand_resolved(), "rr19 errand"))
            finally:
                _dispatch._ERRAND_WORKDIR_BASE = _orig_e  # type: ignore[misc]
                _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]
            _validate("errand", "errand-", captured["hermes_id"], err_ret["hermes_id"])
    finally:
        _subproc.run = _orig_run  # type: ignore[assignment]
        _tool_shim._broker_override = _orig_override  # type: ignore[assignment]

    print("PASS #52.11: dispatch hermes_id (crewmate+errand) passes real RegisterResult + SSOT")


# ===========================================================================
# #52 re-run#20 fix — channel-wake DEV-FLAG + dialog-dismiss meta-guard
# re-run#20: the c1f014d register-fix WORKED but woke=False ×4 — the spawn launched plain
# `claude` with NO --dangerously-load-development-channels server:hermes, so the session
# connected (comm=True) but never loaded the channel-wake patch → #HERMES-WAKE never rendered.
# The flag is re-added + a post-launch dialog-dismiss (mirror issue_launch). ★ CEO load-bearing:
# the dismiss is NOT optional — flag-WITHOUT-working-dismiss reproduces the 2026-05-27 24-stuck-
# CC / ~2.3GB-frozen incident. This guard asserts BOTH the flag AND the dismiss-wiring.
# ===========================================================================

def test_launch_flag_and_dismiss_wiring() -> None:
    """re-run#20 meta-guard (CEO load-bearing, de-vacuified for MAJOR fix): BOTH crewmate +
    errand spawn MUST (a) write a launch.sh carrying --dangerously-load-development-channels
    server:hermes AND (b) wire the post-launch dialog-dismiss — ≥2 `tmux send-keys … Enter`
    to the spawned pane, AFTER the tmux new-window. Asserting the flag ALONE is insufficient:
    flag-without-working-dismiss leaves the CC wedged at the dialog (the 2026-05-27 24-stuck-CC
    / ~2.3GB incident).

    De-vacuified (MAJOR fix): the OLD assertion `id_short in dismiss_target` was VACUOUS —
    `S:00000001` trivially contains `00000001` while tmux silently misroutes to window INDEX 1.
    NEW assertion: the WINDOW COMPONENT of the dismiss target starts with a letter AND contains
    a hyphen (i.e. can NEVER be parsed as a tmux index). A bare all-decimal id_short like
    `00000001` FAILS this assertion (revert-prove).
    """
    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand, spawn_crewmate_session

    flag = "--dangerously-load-development-channels server:hermes"
    events: list[str] = []  # ordered markers: "new-window" + "dismiss:<pane>"

    def _rec_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list):
            if "new-window" in args:
                events.append("new-window")
            elif "send-keys" in args and args[-1] == "Enter":
                events.append(f"dismiss:{args[3]}")  # [tmux, send-keys, -t, <pane>, Enter]
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = AsyncMock(return_value=mock.MagicMock())
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _rec_subproc  # type: ignore[assignment]

    def _assert_flag_and_dismiss(node: str, launch_sh: str) -> None:
        assert flag in launch_sh, f"{node} launch.sh missing wake-flag {flag!r}:\n{launch_sh}"
        assert "new-window" in events, f"{node}: tmux new-window never called ({events})"
        dismiss = [e for e in events if e.startswith("dismiss:")]
        assert len(dismiss) >= 2, (
            f"{node}: dismiss NOT wired — expected ≥2 'send-keys Enter', got events={events} "
            "(flag-without-dismiss = the 2026-05-27 24-stuck-CC failure mode)"
        )
        assert events.index("new-window") < events.index(dismiss[0]), (
            f"{node}: dismiss fired BEFORE tmux new-window ({events})"
        )
        # De-vacuified MAJOR assertion: extract the WINDOW component from the dismiss target
        # (format: "dismiss:{session}:{window}") and assert it is UNAMBIGUOUS — starts with a
        # letter AND contains a hyphen, so tmux CANNOT parse it as a window index.
        # OLD (vacuous): `id_short in target` — S:00000001 contains 00000001, passes while buggy.
        # NEW (correct): window[0].isalpha() and "-" in window — bare all-decimal fails this.
        for ev in dismiss:
            target = ev[len("dismiss:"):]  # strip "dismiss:" prefix
            window = target.split(":")[-1]  # last colon-segment is the window component
            assert window[0].isalpha(), (
                f"{node}: dismiss window {window!r} does NOT start with a letter — "
                f"tmux can parse it as an index (all-digit id_short misfire). "
                f"Full target: {target!r}"
            )
            assert "-" in window, (
                f"{node}: dismiss window {window!r} does NOT contain a hyphen — "
                f"not index-safe. Full target: {target!r}"
            )

    try:
        with tempfile.TemporaryDirectory() as tmp_c:
            _orig_c = _dispatch._CREWMATE_WORKDIR_BASE
            _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp_c)  # type: ignore[misc]
            try:
                events.clear()
                crewmate_id = str(uuid.uuid4())
                asyncio.run(
                    spawn_crewmate_session(
                        parent_agent_id="pm-flag-test",
                        crew_id="crew-flag-test",
                        crewmate_id=crewmate_id,
                        prompt="flag test",
                    )
                )
                cm_launch_sh = (Path(tmp_c) / crewmate_id / "launch.sh").read_text()
            finally:
                _dispatch._CREWMATE_WORKDIR_BASE = _orig_c  # type: ignore[misc]
            _assert_flag_and_dismiss("crewmate", cm_launch_sh)

        with tempfile.TemporaryDirectory() as tmp_e:
            _orig_e = _dispatch._ERRAND_WORKDIR_BASE
            _dispatch._ERRAND_WORKDIR_BASE = Path(tmp_e)  # type: ignore[misc]
            _orig_insert = _dispatch.insert_errand
            _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
            try:
                events.clear()
                err_ret = asyncio.run(dispatch_errand(_errand_resolved(), "flag test"))
                errand_id = err_ret["errand_id"]
                err_launch_sh = (Path(tmp_e) / errand_id / "launch.sh").read_text()
            finally:
                _dispatch._ERRAND_WORKDIR_BASE = _orig_e  # type: ignore[misc]
                _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]
            _assert_flag_and_dismiss("errand", err_launch_sh)
    finally:
        _subproc.run = _orig_run  # type: ignore[assignment]
        _tool_shim._broker_override = _orig_override  # type: ignore[assignment]

    print(
        "PASS #52.12: crewmate+errand launch.sh carry the flag AND wire the 2-Enter dismiss "
        "(window name letter-leading + hyphen — tmux index-safe)"
    )


# ===========================================================================
# #52 MAJOR fix — deterministic all-digit id_short window-name test
# De-vacuifier: forces an all-digit first-8-hex UUID (P≈2.3% random, 100% here)
# and asserts the window name is NEVER index-parseable. A revert to bare id_short
# would produce "00000002" — all digits, no letter, no hyphen — FAILING the assertions.
# ===========================================================================

def test_window_name_helpers_are_index_safe() -> None:
    """DETERMINISTIC all-digit test: _errand_window_name + _crewmate_window_name produce
    names that tmux CANNOT parse as a window index, even when the first 8 hex chars are
    ALL decimal digits.

    Revert-prove: if the helper reverts to bare id_short, "00000002" is returned — all-digits,
    no letter start, no hyphen → isalpha() fails + "-" not in name. This test catches THAT.
    This is the actual de-vacuifier: a functional re-run won't reliably hit the 2.3% case.
    """
    from plugins.workforce.dispatch import _crewmate_window_name, _errand_window_name

    # A UUID whose first 8 hex chars are ALL decimal digits — the exact index-misfire class.
    all_digit_uuid = "00000002-1111-1111-1111-111111111111"

    errand_win = _errand_window_name(all_digit_uuid)
    assert errand_win == "errand-00000002", (
        f"_errand_window_name({all_digit_uuid!r}) = {errand_win!r}, expected 'errand-00000002'"
    )
    assert errand_win[0].isalpha(), (
        f"errand window name {errand_win!r} does NOT start with a letter (index-misfire risk)"
    )
    assert "-" in errand_win, (
        f"errand window name {errand_win!r} does NOT contain a hyphen (index-misfire risk)"
    )
    assert not errand_win.isdigit(), (
        f"errand window name {errand_win!r} is all-digits (revert detected)"
    )

    crewmate_win = _crewmate_window_name(all_digit_uuid)
    assert crewmate_win == "crewmate-00000002", (
        f"_crewmate_window_name({all_digit_uuid!r}) = {crewmate_win!r}, "
        f"expected 'crewmate-00000002'"
    )
    assert crewmate_win[0].isalpha(), (
        f"crewmate window name {crewmate_win!r} does NOT start with a letter (index-misfire risk)"
    )
    assert "-" in crewmate_win, (
        f"crewmate window name {crewmate_win!r} does NOT contain a hyphen (index-misfire risk)"
    )
    assert not crewmate_win.isdigit(), (
        f"crewmate window name {crewmate_win!r} is all-digits (revert detected)"
    )

    print(
        "PASS #52.13: _errand_window_name + _crewmate_window_name are index-safe "
        "for all-decimal id_short (errand-00000002, crewmate-00000002)"
    )


def test_all_digit_crewmate_spawn_produces_index_safe_window() -> None:
    """DETERMINISTIC all-digit spawn integration: force crewmate_id with all-digit first 8
    hex chars and assert the spawned window name + dismiss target are non-index-parseable.

    Revert-prove: if spawn reverts to bare crewmate_id[:8] = '00000002', the window component
    is '00000002' — all-digits, starts with '0' (not alpha), no hyphen → FAILS assertions.
    This test catches that revert DETERMINISTICALLY (no 2.3% luck dependency).
    """
    import plugins.hermes.tool_shim as _tool_shim
    from plugins.workforce.dispatch import spawn_crewmate_session

    # Force an all-digit-first-8 crewmate_id — the exact class tmux would index-misfire.
    all_digit_crewmate_id = "00000002-dead-beef-1234-567890abcdef"

    windows_created: list[str] = []
    dismiss_targets: list[str] = []

    def _rec_subproc(args: object, **kwargs: object) -> object:
        if isinstance(args, list):
            if "new-window" in args:
                # Capture the -n <window_name> argument
                try:
                    n_idx = args.index("-n")
                    windows_created.append(args[n_idx + 1])
                except (ValueError, IndexError):
                    pass
            elif "send-keys" in args and args[-1] == "Enter":
                # Capture the -t <pane> argument
                try:
                    t_idx = args.index("-t")
                    dismiss_targets.append(args[t_idx + 1])
                except (ValueError, IndexError):
                    pass
        class _R:
            returncode = 0
            stdout = ""
            stderr = ""
        return _R()

    _mock_broker = mock.MagicMock()
    _mock_broker.register = AsyncMock(return_value=mock.MagicMock())
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc
    _orig_run = _subproc.run
    _subproc.run = _rec_subproc  # type: ignore[assignment]

    import plugins.workforce.dispatch as _disp_mod
    with tempfile.TemporaryDirectory() as tmp:
        _orig_base = _disp_mod._CREWMATE_WORKDIR_BASE
        _disp_mod._CREWMATE_WORKDIR_BASE = Path(tmp)  # type: ignore[misc]
        try:
            result = asyncio.run(
                spawn_crewmate_session(
                    parent_agent_id="pm-alldigit-test",
                    crew_id="crew-alldigit-test",
                    crewmate_id=all_digit_crewmate_id,
                    prompt="all-digit test",
                )
            )
        finally:
            _subproc.run = _orig_run  # type: ignore[assignment]
            _tool_shim._broker_override = _orig_override  # type: ignore[assignment]
            _disp_mod._CREWMATE_WORKDIR_BASE = _orig_base  # type: ignore[misc]

    # Assert the returned window_name is the SSOT
    returned_win = result.get("window_name", "")
    assert returned_win == "crewmate-00000002", (
        f"window_name returned={returned_win!r}, expected 'crewmate-00000002'"
    )

    # Assert the new-window was created with an index-safe name
    assert windows_created, "No tmux new-window call captured"
    assert windows_created[0] == "crewmate-00000002", (
        f"tmux new-window -n got {windows_created[0]!r}, expected 'crewmate-00000002'"
    )

    # Assert ALL dismiss targets have an index-safe window component
    assert dismiss_targets, "No dismiss send-keys captured"
    for target in dismiss_targets:
        window = target.split(":")[-1]
        assert window[0].isalpha(), (
            f"dismiss target {target!r}: window={window!r} does NOT start with a letter — "
            f"tmux would index-misfire for all-digit id_short. REVERT DETECTED."
        )
        assert "-" in window, (
            f"dismiss target {target!r}: window={window!r} does NOT contain a hyphen — "
            f"not index-safe. REVERT DETECTED."
        )

    print(
        "PASS #52.14: all-digit crewmate_id ('00000002-...') → window='crewmate-00000002' "
        "(index-safe); dismiss targets confirmed non-index-parseable"
    )


def test_dismiss_returncode_warning_logged() -> None:
    """§2c: dismiss send-keys returncode-check — _log.warning fires when rc != 0.

    A non-zero returncode from the dismiss send-keys (e.g. pane gone / window missing)
    MUST surface as a warning (not be swallowed silently). This is the CEO load-bearing-dismiss
    defense-in-depth: with the unambiguous window name the dismiss hits the right pane; the
    rc-check ensures a failure still surfaces.

    Tests both crewmate and errand paths.
    """
    from unittest.mock import patch

    import plugins.hermes.tool_shim as _tool_shim
    import plugins.workforce.dispatch as _dispatch
    from plugins.workforce.dispatch import dispatch_errand, spawn_crewmate_session

    _mock_broker = mock.MagicMock()
    _mock_broker.register = AsyncMock(return_value=mock.MagicMock())
    _orig_override = _tool_shim._broker_override
    _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

    import subprocess as _subproc

    def _failing_dismiss(args: object, **kwargs: object) -> object:
        """Return rc=1 for send-keys (simulates pane-gone / tmux error)."""
        class _R:
            returncode = 1 if (isinstance(args, list) and "send-keys" in args) else 0
            stdout = ""
            stderr = "no pane found"
        return _R()

    _orig_run = _subproc.run
    _subproc.run = _failing_dismiss  # type: ignore[assignment]

    try:
        # --- Crewmate path ---
        with tempfile.TemporaryDirectory() as tmp_c:
            _orig_c = _dispatch._CREWMATE_WORKDIR_BASE
            _dispatch._CREWMATE_WORKDIR_BASE = Path(tmp_c)  # type: ignore[misc]
            crewmate_id = str(uuid.uuid4())
            with patch.object(
                _dispatch._log, "warning", wraps=_dispatch._log.warning
            ) as mock_warn_c:
                try:
                    asyncio.run(
                        spawn_crewmate_session(
                            parent_agent_id="pm-rc-test",
                            crew_id="crew-rc-test",
                            crewmate_id=crewmate_id,
                            prompt="rc test",
                        )
                    )
                except Exception:
                    pass  # register/tmux may also raise in this mock; that's fine
                finally:
                    _dispatch._CREWMATE_WORKDIR_BASE = _orig_c  # type: ignore[misc]
            warn_calls_c = [str(c) for c in mock_warn_c.call_args_list]
            assert any("dismiss" in w and "rc=" in w for w in warn_calls_c), (
                f"crewmate: _log.warning not called for dismiss rc!=0. calls={warn_calls_c}"
            )

        # --- Errand path ---
        with tempfile.TemporaryDirectory() as tmp_e:
            _orig_e = _dispatch._ERRAND_WORKDIR_BASE
            _dispatch._ERRAND_WORKDIR_BASE = Path(tmp_e)  # type: ignore[misc]
            _orig_insert = _dispatch.insert_errand
            _dispatch.insert_errand = lambda *a, **kw: None  # type: ignore[assignment]
            with patch.object(
                _dispatch._log, "warning", wraps=_dispatch._log.warning
            ) as mock_warn_e:
                try:
                    asyncio.run(dispatch_errand(_errand_resolved(), "rc test errand"))
                except Exception:
                    pass
                finally:
                    _dispatch._ERRAND_WORKDIR_BASE = _orig_e  # type: ignore[misc]
                    _dispatch.insert_errand = _orig_insert  # type: ignore[assignment]
            warn_calls_e = [str(c) for c in mock_warn_e.call_args_list]
            assert any("dismiss" in w and "rc=" in w for w in warn_calls_e), (
                f"errand: _log.warning not called for dismiss rc!=0. calls={warn_calls_e}"
            )
    finally:
        _subproc.run = _orig_run  # type: ignore[assignment]
        _tool_shim._broker_override = _orig_override  # type: ignore[assignment]

    print(
        "PASS #52.15: dismiss send-keys rc!=0 → _log.warning fired "
        "(crewmate + errand paths)"
    )


# ===========================================================================
# #52 MAJOR fix — GOLD-STANDARD real-tmux decoy-index resolution
# This bug class hid behind mocked subprocess THREE times (re-run#19/#20 + the
# original meta-guard). A structural isalpha()/hyphen assertion is a PROXY, not
# proof; only a REAL tmux instance proves it actually name-resolves the fixed
# name (and would index-misfire the bare all-digit name). Mirrors the opus repro.
# ===========================================================================

def test_real_tmux_decoy_index_resolution() -> None:
    """GOLD-STANDARD (CEO/PM §13-gating): a REAL tmux instance proves (a) the bare
    all-digit window name "00000002" is parsed by tmux as window INDEX 2 (misfire →
    a DECOY window), and (b) the FIXED helper-derived names ("crewmate-00000002" /
    "errand-00000002") name-resolve to THEIR OWN windows (letter-prefixed → can never
    be an index). Binds to the REAL _crewmate_window_name / _errand_window_name.

    ISOLATION INVIOLABLE: throwaway uuid-suffixed session that can NEVER collide with a
    live/e2e session; killed in finally unconditionally. Never targets claude/kyle-work/
    artemis-e2e/*-crews/*-errands.

    Portability: skips cleanly if tmux is absent (pytest.skip / main()-side print-SKIP).
    """
    import shutil
    import subprocess as _subproc

    if shutil.which("tmux") is None:
        try:
            import pytest
            pytest.skip("tmux not available — real-tmux decoy test requires a tmux binary")
        except ImportError:
            print("SKIP #52.16: tmux not available — real-tmux decoy test skipped")
            return

    from plugins.workforce.dispatch import _crewmate_window_name, _errand_window_name

    # Throwaway, collision-proof session name — uuid suffix guarantees no live/e2e overlap.
    sess = f"argus-rr22-nameresolve-{uuid.uuid4().hex[:8]}"

    def _disp(target: str) -> str:
        """tmux display-message #{window_name} for a target (returns '' on error)."""
        r = _subproc.run(
            ["tmux", "display-message", "-t", target, "-p", "#{window_name}"],
            capture_output=True, text=True,
        )
        return r.stdout.strip()

    try:
        # 1. Base session/window; explicit -t below dodges base-index variance.
        _subproc.run(
            ["tmux", "new-session", "-d", "-s", sess, "-n", "base"],
            check=True, capture_output=True,
        )
        # 2. A window NAMED "decoy-idx-2" placed EXPLICITLY at index 2.
        _subproc.run(
            ["tmux", "new-window", "-t", f"{sess}:2", "-n", "decoy-idx-2"],
            check=True, capture_output=True,
        )
        # 3. A window NAMED "00000002" (bare all-digit name) — lands at a higher free index.
        _subproc.run(
            ["tmux", "new-window", "-t", sess, "-n", "00000002"],
            check=True, capture_output=True,
        )

        # --- BUG-PROOF (non-vacuity): tmux parses "00000002" as INDEX 2 → the DECOY ---
        raw = _disp(f"{sess}:00000002")
        assert raw == "decoy-idx-2", (
            f"BUG-REPRO FAILED on this tmux: target '{sess}:00000002' resolved to "
            f"window_name={raw!r}, expected 'decoy-idx-2' (the window at INDEX 2). "
            f"If it returned '00000002', this tmux name-matched instead of index-parsing "
            f"the all-digit target — the decoy did not reproduce here; do NOT silently pass."
        )

        # --- FIX-PROOF: the helper-derived names resolve to THEIR OWN windows ---
        cw = _crewmate_window_name("00000002-1111-1111-1111-111111111111")
        assert cw == "crewmate-00000002", f"_crewmate_window_name drifted: {cw!r}"
        _subproc.run(
            ["tmux", "new-window", "-t", sess, "-n", cw],
            check=True, capture_output=True,
        )
        got_cw = _disp(f"{sess}:{cw}")
        assert got_cw == cw, (
            f"FIX-PROOF FAILED (crewmate): target '{sess}:{cw}' resolved to {got_cw!r}, "
            f"expected {cw!r} (letter-prefixed name must resolve to its own window, never "
            f"an index)"
        )

        ew = _errand_window_name("00000002-1111-1111-1111-111111111111")
        assert ew == "errand-00000002", f"_errand_window_name drifted: {ew!r}"
        _subproc.run(
            ["tmux", "new-window", "-t", sess, "-n", ew],
            check=True, capture_output=True,
        )
        got_ew = _disp(f"{sess}:{ew}")
        assert got_ew == ew, (
            f"FIX-PROOF FAILED (errand): target '{sess}:{ew}' resolved to {got_ew!r}, "
            f"expected {ew!r} (letter-prefixed name must resolve to its own window, never "
            f"an index)"
        )
    finally:
        # ISOLATION: always tear down the throwaway session — never leak it.
        _subproc.run(["tmux", "kill-session", "-t", sess], capture_output=True)

    print(
        "PASS #52.16: REAL-tmux — bare '00000002' index-misfires to decoy-idx-2 (BUG-PROOF); "
        "'crewmate-00000002' + 'errand-00000002' name-resolve to own windows (FIX-PROOF)"
    )


def main() -> int:
    test_collision_raises_reject_error()
    test_no_collision_for_distinct_name()
    test_revert_prove_spawn_path_reached()
    test_insert_crewmate_persists_name()
    test_killed_crewmate_does_not_block_name_reuse()
    test_invalid_name_raises_reject_error()
    test_valid_name_passes_format_check()
    # #52 Option-A new coverage — crewmate path
    test_spawn_writes_mcp_json_and_brick_wall()
    test_register_before_tmux_ordering()
    test_register_raises_aborts_spawn()
    test_register_called_with_correct_args()
    # #52 MAJOR-1 drift-prevention
    test_dispatch_server_url_default_matches_get_broker()
    # #52 MAJOR-2 errand-path symmetry
    test_errand_spawn_writes_mcp_json_and_brick_wall()
    test_errand_register_called_with_correct_args()
    test_errand_register_before_tmux_ordering()
    test_errand_register_raises_aborts_spawn()
    # #52 re-run#19 — non-mock RegisterResult (digit-leading-UUID bug class)
    test_raw_uuid_hermes_id_rejected_by_real_registerresult()
    test_dispatch_derived_hermes_id_passes_real_registerresult()
    # #52 re-run#20 — channel-wake dev-flag + dialog-dismiss meta-guard (de-vacuified)
    test_launch_flag_and_dismiss_wiring()
    # #52 MAJOR fix — deterministic all-digit window-name tests (de-vacuifier)
    test_window_name_helpers_are_index_safe()
    test_all_digit_crewmate_spawn_produces_index_safe_window()
    # #52 §2c — dismiss returncode-check warning
    test_dismiss_returncode_warning_logged()
    # #52 MAJOR fix — GOLD-STANDARD real-tmux decoy-index resolution
    test_real_tmux_decoy_index_resolution()
    print("\nPASS: all spawn_crewmate_collision tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
