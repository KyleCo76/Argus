"""Permission denial reporting — Phase E.

Provides:
  - PermissionDenied: a sync exception type W3 raises when a rule
    predicate returns False or the caller-context fails HMAC verify.
    Carries the MCP error sub-code and a human-readable message.
  - DenialAuditWriter: a sync writer that INSERTs a row into the
    existing audit_log table (schema at db/migrations/0001:19-27).
    Sync stdlib sqlite3 connection; long-lived (constructed once at
    daemon startup; closed at daemon shutdown).
  - format_denial_error(): build the structured MCP error envelope
    (PERMISSION_DENIED + sub-code + message) that W3 returns on
    denial.

Sealed invariants (do NOT relax without TL + PM coordination):
  - source='core' on every Phase E audit entry. (Not 'plugin' — Phase
    E enforcement is a core daemon concern.)
  - event_type='permission_denied'.
  - details JSON SHAPE:
      {
        "caller_session_id": "...",
        "caller_role": "...",
        "target_plugin_id": "...",
        "target_agent_id": "...",
        "op_name": "...",
        "rule_class": "read|action|errand|admin|break_glass",
        "sub_code": "READ_NOT_PERMITTED|...",
        "issued_at": <float>,
      }
    Do NOT include hmac_signature, parent_id_chain, claim_ids, or any
    other field — the contract is fixed for downstream consumers
    (audit-trail queries, security review).
  - NEVER include the HMAC signature in the audit log.
  - Sync writes via stdlib sqlite3 (NOT aiosqlite) — F's RouterGate
    .check() invariant is sync, and we call denial_audit from inside
    check().
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any, Final

from artemis._interfaces import CallerContext
from artemis.permissions.rules import PermissionSubCode, RuleClass

_log = logging.getLogger(__name__)

_MCP_ERROR_CODE: Final[str] = "PERMISSION_DENIED"
"""Top-level MCP error code per plan §Phase-E line 576."""

_AUDIT_SOURCE: Final[str] = "core"
"""audit_log.source column value for Phase E entries; sealed."""

_AUDIT_EVENT_TYPE: Final[str] = "permission_denied"
"""audit_log.event_type column value for Phase E entries; sealed."""


class PermissionDenied(Exception):
    """Sync exception raised by W3's router_gate.check() on denial.

    Carries the structured error info needed to build the MCP error
    envelope returned to callers. Distinct from runtime errors (those
    bubble as their own types); PermissionDenied is the policy outcome.
    """

    def __init__(
        self,
        *,
        sub_code: PermissionSubCode,
        message: str,
        caller_session_id: str,
        target_agent_id: str,
        op_name: str,
        rule_class: RuleClass,
    ) -> None:
        super().__init__(message)
        self.sub_code = sub_code
        self.message = message
        self.caller_session_id = caller_session_id
        self.target_agent_id = target_agent_id
        self.op_name = op_name
        self.rule_class = rule_class


def format_denial_error(exc: PermissionDenied) -> dict[str, Any]:
    """Build the structured MCP error envelope returned to callers."""
    return {
        "error": {
            "code": _MCP_ERROR_CODE,
            "sub_code": exc.sub_code,
            "message": exc.message,
        }
    }


class DenialAuditWriter:
    """Sync audit-log writer for Phase E denial entries.

    Holds a long-lived stdlib sqlite3 connection (opened once at
    daemon startup via daemon lifespan composition; closed at daemon
    shutdown). SQLite WAL mode handles concurrent writes against the
    daemon's main aiosqlite connection.

    Usage (W3 owns lifecycle):
      writer = DenialAuditWriter(Path("/var/lib/artemis/artemis.db"))
      try:
          writer.write(caller_context, target_agent_id, "close_session",
                       rule_class="action",
                       sub_code="ACTION_REQUIRES_ANCESTOR_OR_PRIMARY")
      finally:
          writer.close()

    Sealed invariants:
      - source='core', event_type='permission_denied' on every row.
      - details JSON shape is the contract; do NOT add fields.
      - NEVER write hmac_signature into details.
      - Connection is opened with isolation_level=None (autocommit)
        so writes flush immediately; audit-trail latency-on-write
        matters for security review.
    """

    def __init__(self, db_path: Path) -> None:
        # isolation_level=None → autocommit. Each .execute() flushes
        # to disk; audit-trail durability matters more than per-write
        # latency on the hot path. WAL mode (set by Phase A migrations)
        # handles concurrency with the main aiosqlite connection.
        self._conn = sqlite3.connect(
            str(db_path),
            isolation_level=None,
            check_same_thread=False,
        )

    def write(
        self,
        caller_context: CallerContext,
        target_agent_id: str,
        op_name: str,
        *,
        rule_class: RuleClass,
        sub_code: PermissionSubCode,
    ) -> None:
        """Insert a single permission_denied row.

        Args:
          caller_context: F's sealed wire-shape CallerContext.
          target_agent_id: the session id the caller tried to act on.
          op_name: the op being denied (matches OP_RULE_REGISTRY key).
          rule_class: which rule class triggered the denial.
          sub_code: the MCP error sub-code (audited for security review
            traceability).

        Does NOT include the HMAC signature in the audit log (sealed).
        """
        details = json.dumps({
            "caller_session_id": caller_context["caller_session_id"],
            "caller_role": caller_context["caller_role"],
            "target_plugin_id": caller_context["target_plugin_id"],
            "target_agent_id": target_agent_id,
            "op_name": op_name,
            "rule_class": rule_class,
            "sub_code": sub_code,
            "issued_at": caller_context["issued_at"],
        })
        self._conn.execute(
            """
            INSERT INTO audit_log
                (ts, source, agent_id, plugin_id, event_type, details)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                int(time.time()),
                _AUDIT_SOURCE,
                caller_context["caller_session_id"],
                caller_context["target_plugin_id"] or None,
                _AUDIT_EVENT_TYPE,
                details,
            ),
        )

    def close(self) -> None:
        """Close the sqlite3 connection. Called at daemon shutdown."""
        self._conn.close()
