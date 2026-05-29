"""Phase 8 Track B: primary_self_relaunch tests.

Tests:
  T_DEFENSIVE_GUARD   (LOAD-BEARING, NON-VACUOUS): exact 3-call tmux sequence
  T_TIMEOUT_RETRY     provider returns None → retry fires; all retries → critical_alert
  T_CRITICAL_ALERT    MAX_RETRIES exhausted → critical alert log + audit call
  T_AUTO_RESTORE_NO_TOKEN  success with --resume; no token-fetch invoked
  T_CEO_GAP_INFORMATIONAL  in-relaunch flag + #ceo wire-point documentation

NON-VACUITY PROOF (T_DEFENSIVE_GUARD):
  Step A — assert-in-place:
    Implementation has two _send("C-c C-u") calls.
    send_calls == [("C-c C-u",), ("C-c C-u",), ("<cmd> --resume <id>", "Enter")] → PASS

  Step B — remove one C-c C-u:
    If EITHER _send("C-c C-u") is removed, send_calls becomes a 2-element list.
    The == assertion fails because the expected list has 3 elements.  FAIL confirmed.

  Step C — restore:
    Restoring both _send("C-c C-u") calls → PASS.

Run: .venv/bin/python argus/lifecycle/primary_relaunch_test.py
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys

# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------


def _run(coro: object) -> None:
    asyncio.run(coro)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# T_DEFENSIVE_GUARD (LOAD-BEARING, NON-VACUOUS)
# ---------------------------------------------------------------------------


async def _t_defensive_guard() -> None:
    """Verify the exact 3-call tmux sequence: C-c C-u, C-c C-u, <launch> Enter.

    Non-vacuity: removing either C-c C-u send from the implementation turns
    the 3-element send_calls into a 2-element list, failing the == assertion.
    """
    import artemis.lifecycle.primary_relaunch as m

    send_calls: list[tuple[str, ...]] = []

    def mock_send(*args: str) -> None:
        send_calls.append(args)

    def provider() -> str | None:
        return "new-sess-abc"  # return immediately — no wait needed

    result = await m.primary_self_relaunch(
        "sess-orig",
        launch_command="claude --mcp-config /x",
        pane_target="claude:primary",
        primary_session_id_provider=provider,
        tmux_send_keys=mock_send,
    )

    assert result.success, f"FAIL T_DEFENSIVE_GUARD: expected success, got {result}"
    assert result.retries_used == 0, (
        f"FAIL T_DEFENSIVE_GUARD: expected retries_used=0, got {result.retries_used}"
    )
    assert result.critical_alert is False, "FAIL T_DEFENSIVE_GUARD: unexpected critical_alert"

    expected = [
        ("C-c C-u",),
        ("C-c C-u",),
        ("claude --mcp-config /x --resume sess-orig", "Enter"),
    ]
    assert send_calls == expected, (
        f"FAIL T_DEFENSIVE_GUARD: send_calls mismatch\n"
        f"  expected: {expected}\n"
        f"  got:      {send_calls}"
    )
    print("PASS T_DEFENSIVE_GUARD: exact 3-call sequence confirmed")
    print("  NON-VACUITY: removing either C-c C-u reduces list to 2 elements → assertion fails")


# ---------------------------------------------------------------------------
# T_TIMEOUT_RETRY
# ---------------------------------------------------------------------------


async def _t_timeout_retry() -> None:
    """Provider always returns None → retry fires; all MAX_RETRIES exhaust → critical_alert.

    NON-VACUITY PROOF (guard fix, LC-T32-style 3-step):
      Step A — fix in place (`> MAX_RETRIES`):
        3 cycles × 3 sends = 9 total; retries_used=3; critical_alert=True. PASS.

      Step B — revert guard to `>= MAX_RETRIES`:
        2 total cycles (initial + 1 retry) → 6 sends ≠ 9.
        `assert len(send_calls) == 9` FAILS (would be 6). FAIL confirmed.

      Step C — restore (`> MAX_RETRIES`):
        9 sends; PASS.

    Note: `retries` variable counts ALL failed loop iterations including the initial attempt.
    With MAX_RETRIES=2, the fixed guard (`>`) allows 3 iterations before CRITICAL, giving
    retries_used=3 (initial-fail + retry1-fail + retry2-fail). Plan L897 "retry up to 2" =
    3 total cycles; the constant PRIMARY_RELAUNCH_MAX_RETRIES=2 is UNCHANGED.
    """
    import artemis.lifecycle.primary_relaunch as m

    send_calls: list[tuple[str, ...]] = []

    def mock_send(*args: str) -> None:
        send_calls.append(args)

    def provider() -> str | None:
        return None  # never registers

    # Patch timeout to 0 (immediate) and max_retries=2 for speed.
    orig_timeout = m.PRIMARY_RELAUNCH_TIMEOUT_SEC
    orig_max = m.PRIMARY_RELAUNCH_MAX_RETRIES
    orig_poll = m._POLL_INTERVAL
    m.PRIMARY_RELAUNCH_TIMEOUT_SEC = 0  # type: ignore[misc]
    m.PRIMARY_RELAUNCH_MAX_RETRIES = 2  # type: ignore[misc]
    m._POLL_INTERVAL = 0.0

    try:
        result = await m.primary_self_relaunch(
            "sess-timeout",
            launch_command="claude",
            pane_target="claude:primary",
            primary_session_id_provider=provider,
            tmux_send_keys=mock_send,
            audit_writer=_NullAuditWriter(),
        )
    finally:
        m.PRIMARY_RELAUNCH_TIMEOUT_SEC = orig_timeout  # type: ignore[misc]
        m.PRIMARY_RELAUNCH_MAX_RETRIES = orig_max  # type: ignore[misc]
        m._POLL_INTERVAL = orig_poll

    assert not result.success, "FAIL T_TIMEOUT_RETRY: expected success=False"
    assert result.critical_alert, "FAIL T_TIMEOUT_RETRY: expected critical_alert=True"
    # retries counts all failed iterations (initial-fail=1, retry1-fail=2, retry2-fail=3)
    assert result.retries_used == 3, (
        f"FAIL T_TIMEOUT_RETRY: expected retries_used=3, got {result.retries_used}"
    )
    # 3 cycles × 3 sends each = 9 total send_keys calls
    assert len(send_calls) == 9, (
        f"FAIL T_TIMEOUT_RETRY: expected 9 sends (3 cycles × 3), got {len(send_calls)}"
    )
    # Each cycle has the same C-c C-u, C-c C-u, launch pattern
    for attempt in range(3):
        base = attempt * 3
        assert send_calls[base] == ("C-c C-u",), (
            f"FAIL T_TIMEOUT_RETRY: attempt {attempt} send[0] wrong: {send_calls[base]}"
        )
        assert send_calls[base + 1] == ("C-c C-u",), (
            f"FAIL T_TIMEOUT_RETRY: attempt {attempt} send[1] wrong: {send_calls[base + 1]}"
        )
        assert send_calls[base + 2] == ("claude --resume sess-timeout", "Enter"), (
            f"FAIL T_TIMEOUT_RETRY: attempt {attempt} send[2] wrong: {send_calls[base + 2]}"
        )
    print("PASS T_TIMEOUT_RETRY: 3 cycles × 3 sends = 9; retries_used=3; critical_alert=True")


# ---------------------------------------------------------------------------
# T_CRITICAL_ALERT
# ---------------------------------------------------------------------------


class _CapturingAuditWriter:
    """Records audit.write() calls for assertion."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def write(
        self, *, source: str, agent_id: str, event_type: str, details: str
    ) -> None:
        self.calls.append(
            {"source": source, "agent_id": agent_id, "event_type": event_type, "details": details}
        )


class _NullAuditWriter:
    """Silently discards audit writes (used in tests that don't inspect audit)."""

    async def write(
        self, *, source: str, agent_id: str, event_type: str, details: str
    ) -> None:
        pass


async def _t_critical_alert() -> None:
    """All retries exhausted → critical alert log + audit row with correct payload."""
    import artemis.lifecycle.primary_relaunch as m

    writer = _CapturingAuditWriter()

    orig_timeout = m.PRIMARY_RELAUNCH_TIMEOUT_SEC
    orig_max = m.PRIMARY_RELAUNCH_MAX_RETRIES
    orig_poll = m._POLL_INTERVAL
    m.PRIMARY_RELAUNCH_TIMEOUT_SEC = 0  # type: ignore[misc]
    m.PRIMARY_RELAUNCH_MAX_RETRIES = 2  # type: ignore[misc]
    m._POLL_INTERVAL = 0.0

    try:
        result = await m.primary_self_relaunch(
            "sess-crit",
            launch_command="claude",
            pane_target="claude:primary",
            primary_session_id_provider=lambda: None,
            tmux_send_keys=lambda *a: None,
            audit_writer=writer,
        )
    finally:
        m.PRIMARY_RELAUNCH_TIMEOUT_SEC = orig_timeout  # type: ignore[misc]
        m.PRIMARY_RELAUNCH_MAX_RETRIES = orig_max  # type: ignore[misc]
        m._POLL_INTERVAL = orig_poll

    assert result.critical_alert, "FAIL T_CRITICAL_ALERT: expected critical_alert=True"
    assert len(writer.calls) == 1, (
        f"FAIL T_CRITICAL_ALERT: expected 1 audit call, got {len(writer.calls)}"
    )
    call = writer.calls[0]
    assert call["source"] == "core", f"FAIL T_CRITICAL_ALERT: source={call['source']!r}"
    assert call["agent_id"] == "sess-crit", "FAIL T_CRITICAL_ALERT: agent_id mismatch"
    assert call["event_type"] == "primary_relaunch_critical_alert", (
        f"FAIL T_CRITICAL_ALERT: event_type={call['event_type']!r}"
    )
    details = json.loads(call["details"])
    assert details["session_id"] == "sess-crit"
    assert details["retries_used"] == 3  # 3 failed iterations (initial + 2 retries) before CRITICAL
    assert details["event"] == "primary_relaunch_critical_alert"
    print("PASS T_CRITICAL_ALERT: audit row written with correct payload on retry exhaustion")


# ---------------------------------------------------------------------------
# T_AUTO_RESTORE_NO_TOKEN
# ---------------------------------------------------------------------------


async def _t_auto_restore_no_token() -> None:
    """--resume restores primary status; no fresh-token request invoked.

    Phase 2 respawn-eligibility: the new CC auto-claims primary on --resume
    without a fresh bootstrap token.  Verified by:
      (a) result.success=True (relaunch completed)
      (b) the launch command sent to tmux contains '--resume' (not a token arg)
      (c) no token-fetch function was called within primary_self_relaunch
          (the function only calls tmux_send_keys + primary_session_id_provider)
    """
    import artemis.lifecycle.primary_relaunch as m

    sent: list[tuple[str, ...]] = []

    result = await m.primary_self_relaunch(
        "sess-resume",
        launch_command="claude --mcp-config /cfg.json",
        pane_target="claude:primary",
        primary_session_id_provider=lambda: "sess-resume-new",
        tmux_send_keys=lambda *a: sent.append(a),
    )

    assert result.success, "FAIL T_AUTO_RESTORE_NO_TOKEN: expected success"
    # The relaunch send must contain --resume, not any token arg.
    launch_sends = [s for s in sent if len(s) == 2 and s[1] == "Enter"]
    assert len(launch_sends) == 1, (
        f"FAIL T_AUTO_RESTORE_NO_TOKEN: expected 1 launch send, got {launch_sends}"
    )
    launch_line = launch_sends[0][0]
    assert "--resume sess-resume" in launch_line, (
        f"FAIL T_AUTO_RESTORE_NO_TOKEN: '--resume' not in launch line: {launch_line!r}"
    )
    assert "token" not in launch_line.lower(), (
        f"FAIL T_AUTO_RESTORE_NO_TOKEN: unexpected 'token' in launch line: {launch_line!r}"
    )
    print("PASS T_AUTO_RESTORE_NO_TOKEN: --resume in launch send; no token arg present")


# ---------------------------------------------------------------------------
# T_CEO_GAP_INFORMATIONAL
# ---------------------------------------------------------------------------


async def _t_ceo_gap_informational() -> None:
    """in-relaunch flag set during gap; #ceo resolver returns informational when primary absent.

    Wire-point documentation:
      The ``#ceo`` informational response is implemented in
      ``artemis.plugin.hermes_name_resolver._resolve_non_self`` (the ``addr == "ceo"``
      branch, lines 294-307).  When ``_get_primary_id(sessions_conn)`` returns None
      (because no active row has ``is_primary=1``), the resolver returns:
        ``{"informational": "primary not registered, relaunch in progress"}``
      This is the gap-window behavior.  No coupling to ``_relaunch_sessions`` is
      needed in the resolver; the flag here serves callers that need programmatic
      relaunch-vs-unregistered distinction.
    """
    import artemis.lifecycle.primary_relaunch as m
    from artemis.plugin.hermes_name_resolver import resolve_address

    # Part 1: verify in-relaunch flag is True when provider is polled.
    flag_during_gap: list[bool] = []

    def provider() -> str | None:
        flag_during_gap.append(m.is_relaunch_in_progress("sess-gap"))
        return "sess-gap-new"

    result = await m.primary_self_relaunch(
        "sess-gap",
        launch_command="claude",
        pane_target="claude:primary",
        primary_session_id_provider=provider,
        tmux_send_keys=lambda *a: None,
    )

    assert result.success
    assert flag_during_gap, "FAIL T_CEO_GAP_INFORMATIONAL: provider never called"
    assert flag_during_gap[0], (
        "FAIL T_CEO_GAP_INFORMATIONAL: in-relaunch flag not set when provider was polled"
    )
    # After return, flag must be cleared.
    assert not m.is_relaunch_in_progress("sess-gap"), (
        "FAIL T_CEO_GAP_INFORMATIONAL: flag not cleared after return"
    )

    # Part 2: verify hermes_name_resolver returns informational when no primary registered.
    # Use an in-memory sqlite3 with a sessions table that has no active primary row.
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE sessions"
        " (agent_id TEXT, is_primary INTEGER NOT NULL DEFAULT 0,"
        "  status TEXT NOT NULL DEFAULT 'active', role TEXT)"
    )
    # No rows → _get_primary_id returns None → informational dict returned.
    informational = resolve_address(
        hermes_conn=conn,
        sessions_conn=conn,
        wf_conn=None,
        caller_id="tl-worker-1",
        address="#ceo",
    )
    conn.close()

    assert isinstance(informational, dict), (
        f"FAIL T_CEO_GAP_INFORMATIONAL: expected dict, got {type(informational)}: {informational}"
    )
    assert "informational" in informational, (
        f"FAIL T_CEO_GAP_INFORMATIONAL: 'informational' key missing from {informational}"
    )
    assert "relaunch" in informational["informational"].lower(), (
        f"FAIL T_CEO_GAP_INFORMATIONAL: expected 'relaunch' in message: {informational}"
    )

    print("PASS T_CEO_GAP_INFORMATIONAL: flag set during gap; #ceo → informational when no primary")
    print(
        "  WIRE-POINT: hermes_name_resolver._resolve_non_self addr=='ceo'"
        " → _get_primary_id() None"
    )


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def _run_all() -> None:
    _run(_t_defensive_guard())
    _run(_t_timeout_retry())
    _run(_t_critical_alert())
    _run(_t_auto_restore_no_token())
    _run(_t_ceo_gap_informational())

    print("\nPASS: all primary_relaunch_test tests (5/5)")


if __name__ == "__main__":
    _run_all()
    sys.exit(0)
