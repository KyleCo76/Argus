"""Sealed caller-context HMAC signing and verification.

The daemon constructs a CallerContext (sealed TypedDict at
artemis._interfaces.CallerContext) when it receives an MCP tool call bound
for a prefixed (${plugin_name}_${tool_name}) target. This module provides:

  - load_hmac_key(): reads /etc/artemis/hmac.key (or ARTEMIS_HMAC_KEY_PATH
    env override) at daemon startup; fail-fast if missing or wrong mode.
  - sign_caller_context(context, key): computes HMAC-SHA256 over the
    sealed fields (caller_session_id || caller_role || target_plugin_id ||
    issued_at) and returns the hex signature.
  - verify_caller_context(context, key): constant-time verification.

Sealed invariants (do NOT relax without TL + PM coordination):
  - HMAC-SHA256 only (no SHA1; no MD5; no truncation).
  - Constant-time comparison via hmac.compare_digest (NEVER `==`).
  - Signature input order: caller_session_id || caller_role ||
    target_plugin_id || issued_at — matches F's docstring at
    argus/_interfaces.py:570-572.
  - NEVER log the key bytes or the signature bytes.
  - Mode 0400 required on the key file; load_hmac_key fails fast if the
    mode is wrong (operator must fix; refuses silent re-chmod).
  - The key is loaded ONCE at daemon startup (module-level cache); a
    daemon restart is required to pick up rotation (v2 concern).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import stat
from pathlib import Path
from typing import Final

from artemis._interfaces import CallerContext

_log = logging.getLogger(__name__)

_DEFAULT_KEY_PATH: Final[Path] = Path("/etc/artemis/hmac.key")
"""Production key path; matches artemis.daemon.install.DEFAULT_KEY_PATH."""

_ENV_KEY_PATH: Final[str] = "ARTEMIS_HMAC_KEY_PATH"
"""Env-var override for CI test isolation. Tests set this to a temp path."""

_FIELD_SEP: Final[bytes] = b"\x1f"
"""ASCII Unit Separator (0x1f) — separates concatenated fields in the
HMAC input. Stable + cannot appear in legitimate field values
(caller_session_id is hex; caller_role is lowercase ASCII;
target_plugin_id is identifier-charset; issued_at is decimal). Sealed."""

_MIN_KEY_BYTES: Final[int] = 32


class HmacKeyError(RuntimeError):
    """Raised when the HMAC key cannot be loaded (missing, wrong mode,
    or too short). Distinct from PermissionError so callers can branch
    on the cause (operator install issue vs filesystem permission)."""


def load_hmac_key(path: Path | None = None) -> bytes:
    """Load the HMAC key from disk; fail-fast on any error.

    Args:
      path: optional override; defaults to ARTEMIS_HMAC_KEY_PATH env-var
        if set, else _DEFAULT_KEY_PATH.

    Returns:
      The raw key bytes (≥32 bytes).

    Raises:
      HmacKeyError: key missing, wrong mode, or too short. Error
        message points at `python -m artemis.daemon.install` for fix.
    """
    effective = (
        path
        if path is not None
        else Path(os.environ.get(_ENV_KEY_PATH, str(_DEFAULT_KEY_PATH)))
    )
    if not effective.exists():
        raise HmacKeyError(
            f"HMAC key not found at {effective}. Run "
            f"`python -m artemis.daemon.install` to generate it (W0-install)."
        )
    current_mode = stat.S_IMODE(effective.stat().st_mode)
    if current_mode != 0o400:
        raise HmacKeyError(
            f"HMAC key at {effective} has mode {oct(current_mode)} — "
            f"expected 0o400. Operator must fix manually."
        )
    key = effective.read_bytes()
    if len(key) < _MIN_KEY_BYTES:
        raise HmacKeyError(
            f"HMAC key at {effective} is {len(key)} bytes — "
            f"expected ≥{_MIN_KEY_BYTES}. Regenerate via "
            f"`python -m artemis.daemon.install` after removing the file."
        )
    _log.info("HMAC key loaded from %s (%d bytes)", effective, len(key))
    return key


def _signature_input(context: CallerContext) -> bytes:
    """Build the HMAC input from F's sealed CallerContext fields.

    Order MUST match F's docstring at argus/_interfaces.py:570-572:
      caller_session_id || caller_role || target_plugin_id || issued_at
    Separator is _FIELD_SEP (0x1f). hmac_signature is NOT part of input
    (chicken-and-egg).
    """
    return _FIELD_SEP.join(
        (
            context["caller_session_id"].encode("ascii"),
            context["caller_role"].encode("ascii"),
            context["target_plugin_id"].encode("ascii"),
            repr(context["issued_at"]).encode("ascii"),
        )
    )


def sign_caller_context(context: CallerContext, key: bytes) -> str:
    """Compute the HMAC-SHA256 signature for `context` under `key`.

    Returns hex-encoded signature suitable for the hmac_signature field
    on CallerContext (per F's sealed TypedDict at _interfaces.py:570-574).
    """
    mac = hmac.new(key, _signature_input(context), hashlib.sha256)
    return mac.hexdigest()


def verify_caller_context(context: CallerContext, key: bytes) -> bool:
    """Constant-time HMAC verification.

    Returns True on match; False on any mismatch (tampered, wrong key,
    malformed signature field). Logs ONLY on failure (success is the
    happy path; sealed no-log-on-success invariant per F invariant at
    _interfaces.py:606-609).
    """
    expected = sign_caller_context(context, key)
    presented = context.get("hmac_signature", "")
    if not hmac.compare_digest(expected, presented):
        _log.warning(
            "HMAC verification failed for caller_session_id=%s target_plugin_id=%s",
            context.get("caller_session_id", "<missing>"),
            context.get("target_plugin_id", "<missing>"),
        )
        return False
    return True
