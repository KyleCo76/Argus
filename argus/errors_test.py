"""RejectError smoke-test — shape, frozen, import, audit-row integration.

Tests:
 1. Importable from argus.errors.
 2. Shape: exactly {reason, human_message, correction_hint}.
 3. Frozen: assigning a field raises FrozenInstanceError.
 4. Sample rejection emits exactly ONE audit row via the existing _write_audit_row chain.

Run: .venv/bin/python argus/errors_test.py
"""

import dataclasses
import os
import sqlite3
import tempfile


def test_import_and_shape() -> None:
    """Cell 1: importable from argus.errors; has the 3 required fields."""
    from argus.errors import RejectError

    err = RejectError(
        reason="crew_not_owned_by_caller",
        human_message="You do not own this crew.",
        correction_hint="Only the crew's parent may dismiss it.",
    )
    assert err.reason == "crew_not_owned_by_caller"
    assert err.human_message == "You do not own this crew."
    assert err.correction_hint == "Only the crew's parent may dismiss it."

    fields = {f.name for f in dataclasses.fields(err)}
    assert fields == {"reason", "human_message", "correction_hint"}, (
        f"unexpected field set: {fields}"
    )
    print("PASS cell 1: RejectError importable + 3-field shape correct")


def test_frozen() -> None:
    """Cell 2: RejectError is frozen — assigning a field raises FrozenInstanceError."""
    from argus.errors import RejectError

    err = RejectError(
        reason="test_frozen",
        human_message="immutable",
        correction_hint="cannot change",
    )
    try:
        err.reason = "mutated"  # type: ignore[misc]
        raise AssertionError("expected FrozenInstanceError; assignment succeeded")
    except dataclasses.FrozenInstanceError:
        pass
    print("PASS cell 2: frozen — assignment raises FrozenInstanceError")


def test_is_exception() -> None:
    """Cell 3: RejectError is an Exception subclass (can be raised/caught)."""
    from argus.errors import RejectError

    try:
        raise RejectError(
            reason="can_be_raised",
            human_message="test raise",
            correction_hint="catch it",
        )
    except RejectError as e:
        assert e.reason == "can_be_raised"
    print("PASS cell 3: RejectError is a raisable/catchable Exception")


def test_sample_rejection_emits_audit_row() -> None:
    """Cell 4: a sample rejection emits exactly ONE audit row via _write_audit_row.

    Demonstrates the contract: RejectError is constructed; call site writes the
    audit row using the existing _write_audit_row chain; exactly one row lands
    with the hash chain intact.
    """
    import json

    from argus.db.schema import apply_pending_migrations
    from argus.errors import RejectError
    from argus.plugin.argus_internal_signals import _write_audit_row

    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "argus.db")
        apply_pending_migrations(db_path)
        os.environ["ARGUS_DATA_DIR"] = tmp
        try:
            # Construct the rejection (call site responsibility)
            rejection = RejectError(
                reason="crew_not_owned_by_caller",
                human_message="You do not own crew 'alpha'.",
                correction_hint="Only the crew's parent (tl-foo) may dismiss it.",
            )
            # Call site writes the audit row — one row per rejection
            _write_audit_row(
                source="plugin",
                agent_id="pm-artemis",
                plugin_id="workforce",
                event_type="rejection",
                details=json.dumps({
                    "reason": rejection.reason,
                    "caller": "pm-artemis",
                    "target": "crew/alpha",
                }),
            )
        finally:
            del os.environ["ARGUS_DATA_DIR"]

        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute(
                "SELECT id, agent_id, event_type, row_hash FROM audit_log"
                " WHERE event_type='rejection'"
            ).fetchall()
            assert len(rows) == 1, f"expected exactly 1 audit row; got {len(rows)}"
            row_id, agent_id, event_type, row_hash = rows[0]
            assert agent_id == "pm-artemis", f"wrong agent_id: {agent_id!r}"
            assert event_type == "rejection"
            assert row_hash is not None, "expected row_hash to be set (chain active)"
            print(
                f"PASS cell 4: rejection emits 1 audit row "
                f"(id={row_id}, row_hash={row_hash[:16]}...)"
            )
        finally:
            conn.close()


def main() -> int:
    test_import_and_shape()
    test_frozen()
    test_is_exception()
    test_sample_rejection_emits_audit_row()
    print("\nPASS: all 4 RejectError cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
