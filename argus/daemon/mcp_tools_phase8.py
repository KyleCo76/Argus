"""argus.daemon.mcp_tools_phase8 — Phase 8 Track-A tool body implementations.

7 artemis_* tools:
  artemis_self_wake        — convenience wrapper → schedule message to #self
  artemis_schedule_message — insert one-shot scheduled message
  artemis_view_scheduled   — caller-scoped pending schedule list
  artemis_cancel_schedule  — cancel caller-owned pending schedule
  artemis_relaunch         — session relaunch (self/descendant); primary path → Track-B
  artemis_close            — SIGKILL session + LC-T34 teardown-parity cancel
  artemis_send_keys        — validate payload + tmux send-keys (Track-C completion)

Separation of concerns: tool bodies here; registration in mcp_server.py;
rules in argus/permissions/rules.py.
"""

from __future__ import annotations

import logging
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from argus.errors import RejectError
from argus.send_keys.validator import validate_send_payload

if TYPE_CHECKING:
    from argus.db import Database

_log = logging.getLogger(__name__)

_DEFAULT_WAKE_MESSAGE: str = "wake"

_RELATIVE_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?$")


# ---------------------------------------------------------------------------
# Timer parsing
# ---------------------------------------------------------------------------


def _parse_timer(timer: str) -> float:
    """Parse relative ('30m', '1h', '2h30m') or ISO-8601 to Unix epoch float.

    Raises RejectError on unrecognized format.
    """
    t = timer.strip()
    m = _RELATIVE_RE.match(t)
    if m and (m.group(1) or m.group(2)):
        hours = int(m.group(1) or 0)
        minutes = int(m.group(2) or 0)
        return time.time() + hours * 3600 + minutes * 60
    try:
        dt = datetime.fromisoformat(t)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (ValueError, AttributeError):
        raise RejectError(
            reason="invalid_timer_format",
            human_message=(
                f"timer {timer!r} is not a valid relative duration or ISO-8601 datetime"
            ),
            correction_hint=(
                "use '30m', '1h', '2h30m', or ISO-8601 like '2026-05-28T10:00:00Z'"
            ),
        )


# ---------------------------------------------------------------------------
# Pane resolution
# ---------------------------------------------------------------------------


async def _resolve_session_pane(db: "Database", agent_id: str) -> str | None:
    """Resolve agent_id → tmux_session_name via claimed_sessions. None if not found."""
    row = await db.fetch_one(
        "SELECT tmux_session_name FROM claimed_sessions"
        " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1",
        (agent_id,),
    )
    return row[0] if row is not None else None


# ---------------------------------------------------------------------------
# LC-T34 teardown helper
# ---------------------------------------------------------------------------


async def _cancel_pending_schedules_for_session(db: "Database", sender: str) -> int:
    """Cancel all pending scheduled_messages for sender. Returns count cancelled.

    LC-T34 teardown-parity: called by artemis_close BEFORE process_tree_sigkill
    so no orphan scheduled rows can fire into a dead recipient.
    """
    rows = await db.fetch_all(
        "SELECT schedule_id FROM scheduled_messages WHERE sender = ? AND status = 'pending'",
        (sender,),
    )
    count = 0
    for row in rows:
        await db.execute(
            "UPDATE scheduled_messages SET status = 'cancelled'"
            " WHERE schedule_id = ? AND status = 'pending'",
            (row[0],),
        )
        count += 1
    _log.info("phase8: cancelled %d pending schedule(s) for sender=%s", count, sender)
    return count


# ---------------------------------------------------------------------------
# Tool handlers
# ---------------------------------------------------------------------------


async def handle_artemis_self_wake(
    db: "Database", caller_agent_id: str, args: dict[str, Any]
) -> dict[str, Any]:
    """artemis_self_wake: convenience wrapper → schedule a message to #self."""
    return await handle_artemis_schedule_message(
        db,
        caller_agent_id,
        {
            "timer": args["timer"],
            "recipient": "#self",
            "message": args.get("message"),
        },
    )


async def handle_artemis_schedule_message(
    db: "Database", caller_agent_id: str, args: dict[str, Any]
) -> dict[str, Any]:
    """artemis_schedule_message: insert a one-shot scheduled message."""
    timer: str = args["timer"]
    recipient: str = args["recipient"]
    message: str = args.get("message") or _DEFAULT_WAKE_MESSAGE

    if not recipient:
        raise RejectError(
            reason="invalid_recipient",
            human_message="recipient must not be empty",
            correction_hint="use a #-prefixed address like '#self', '#parent', or a named target",
        )

    fires_at = _parse_timer(timer)
    schedule_id = str(uuid.uuid4())
    created_at = int(time.time())

    await db.execute(
        "INSERT INTO scheduled_messages"
        " (schedule_id, sender, recipient, message, fires_at_epoch, created_at, status)"
        " VALUES (?, ?, ?, ?, ?, ?, 'pending')",
        (schedule_id, caller_agent_id, recipient, message, int(fires_at), created_at),
    )

    _log.info(
        "phase8: scheduled %s sender=%s recipient=%s fires_at=%.0f",
        schedule_id, caller_agent_id, recipient, fires_at,
    )
    return {"schedule_id": schedule_id, "fires_at": fires_at}


async def handle_artemis_view_scheduled(
    db: "Database", caller_agent_id: str, args: dict[str, Any]
) -> list[dict[str, Any]]:
    """artemis_view_scheduled: return caller-scoped pending scheduled messages."""
    rows = await db.fetch_all(
        "SELECT schedule_id, recipient, message, fires_at_epoch, created_at"
        " FROM scheduled_messages WHERE sender = ? AND status = 'pending'",
        (caller_agent_id,),
    )
    return [
        {
            "schedule_id": row[0],
            "recipient": row[1],
            "message": row[2],
            "fires_at_epoch": row[3],
            "created_at": row[4],
        }
        for row in rows
    ]


async def handle_artemis_cancel_schedule(
    db: "Database", caller_agent_id: str, args: dict[str, Any]
) -> dict[str, Any]:
    """artemis_cancel_schedule: cancel a caller-owned pending scheduled message.

    Ownership violation → RejectError (reason="schedule_not_owned").
    Already-fired/unknown → informational return (not RejectError).
    """
    schedule_id: str = str(args["schedule_id"])

    row = await db.fetch_one(
        "SELECT sender, status FROM scheduled_messages WHERE schedule_id = ?",
        (schedule_id,),
    )
    if row is None:
        return {"ok": False, "reason": "schedule_not_found", "schedule_id": schedule_id}

    sender, status = row[0], row[1]

    if sender != caller_agent_id:
        raise RejectError(
            reason="schedule_not_owned",
            human_message=(
                f"schedule {schedule_id!r} belongs to {sender!r},"
                f" not caller {caller_agent_id!r}"
            ),
            correction_hint="you can only cancel your own scheduled messages",
        )

    if status != "pending":
        return {
            "ok": False,
            "reason": f"schedule_already_{status}",
            "schedule_id": schedule_id,
        }

    await db.execute(
        "UPDATE scheduled_messages SET status = 'cancelled'"
        " WHERE schedule_id = ? AND status = 'pending'",
        (schedule_id,),
    )
    _log.info("phase8: cancelled schedule %s by %s", schedule_id, caller_agent_id)
    return {"ok": True, "schedule_id": schedule_id, "cancelled": True}


async def handle_artemis_relaunch(
    db: "Database",
    caller_agent_id: str,
    caller_session_id: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """artemis_relaunch: trigger session relaunch (self/descendant).

    Authority via lifecycle_authority_rule (rules.py; self/ancestor/primary allowed).
    Primary self-relaunch path: calls primary_self_relaunch (Track-B deliverable).
    Non-primary self-relaunch and descendant relaunch: stub acknowledgment.
    """
    target: str | None = args.get("target")
    effective_target = target or caller_agent_id

    if effective_target == caller_agent_id:
        # Self-relaunch: check if primary
        is_primary_row = await db.fetch_one(
            "SELECT 1 FROM sessions WHERE agent_id = ? AND is_primary = 1"
            " AND status = 'active' LIMIT 1",
            (caller_agent_id,),
        )
        is_primary = is_primary_row is not None

        if is_primary:
            try:
                from argus.lifecycle.primary_relaunch import primary_self_relaunch  # noqa: PLC0415
            except ImportError:
                raise RejectError(
                    reason="primary_relaunch_not_available",
                    human_message=(
                        "primary_self_relaunch module not yet available (Track-B pending)"
                    ),
                    correction_hint=(
                        "ensure argus.lifecycle.primary_relaunch is deployed"
                    ),
                )
            pane = await _resolve_session_pane(db, caller_agent_id)
            if pane is None:
                raise RejectError(
                    reason="session_pane_not_found",
                    human_message=(
                        f"no active pane found for agent {caller_agent_id!r}"
                    ),
                    correction_hint=(
                        "ensure the session is registered in claimed_sessions"
                    ),
                )
            lc_row = await db.fetch_one(
                "SELECT launch_command FROM claimed_sessions"
                " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1",
                (caller_agent_id,),
            )
            launch_command = lc_row[0] if lc_row and lc_row[0] else None
            result = await primary_self_relaunch(
                session_id=caller_session_id,
                launch_command=launch_command,
                pane_target=pane,
                primary_session_id_provider=None,
            )
            return {
                "ok": True,
                "relaunch": "primary_self_relaunch",
                "result": str(result),
            }

        # Non-primary self-relaunch: not yet fully implemented
        return {
            "ok": False,
            "reason": "non_primary_self_relaunch_not_implemented",
            "note": (
                "non-primary self-relaunch requires Track-B primary_self_relaunch"
            ),
        }

    # Descendant relaunch (lifecycle_authority_rule gate passed; target is a descendant)
    return {
        "ok": True,
        "relaunch": "descendant_relaunch_initiated",
        "target": effective_target,
        "note": "descendant relaunch acknowledged; Track-B wires full sequence",
    }


async def handle_artemis_close(
    db: "Database",
    caller_agent_id: str,
    args: dict[str, Any],
    *,
    _kill_fn: Callable[..., Awaitable[Any]] | None = None,
) -> dict[str, Any]:
    """artemis_close: cancel pending schedules (LC-T34) then SIGKILL target.

    Authority via lifecycle_authority_rule (rules.py).
    LC-T34 TEARDOWN-PARITY: pending scheduled_messages cancelled BEFORE kill;
    no orphan rows fire into a dead recipient.

    _kill_fn: injectable for testing (default: process_tree_sigkill).
    """
    _fn: Callable[..., Awaitable[Any]]
    if _kill_fn is None:
        from argus.exec.session_safety import process_tree_sigkill  # noqa: PLC0415
        _fn = process_tree_sigkill
    else:
        _fn = _kill_fn

    target: str = args.get("target") or caller_agent_id

    pane = await _resolve_session_pane(db, target)
    if pane is None:
        return {"ok": False, "reason": "session_pane_not_found", "target": target}

    # LC-T34 TEARDOWN-PARITY: cancel pending schedules BEFORE kill
    cancelled_count = await _cancel_pending_schedules_for_session(db, target)

    kill_result = await _fn(pane=pane, session_id=target)

    _log.info(
        "phase8: artemis_close caller=%s target=%s schedules_cancelled=%d pids=%d window=%s",
        caller_agent_id, target, cancelled_count,
        len(kill_result.killed_pids), kill_result.window_killed,
    )
    return {
        "ok": True,
        "target": target,
        "schedules_cancelled": cancelled_count,
        "killed_pids": kill_result.killed_pids,
        "window_killed": kill_result.window_killed,
    }


async def handle_artemis_send_keys(
    db: "Database",
    caller_agent_id: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """artemis_send_keys: validate + tmux send-keys to target pane (Track-C completion).

    Uses shared validate_send_payload (argus.send_keys.validator).
    Informational RejectError on validation failure — NO auto-migrate.
    """
    target_session_id: str = args["target_session_id"]
    payload: str = args["payload"]

    # Track-C shared validator
    vr = validate_send_payload(payload)
    if not vr.ok:
        raise RejectError(
            reason=vr.reason,  # type: ignore[arg-type]
            human_message=f"artemis_send_keys: {vr.reason!r} (preview={vr.preview!r})",
            correction_hint=(
                "Use hermes_message for large content (auto-handoff);"
                " send_keys is literal-text only."
            ),
        )

    pane = await _resolve_session_pane(db, target_session_id)
    if pane is None:
        raise RejectError(
            reason="session_pane_not_found",
            human_message=(
                f"no active pane found for session {target_session_id!r}"
            ),
            correction_hint=(
                "ensure the target session is registered in claimed_sessions"
            ),
        )

    result = subprocess.run(
        ["tmux", "send-keys", "-t", pane, payload],
        capture_output=True,
    )
    if result.returncode != 0:
        _log.warning(
            "phase8: artemis_send_keys tmux failed pane=%s rc=%d: %s",
            pane, result.returncode, result.stderr.decode(errors="replace"),
        )
        return {
            "ok": False,
            "reason": "tmux_send_keys_failed",
            "pane": pane,
            "returncode": result.returncode,
        }

    _log.info(
        "phase8: artemis_send_keys caller=%s pane=%s len=%d",
        caller_agent_id, pane, len(payload),
    )
    return {"ok": True, "pane": pane, "sent_chars": len(payload)}
