"""Argus internal signal-emission helper — V2 Phase II II.6 wave-1.

Argus emits internal signals (stall-detect, plugin-unhealthy, worker-complete,
function-surface-drift, budget-plateau) via the standard Hermes send_message
surface using the `internal:<signal_name>:` content prefix convention (memo
§2.4). The sender identity for these emissions is the Argus plugin process
itself (agent_id=pm-argus for the centralized Argus daemon); send-as-other
identity (§2.5) is NOT used for routine signal-driven messages.

Audit-log integration: each emission writes an audit row with
event_type=argus_internal_signal + signal_name in the payload, so downstream
subscribers can filter cleanly.

Sealed invariants (memo §2.4 + Phase II invariant 4):
  - content prefix: `internal:<signal_name>:<payload>`
    (lower-case signal_name; no spaces in signal_name)
  - sender identity: Argus emits as itself (NO send-as-other for routine signals)
  - audit event_type: `argus_internal_signal`
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from typing import Literal

_log = logging.getLogger(__name__)

SignalName = Literal[
    "session_stalled",
    "plugin_unhealthy",
    "worker_complete",
    "function_surface_drift",
    "budget_plateau",
    # extensible — add new signal names here as wave-2 expands wireup
]


def format_internal_signal_content(signal_name: SignalName, payload: str) -> str:
    """Return the canonical content string `internal:<signal_name>:<payload>`.

    signal_name MUST be lower_snake_case (no spaces); enforced by Literal type.
    payload is application-level data (JSON-string OR plain text).
    """
    return f"internal:{signal_name}:{payload}"


async def emit_internal_signal(
    signal_name: SignalName,
    target: str,
    payload: str,
    *,
    urgency: str = "normal",
    audit_conn: sqlite3.Connection | None = None,
) -> dict:
    """Emit an Argus-internal signal via the Hermes tool surface.

    Calls `plugins.hermes.tool_shim.send_message(target, payload=content,
    message_type='STATUS_REPORT', urgency=urgency)` where `content` is the
    canonical prefix-formatted string. Writes audit row with
    event_type=argus_internal_signal + signal_name.

    Returns the shim's response dict (placeholder envelope at wave-1
    until II.2 wires admin-socket; production behavior arrives with II.2).
    """
    # lazy import: avoids circular dep with plugins.hermes at module load; promote after II.2
    from plugins.hermes.tool_shim import send_message
    content = format_internal_signal_content(signal_name, payload)
    response = await send_message(
        target=target,
        payload=content,
        message_type="STATUS_REPORT",
        urgency=urgency,
        effective_sender=None,  # routine signals are NOT send-as-other (§2.4 invariant)
    )
    if audit_conn is not None:
        _write_audit_row(audit_conn, signal_name, target, content, response)
    return response


def _write_audit_row(
    conn: sqlite3.Connection,
    signal_name: str,
    target: str,
    content: str,
    response: dict,
) -> None:
    """Insert audit row with event_type=argus_internal_signal."""
    details = json.dumps({
        "signal_name": signal_name,
        "target": target,
        "content": content,
        "response_status": response.get("status", "unknown"),
    })
    conn.execute(
        "INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (int(time.time()), "plugin", "pm-argus", "hermes", "argus_internal_signal", details),
    )
    conn.commit()
    _log.debug("audit row written: signal=%s target=%s", signal_name, target)
