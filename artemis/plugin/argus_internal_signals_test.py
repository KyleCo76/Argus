"""Smoke-test: argus_internal_signals helper module — content formatting + emit-shim integration."""
import asyncio
import os
import sqlite3
import tempfile

from artemis.plugin.argus_internal_signals import (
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
    # emit_internal_signal calls V3 send_message(target, payload, effective_sender). With no
    # caller context bound (unit test, no daemon), send_message returns the acl_unavailable
    # envelope. The load-bearing point: emit completes WITHOUT TypeError — run#1 regression had
    # stale message_type/urgency kwargs that crashed EVERY emit. NON-VACUOUS: restoring those
    # kwargs re-introduces the TypeError → this assertion would fail (emit raises, not returns).
    response = asyncio.run(emit_internal_signal(
        signal_name="session_stalled",
        target="pm-argus",
        payload='{"agent_id": "test-stalled"}',
    ))
    assert isinstance(response, dict), f"expected dict response; got {type(response)!r}"
    assert response.get("error") == "acl_unavailable", \
        f"expected acl_unavailable (no caller ctx in unit test); got {response!r}"
    print("PASS: argus_internal_signals smoke (emit completes; V3 send_message sig)")

    # Real audit-write verification (banked feedback_skeleton_pass_not_runtime_pass):
    # Use ARTEMIS_DATA_DIR env var to redirect _write_audit_row to a temp DB.
    # apply_pending_migrations runs all migrations (incl 0007+0008) so the schema
    # includes actor_role, effective_sender, final_effective_sender_at_recipient,
    # prev_row_hash, row_hash columns added in II.7 W3.
    with tempfile.TemporaryDirectory() as tmp_dir:
        from artemis.db.schema import apply_pending_migrations
        db_path = os.path.join(tmp_dir, "artemis.db")
        apply_pending_migrations(db_path)

        os.environ["ARTEMIS_DATA_DIR"] = tmp_dir
        try:
            _write_audit_row(
                source="plugin",
                agent_id="pm-argus",
                plugin_id="hermes",
                event_type="argus_internal_signal",
                details='{"signal_name": "session_stalled", "target": "pm-argus"}',
            )
        finally:
            del os.environ["ARTEMIS_DATA_DIR"]

        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT id, agent_id, event_type, row_hash FROM audit_log"
            " WHERE event_type='argus_internal_signal'"
        ).fetchall()
        conn.close()

    assert len(rows) >= 1, "expected 1+ audit_log rows post _write_audit_row; got 0"
    row_id, agent_id, event_type, row_hash = rows[0]
    assert agent_id == "pm-argus", f"expected agent_id='pm-argus'; got {agent_id!r}"
    assert row_hash is not None, "expected row_hash to be set (chain active)"
    print(f"PASS: audit_log row written + verified ({len(rows)} rows; row_hash={row_hash[:16]}...)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
