"""Per-session token issuance, storage, and .mcp.json generation.

Security model:
- Plaintext token: minted at session launch; written ONLY to a per-session tmpfile
  (mode 0600, readable only by the launching user). Never persisted in SQLite.
- Token hash (sha256 hex): stored in SQLite sessions.token_hash. Used for
  validation comparisons in W3 middleware (hash(presented token) == stored hash).
- .mcp.json: carries the token to the spawned CC process via ${ARGUS_SESSION_TOKEN}
  env-var expansion in the headers field (Phase 3 Decision 1: static headers, v1).
"""

from __future__ import annotations

import hashlib
import os
import pwd
import secrets
import time
import uuid
from pathlib import Path

from argus._interfaces import Database

ARGUS_SESSION_TOKEN_TMPFILE_DIR = Path("/tmp/argus-session-tokens")


def mint_session_token() -> str:
    """Return a ≥32-byte URL-safe random token (base64url; no +, /, = chars).

    URL-safe encoding anticipates the URL-path identity fallback
    (phase-a-url-path-fallback.md) where the token appears in the URL path.
    32 bytes input → ~43 chars output.
    """
    return secrets.token_urlsafe(32)


def hash_token(plaintext: str) -> str:
    """Return the sha256 hex digest of the plaintext token (64 chars).

    Used for storage in sessions.token_hash AND for validation comparisons
    in W3 middleware. sha256(presented_token) == stored_hash → accept.
    """
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def write_tmpfile(plaintext: str, agent_id: str, launching_user: str) -> Path:
    """Write plaintext token to /tmp/argus-session-tokens/<agent_id>.token.

    Ensures the parent directory exists (mode 0700). The token file is
    mode 0600, owned by the launching user's uid/gid. Returns the path.

    launching_user is a POSIX username string (e.g., 'kyle'). Ownership is
    set via os.chown so the file is readable only by that user.
    """
    _ensure_tmpfile_dir()

    token_path = ARGUS_SESSION_TOKEN_TMPFILE_DIR / f"{agent_id}.token"

    # Write with restrictive permissions from the start.
    # O_WRONLY|O_CREAT|O_TRUNC with mode 0o600 — the umask may restrict further
    # but we use os.chmod to set exactly 0o600 regardless of umask.
    fd = os.open(str(token_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, plaintext.encode("utf-8"))
    finally:
        os.close(fd)

    os.chmod(token_path, 0o600)

    try:
        pw = pwd.getpwnam(launching_user)
        os.chown(token_path, pw.pw_uid, pw.pw_gid)
    except KeyError:
        # launching_user not found in passwd — leave ownership as daemon user.
        # This is a best-effort security measure; the 0600 mode still restricts
        # access to whoever runs the daemon.
        pass

    return token_path


def _ensure_tmpfile_dir() -> None:
    """Create /tmp/argus-session-tokens with mode 0700 if it doesn't exist."""
    ARGUS_SESSION_TOKEN_TMPFILE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Enforce 0700 even if the directory already existed with different perms.
    os.chmod(ARGUS_SESSION_TOKEN_TMPFILE_DIR, 0o700)


async def register_session(
    db: Database,
    agent_id: str,
    plaintext_token: str,
    tmpfile_path: Path,
    launching_user: str,
) -> str:
    """Insert a new active session row and a session_created audit_log entry.

    Returns the new session UUID.

    sessions.token_hash stores hash_token(plaintext_token); the plaintext
    is NOT stored in SQLite — it lives only in the tmpfile at tmpfile_path.
    """
    session_id = str(uuid.uuid4())
    token_hash = hash_token(plaintext_token)
    now_s = int(time.time())
    now_ms = int(time.time() * 1000)

    async with db.transaction():
        await db.execute(
            """
            INSERT INTO sessions
                (id, agent_id, token_hash, tmpfile_path, launching_user, created_at, status)
            VALUES (?, ?, ?, ?, ?, ?, 'active')
            """,
            (session_id, agent_id, token_hash, str(tmpfile_path), launching_user, now_s),
        )
        await db.execute(
            """
            INSERT INTO audit_log (ts, source, agent_id, event_type, details)
            VALUES (?, 'core', ?, 'session_created', ?)
            """,
            (now_ms, agent_id, f'{{"session_id": "{session_id}"}}'),
        )

    return session_id


def generate_mcp_json(daemon_port: int) -> dict[str, object]:
    """Return the per-session .mcp.json content dict (header mode, v1).

    The launching environment sets ARGUS_SESSION_TOKEN=<plaintext> before
    invoking CC. CC expands ${ARGUS_SESSION_TOKEN} in the headers field at
    MCP-connect time (Phase 3 Decision 1: static headers; NOT headersHelper).

    For URL-path fallback mode, see phase-a-url-path-fallback.md §Design Point 3.
    That path is dormant in v1 — generate_mcp_json always emits header mode.
    """
    return {
        "mcpServers": {
            "argus": {
                "type": "sse",
                "url": f"http://127.0.0.1:{daemon_port}/sse",
                "headers": {"X-Argus-Token": "${ARGUS_SESSION_TOKEN}"},
            }
        }
    }
