"""Bare-Python smoke-test — audit_reader chain verification (Strategy 1 prong (a)).

No pytest. Run: .venv/bin/python argus/daemon/audit_reader_test.py

Tests: 8 cells per II.7 W3 brief §4.1.
"""
import hashlib
import json
import os
import sqlite3
import tempfile

from artemis.daemon.audit_reader import (
    GENESIS,
    ChainBreak,
    canonical_serialize,
    compute_row_hash,
    verify_chain,
)

_SCHEMA = """
CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    source      TEXT NOT NULL,
    agent_id    TEXT,
    plugin_id   TEXT,
    event_type  TEXT NOT NULL,
    details     TEXT,
    actor_role  TEXT,
    effective_sender TEXT,
    final_effective_sender_at_recipient TEXT,
    prev_row_hash TEXT,
    row_hash TEXT
);
"""


def _make_db() -> tuple[sqlite3.Connection, str]:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.executescript(_SCHEMA)
    return conn, path


def _insert_row(
    conn: sqlite3.Connection,
    *,
    ts: int = 1000,
    source: str = "plugin",
    agent_id: str = "pm-argus",
    plugin_id: str = "hermes",
    event_type: str = "send_message",
    details: str = "{}",
    actor_role: str | None = None,
    effective_sender: str | None = None,
    final_effective_sender_at_recipient: str | None = None,
    prev_row_hash: str | None = None,
    row_hash: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO audit_log "
        "(ts, source, agent_id, plugin_id, event_type, details, "
        "actor_role, effective_sender, final_effective_sender_at_recipient, "
        "prev_row_hash, row_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ts, source, agent_id, plugin_id, event_type, details,
         actor_role, effective_sender, final_effective_sender_at_recipient,
         prev_row_hash, row_hash),
    )
    conn.commit()
    return cur.lastrowid  # type: ignore[return-value]


def _row_dict(
    *,
    ts: int = 1000,
    source: str = "plugin",
    agent_id: str = "pm-argus",
    plugin_id: str = "hermes",
    event_type: str = "send_message",
    details: str = "{}",
    actor_role: str | None = None,
    effective_sender: str | None = None,
    final_effective_sender_at_recipient: str | None = None,
) -> dict:
    return {
        "ts": ts, "source": source, "agent_id": agent_id, "plugin_id": plugin_id,
        "event_type": event_type, "details": details, "actor_role": actor_role,
        "effective_sender": effective_sender,
        "final_effective_sender_at_recipient": final_effective_sender_at_recipient,
    }


def test_empty_db() -> None:
    """Cell 1: empty audit_log → verify_chain returns None."""
    conn, path = _make_db()
    try:
        result = verify_chain(conn)
        assert result is None, f"expected None for empty DB; got {result!r}"
        print("PASS cell 1: empty DB → None")
    finally:
        conn.close()
        os.unlink(path)


def test_single_valid_row() -> None:
    """Cell 2: single row with prev_row_hash=GENESIS + valid row_hash → chain intact."""
    conn, path = _make_db()
    try:
        rd = _row_dict()
        expected_hash = compute_row_hash(GENESIS, rd)
        _insert_row(conn, prev_row_hash=GENESIS, row_hash=expected_hash)
        result = verify_chain(conn)
        assert result is None, f"expected None for valid single row; got {result!r}"
        print("PASS cell 2: single valid row → None")
    finally:
        conn.close()
        os.unlink(path)


def test_multi_row_valid_chain() -> None:
    """Cell 3: multi-row valid chain (GENESIS → row1 → row2 → row3) → None."""
    conn, path = _make_db()
    try:
        prev = GENESIS
        for i in range(3):
            rd = _row_dict(ts=1000 + i, details=f'{{"i":{i}}}')
            rh = compute_row_hash(prev, rd)
            _insert_row(conn, ts=1000 + i, details=f'{{"i":{i}}}',
                        prev_row_hash=prev, row_hash=rh)
            prev = rh
        result = verify_chain(conn)
        assert result is None, f"expected None for valid 3-row chain; got {result!r}"
        print("PASS cell 3: multi-row valid chain → None")
    finally:
        conn.close()
        os.unlink(path)


def test_chain_break_prev_hash_mismatch() -> None:
    """Cell 4: chain-break by prev_row_hash mismatch → ChainBreak with correct row_id."""
    conn, path = _make_db()
    try:
        rd0 = _row_dict(ts=1000)
        rh0 = compute_row_hash(GENESIS, rd0)
        _insert_row(conn, ts=1000, prev_row_hash=GENESIS, row_hash=rh0)

        rd1 = _row_dict(ts=1001)
        rh1 = compute_row_hash(rh0, rd1)
        broken_id = _insert_row(conn, ts=1001, prev_row_hash="WRONG_PREV", row_hash=rh1)

        result = verify_chain(conn)
        assert isinstance(result, ChainBreak), f"expected ChainBreak; got {result!r}"
        assert result.row_id == broken_id, f"wrong row_id: {result.row_id} != {broken_id}"
        assert result.expected_hash == rh0
        assert result.actual_hash == "WRONG_PREV"
        print(f"PASS cell 4: prev_hash mismatch → ChainBreak(row_id={broken_id})")
    finally:
        conn.close()
        os.unlink(path)


def test_chain_break_row_hash_recompute_mismatch() -> None:
    """Cell 5: chain-break by row_hash recompute mismatch → ChainBreak."""
    conn, path = _make_db()
    try:
        rd0 = _row_dict(ts=1000)
        bad_hash = "a" * 64  # wrong hash for the row
        tampered_id = _insert_row(conn, ts=1000, prev_row_hash=GENESIS, row_hash=bad_hash)

        result = verify_chain(conn)
        assert isinstance(result, ChainBreak), f"expected ChainBreak; got {result!r}"
        assert result.row_id == tampered_id
        # expected_hash is the recomputed hash; actual_hash is the stored (bad) hash
        expected_recomputed = compute_row_hash(GENESIS, rd0)
        assert result.expected_hash == expected_recomputed
        assert result.actual_hash == bad_hash
        print(f"PASS cell 5: row_hash recompute mismatch → ChainBreak(row_id={tampered_id})")
    finally:
        conn.close()
        os.unlink(path)


def test_pre_chain_rows_skipped() -> None:
    """Cell 6: pre-chain rows (row_hash NULL) intermixed → chain walk skips them."""
    conn, path = _make_db()
    try:
        # Insert 2 pre-chain rows (no hash)
        _insert_row(conn, ts=900)
        _insert_row(conn, ts=901)

        # Insert valid chain row
        rd = _row_dict(ts=1000)
        rh = compute_row_hash(GENESIS, rd)
        _insert_row(conn, ts=1000, prev_row_hash=GENESIS, row_hash=rh)

        result = verify_chain(conn)
        assert result is None, f"expected None (pre-chain rows skipped); got {result!r}"
        print("PASS cell 6: pre-chain NULL rows skipped; chain intact")
    finally:
        conn.close()
        os.unlink(path)


def test_canonical_serialize_deterministic() -> None:
    """Cell 7: canonical_serialize produces bytes-exact output (sort_keys + separators + UTF-8)."""
    row = {
        "ts": 1234567890,
        "source": "plugin",
        "agent_id": "pm-argus",
        "plugin_id": "hermes",
        "event_type": "send_message",
        "details": '{"target":"ceo-1"}',
        "actor_role": "pm",
        "effective_sender": None,
        "final_effective_sender_at_recipient": "pm-argus",
    }
    result = canonical_serialize(row)
    # Reconstruct manually — sort_keys guarantees alphabetical field order
    expected_dict = {k: row.get(k) for k in (
        "ts", "source", "agent_id", "plugin_id", "event_type", "details",
        "actor_role", "effective_sender", "final_effective_sender_at_recipient",
    )}
    expected = json.dumps(
        expected_dict, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    assert result == expected, (
        f"canonical_serialize mismatch:\n  got: {result!r}\n  want: {expected!r}"
    )

    # Verify sort_keys: keys should be in sorted order in output
    decoded = json.loads(result.decode("utf-8"))
    assert list(decoded.keys()) == sorted(decoded.keys())
    print("PASS cell 7: canonical_serialize bytes-exact + sort_keys verified")


def test_compute_row_hash_matches_manual_sha256() -> None:
    """Cell 8: compute_row_hash matches manual SHA-256 of known prev⊕canonical bytes."""
    prev_hash = GENESIS
    row = _row_dict(ts=9999, agent_id="tl-hermes-migration")
    result = compute_row_hash(prev_hash, row)

    # Manual recompute
    canonical_bytes = canonical_serialize(row)
    manual = hashlib.sha256(prev_hash.encode("utf-8") + canonical_bytes).hexdigest()
    assert result == manual, f"compute_row_hash mismatch: {result!r} != {manual!r}"
    assert len(result) == 64  # SHA-256 hex digest is always 64 chars
    print(f"PASS cell 8: compute_row_hash == manual SHA-256 ({result[:16]}...)")


def main() -> int:
    test_empty_db()
    test_single_valid_row()
    test_multi_row_valid_chain()
    test_chain_break_prev_hash_mismatch()
    test_chain_break_row_hash_recompute_mismatch()
    test_pre_chain_rows_skipped()
    test_canonical_serialize_deterministic()
    test_compute_row_hash_matches_manual_sha256()
    print("\nPASS: all 8 audit_reader cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
