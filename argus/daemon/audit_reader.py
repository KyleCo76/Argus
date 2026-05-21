"""II.7 W3 audit_reader — row-hash chain verification.

Daemon-side-only chain-break detection. Hermes-router post-II.2 has zero
audit_log schema knowledge.

Per W1 joint-design memo §D.3 (commit beb262a; CEO §13 APPROVED YES BINDING).
"""

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass

_log = logging.getLogger(__name__)

GENESIS = "GENESIS"  # First chain row's prev_row_hash; W1 §D.3 PM-Hermes §D.4 confirmed.

# Canonical 9-field row contents for hashing (W1 §D.3):
# {ts, source, agent_id, plugin_id, event_type, details, actor_role,
#  effective_sender, final_effective_sender_at_recipient}
# Excludes: id, prev_row_hash, row_hash (metadata).
_HASH_FIELDS = (
    "ts", "source", "agent_id", "plugin_id", "event_type", "details",
    "actor_role", "effective_sender", "final_effective_sender_at_recipient",
)


def canonical_serialize(row: dict) -> bytes:
    """Canonical row → bytes (sort_keys + no whitespace + UTF-8) per W1 §D.3."""
    return json.dumps(
        {k: row.get(k) for k in _HASH_FIELDS},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_row_hash(prev_hash: str, row: dict) -> str:
    """SHA-256 hash of prev_hash bytes ⊕ canonical row bytes."""
    return hashlib.sha256(
        prev_hash.encode("utf-8") + canonical_serialize(row)
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class ChainBreak:
    row_id: int
    expected_hash: str
    actual_hash: str


def verify_chain(conn: sqlite3.Connection) -> ChainBreak | None:
    """Walk audit_log chain ascending by id; return first break or None.

    Chain begins at first row with non-NULL row_hash; pre-migration rows
    (row_hash IS NULL) are skipped.
    """
    cur = conn.execute(
        "SELECT id, ts, source, agent_id, plugin_id, event_type, details, "
        "actor_role, effective_sender, final_effective_sender_at_recipient, "
        "prev_row_hash, row_hash "
        "FROM audit_log "
        "WHERE row_hash IS NOT NULL "
        "ORDER BY id ASC"
    )
    rows = cur.fetchall()
    if not rows:
        return None  # No chain rows yet.

    expected_prev = GENESIS
    for row in rows:
        row_dict = dict(zip(
            ("id", "ts", "source", "agent_id", "plugin_id", "event_type", "details",
             "actor_role", "effective_sender", "final_effective_sender_at_recipient",
             "prev_row_hash", "row_hash"),
            row,
        ))
        if row_dict["prev_row_hash"] != expected_prev:
            cb = ChainBreak(
                row_id=row_dict["id"],
                expected_hash=expected_prev,
                actual_hash=row_dict["prev_row_hash"],
            )
            _log.warning("audit chain break detected: %s", cb)
            return cb
        recomputed = compute_row_hash(expected_prev, row_dict)
        if recomputed != row_dict["row_hash"]:
            cb = ChainBreak(
                row_id=row_dict["id"],
                expected_hash=recomputed,
                actual_hash=row_dict["row_hash"],
            )
            _log.warning("audit chain break detected: %s", cb)
            return cb
        expected_prev = row_dict["row_hash"]

    return None  # Chain intact.
