"""Smoke-test: argus_internal_signals helper module — content formatting + emit-shim integration."""
import asyncio
import os
import sqlite3
import tempfile

from argus.plugin.argus_internal_signals import (
    _write_audit_row,
    emit_internal_signal,
    format_internal_signal_content,
)


def main() -> int:
    # Content formatting
    assert format_internal_signal_content("session_stalled", '{"agent_id": "tl-xxx"}') == \
        'internal:session_stalled:{"agent_id": "tl-xxx"}'
    assert format_internal_signal_content("plugin_unhealthy", "plugin=workforce") == \
        "internal:plugin_unhealthy:plugin=workforce"
    # emit_internal_signal returns the shim's placeholder envelope at wave-1
    response = asyncio.run(emit_internal_signal(
        signal_name="session_stalled",
        target="pm-argus",
        payload='{"agent_id": "test-stalled"}',
    ))
    assert response.get("status") == "not_wired"  # wave-1 shim placeholder
    print("PASS: argus_internal_signals smoke")

    # Real audit-write verification (banked feedback_skeleton_pass_not_runtime_pass):
    # SELECT from audit_log AFTER write to prove row presence — function-call-returns ≠ correctness.
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE audit_log (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        ts          INTEGER NOT NULL,
        source      TEXT NOT NULL CHECK (source IN ('core', 'plugin')),
        agent_id    TEXT,
        plugin_id   TEXT,
        event_type  TEXT NOT NULL,
        details     TEXT
    );
    """)
    _write_audit_row(
        conn,
        "session_stalled",
        "pm-argus",
        "internal:session_stalled:test",
        {"status": "not_wired"},
    )
    rows = conn.execute(
        "SELECT id FROM audit_log WHERE event_type='argus_internal_signal'"
        " AND details LIKE '%session_stalled%'"
    ).fetchall()
    assert len(rows) >= 1, "expected 1+ audit_log rows post _write_audit_row; got 0"
    print(f"PASS: audit_log row written + verified ({len(rows)} rows)")

    conn.close()
    os.unlink(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
