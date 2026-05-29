"""Session interrupt — Ctrl+C routing to CC pane.

interrupt_session(agent_id) sends Ctrl+C (C-c via tmux send-keys) to the
CC pane of the named agent. Per Phase C sealed signal-routing contract,
Ctrl+C MUST route to CC pane (NOT exec pane). The exec pane runs bash
commands; CC pane runs the Claude Code agent. Interrupting the agent vs
interrupting an in-flight bash command are different operations.

This file implements the agent-interrupt operation only. Bash-command
interruption is Phase C's responsibility.

Audit log: interrupt_session does NOT write to audit_log. The event_type
'session_interrupted' is absent from the joint schema memo §3 (only
'session_closed', 'session_compacted', 'session_yielded', 'session_reclaimed'
are locked for the Parent TL surface). Interrupt is observable from the CC
pane's hook stream. This choice is documented for tl-lifecycle review.
The audit_writer parameter is accepted in the signature for future use.
"""

from __future__ import annotations

import logging
import subprocess
import time
from dataclasses import dataclass

from artemis.db import get_db
from artemis.lifecycle.close import AuditLogWriter

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class InterruptResult:
    agent_id: str
    cc_pane: str
    interrupted_ts: int


_SQL_RESOLVE_PANE = (
    "SELECT tmux_session_name FROM claimed_sessions"
    " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1"
)

# Phase C signal-routing contract (sealed in argus/exec/signals.py):
#   cancel_command  → exec pane  (SIGTERM to command's process group)
#   interrupt_session → CC pane  (Ctrl+C to the Claude Code agent)
# Sending Ctrl+C to the exec pane would cancel the bash command, NOT the agent.
# This check is HARD: if the resolver ever returns an exec pane, we raise.
_EXEC_PANE_PREFIX = "artemis-exec-"


def _is_exec_pane(session_name: str) -> bool:
    """Return True if the resolved session name looks like a Phase C exec pane.

    Exec panes are windows named 'artemis-exec-<session_id>' per pane.py.
    If interrupt_session ever resolves to one, the Phase C contract is violated.
    """
    return session_name.startswith(_EXEC_PANE_PREFIX)


def _send_ctrl_c(target: str) -> bool:
    """Send C-c (tmux keysym) to target pane. Returns True on success.

    'C-c' is the tmux key name for Ctrl+C — do NOT use -l (literal) flag here;
    'C-c' must be interpreted as a tmux keysym, not typed literally.
    No Enter after Ctrl+C: the interrupt signal is self-contained.
    """
    result = subprocess.run(
        ["tmux", "send-keys", "-t", target, "C-c"],
        capture_output=True,
    )
    return result.returncode == 0


async def interrupt_session(
    agent_id: str,
    *,
    audit_writer: AuditLogWriter,
) -> InterruptResult:
    """Interrupt the CC agent by sending Ctrl+C to its CC pane.

    Routes to the CC pane ONLY — per Phase C sealed contract in
    argus/exec/signals.py. Raises if agent_id is unknown, has no active
    claim, or if the resolver returns an exec pane (contract violation).

    audit_writer is accepted for interface symmetry with close_session but
    not used: 'session_interrupted' has no locked payload shape in the joint
    schema memo §3. See module docstring for rationale.
    """
    db = await get_db()

    pane_row = await db.fetch_one(_SQL_RESOLVE_PANE, (agent_id,))
    if pane_row is None:
        _log.error("interrupt_session: no active claim for agent_id %r", agent_id)
        raise ValueError(f"interrupt_session: unknown or unclaimed agent_id {agent_id!r}")

    session_name = str(pane_row[0])

    if _is_exec_pane(session_name):
        raise RuntimeError(
            f"interrupt_session: resolved pane {session_name!r} is an exec pane — "
            "Phase C contract violation; Ctrl+C must target the CC pane only"
        )

    interrupted_ts = int(time.time())
    ok = _send_ctrl_c(session_name)
    if not ok:
        _log.error(
            "interrupt_session: tmux send-keys C-c failed for agent %r pane %r",
            agent_id,
            session_name,
        )
        raise RuntimeError(
            f"interrupt_session: failed to send Ctrl+C to pane {session_name!r}"
        )

    _log.info("interrupt_session: Ctrl+C sent to CC pane %r for agent %r", session_name, agent_id)
    return InterruptResult(
        agent_id=agent_id,
        cc_pane=session_name,
        interrupted_ts=interrupted_ts,
    )
