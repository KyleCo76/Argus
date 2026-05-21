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

from argus.daemon.hierarchy_resolver import HierarchyResolver
from argus.permissions.effective_sender_rule import (
    SIBLING_PM_IMPERSONATION_FORBIDDEN,
    effective_sender_allowed,
)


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
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    _run_tests()
