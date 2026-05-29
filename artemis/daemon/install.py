"""Daemon install-time setup — HMAC key generation for sealed caller-context.

This module is run during daemon install/first-boot to ensure
/etc/artemis/hmac.key exists. It is idempotent: if the key file exists with
mode 0400, the module is a no-op.

Usage:
  As a module:  python -m artemis.daemon.install
  As a function: from artemis.daemon.install import ensure_hmac_key
                 ensure_hmac_key()

The key signs cross-session caller-contexts at the Phase E router gate.
Compromise of this key compromises the cross-session permission boundary;
treat with appropriate operational care.

Sealed invariants (do NOT relax without TL + PM coordination):
  - Mode 0400 (read-only for owner; no group/world access).
  - Owner argus-admin or root; the install script does NOT enforce
    ownership (operator responsibility); we DO chown if running as root.
  - ≥32 random bytes via secrets.token_bytes(32). The key is binary; do
    not write hex / base64.
  - Idempotent: if the file exists with correct mode, no-op (do NOT
    regenerate — that would invalidate in-flight signatures).
  - NEVER log the key value.
"""

import logging
import os
import secrets
import stat
import sys
from pathlib import Path

_log = logging.getLogger(__name__)

DEFAULT_KEY_PATH = Path("/etc/artemis/hmac.key")
"""Production default key path. Overridable via the ARTEMIS_HMAC_KEY_PATH env var
(symmetric with caller_context.load_hmac_key, which reads the same env) or an
explicit `path` argument — so non-root/CI boot writes where the loader reads."""

_KEY_BYTES = 32
"""≥32 random bytes per plan §E.guidance line 579."""

_REQUIRED_MODE = 0o400
"""Mode 0400: read-only for owner, no group/world access."""


def ensure_hmac_key(path: Path | None = None) -> Path:
    """Ensure the HMAC key file exists at `path` with correct mode.

    Idempotent. If the file exists with mode 0400, returns immediately.
    If the file exists with the wrong mode, raises (operator must fix
    manually — silent re-chmod could mask permission attacks).
    If the file does not exist, generates 32 random bytes and writes
    with mode 0400.

    Args:
      path: optional override (used by tests + non-default deployments).
        Defaults to the ARTEMIS_HMAC_KEY_PATH env var if set, else DEFAULT_KEY_PATH.

    Returns:
      The path that was ensured.

    Raises:
      PermissionError: if the path's parent directory cannot be created
        OR the file exists with the wrong mode.
      OSError: bubbled from filesystem operations.
    """
    # Option B (pm Decision, Track-D boot-blocker #2): the GENERATOR must be
    # symmetric with the LOADER. caller_context.load_hmac_key honors
    # ARTEMIS_HMAC_KEY_PATH; if the generator ignores it, non-root/CI boot
    # writes to /etc/artemis (root-only) and fails while the loader reads the
    # env path. Honor the env here so the generator writes where the loader reads.
    if path is not None:
        target = path
    else:
        target = Path(os.environ.get("ARTEMIS_HMAC_KEY_PATH", str(DEFAULT_KEY_PATH)))
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        current_mode = stat.S_IMODE(target.stat().st_mode)
        if current_mode != _REQUIRED_MODE:
            raise PermissionError(
                f"HMAC key at {target} has mode {oct(current_mode)} — "
                f"expected {oct(_REQUIRED_MODE)}. Operator must fix manually "
                f"(refusing silent chmod to avoid masking permission attacks)."
            )
        _log.info("HMAC key already present at %s (mode 0400); no-op", target)
        return target

    # Generate + write atomically: write to .tmp, then rename. Avoids
    # readers seeing a half-written file.
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(secrets.token_bytes(_KEY_BYTES))
    os.chmod(tmp, _REQUIRED_MODE)
    # chown to root if running as root (best-effort; non-root invocation
    # leaves owner as the install user)
    if os.geteuid() == 0:
        os.chown(tmp, 0, 0)
    tmp.rename(target)
    _log.info("HMAC key generated at %s (mode 0400, %d bytes)", target, _KEY_BYTES)
    return target


def _main() -> int:
    """CLI entry: `python -m artemis.daemon.install` → ensure key + report."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        path = ensure_hmac_key()
    except PermissionError as exc:
        _log.error("ensure_hmac_key failed: %s", exc)
        return 1
    print(f"OK: HMAC key ensured at {path}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
