"""artemis-ctl shared auth-key validation helper.

LC-T21 doctrine (CEO #5 BANK NOW 2026-05-23 §6.2): artemis-ctl auth gates
MUST verify scope-key against Aletheia DB existence — syntactic-only
validation is auth-gate bypass per tier-c-51 FINDING.

Opt-in via LIVETEST_ALETHEIA_KEY env var (presence triggers validation;
absence = legacy no-auth path, preserved for existing CLI usage).
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

_ALETHEIA_DB = Path.home() / ".aletheia" / "data" / "aletheia.db"


class AuthKeyError(PermissionError):
    """Raised when LIVETEST_ALETHEIA_KEY validation fails."""


def verify_aletheia_key_from_env() -> None:
    """Validate LIVETEST_ALETHEIA_KEY env var against aletheia.db keys table.

    Behavior:
        - If LIVETEST_ALETHEIA_KEY env var ABSENT: no-op (preserves legacy
          no-auth-gate path for existing artemis-ctl usage).
        - If PRESENT: env value is FILE PATH; read file content (64 hex chars);
          query aletheia.db keys WHERE key_value=? AND revoked=0; if zero
          rows, raise AuthKeyError.

    Returns:
        None on success.

    Raises:
        AuthKeyError: when key validation fails. artemis-ctl entry points
            should catch and map to exit code (see error_to_exit_code).

    NB: A5 SEALED — do NOT log/print key bytes/hash/hex. Error messages
        carry shape-only metadata (length, file mode, RC).
    """
    key_path_str = os.environ.get("LIVETEST_ALETHEIA_KEY")
    if not key_path_str:
        return  # legacy path; no auth gate
    key_path = Path(key_path_str)
    if not key_path.exists():
        raise AuthKeyError("auth: keyfile missing")
    key_value = key_path.read_text().strip()
    if len(key_value) != 64:
        raise AuthKeyError(f"auth: keyfile length invalid (got {len(key_value)} chars)")
    with sqlite3.connect(str(_ALETHEIA_DB)) as conn:
        row = conn.execute(
            "SELECT 1 FROM keys WHERE key_value=? AND revoked=0 LIMIT 1",
            (key_value,),
        ).fetchone()
    if not row:
        raise AuthKeyError("auth: key not in aletheia.db or revoked")
