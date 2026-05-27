"""Hermes plugin scheduled-message infra — P-W3 deliverable.

DB-backed one-shot scheduled message delivery on the scheduled_messages table
(migration 0012). No blocking poll-loop — dequeue_and_deliver is a pure function
driven by the caller (Artemis-core timer, artemis.timer.*, when it lands).
"""
from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable

_log = logging.getLogger(__name__)

# Injectable emit seam: emit_fn(event_name, data) -> None.
# Event names from canonical table §2.1 (artemis.schedule.*).
# When None, events are no-op (emit-wiring worker registers actual router callbacks).
EmitCallback = Callable[[str, dict], None]

# Injectable internal-send fn: async (recipient, content, *, sender) -> SendResult.
# In production, a partially-applied artemis_hermes_send_internal with infrastructure bound.
InternalSendFn = Callable[..., Awaitable]


def schedule_message(
    conn: sqlite3.Connection,
    sender: str,
    recipient: str,
    message: str,
    fires_at_epoch: int,
    *,
    emit: EmitCallback | None = None,
) -> str:
    """Persist a scheduled message. Returns schedule_id (uuid4, status='pending').

    Emits artemis.schedule.requested (before insert) + artemis.schedule.succeeded (after commit).
    On DB error raises — caller may emit artemis.schedule.failed if desired.
    """
    schedule_id = str(uuid.uuid4())
    created_at = int(time.time())

    _emit(emit, "artemis.schedule.requested", {
        "schedule_id": schedule_id,
        "sender": sender,
        "recipient": recipient,
        "fires_at_epoch": fires_at_epoch,
    })

    conn.execute(
        "INSERT INTO scheduled_messages"
        " (schedule_id, sender, recipient, message, fires_at_epoch, created_at, status)"
        " VALUES (?, ?, ?, ?, ?, ?, 'pending')",
        (schedule_id, sender, recipient, message, fires_at_epoch, created_at),
    )
    conn.commit()

    _emit(emit, "artemis.schedule.succeeded", {
        "schedule_id": schedule_id,
        "fires_at_epoch": fires_at_epoch,
    })
    return schedule_id


def cancel_schedule(
    conn: sqlite3.Connection,
    schedule_id: str,
    *,
    emit: EmitCallback | None = None,
) -> bool:
    """Cancel a pending scheduled message. Returns True if cancelled, False if not pending."""
    cur = conn.execute(
        "UPDATE scheduled_messages SET status='cancelled'"
        " WHERE schedule_id=? AND status='pending'",
        (schedule_id,),
    )
    conn.commit()
    cancelled = cur.rowcount > 0
    if cancelled:
        _emit(emit, "artemis.schedule.cancelled", {"schedule_id": schedule_id})
    return cancelled


async def dequeue_and_deliver(
    conn: sqlite3.Connection,
    now_epoch: int | float,
    internal_send_fn: InternalSendFn,
    *,
    emit: EmitCallback | None = None,
) -> list[str]:
    """Dequeue due pending rows and deliver via internal_send_fn. Returns delivered schedule_ids.

    ONE-SHOT: delivered rows transition pending→fired and never re-fire (recurring→V4).
    Past-due rows (fires_at_epoch < now) fire immediately (catch-up).
    No blocking poll-loop — caller drives invocation (Artemis-core timer seam).
    """
    rows = conn.execute(
        "SELECT schedule_id, sender, recipient, message, fires_at_epoch"
        " FROM scheduled_messages"
        " WHERE status='pending' AND fires_at_epoch<=?",
        (now_epoch,),
    ).fetchall()

    delivered: list[str] = []
    for schedule_id, sender, recipient, message, fires_at_epoch in rows:
        _emit(emit, "artemis.schedule.fired", {
            "schedule_id": schedule_id,
            "sender": sender,
            "recipient": recipient,
            "fires_at_epoch": fires_at_epoch,
        })
        try:
            await internal_send_fn(recipient, message, sender=sender)
            conn.execute(
                "UPDATE scheduled_messages SET status='fired' WHERE schedule_id=?",
                (schedule_id,),
            )
            conn.commit()
            delivered.append(schedule_id)
        except Exception:
            _log.exception(
                "dequeue_and_deliver: delivery failed for schedule_id=%s", schedule_id
            )
            # Row stays pending — caller may retry on next dequeue cycle.

    return delivered


def _emit(emit: EmitCallback | None, event: str, data: dict) -> None:
    if emit is None:
        _log.debug("emit (no seam): %s %r", event, data)
        return
    try:
        emit(event, data)
    except Exception:
        _log.warning("emit seam raised for event %r", event, exc_info=True)
