"""Shared types for the Phase 4 Sentinel monitoring-core module."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class AlertPayload:
    """Structured alert payload (RejectError-style)."""

    reason: str
    human_message: str
    recovery_hint: str


@runtime_checkable
class InternalSender(Protocol):
    """Deliver a Sentinel alert to target recipients.

    Phase 3-H implements the real version via artemis_hermes_send_internal.
    Wire a NullInternalSender until that phase lands.
    """

    async def send(
        self,
        target: str,
        payload: AlertPayload,
        *,
        kind: str,
    ) -> None:
        """Send alert to target (session name / channel like '#ceo')."""
        ...


@dataclass
class SkipConfig:
    """Hierarchical skip list: a pane is skipped if its session OR window OR pane
    name appears in `targets`."""

    targets: list[str] = field(default_factory=list)

    def should_skip(self, session: str, window: str, pane: str) -> bool:
        return any(t in (session, window, pane) for t in self.targets)


@dataclass
class PaneInfo:
    """Snapshot of one tmux pane for a Sentinel cycle."""

    session: str
    window: str
    pane_target: str  # e.g. "claude:tl-argus"
    content: str      # last ~25 lines of capture-pane output


@dataclass
class SentinelState:
    """Aggregated per-role state snapshot for artemis_argus_status."""

    enabled: bool
    cycle_count: int
    role1_last_action: dict[str, Any] = field(default_factory=dict)
    role2_last_action: dict[str, Any] = field(default_factory=dict)
    role3_last_action: dict[str, Any] = field(default_factory=dict)
    role4_last_action: dict[str, Any] = field(default_factory=dict)
    foundation_mismatch_files: list[str] = field(default_factory=list)
