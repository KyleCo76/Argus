"""Shared CLI helpers for artemis-ctl claim-session / release-session subcommands.

The actual subcommand entries (register + run) live in argus/ctl/claim_session.py
and argus/ctl/release_session.py (discovered via pkgutil from artemis/ctl/__init__.py).
This module factors out the common argparse fragments + output formatting +
shared error → exit-code mapping.
"""

from __future__ import annotations

from artemis.claim.manager import (
    ClaimRecord,
    NoActiveClaimError,
    SessionNotFoundError,
    SessionVanishedError,
)
from artemis.ctl._auth import AuthKeyError

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_INVALID_INPUT = 2
EXIT_VANISHED_BLOCKED = 3  # vanished without --force; refuse
EXIT_AUTH_DENIED = 4  # LC-T21: LIVETEST_ALETHEIA_KEY validation failed


def format_claim_record(record: ClaimRecord) -> str:
    """Human-readable single-line summary of a ClaimRecord."""
    released = str(record.released_at) if record.released_at is not None else "-"
    return (
        f"[{record.status}] {record.tmux_session_name}"
        f"  type={record.claim_type}"
        f"  by={record.claimed_by_agent_id}"
        f"  claimed_at={record.claimed_at}"
        f"  released_at={released}"
    )


def error_to_exit_code(exc: Exception) -> int:
    """Map known ClaimManager exceptions to artemis-ctl exit codes."""
    if isinstance(exc, AuthKeyError):
        return EXIT_AUTH_DENIED
    if isinstance(exc, SessionVanishedError):
        return EXIT_VANISHED_BLOCKED
    if isinstance(exc, (SessionNotFoundError, NoActiveClaimError)):
        return EXIT_INVALID_INPUT
    return EXIT_FAILED
