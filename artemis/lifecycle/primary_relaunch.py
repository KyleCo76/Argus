"""Primary same-pane self-relaunch routine (Phase 8 Track B).

Implements the 8-step sequence invoked when the primary CC calls
``artemis_relaunch()``.  Track A's ``artemis_relaunch`` MCP tool calls
``primary_self_relaunch`` for the primary-self case; Track A mocks this
module in its own tests.  DO NOT register an MCP tool here.

The defensive double ``C-c C-u`` guard at steps 3+4 is LOAD-BEARING:
if a Hermes message arrives between the initial interrupt (step 3) and
the relaunch send (step 5), it is prepended to the launch command string,
causing a silent forever-hang.  The second guard (step 4) re-clears the
input line immediately before step 5.

State surviving relaunch (preserved via --resume + Hermes inbox persistence):
  launch_command, session_id, conversation, Hermes inbox,
  scheduled_messages, crew memberships, primary status.

``#ceo`` gap-window informational response — integration wire-point:
  Handled by ``artemis.plugin.hermes_name_resolver._get_primary_id() → None``
  (module lines 305-307).  When the primary CC exits and before the new CC
  registers, ``_get_primary_id()`` returns None, causing ``resolve_address``
  to return ``{"informational": "primary not registered, relaunch in progress"}``.
  No additional flag check is needed in the resolver.  The module-level
  ``_relaunch_sessions`` set is exposed via ``is_relaunch_in_progress()`` for
  callers that need to distinguish a planned relaunch from an unregistered primary.

Track A imports (keep stable):
  primary_self_relaunch, RelaunchResult,
  PRIMARY_RELAUNCH_TIMEOUT_SEC, PRIMARY_RELAUNCH_MAX_RETRIES
"""
from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

PRIMARY_RELAUNCH_TIMEOUT_SEC: Final[int] = 60
PRIMARY_RELAUNCH_MAX_RETRIES: Final[int] = 2

_log = logging.getLogger(__name__)
_POLL_INTERVAL: float = 0.25

# Module-level in-relaunch registry — set during step 6, cleared on exit.
_relaunch_sessions: set[str] = set()


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class RelaunchResult:
    success: bool
    retries_used: int
    elapsed_sec: float
    critical_alert: bool  # True iff all retries exhausted


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def is_relaunch_in_progress(session_id: str) -> bool:
    """Return True if session_id has an active primary self-relaunch in progress.

    Wire-point for callers distinguishing a planned relaunch gap from a
    permanently unregistered primary.  The ``#ceo`` gap-window informational
    response is handled independently by ``hermes_name_resolver._get_primary_id()
    → None`` (no coupling to this flag is required there).
    """
    return session_id in _relaunch_sessions


# ---------------------------------------------------------------------------
# Tmux send-keys implementation
# ---------------------------------------------------------------------------


def _make_real_send_keys(pane_target: str) -> Callable[..., None]:
    """Return a send-keys callable bound to pane_target for real tmux use.

    Call semantics (mirrors the mock-injectable interface):
      _send("C-c C-u")           → tmux send-keys -t <pane> C-c C-u
      _send("<text>", "Enter")   → tmux send-keys -t <pane> -l <text>
                                   tmux send-keys -t <pane> Enter
    """

    def _send(*args: str) -> None:
        if len(args) == 2 and args[1] == "Enter":
            subprocess.run(
                ["tmux", "send-keys", "-t", pane_target, "-l", args[0]],
                capture_output=True,
            )
            subprocess.run(
                ["tmux", "send-keys", "-t", pane_target, "Enter"],
                capture_output=True,
            )
        else:
            # Space-separated tmux key names (e.g. "C-c C-u" → two keys).
            subprocess.run(
                ["tmux", "send-keys", "-t", pane_target, *args[0].split()],
                capture_output=True,
            )

    return _send


# ---------------------------------------------------------------------------
# Wait helper
# ---------------------------------------------------------------------------


async def _wait_for_reregister(
    provider: Callable[[], str | None],
    timeout_sec: int,
) -> str | None:
    """Poll provider until it returns a non-None value or timeout expires.

    Returns the new primary session_id on success, None on timeout.
    Phase 2 respawn-eligibility: the new CC auto-claims primary on --resume
    without a fresh token; ``provider`` reflects this re-registration.
    """
    deadline = asyncio.get_event_loop().time() + timeout_sec
    while True:
        result = provider()
        if result is not None:
            return result
        if asyncio.get_event_loop().time() >= deadline:
            return None
        await asyncio.sleep(_POLL_INTERVAL)


# ---------------------------------------------------------------------------
# Critical-alert audit
# ---------------------------------------------------------------------------


async def _write_critical_audit(
    session_id: str,
    retries: int,
    elapsed: float,
    audit_writer: object | None,
) -> None:
    details = json.dumps(
        {
            "elapsed_sec": round(elapsed, 2),
            "event": "primary_relaunch_critical_alert",
            "retries_used": retries,
            "session_id": session_id,
        },
        sort_keys=True,
    )
    if audit_writer is None:
        try:
            from artemis.db import get_db  # noqa: PLC0415

            db = await get_db()
            await db.execute(
                "INSERT INTO audit_log"
                " (ts, source, agent_id, plugin_id, event_type, details)"
                " VALUES (?, ?, ?, NULL, ?, ?)",
                (
                    int(time.time()),
                    "core",
                    session_id,
                    "primary_relaunch_critical_alert",
                    details,
                ),
            )
        except Exception:
            _log.exception(
                "primary_self_relaunch: failed to write critical audit row for session_id=%s",
                session_id,
            )
    else:
        await audit_writer.write(  # type: ignore[union-attr]
            source="core",
            agent_id=session_id,
            event_type="primary_relaunch_critical_alert",
            details=details,
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def primary_self_relaunch(
    session_id: str,
    *,
    launch_command: str,
    pane_target: str,
    primary_session_id_provider: Callable[[], str | None],
    tmux_send_keys: Callable[..., None] | None = None,  # injectable for tests
    audit_writer: object | None = None,  # AuditLogWriter-compatible; injectable for tests
) -> RelaunchResult:
    """8-step primary same-pane self-relaunch.

    Step 1: Track-A precondition — primary called artemis_relaunch();
            Track A invokes this function.
    Step 2: launch_command + session_id passed as arguments.
    Step 3: tmux send-keys -t <pane> C-c C-u (interrupt + clear input line).
    Step 4: DEFENSIVE SECOND C-c C-u immediately before step 5.
            LOAD-BEARING: if a Hermes message arrived between step 3 and
            step 5, this re-clears the input line.  Omission = silent
            forever-hang (message prepended to launch command string).
    Step 5: tmux send-keys -t <pane> '<launch_command> --resume <session_id>' Enter.
    Step 6: Mark primary in-relaunch (adds to _relaunch_sessions set).
    Step 7: Poll primary_session_id_provider() up to PRIMARY_RELAUNCH_TIMEOUT_SEC
            for a re-bound primary session id.
    Step 8: Re-register succeeded → RelaunchResult(success=True).
            Timeout → retry steps 3-5 up to PRIMARY_RELAUNCH_MAX_RETRIES.
            All retries exhausted → CRITICAL ALERT + manual recovery flag.
    """
    start = asyncio.get_event_loop().time()
    _send = (
        tmux_send_keys if tmux_send_keys is not None else _make_real_send_keys(pane_target)
    )

    # Step 6: mark in-relaunch before initiating the first send-keys sequence.
    _relaunch_sessions.add(session_id)

    retries = 0
    try:
        while True:
            # Step 3: interrupt current input + clear input line.
            _send("C-c C-u")
            # Step 4: DEFENSIVE SECOND C-c C-u (LOAD-BEARING).
            # Re-clears the input line in case a Hermes message was injected
            # between step 3 and step 5.  Removing either C-c C-u guard causes
            # a silent forever-hang on Hermes message arrival during exit.
            _send("C-c C-u")
            # Step 5: send the actual relaunch command.
            _send(f"{launch_command} --resume {session_id}", "Enter")

            # Step 7: wait for new CC to re-register as primary.
            # Phase 2 respawn-eligibility: --resume auto-restores primary status;
            # no fresh bootstrap token is required.
            new_id = await _wait_for_reregister(
                primary_session_id_provider, PRIMARY_RELAUNCH_TIMEOUT_SEC
            )

            if new_id is not None:
                # Step 8: SUCCESS.
                elapsed = asyncio.get_event_loop().time() - start
                _log.info(
                    "primary_self_relaunch: SUCCESS session_id=%s new_primary_id=%s "
                    "retries_used=%d elapsed=%.2fs",
                    session_id,
                    new_id,
                    retries,
                    elapsed,
                )
                return RelaunchResult(
                    success=True,
                    retries_used=retries,
                    elapsed_sec=elapsed,
                    critical_alert=False,
                )

            # Timeout — increment retry counter.
            retries += 1
            if retries > PRIMARY_RELAUNCH_MAX_RETRIES:
                # Step 8: all retries exhausted → CRITICAL ALERT.
                elapsed = asyncio.get_event_loop().time() - start
                _log.critical(
                    "primary_self_relaunch: ALL RETRIES EXHAUSTED for session_id=%s; "
                    "retries_used=%d elapsed=%.2fs; MANUAL RECOVERY REQUIRED; "
                    "Argus continues monitoring/routing without a registered primary",
                    session_id,
                    retries,
                    elapsed,
                )
                await _write_critical_audit(session_id, retries, elapsed, audit_writer)
                return RelaunchResult(
                    success=False,
                    retries_used=retries,
                    elapsed_sec=elapsed,
                    critical_alert=True,
                )

            _log.warning(
                "primary_self_relaunch: timeout on attempt; retry %d/%d for session_id=%s",
                retries,
                PRIMARY_RELAUNCH_MAX_RETRIES,
                session_id,
            )
    finally:
        _relaunch_sessions.discard(session_id)
