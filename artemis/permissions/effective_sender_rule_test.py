"""Smoke test for effective_sender_allowed — 12-row matrix per W1 §C.3.

Strategy 1 prong (a): bare-Python driver (no pytest). Run via:
  .venv/bin/python argus/permissions/effective_sender_rule_test.py

Hierarchy for test cases (stub HierarchyResolver hardcodes ancestry):
  ceo-1
    pm-argus
      tl-hermes-migration
        ii7-joint-design-memo-w1
    pm-hermes               (sibling of pm-argus)
      tl-ii2-router-w1      (worker under pm-hermes tree)
"""
from __future__ import annotations

from pathlib import Path

from artemis._interfaces import CallerContext
from artemis.daemon.hierarchy_resolver import HierarchyResolver
from artemis.permissions.effective_sender_rule import (
    SIBLING_PM_IMPERSONATION_FORBIDDEN,
    effective_sender_allowed,
)
from artemis.permissions.rules import ResolvedRequest, evaluate


class _StubHierarchyResolver(HierarchyResolver):
    """Stub resolver with hardcoded ancestry for test matrix. No DB access."""

    _PARENT: dict[str, str | None] = {
        "ceo-1": None,
        "pm-argus": "ceo-1",
        "pm-hermes": "ceo-1",
        "tl-hermes-migration": "pm-argus",
        "ii7-joint-design-memo-w1": "tl-hermes-migration",
        "tl-ii2-router-w1": "pm-hermes",
    }

    def __init__(self) -> None:
        super().__init__(db_path=Path("/nonexistent"))

    def is_descendant(self, agent_id: str, ancestor_id: str) -> bool:
        current: str | None = agent_id
        seen: set[str] = {agent_id}
        while True:
            parent = self._PARENT.get(current)  # type: ignore[arg-type]
            if parent is None:
                return False
            if parent == ancestor_id:
                return True
            if parent in seen:
                return False
            seen.add(parent)
            current = parent

    def is_sibling_pm(self, a: str, b: str) -> bool:
        if a == b:
            return False
        if not (a.startswith("pm-") and b.startswith("pm-")):
            return False
        return not self.is_descendant(b, a) and not self.is_descendant(a, b)


class _TrackingResolver(_StubHierarchyResolver):
    """Wraps _StubHierarchyResolver and records whether is_sibling_pm was invoked.

    Non-vacuity probe: if effective_sender_rule.py:40-41 are deleted, is_sibling_pm
    is never called — sibling_pm_called stays False → assertion in
    test_sibling_pm_deny_non_vacuous fails, proving lines 40-41 are load-bearing.
    """

    def __init__(self) -> None:
        super().__init__()
        self.sibling_pm_called = False
        self.sibling_pm_result: bool | None = None

    def is_sibling_pm(self, a: str, b: str) -> bool:
        result = super().is_sibling_pm(a, b)
        self.sibling_pm_called = True
        self.sibling_pm_result = result
        return result


def test_sibling_pm_deny_non_vacuous() -> None:
    """REGRESSION + REVERT-PROVE: sibling-PM deny is load-bearing (non-vacuous).

    Uses _TrackingResolver (faithful semantics + call recorder) to prove that
    effective_sender_rule.py:40-41 are actually exercised on the sibling-PM path.

    Non-vacuity: if lines 40-41 are deleted, is_sibling_pm is never called,
    sibling_pm_called stays False, and the assertion below FAILS — demonstrating
    that the explicit deny is not redundant with the fallthrough logic.

    3-step empirical proof (see report):
      (1) lines 40-41 in place    → test PASSES (sibling_pm_called=True)
      (2) lines 40-41 deleted     → test FAILS  (sibling_pm_called=False)
      (3) lines 40-41 restored    → test PASSES
    """
    stub = _TrackingResolver()
    result = effective_sender_allowed(
        caller_agent_id="pm-argus",
        caller_role="pm",
        proposed_effective_sender="pm-hermes",
        hierarchy_resolver=stub,
    )
    assert result is False, (
        f"sibling-PM impersonation MUST be denied; got {result!r}"
    )
    assert stub.sibling_pm_called, (
        "is_sibling_pm MUST be invoked on the sibling-PM code path "
        "(if this fails: effective_sender_rule.py:40-41 were deleted — "
        "the explicit sibling deny is absent)"
    )
    assert stub.sibling_pm_result is True, (
        f"is_sibling_pm(pm-argus, pm-hermes) must return True (they ARE siblings); "
        f"got {stub.sibling_pm_result!r}"
    )
    print(
        "PASS sibling-PM non-vacuous regression: denied + is_sibling_pm called + "
        "returned True (sibling confirmed: pm-argus ↔ pm-hermes)"
    )


def test_sibling_pm_deny_via_evaluate() -> None:
    """Verify sub_code=SIBLING_PM_IMPERSONATION_FORBIDDEN through the full evaluate() path.

    Exercises: evaluate() → _effective_sender_predicate → HierarchyResolver →
    effective_sender_allowed. With no DB on disk, is_descendant returns False
    for both directions → is_sibling_pm returns True for two pm- agents →
    explicit deny fires → PermissionResult(allowed=False, sub_code=SIBLING_PM_...).
    """
    ctx: CallerContext = {
        "caller_session_id": "pm-caller-session",
        "caller_role": "pm",
        "target_plugin_id": "hermes",
        "issued_at": 1_700_000_000.0,
        "hmac_signature": "",
    }
    request = ResolvedRequest(
        op_name="send_message_effective_sender",
        caller_context=ctx,
        target_agent_id="pm-victim",
        relationship="unrelated",  # inert on this path; see _RELATIONSHIP_UNUSED in tool_shim
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
        caller_agent_id="pm-caller",
        effective_sender_target="pm-victim",
    )
    perm = evaluate(request)
    assert perm.allowed is False, (
        f"sibling-PM impersonation via evaluate() must be denied; got allowed={perm.allowed!r}"
    )
    assert perm.sub_code == SIBLING_PM_IMPERSONATION_FORBIDDEN, (
        f"sub_code must be SIBLING_PM_IMPERSONATION_FORBIDDEN; got {perm.sub_code!r}"
    )
    print(
        f"PASS sibling-PM via evaluate(): allowed={perm.allowed}, "
        f"sub_code={perm.sub_code}"
    )


def _run_tests() -> None:
    resolver = _StubHierarchyResolver()
    cases = [
        # cell, caller_agent_id, caller_role, proposed_effective_sender, expected
        (1,  "ceo-1",                    "ceo",    "pm-argus",                  True),
        (2,  "ceo-1",                    "ceo",    "ii7-joint-design-memo-w1",  True),
        (3,  "pm-argus",                 "pm",     "tl-hermes-migration",       True),
        (4,  "pm-argus",                 "pm",     "pm-argus",                  True),
        (5,  "pm-argus",                 "pm",     "pm-hermes",                 False),
        (6,  "pm-argus",                 "pm",     "ceo-1",                     False),
        (7,  "tl-hermes-migration",      "tl",     "ii7-joint-design-memo-w1",  True),
        (8,  "tl-hermes-migration",      "tl",     "pm-argus",                  False),
        (9,  "tl-hermes-migration",      "tl",     "tl-ii2-router-w1",          False),
        (10, "ii7-joint-design-memo-w1", "worker", "ii7-joint-design-memo-w1",  True),
        (11, "ii7-joint-design-memo-w1", "worker", "pm-argus",                  False),
        (12, "errand-abc",               "errand", "pm-argus",                  False),
    ]

    passed = 0
    failed = 0
    for cell, caller, role, proposed, expected in cases:
        result = effective_sender_allowed(
            caller_agent_id=caller,
            caller_role=role,
            proposed_effective_sender=proposed,
            hierarchy_resolver=resolver,
        )
        ok = result == expected
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
            print(
                f"  {status} cell={cell}: caller={caller} role={role}"
                f" proposed={proposed} expected={expected} got={result}"
            )

    # Verify SIBLING_PM_IMPERSONATION_FORBIDDEN constant value
    assert SIBLING_PM_IMPERSONATION_FORBIDDEN == "SIBLING_PM_IMPERSONATION_FORBIDDEN", (
        f"constant mismatch: {SIBLING_PM_IMPERSONATION_FORBIDDEN!r}"
    )

    print(f"{passed}/{passed + failed} PASS")

    # #19 OPT-1 regression tests: non-vacuous sibling-PM deny
    test_sibling_pm_deny_non_vacuous()
    test_sibling_pm_deny_via_evaluate()

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    _run_tests()
