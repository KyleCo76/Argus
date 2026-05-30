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
    audit_conn: sqlite3.Connection | None = None,  # deprecated; _write_audit_row resolves own conn
) -> dict:
    """Emit an Argus-internal signal via the Hermes tool surface.

    Calls `plugins.hermes.tool_shim.send_message(target, payload=content)` where
    `content` is the canonical prefix-formatted string (`internal:<signal_name>:...`).
    Writes audit row with event_type=argus_internal_signal + signal_name.

    Returns the shim's response dict (placeholder envelope at wave-1
    until II.2 wires admin-socket; production behavior arrives with II.2).
    """
    # lazy import: avoids circular dep with plugins.hermes at module load; promote after II.2
    from plugins.hermes.tool_shim import send_message
    content = format_internal_signal_content(signal_name, payload)
    # run#1 fix (E2E-caught): V3 send_message is (target, payload, effective_sender) — the V2
    # message_type/urgency kwargs were dropped in the #60-B attribution-trust-root refactor; the
    # stale call-site raised TypeError on EVERY emit. The signal TYPE is already encoded in
    # `content` (internal:<signal_name>:...); urgency is preserved in the audit row below.
    response = await send_message(
        target=target,
        payload=content,
        effective_sender=None,  # routine signals are NOT send-as-other (§2.4 invariant)
    )
    _write_audit_row(
        source="plugin",
        agent_id=None,  # F-MINOR-1: read from _caller_context_var; fallback="pm-argus"
        plugin_id="hermes",
        event_type="argus_internal_signal",
        details=json.dumps({
            "signal_name": signal_name,
            "target": target,
            "content": content,
            "urgency": urgency,  # folded into audit (V3 send_message carries no urgency)
            "response_status": response.get("status", "unknown"),
        }),
    )
    return response


def _write_audit_row(
    ts: int | None = None,
    source: str = "plugin",
    agent_id: str | None = None,
    plugin_id: str = "hermes",
    event_type: str = "send_message",
    details: str = "",
    actor_role: str | None = None,
    effective_sender: str | None = None,
    final_effective_sender_at_recipient: str | None = None,
) -> None:
    """Write audit row + compute row_hash if chain active.

    Per W1 II.7 §D.3 + §F.3 BINDING.
    """
    if agent_id is None:
        # lazy import: avoids circular dep with argus.daemon.mcp_server at module load
        # (mcp_server imports argus.plugin.argus_internal_signals for status emissions);
        # promote to top-level when daemon→plugin dep direction reverses (post-II.2 W4)
        from artemis.daemon.mcp_server import _caller_context_var  # noqa: PLC0415
        ctx = _caller_context_var.get()
        agent_id = ctx.agent_id if ctx else "pm-argus"  # fallback for legacy callsites

    ts_val = ts if ts is not None else int(time.time())

    try:
        # lazy import: avoids importing daemon modules at plugin module-load time
        from artemis.daemon.hierarchy_resolver import _resolve_argus_db_path  # noqa: PLC0415
        db_path = _resolve_argus_db_path()
        if not db_path.exists():
            _log.debug("audit_log DB not available at %s; skipping audit write", db_path)
            return

        with sqlite3.connect(str(db_path)) as conn:
            # lazy import: avoids importing audit_reader at module load (daemon-side only)
            from artemis.daemon.audit_reader import GENESIS, compute_row_hash  # noqa: PLC0415
            last_row = conn.execute(
                "SELECT row_hash FROM audit_log WHERE row_hash IS NOT NULL"
                " ORDER BY id DESC LIMIT 1"
            ).fetchone()
            prev_hash = last_row[0] if last_row else GENESIS

            row_dict = {
                "ts": ts_val,
                "source": source,
                "agent_id": agent_id,
                "plugin_id": plugin_id,
                "event_type": event_type,
                "details": details,
                "actor_role": actor_role,
                "effective_sender": effective_sender,
                "final_effective_sender_at_recipient": final_effective_sender_at_recipient,
            }
            new_hash = compute_row_hash(prev_hash, row_dict)

            conn.execute(
                "INSERT INTO audit_log "
                "(ts, source, agent_id, plugin_id, event_type, details, "
                "actor_role, effective_sender, final_effective_sender_at_recipient, "
                "prev_row_hash, row_hash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ts_val, source, agent_id, plugin_id, event_type, details,
                 actor_role, effective_sender, final_effective_sender_at_recipient,
                 prev_hash, new_hash),
            )
            conn.commit()
            _log.debug("audit row written: event_type=%s agent_id=%s", event_type, agent_id)
    except Exception as exc:
        _log.debug("audit row write failed (non-fatal): %s", exc)
