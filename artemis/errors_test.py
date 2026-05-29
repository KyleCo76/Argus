"""RejectError smoke-test — shape, raise patterns, import, audit-row integration.

Tests:
 1. Importable from artemis.errors.
 2. Shape: exactly {reason, human_message, correction_hint}.
 3. Raise patterns (FrozenInstanceError-fix regression): plain raise, raise X from Y,
    and .with_traceback() all work WITHOUT FrozenInstanceError.
 4. Sample rejection emits exactly ONE audit row via the existing _write_audit_row chain.

Run: .venv/bin/python argus/errors_test.py
"""

import dataclasses
import os
import sqlite3
import sys
import tempfile


def test_import_and_shape() -> None:
    """Cell 1: importable from artemis.errors; has the 3 required fields."""
    from artemis.errors import RejectError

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


def test_raise_patterns_no_frozeninstanceerror() -> None:
    """Cell 2: raise/re-raise patterns work WITHOUT FrozenInstanceError.

    With @dataclass(frozen=True), Python's exception machinery auto-mutates
    __traceback__ on raise and __cause__/__context__ on 'raise X from Y',
    causing FrozenInstanceError. Dropping frozen=True (keeping slots=True) fixes
    this. Three patterns all verified:
      - plain raise + catch
      - raise OtherError from caught_reject_error (chained)
      - RejectError(...).with_traceback(tb)
    """
    from artemis.errors import RejectError

    # Pattern 1: plain raise
    raised_ok = False
    try:
        raise RejectError(
            reason="handoff_pointer_overflow",
            human_message="test plain raise",
            correction_hint="n/a",
        )
    except RejectError as e:
        assert e.reason == "handoff_pointer_overflow"
        raised_ok = True
    assert raised_ok, "plain raise did not raise RejectError"

    # Pattern 2: raise OtherError from caught RejectError (chained exception)
    try:
        try:
            raise RejectError(
                reason="inner_reason",
                human_message="inner reject",
                correction_hint="n/a",
            )
        except RejectError as inner:
            raise RuntimeError("outer") from inner
    except RuntimeError as outer:
        cause = outer.__cause__
        assert isinstance(cause, RejectError), (
            f"expected __cause__ to be RejectError; got {type(cause)}"
        )
        assert cause.reason == "inner_reason"

    # Pattern 3: .with_traceback()
    try:
        raise ValueError("seed traceback")
    except ValueError:
        tb = sys.exc_info()[2]

    chained = RejectError(
        reason="with_tb_test",
        human_message="testing with_traceback",
        correction_hint="n/a",
    )
    try:
        raise chained.with_traceback(tb)
    except RejectError as e:
        assert e.reason == "with_tb_test"

    print("PASS cell 2: raise patterns (plain, chained, with_traceback) — no FrozenInstanceError")


def test_is_exception() -> None:
    """Cell 3: RejectError is an Exception subclass (can be raised/caught)."""
    from artemis.errors import RejectError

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

    from artemis.db.schema import apply_pending_migrations
    from artemis.errors import RejectError
    from artemis.plugin.argus_internal_signals import _write_audit_row

    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "artemis.db")
        apply_pending_migrations(db_path)
        os.environ["ARTEMIS_DATA_DIR"] = tmp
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
            del os.environ["ARTEMIS_DATA_DIR"]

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
    test_raise_patterns_no_frozeninstanceerror()
    test_is_exception()
    test_sample_rejection_emits_audit_row()
    print("\nPASS: all 4 RejectError cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
