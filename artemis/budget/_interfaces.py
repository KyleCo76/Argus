"""artemis.budget._interfaces — injectable Protocols for Phase 5 budget subsystem.

Real implementations wired at Phase 3-H (InternalSender) and Phase 3-P/8
(ScheduleCancel / SessionMessenger). Null stubs used until those phases land.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class InternalSender(Protocol):
    """Phase 3-H interface — delivers alerts via artemis_hermes_send_internal."""

    async def send_alert(self, message: str, recipients: list[str]) -> None: ...


@runtime_checkable
class ScheduleCancel(Protocol):
    """Phase 3-P/8 interface — cancels scheduled message jobs."""

    async def cancel_all_scheduled(self) -> None: ...


@runtime_checkable
class SessionMessenger(Protocol):
    """Phase 3-P interface — control messages to active sessions."""

    async def broadcast_save_halt(self) -> None: ...
    async def send_esc_submit_to_all(self, count: int) -> None: ...


@runtime_checkable
class SessionProvider(Protocol):
    """Returns (pane_name, is_active) for all registered sessions."""

    async def get_sessions(self) -> list[tuple[str, bool]]: ...


# ---------------------------------------------------------------------------
# Null stubs — used until Phase 3-H / 3-P / 8 land
# ---------------------------------------------------------------------------


class NullSender:
    async def send_alert(self, message: str, recipients: list[str]) -> None:  # type: ignore[override]
        del message, recipients


class NullScheduleCancel:
    async def cancel_all_scheduled(self) -> None:
        pass


class NullSessionMessenger:
    async def broadcast_save_halt(self) -> None:
        pass

    async def send_esc_submit_to_all(self, count: int) -> None:  # type: ignore[override]
        del count


class NullSessionProvider:
    async def get_sessions(self) -> list[tuple[str, bool]]:
        return []
