"""Tests for scheduler.py — P-W3 deliverable.

Uses in-memory sqlite with 0012 schema. No real sleeps — dequeue driven with explicit now_epoch.
"""
from __future__ import annotations

import sqlite3
import time

import pytest

from plugins.hermes.scheduler import (
    cancel_schedule,
    dequeue_and_deliver,
    schedule_message,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE scheduled_messages (
    schedule_id      TEXT PRIMARY KEY,
    sender           TEXT,
    recipient        TEXT,
    message          TEXT,
    fires_at_epoch   INTEGER,
    created_at       INTEGER,
    status           TEXT,
    CHECK (status IN ('pending', 'fired', 'cancelled'))
);
CREATE INDEX idx_scheduled_messages_fires_at
    ON scheduled_messages(fires_at_epoch)
    WHERE status = 'pending';
"""


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(_SCHEMA_SQL)
    conn.commit()
    return conn


def _row(conn: sqlite3.Connection, schedule_id: str) -> dict | None:
    row = conn.execute(
        "SELECT schedule_id, sender, recipient, message, fires_at_epoch, status"
        " FROM scheduled_messages WHERE schedule_id=?",
        (schedule_id,),
    ).fetchone()
    if row is None:
        return None
    keys = ["schedule_id", "sender", "recipient", "message", "fires_at_epoch", "status"]
    return dict(zip(keys, row))


async def _noop_send(recipient: str, content: str, *, sender: str) -> None:
    pass


# ---------------------------------------------------------------------------
# schedule_message
# ---------------------------------------------------------------------------


def test_schedule_message_persists_pending_row() -> None:
    """schedule_message inserts a pending row with correct fields."""
    conn = _make_conn()
    sid = schedule_message(conn, "sentinel", "#ceo", "hello", 9999999)

    assert isinstance(sid, str) and len(sid) == 36  # uuid4
    row = _row(conn, sid)
    assert row is not None
    assert row["status"] == "pending"
    assert row["sender"] == "sentinel"
    assert row["recipient"] == "#ceo"
    assert row["message"] == "hello"
    assert row["fires_at_epoch"] == 9999999


def test_schedule_message_emits_requested_and_succeeded() -> None:
    """schedule_message emits artemis.schedule.requested then .succeeded."""
    conn = _make_conn()
    emitted: list[tuple[str, dict]] = []
    schedule_message(conn, "s", "r", "m", 100, emit=lambda e, d: emitted.append((e, d)))

    names = [e[0] for e in emitted]
    assert names == ["artemis.schedule.requested", "artemis.schedule.succeeded"]


# ---------------------------------------------------------------------------
# cancel_schedule
# ---------------------------------------------------------------------------


def test_cancel_pending_returns_true() -> None:
    conn = _make_conn()
    sid = schedule_message(conn, "s", "r", "m", 100)
    assert cancel_schedule(conn, sid) is True
    assert _row(conn, sid)["status"] == "cancelled"


def test_cancel_already_fired_returns_false() -> None:
    """Cannot cancel a non-pending row."""
    conn = _make_conn()
    sid = schedule_message(conn, "s", "r", "m", 100)
    # Manually mark fired
    conn.execute("UPDATE scheduled_messages SET status='fired' WHERE schedule_id=?", (sid,))
    conn.commit()
    assert cancel_schedule(conn, sid) is False


def test_cancel_unknown_returns_false() -> None:
    conn = _make_conn()
    assert cancel_schedule(conn, "no-such-id") is False


def test_cancel_emits_cancelled() -> None:
    conn = _make_conn()
    sid = schedule_message(conn, "s", "r", "m", 100)
    emitted: list[str] = []
    cancel_schedule(conn, sid, emit=lambda e, d: emitted.append(e))
    assert "artemis.schedule.cancelled" in emitted


@pytest.mark.asyncio
async def test_cancelled_row_not_delivered() -> None:
    """A cancelled row is never delivered by dequeue_and_deliver."""
    conn = _make_conn()
    sid = schedule_message(conn, "s", "r", "m", 50)
    cancel_schedule(conn, sid)

    calls: list = []

    async def capturing_send(recipient: str, content: str, *, sender: str) -> None:
        calls.append((sender, recipient, content))

    delivered = await dequeue_and_deliver(conn, 9999, capturing_send)
    assert sid not in delivered
    assert calls == []


# ---------------------------------------------------------------------------
# dequeue_and_deliver
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dequeue_delivers_due_row() -> None:
    """Row with fires_at_epoch <= now_epoch is delivered and transitions to 'fired'."""
    conn = _make_conn()
    now = int(time.time())
    sid = schedule_message(conn, "sentinel", "direct-agent-aa", "wake up", now - 10)

    calls: list[tuple[str, str, str]] = []

    async def capturing_send(recipient: str, content: str, *, sender: str) -> None:
        calls.append((sender, recipient, content))

    delivered = await dequeue_and_deliver(conn, now, capturing_send)

    assert sid in delivered
    assert _row(conn, sid)["status"] == "fired"
    assert calls == [("sentinel", "direct-agent-aa", "wake up")]


@pytest.mark.asyncio
async def test_dequeue_skips_future_row() -> None:
    """Row with fires_at_epoch > now_epoch is NOT delivered."""
    conn = _make_conn()
    now = int(time.time())
    sid = schedule_message(conn, "s", "r", "m", now + 9999)

    delivered = await dequeue_and_deliver(conn, now, _noop_send)

    assert sid not in delivered
    assert _row(conn, sid)["status"] == "pending"


@pytest.mark.asyncio
async def test_dequeue_one_shot_no_double_fire() -> None:
    """REVERT-PROVE: a fired row is NOT re-delivered on a second dequeue_and_deliver call."""
    conn = _make_conn()
    now = int(time.time())
    sid = schedule_message(conn, "s", "r", "m", now - 5)

    calls: list = []

    async def capturing_send(recipient: str, content: str, *, sender: str) -> None:
        calls.append(1)

    # First dequeue: delivers
    delivered1 = await dequeue_and_deliver(conn, now, capturing_send)
    assert sid in delivered1
    assert _row(conn, sid)["status"] == "fired"
    assert len(calls) == 1

    # Second dequeue: MUST NOT re-deliver (one-shot invariant)
    delivered2 = await dequeue_and_deliver(conn, now + 100, capturing_send)
    assert sid not in delivered2
    assert len(calls) == 1, "fired row must not be delivered again"


@pytest.mark.asyncio
async def test_dequeue_pastdue_fires_immediately() -> None:
    """Past-due row (fires_at_epoch < now) fires immediately on catch-up dequeue."""
    conn = _make_conn()
    old_epoch = int(time.time()) - 3600  # 1 hour ago
    sid = schedule_message(conn, "lethe", "r", "catch-up msg", old_epoch)

    calls: list = []

    async def capturing_send(recipient: str, content: str, *, sender: str) -> None:
        calls.append(content)

    delivered = await dequeue_and_deliver(conn, int(time.time()), capturing_send)

    assert sid in delivered
    assert calls == ["catch-up msg"]
    assert _row(conn, sid)["status"] == "fired"


@pytest.mark.asyncio
async def test_dequeue_emits_fired_event() -> None:
    """dequeue_and_deliver emits artemis.schedule.fired for each delivered row."""
    conn = _make_conn()
    now = int(time.time())
    schedule_message(conn, "s", "r", "m", now - 1)

    emitted: list[str] = []
    await dequeue_and_deliver(
        conn, now, _noop_send, emit=lambda e, _d: emitted.append(e)
    )

    assert "artemis.schedule.fired" in emitted


@pytest.mark.asyncio
async def test_dequeue_delivers_correct_fields() -> None:
    """dequeue_and_deliver calls internal_send_fn with (recipient, message, sender=sender)."""
    conn = _make_conn()
    now = int(time.time())
    schedule_message(conn, "budget", "#leaderboard", "summary", now - 1)

    calls: list[dict] = []

    async def capturing_send(recipient: str, content: str, *, sender: str) -> None:
        calls.append({"sender": sender, "recipient": recipient, "content": content})

    await dequeue_and_deliver(conn, now, capturing_send)

    assert len(calls) == 1
    assert calls[0] == {
        "sender": "budget",
        "recipient": "#leaderboard",
        "content": "summary",
    }
