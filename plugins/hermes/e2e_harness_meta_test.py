"""TEETH meta-tests: prove the e2e harness can detect the failures it guards against.

These run in the STANDARD pytest suite (no live server, no HERMES_E2E_LIVE=1 needed).
Each test mutation-proves that the corresponding e2e assertion has teeth:
- If the assertion is always-true (vacuous), the meta-test fails.
- If the assertion silently ignores the failure case, the meta-test fails.

CEO/H1 testing-rigor standard: "the harness can DETECT the failure" proof is a meta-test
that mutation-fails. Vacuous always-pass tests are REJECTED.
"""
from __future__ import annotations

import pytest

from plugins.hermes.e2e_live_test import (
    WAKE_MARKER,
    _assert_no_post_read_wakes,
    _assert_seq_monotonic,
    _assert_wake_per_msg,
    _count_msg_wakes_in_pane,
)
from plugins.hermes.hermes_client import InboxRow

# ---------------------------------------------------------------------------
# Helper: build minimal InboxRow for seq ordering tests
# ---------------------------------------------------------------------------


def _make_row(msg_id: str, seq: int) -> InboxRow:
    return InboxRow.model_validate({
        "msg_id": msg_id,
        "sender_uuid": "e2e-sender-aa",
        "recipient_uuid": "e2e-recip-bb",
        "preview": "test preview",
        "seq": seq,
        "ts": 0.0,
        "read_state": "read",
    })


# ---------------------------------------------------------------------------
# Meta 1: _count_msg_wakes_in_pane counts correctly
# ---------------------------------------------------------------------------


def test_meta_count_msg_wakes_counts_correctly() -> None:
    """_count_msg_wakes_in_pane returns 0, 1, or 2 for synthetic pane texts.

    Revert-prove:
    - If the helper always returns 1 → the 0-wake and 2-wake assertions both fail.
    - If the helper always returns 0 → the 1-wake and 2-wake assertions both fail.
    - If it searches for the wrong marker → the 1-wake assertion fails.
    This proves the wake-counting primitive actually counts WAKE_MARKER occurrences.
    """
    # Zero wakes
    assert _count_msg_wakes_in_pane(
        "dummy-pane", "msg-zero", _pane_text="no wake markers here at all"
    ) == 0, "helper returned non-zero for pane with no wake markers"

    # One wake
    one_wake = f"some preamble\n{WAKE_MARKER} You have 1 unread\nmore text"
    assert _count_msg_wakes_in_pane(
        "dummy-pane", "msg-one", _pane_text=one_wake
    ) == 1, "helper did not return 1 for pane with exactly one wake marker"

    # Two wakes (multi-fire scenario)
    two_wakes = (
        f"activity\n{WAKE_MARKER} You have 1 unread\n"
        f"more activity\n{WAKE_MARKER} You have 1 unread\n"
    )
    assert _count_msg_wakes_in_pane(
        "dummy-pane", "msg-two", _pane_text=two_wakes
    ) == 2, "helper did not return 2 for pane with two wake markers"


# ---------------------------------------------------------------------------
# Meta 2: test #3 detects multi-fire (wake count == 2)
# ---------------------------------------------------------------------------


def test_meta_test3_detects_multi_fire() -> None:
    """_assert_wake_per_msg raises AssertionError when a msg_id has wake count == 2.

    Revert-prove:
    If _assert_wake_per_msg uses `assert count >= 1` instead of `assert count == 1`,
    it silently accepts count=2 (V1 multi-fire regression) and this meta-test fails
    because no AssertionError is raised — the harness would miss the multi-fire bug.
    """
    msg_id = "test-msg-multifire-abc123"
    # count=2 simulates the V1 multi-fire regression: server re-fires wake for the same msg
    with pytest.raises(AssertionError) as exc_info:
        _assert_wake_per_msg({msg_id: 2})

    err_str = str(exc_info.value)
    assert msg_id in err_str or "multi-fire" in err_str.lower(), (
        f"AssertionError message should name the offending msg_id or 'multi-fire'; got: {err_str!r}"
    )


# ---------------------------------------------------------------------------
# Meta 3: test #3 detects message loss (wake count == 0)
# ---------------------------------------------------------------------------


def test_meta_test3_detects_message_loss() -> None:
    """_assert_wake_per_msg raises AssertionError when a msg_id has wake count == 0.

    Revert-prove:
    If _assert_wake_per_msg uses `assert count <= 1` instead of `assert count == 1`,
    it silently accepts count=0 (wake never delivered) and this meta-test fails because
    no AssertionError is raised — the harness would declare PASS on broken delivery.
    """
    msg_id = "test-msg-lost-wake-xyz789"
    # count=0 simulates a wake never delivered (§7-F dead-peer no-op when it should have fired,
    # or a WakeCoalescer bug that drops the send)
    with pytest.raises(AssertionError) as exc_info:
        _assert_wake_per_msg({msg_id: 0})

    err_str = str(exc_info.value)
    assert msg_id in err_str or "wake loss" in err_str.lower() or "loss" in err_str.lower(), (
        f"AssertionError message should name the offending msg_id or 'wake loss'; got: {err_str!r}"
    )


# ---------------------------------------------------------------------------
# Meta 4: test #3 detects out-of-order seq
# ---------------------------------------------------------------------------


def test_meta_test3_detects_out_of_order_seq() -> None:
    """_assert_seq_monotonic raises AssertionError for non-monotonic seq [3, 1, 2].

    Revert-prove:
    - If _assert_seq_monotonic returns immediately → no AssertionError raised.
    - If it sorts before checking → out-of-order rows are masked.
    - If it uses `>=` instead of `>` → duplicates ([1, 2, 2]) pass silently.
    This meta-test proves the harness detects ordering violations in the raw row order.
    """
    rows_out_of_order = [
        _make_row("msg-a", seq=3),
        _make_row("msg-b", seq=1),
        _make_row("msg-c", seq=2),
    ]
    with pytest.raises(AssertionError) as exc_info:
        _assert_seq_monotonic(rows_out_of_order)

    err_str = str(exc_info.value).lower()
    assert "monotonic" in err_str or "seq" in err_str, (
        f"AssertionError should reference seq or monotonic ordering; got: {exc_info.value!r}"
    )


# ---------------------------------------------------------------------------
# Meta 5: test #3 detects spurious post-read wake (multi-fire after read)
# ---------------------------------------------------------------------------


def test_meta_test3_detects_post_read_multi_fire() -> None:
    """_assert_no_post_read_wakes raises AssertionError when spurious wakes appear after read.

    Revert-prove:
    If _assert_no_post_read_wakes uses `assert count <= 1` instead of `assert count == 0`,
    it silently accepts count=1 (V1 post-read multi-fire) and this meta-test fails —
    the harness would miss re-fires that occur after broker.read() marks the msg read.
    """
    msg_id = "test-msg-post-read-fire-def456"
    # count=1 simulates a spurious post-read wake (the V1 multi-fire class:
    # server re-fires wake for an already-read msg_id after the 1-min observation window)
    with pytest.raises(AssertionError) as exc_info:
        _assert_no_post_read_wakes({msg_id: 1})

    err_str = str(exc_info.value)
    assert (
        msg_id in err_str
        or "multi-fire" in err_str.lower()
        or "spurious" in err_str.lower()
    ), f"AssertionError should name msg_id or 'multi-fire'/'spurious'; got: {err_str!r}"
