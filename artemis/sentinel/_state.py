"""argus_state DB helpers for Sentinel state persistence (Phase 4).

All Sentinel state is stored in the argus_state table (migration 0015) so it
survives daemon restarts.

Schema: (role, scope_key, state_key) → state_value TEXT, updated_at INTEGER

Role namespaces used:
  sentinel.role1  — Role 1 repeated-permission tracker
  sentinel.role2  — Role 2 tag-driven per-window cooldown + hash tracking
  sentinel.role3  — Role 3 crashed-shell cooldown + primary respawn counter
  foundation      — Role 4 foundation baselines (sha256 per file path)
  sentinel.config — Per-session opt-out (artemis_argus_disable)
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from artemis.db import Database

_ROLE1 = "sentinel.role1"
_ROLE2 = "sentinel.role2"
_ROLE3 = "sentinel.role3"
_FOUNDATION = "foundation"
_CONFIG = "sentinel.config"


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


async def _get(db: "Database", role: str, scope: str, key: str) -> str | None:
    row = await db.fetch_one(
        "SELECT state_value FROM argus_state WHERE role=? AND scope_key=? AND state_key=?",
        (role, scope, key),
    )
    return row[0] if row else None


async def _set(db: "Database", role: str, scope: str, key: str, value: str) -> None:
    now = int(time.time())
    await db.execute(
        """INSERT INTO argus_state (role, scope_key, state_key, state_value, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (role, scope_key, state_key) DO UPDATE SET
               state_value = excluded.state_value,
               updated_at  = excluded.updated_at""",
        (role, scope, key, value, now),
    )


async def _delete(db: "Database", role: str, scope: str, key: str) -> None:
    await db.execute(
        "DELETE FROM argus_state WHERE role=? AND scope_key=? AND state_key=?",
        (role, scope, key),
    )


# ---------------------------------------------------------------------------
# Role 1 — repeated permission tracker
# ---------------------------------------------------------------------------


async def get_permission_times(db: "Database", window: str) -> list[int]:
    raw = await _get(db, _ROLE1, window, "permission_times")
    return json.loads(raw) if raw else []


async def set_permission_times(db: "Database", window: str, times: list[int]) -> None:
    await _set(db, _ROLE1, window, "permission_times", json.dumps(times))


# ---------------------------------------------------------------------------
# Generic cooldown (Role 2 + Role 3)
# ---------------------------------------------------------------------------


async def get_cooldown_until(db: "Database", role: str, window: str) -> int:
    raw = await _get(db, role, window, "cooldown_until")
    return int(raw) if raw else 0


async def set_cooldown_until(db: "Database", role: str, window: str, until: int) -> None:
    await _set(db, role, window, "cooldown_until", str(until))


# ---------------------------------------------------------------------------
# Role 2 — hash-based prediction-text backoff
# ---------------------------------------------------------------------------


async def get_hash_state(db: "Database", window: str) -> tuple[str, int]:
    """Returns (last_hash, unchanged_count)."""
    h = await _get(db, _ROLE2, window, "input_hash") or ""
    cnt_raw = await _get(db, _ROLE2, window, "hash_count")
    cnt = int(cnt_raw) if cnt_raw else 0
    return h, cnt


async def set_hash_state(db: "Database", window: str, h: str, count: int) -> None:
    await _set(db, _ROLE2, window, "input_hash", h)
    await _set(db, _ROLE2, window, "hash_count", str(count))


async def clear_hash_state(db: "Database", window: str) -> None:
    await _delete(db, _ROLE2, window, "input_hash")
    await _delete(db, _ROLE2, window, "hash_count")


# ---------------------------------------------------------------------------
# Role 3 — primary respawn tracking
# ---------------------------------------------------------------------------


async def get_primary_respawn_state(db: "Database") -> tuple[int, int]:
    """Returns (respawn_count, window_start_epoch)."""
    raw = await _get(db, _ROLE3, "primary", "respawn_state")
    if not raw:
        return 0, 0
    d = json.loads(raw)
    return d.get("count", 0), d.get("window_start", 0)


async def set_primary_respawn_state(
    db: "Database", count: int, window_start: int
) -> None:
    await _set(
        db,
        _ROLE3,
        "primary",
        "respawn_state",
        json.dumps({"count": count, "window_start": window_start}),
    )


async def reset_primary_respawn_state(db: "Database") -> None:
    await _delete(db, _ROLE3, "primary", "respawn_state")


# ---------------------------------------------------------------------------
# Per-session opt-out (artemis_argus_disable)
# ---------------------------------------------------------------------------


async def is_session_disabled(db: "Database", session: str) -> bool:
    val = await _get(db, _CONFIG, session, "artemis_argus_disable")
    return val == "true"


async def set_session_disabled(db: "Database", session: str, disabled: bool) -> None:
    await _set(db, _CONFIG, session, "artemis_argus_disable", "true" if disabled else "false")


# ---------------------------------------------------------------------------
# Role 4 — foundation baselines
# ---------------------------------------------------------------------------


async def get_all_baselines(db: "Database") -> dict[str, str]:
    """Return {path: sha256} for all tracked foundation baselines."""
    rows = await db.fetch_all(
        "SELECT scope_key, state_value FROM argus_state WHERE role=? AND state_key='sha256'",
        (_FOUNDATION,),
    )
    return {r[0]: r[1] for r in rows}


async def set_baseline(db: "Database", path: str, sha256: str) -> None:
    await _set(db, _FOUNDATION, path, "sha256", sha256)


async def remove_baseline(db: "Database", path: str) -> None:
    await _delete(db, _FOUNDATION, path, "sha256")


def compute_sha256(path: str | Path) -> str | None:
    """Compute SHA256 of a file. Returns None if file missing or unreadable."""
    p = Path(path).expanduser()
    try:
        h = hashlib.sha256()
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None
