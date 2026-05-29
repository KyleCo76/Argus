"""Hermes plugin internal-send primitive — P-W3 deliverable.

artemis_hermes_send_internal: NOT session-facing.
Consumed by Lethe (P9), Sentinel (P4), budget (P5), scheduler (P3-P).
"""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable

from artemis.errors import RejectError
from artemis.plugin.hermes_name_resolver import resolve_address
from plugins.hermes.hermes_client import HermesBrokerClient, SendResult, SendState

_log = logging.getLogger(__name__)

# Injectable failure-seam: invoked when send_state==failed (Artemis send-keys fallback).
# Signature: (sender, recipient_agent_id, content) -> None (fire-and-forget side-effect).
# Defines a clean seam — do NOT reimplement send-keys here; Phase 6 owns that primitive.
FailureCallback = Callable[[str, str, str], None]


async def artemis_hermes_send_internal(
    recipient: str,
    content: str,
    *,
    sender: str,
    broker: HermesBrokerClient,
    hermes_conn: sqlite3.Connection,
    sessions_conn: sqlite3.Connection,
    wf_conn: sqlite3.Connection | None = None,
    on_send_failed: FailureCallback | None = None,
) -> SendResult:
    """Internal message send primitive — NOT session-facing.

    Resolves recipient (#name → agent_id via name-resolver, or raw agent_id pass-through).
    Attributes explicit sender (e.g. "sentinel", "lethe", "budget").
    Echoes Hermes's msg_id — NEVER synthesizes (AGREED §1.3 P-ASSERT).
    On terminal send_state==failed → invokes on_send_failed seam (send-keys fallback).
    """
    if recipient.startswith("#"):
        resolved = resolve_address(hermes_conn, sessions_conn, wf_conn, sender, recipient)
        if isinstance(resolved, dict):
            # #ceo informational gap-window: primary not yet registered
            raise RejectError(
                reason="recipient_unresolvable",
                human_message=f"recipient {recipient!r} unresolvable: {resolved}",
                correction_hint="retry when primary session is registered",
            )
        recipient_agent_id: str = resolved
    else:
        recipient_agent_id = recipient

    result = await broker.send(sender, recipient_agent_id, content)

    if result.send_state == SendState.failed:
        _log.warning(
            "artemis_hermes_send_internal: send failed (msg_id=%s sender=%s recipient=%s)",
            result.msg_id,
            sender,
            recipient_agent_id,
        )
        if on_send_failed is not None:
            on_send_failed(sender, recipient_agent_id, content)

    return result
