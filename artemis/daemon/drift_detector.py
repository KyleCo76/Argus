"""Argus daemon drift detector — function-surface delta between Argus manifest and Hermes MCP.

Compares Argus's _HERMES_TOOL_NAMES re-export manifest (plugins/hermes/__init__.py)
against Hermes's actual exposed tool surface via MCP session.list_tools() (A1 Option-1).

INCONCLUSIVE (A4): returns DriftReport(inconclusive=True) without audit emit on:
- aggregator missing hermes session
- session.list_tools() raised any exception
- launch_spec_consumer.get_launch_spec() returned None (parse-fail OR session unavailable)

A5 sealed: token-no-log scrub via W1 _scrub_dict + local _scrub_exception_str;
4-field audit row via _write_audit_row API (never direct SQL); _log module logger.

CEO §13 PRECISION: actual_sender value rides on the agent_id= kwarg (not the non-existent
actual_sender kwarg). DB column name is agent_id per II.7 backward-compat split.
See argus/plugin/argus_internal_signals.py:92-112.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from artemis.daemon.launch_spec_consumer import (
    _HERMES_PLUGIN_ID,
    _SENSITIVE_SUBSTRINGS,
    _scrub_dict,
    _SessionProvider,
)

_log = logging.getLogger(__name__)


class _LaunchSpecConsumerLike(Protocol):
    """Structural interface for LaunchSpecConsumer — allows mock injection in tests."""

    async def get_launch_spec(self, version: str = "v1") -> Any: ...

    def _invalidate_cache(self) -> None: ...


@dataclass(frozen=True, slots=True)
class DriftReport:
    """Result of detect_drift. Emitted via 4-field audit row on non-INCONCLUSIVE delta."""

    missing_reexports: list[str] = field(default_factory=list)
    stale_reexports: list[str] = field(default_factory=list)
    spec_version: str = "?"
    inconclusive: bool = False
    inconclusive_reason: str = ""


def _scrub_exception_str(s: str) -> str:
    """String-level scrub for exception messages containing token-bearing assignment patterns."""
    for substr in _SENSITIVE_SUBSTRINGS:
        s = re.sub(
            rf"({re.escape(substr)}[\w]*\s*[=:]+\s*)"
            r"""["']?([^"',\s}]+)["']?""",
            r"\1<REDACTED>",
            s,
        )
    return s


async def _emit_drift_audit(report: DriftReport) -> None:
    """Emit drift alert via _write_audit_row (II.7 W3 4-field + chain-aware).

    PRECISION NOTE: actual_sender semantics ride on the agent_id= kwarg.
    The DB column is named agent_id for II.7 backward-compat (not actual_sender kwarg,
    which does not exist). See argus/plugin/argus_internal_signals.py:92-112.
    """
    from artemis.plugin.argus_internal_signals import _write_audit_row  # noqa: PLC0415

    details_dict: dict[str, object] = {
        "missing_reexports": report.missing_reexports,
        "stale_reexports": report.stale_reexports,
        "spec_version": report.spec_version,
    }
    scrubbed_details = _scrub_exception_str(json.dumps(_scrub_dict(details_dict)))

    _write_audit_row(
        agent_id="pm-argus",                            # CEO §13: actual_sender → agent_id column
        actor_role="PM",                                # Argus-internal PM-perspective alert
        effective_sender="pm-argus",                    # no impersonation
        final_effective_sender_at_recipient="pm-argus",
        event_type="drift_detected",
        details=scrubbed_details,
        plugin_id="hermes",
    )


async def detect_drift(
    aggregator: _SessionProvider,
    launch_spec_consumer: _LaunchSpecConsumerLike,
) -> DriftReport:
    """Compare Argus _HERMES_TOOL_NAMES vs Hermes session.list_tools (A1 Option-1).

    Emits drift via _write_audit_row if non-INCONCLUSIVE delta detected
    (A5 sealed: 4-field audit + row-hash chain; CEO §13: agent_id= kwarg).

    INCONCLUSIVE on (A4):
    - aggregator._sessions missing _HERMES_PLUGIN_ID key
    - await session.list_tools() raised any exception
    - launch_spec_consumer.get_launch_spec() returned None (parse-fail OR session unavailable)

    Fallbacks documented (NOT implemented — A4 catches Option-1 runtime failures):
    - Option-2: hermes://tools read_resource analog (not implemented)
    - Option-3: local snapshot comparison (not implemented)
    """
    # 1. Fetch launch_spec for spec_version on report
    spec = await launch_spec_consumer.get_launch_spec("v1")
    if spec is None:
        return DriftReport(
            inconclusive=True,
            inconclusive_reason="launch_spec parse failed (see W1 log)",
        )

    # 2. Fetch Hermes tool surface (A1 Option-1 ANCHORED)
    session = aggregator._sessions.get(_HERMES_PLUGIN_ID)
    if session is None:
        return DriftReport(
            inconclusive=True,
            inconclusive_reason="aggregator missing hermes session",
            spec_version=spec.schema_version,
        )

    try:
        result = await session.list_tools()
    except Exception as exc:
        scrubbed = _scrub_exception_str(str(exc))
        _log.warning("drift detection INCONCLUSIVE (list_tools failed): %s", scrubbed)
        return DriftReport(
            inconclusive=True,
            inconclusive_reason=scrubbed,
            spec_version=spec.schema_version,
        )

    hermes_tool_names = {t.name for t in result.tools}

    # 3. Load Argus's expected manifest (local import: defers circular-load risk at module init).
    # Circular risk: plugins.hermes may import artemis.daemon modules at load time;
    # local import defers until detect_drift call. Promote to top-level post-II.2 W4.
    from plugins.hermes import _HERMES_TOOL_NAMES  # noqa: PLC0415

    argus_expected = set(_HERMES_TOOL_NAMES)

    # 4. Compute delta
    missing_reexports = sorted(hermes_tool_names - argus_expected)   # in Hermes, not in Argus
    stale_reexports = sorted(argus_expected - hermes_tool_names)     # in Argus, not in Hermes

    report = DriftReport(
        missing_reexports=missing_reexports,
        stale_reexports=stale_reexports,
        spec_version=spec.schema_version,
        inconclusive=False,
    )

    # 5. Emit audit row + invalidate cache if delta non-empty
    if missing_reexports or stale_reexports:
        await _emit_drift_audit(report)
        launch_spec_consumer._invalidate_cache()

    return report
