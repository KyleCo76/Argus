"""Session compact — /compact send-keys with #SEND-KEYS tag invariant.

compact_session(agent_id) sends the literal text `#SEND-KEYS <window-name>
/compact` followed by Enter via `tmux send-keys` to the target agent's
tmux window. The #SEND-KEYS tag is REQUIRED (CR-D item 3 invariant) for
Sentinel send-key-watcher coexistence during the multi-week proof window
before Sentinel role-2 (auto-injector) retires.

Audit log payload (per joint schema memo §4):
    {"agent_id": ..., "compact_ts": int,
     "send_keys_tag": "#SEND-KEYS <recipient-window-name>"}
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import time
from dataclasses import dataclass

from artemis.db import get_db
from artemis.lifecycle.close import AuditLogWriter

_log = logging.getLogger(__name__)

_SEND_KEYS_SLEEP_S: float = 0.25
_EXEC_PANE_PREFIX = "artemis-exec-"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class CompactTargetError(Exception):
    """Raised when agent_id cannot be resolved to an active CC pane."""


# ---------------------------------------------------------------------------
# Public result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompactResult:
    agent_id: str
    window_name: str
    send_keys_tag: str  # the full "#SEND-KEYS <window-name>" prefix sent
    compact_ts: int


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------


_SQL_RESOLVE_PANE = (
    "SELECT tmux_session_name FROM claimed_sessions"
    " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1"
)


# ---------------------------------------------------------------------------
# Tmux helpers
# ---------------------------------------------------------------------------


def _send_payload(window_name: str, payload: str) -> int:
    """Send payload text to window via send-keys -l (literal). Returns returncode."""
    r = subprocess.run(
        ["tmux", "send-keys", "-t", window_name, "-l", payload],
        capture_output=True,
    )
    return r.returncode


def _send_enter(window_name: str) -> None:
    """Send Enter keysym to window (no -l — 'Enter' must be tmux keysym)."""
    subprocess.run(
        ["tmux", "send-keys", "-t", window_name, "Enter"],
        capture_output=True,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def compact_session(
    agent_id: str,
    *,
    audit_writer: AuditLogWriter,
) -> CompactResult:
    """Send /compact to agent's CC pane with required #SEND-KEYS tag invariant.

    Resolves agent_id → CC window name via claimed_sessions. Sends the
    `#SEND-KEYS <window-name> /compact` payload + Enter to the CC pane.
    Writes session_compacted audit entry unconditionally (signal-fired
    invariant; outcome is the agent's responsibility — recovery decisions
    surfaced, not made).

    Raises CompactTargetError if agent_id is unknown or has no active claim.

    send-keys returncode != 0 (window vanished between resolve and send):
    logged as warning; audit entry still written; Enter NOT sent.

    The #SEND-KEYS tag in the payload is the RECIPIENT window name (not the
    sender). This is the CR-D item 3 invariant for Sentinel coexistence.
    Window name used (not numeric index) per banked feedback_tmux_send_keys_use_window_names.
    """
    db = await get_db()

    pane_row = await db.fetch_one(_SQL_RESOLVE_PANE, (agent_id,))
    if pane_row is None:
        raise CompactTargetError(
            f"compact_session: no active claim for agent_id {agent_id!r}"
        )

    window_name = str(pane_row[0])

    if window_name.startswith(_EXEC_PANE_PREFIX):
        raise CompactTargetError(
            f"compact_session: resolved window {window_name!r} is an exec pane — "
            "compact targets the CC pane only"
        )

    # CR-D item 3 HARD invariant: #SEND-KEYS tag MUST appear at payload start.
    # Tag value is the RECIPIENT window name.
    send_keys_tag = f"#SEND-KEYS {window_name}"
    payload = f"{send_keys_tag} /compact"
    compact_ts = int(time.time())

    rc = _send_payload(window_name, payload)
    if rc != 0:
        _log.warning(
            "compact_session: send-keys returned %d for window %r (agent %r); "
            "window may have vanished — audit entry written regardless",
            rc,
            window_name,
            agent_id,
        )
    else:
        await asyncio.sleep(_SEND_KEYS_SLEEP_S)
        _send_enter(window_name)
        _log.info(
            "compact_session: /compact sent to window %r for agent %r (tag=%r)",
            window_name,
            agent_id,
            send_keys_tag,
        )

    details = json.dumps(
        {
            "agent_id": agent_id,
            "compact_ts": compact_ts,
            "send_keys_tag": send_keys_tag,
        },
        sort_keys=True,
    )
    await audit_writer.write(
        source="core",
        agent_id=agent_id,
        event_type="session_compacted",
        details=details,
    )

    return CompactResult(
        agent_id=agent_id,
        window_name=window_name,
        send_keys_tag=send_keys_tag,
        compact_ts=compact_ts,
    )
