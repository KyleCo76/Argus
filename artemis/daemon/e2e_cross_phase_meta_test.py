"""TEETH meta-tests: prove the Track D cross-phase e2e assertion helpers can
DETECT the failures they guard against (CEO/H1 standard — mirrors
plugins/hermes/e2e_harness_meta_test.py).

These run in the STANDARD pytest suite (no booted daemon needed). Each test
mutation-proves a helper has teeth: feed it the failure case and require a raise;
feed it the pass case and require NO raise. A vacuous always-pass helper fails
these meta-tests.
"""
from __future__ import annotations

import pytest

from artemis.daemon.e2e_cross_phase_test import (
    assert_http_status,
    assert_role_scoped_rows,
    assert_topic_broadcast,
)

# ---------------------------------------------------------------------------
# Meta 1: assert_topic_broadcast detects a MISSING topic
# ---------------------------------------------------------------------------


def test_meta_topic_broadcast_detects_missing_topic() -> None:
    """assert_topic_broadcast raises when the wanted topic is NOT in the capture.

    Revert-prove: if the helper always-passed (or matched a substring of a
    stringified blob), driving a capture list WITHOUT the topic would not raise
    and this meta-test fails — the harness would miss a dropped broadcast.
    """
    captured = [("argus.session.ctx_changed", {"five_hour_pct": 91.0})]
    with pytest.raises(AssertionError) as exc:
        assert_topic_broadcast(captured, "argus.budget.threshold_crossed")
    assert "argus.budget.threshold_crossed" in str(exc.value)


def test_meta_topic_broadcast_passes_when_present() -> None:
    """assert_topic_broadcast does NOT raise when the topic IS present.

    Revert-prove: if the helper always-raised, this would fail — proving the
    pass case is reachable (not a vacuous always-raise).
    """
    captured = [
        ("argus.session.ctx_changed", {"five_hour_pct": 91.0}),
        ("argus.budget.threshold_crossed", {"threshold": 90}),
    ]
    assert_topic_broadcast(captured, "argus.budget.threshold_crossed")


def test_meta_topic_broadcast_rejects_substring_false_positive() -> None:
    """A topic that is only a SUBSTRING of a captured topic must NOT pass — the
    helper does exact key membership, not substring containment.

    Revert-prove: if the helper used ``any(want in t for t, _ in captured)`` it
    would wrongly accept 'argus.session' (a prefix of the captured key); this
    meta-test would then fail to raise.
    """
    captured = [("argus.session.ctx_changed", {})]
    with pytest.raises(AssertionError):
        assert_topic_broadcast(captured, "argus.session")


# ---------------------------------------------------------------------------
# Meta 2: assert_http_status detects a mismatched status (exact, not >=)
# ---------------------------------------------------------------------------


def test_meta_http_status_detects_401_where_204_expected() -> None:
    """assert_http_status raises when a 401 is observed but 204 expected.

    Revert-prove: if the helper used ``>= 200 and < 500`` or always-passed, a 401
    where a 204 is required would slip through and this meta-test fails — the
    hook→daemon auth/accept distinction would be lost.
    """
    with pytest.raises(AssertionError) as exc:
        assert_http_status(401, 204, what="valid-token hook POST")
    assert "204" in str(exc.value) and "401" in str(exc.value)


def test_meta_http_status_detects_204_where_401_expected() -> None:
    """assert_http_status raises when a 204 is observed but 401 expected.

    Revert-prove: an auth-bypass regression (204 on a bad token) must be caught;
    if the helper ignored the expected value this would not raise.
    """
    with pytest.raises(AssertionError):
        assert_http_status(204, 401, what="missing-token hook POST")


def test_meta_http_status_passes_on_exact_match() -> None:
    """assert_http_status does NOT raise on an exact match (pass case reachable)."""
    assert_http_status(204, 204, what="valid-token hook POST")


# ---------------------------------------------------------------------------
# Meta 3: assert_role_scoped_rows detects a LEAK and a MISSING-self
# ---------------------------------------------------------------------------


def test_meta_role_scoped_detects_leak() -> None:
    """assert_role_scoped_rows raises when the forbidden agent is visible (leak).

    Revert-prove: if the visible-set check collapsed to 'return all sessions'
    (role-scope removed), the forbidden agent would appear and a vacuous helper
    would not raise — this meta-test fails, missing the scope leak.
    """
    rows = [{"agent_id": "tl-a"}, {"agent_id": "worker-x"}]  # worker-x = leak
    with pytest.raises(AssertionError) as exc:
        assert_role_scoped_rows(rows, caller_agent_id="tl-a", forbidden_agent_id="worker-x")
    assert "worker-x" in str(exc.value)


def test_meta_role_scoped_detects_missing_self() -> None:
    """assert_role_scoped_rows raises when the caller's own row is absent.

    Revert-prove: a helper that only checked 'no leak' would accept a result that
    silently dropped the caller's own row (an over-restriction bug); this
    meta-test proves the self-visibility leg has teeth.
    """
    rows = [{"agent_id": "pm-a"}]  # caller tl-a missing
    with pytest.raises(AssertionError):
        assert_role_scoped_rows(rows, caller_agent_id="tl-a", forbidden_agent_id="worker-x")


def test_meta_role_scoped_passes_on_correct_scope() -> None:
    """assert_role_scoped_rows does NOT raise when caller is present + no leak."""
    rows = [{"agent_id": "tl-a"}, {"agent_id": "pm-a"}]  # self + parent, no worker-x
    assert_role_scoped_rows(rows, caller_agent_id="tl-a", forbidden_agent_id="worker-x")
