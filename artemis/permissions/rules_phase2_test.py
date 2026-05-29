"""Phase-2 §2.6 authority rules test — C1, C2, REVERT-PROVE, 25-op regression.

Tests:
  C1  crew_create_self_only_rule: self allowed; primary cross-session DENIED;
      peer DENIED; {errand,crew,crewmate} callers DENIED.
  C2  lifecycle_authority_rule: self/ancestor/primary allowed;
      peer → PEER_LIFECYCLE_DENIED; descendant/unrelated DENIED.
  REVERT-PROVE: show the old crew_errand_rule WOULD allow what the new rule DENIES.
  25-OP REGRESSION: all 25 OP_RULE_REGISTRY entries have expected predicate/sub_code.

Run: .venv/bin/python argus/permissions/rules_phase2_test.py
"""
from __future__ import annotations

from artemis._interfaces import CallerContext
from artemis.permissions.rules import (
    OP_RULE_REGISTRY,
    PermissionSubCode,
    ResolvedRequest,
    action_rule,
    admin_rule,
    break_glass_rule,
    crew_create_self_only_rule,
    crew_errand_rule,
    errand_rule,
    lifecycle_authority_rule,
    primary_aux_depth_rule,
    primary_aux_spawn_rule,
    read_rule,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ctx(role: str = "pm", session_id: str = "caller-session") -> CallerContext:
    return {
        "caller_session_id": session_id,
        "caller_role": role,
        "target_plugin_id": "workforce",
        "issued_at": 1_700_000_000.0,
        "hmac_signature": "",
    }


def _req(
    role: str = "pm",
    relationship: str = "self",
    is_primary: bool = False,
    is_direct_parent: bool = False,
    break_glass: bool = False,
    caller_session_id: str = "caller-session",
    target_agent_id: str = "target-session",
) -> ResolvedRequest:
    return ResolvedRequest(
        caller_context=_ctx(role=role, session_id=caller_session_id),
        target_agent_id=target_agent_id,
        relationship=relationship,  # type: ignore[arg-type]
        is_primary=is_primary,
        is_direct_parent=is_direct_parent,
        break_glass_token_present=break_glass,
    )


# ---------------------------------------------------------------------------
# C1: crew_create_self_only_rule
# ---------------------------------------------------------------------------

def test_c1_self_allowed() -> None:
    """Self-relationship is always allowed regardless of role."""
    req = _req(role="pm", relationship="self")
    assert crew_create_self_only_rule(req) is True, "C1: self should be ALLOWED"
    print("PASS C1.1: self allowed")


def test_c1_primary_cross_session_denied() -> None:
    """Primary attempting create_crew on another session's crew is DENIED (§2.6 core change)."""
    req = _req(role="pm", relationship="ancestor", is_primary=True)
    assert crew_create_self_only_rule(req) is False, (
        "C1: primary cross-session create should be DENIED"
    )
    print("PASS C1.2: primary cross-session create denied")


def test_c1_primary_direct_parent_denied() -> None:
    """Primary as direct parent is DENIED — self-only removes is_direct_parent allowance."""
    req = _req(role="pm", relationship="ancestor", is_primary=True, is_direct_parent=True)
    assert crew_create_self_only_rule(req) is False, (
        "C1: is_direct_parent should NOT allow cross-session create"
    )
    print("PASS C1.3: direct parent denied (not self)")


def test_c1_peer_denied() -> None:
    """Peer callers are denied."""
    req = _req(role="pm", relationship="peer")
    assert crew_create_self_only_rule(req) is False, "C1: peer should be DENIED"
    print("PASS C1.4: peer denied")


def test_c1_errand_role_denied() -> None:
    """errand role denied — recursion guardrail."""
    req = _req(role="errand", relationship="self")
    assert crew_create_self_only_rule(req) is False, "C1: errand caller should be DENIED"
    print("PASS C1.5: errand role denied")


def test_c1_crew_role_denied() -> None:
    """crew role denied — recursion guardrail."""
    req = _req(role="crew", relationship="self")
    assert crew_create_self_only_rule(req) is False, "C1: crew caller should be DENIED"
    print("PASS C1.6: crew role denied")


def test_c1_crewmate_role_denied() -> None:
    """crewmate role denied — recursion guardrail."""
    req = _req(role="crewmate", relationship="self")
    assert crew_create_self_only_rule(req) is False, "C1: crewmate caller should be DENIED"
    print("PASS C1.7: crewmate role denied")


def test_c1_ancestor_non_primary_denied() -> None:
    """Non-primary ancestor caller is DENIED."""
    req = _req(role="pm", relationship="ancestor", is_primary=False)
    assert crew_create_self_only_rule(req) is False, (
        "C1: non-primary ancestor should be DENIED"
    )
    print("PASS C1.8: non-primary ancestor denied")


# ---------------------------------------------------------------------------
# C2: lifecycle_authority_rule
# ---------------------------------------------------------------------------

def test_c2_self_allowed() -> None:
    req = _req(role="pm", relationship="self")
    assert lifecycle_authority_rule(req) is True, "C2: self should be ALLOWED"
    print("PASS C2.1: self allowed")


def test_c2_ancestor_allowed() -> None:
    """ancestor = caller IS ancestor of target → target is caller's descendant → ALLOW."""
    req = _req(role="pm", relationship="ancestor", is_primary=False)
    assert lifecycle_authority_rule(req) is True, (
        "C2: ancestor (caller above target) should be ALLOWED"
    )
    print("PASS C2.2: ancestor (caller above target) allowed")


def test_c2_primary_allowed() -> None:
    """Primary wholesale: is_primary=True allows regardless of relationship."""
    for rel in ("peer", "descendant", "unrelated", "ancestor", "self"):
        req = _req(role="pm", relationship=rel, is_primary=True)
        assert lifecycle_authority_rule(req) is True, (
            f"C2: primary should be ALLOWED for relationship={rel!r}"
        )
    print("PASS C2.3: primary wholesale allowed for all relationships")


def test_c2_peer_denied() -> None:
    """Peer callers denied (PEER_LIFECYCLE_DENIED)."""
    req = _req(role="pm", relationship="peer", is_primary=False)
    assert lifecycle_authority_rule(req) is False, (
        "C2: peer should be DENIED (PEER_LIFECYCLE_DENIED)"
    )
    print("PASS C2.4: peer denied")


def test_c2_descendant_denied() -> None:
    """descendant = caller IS below target → target is caller's ancestor → DENY."""
    req = _req(role="pm", relationship="descendant", is_primary=False)
    assert lifecycle_authority_rule(req) is False, (
        "C2: descendant (caller below target) should be DENIED"
    )
    print("PASS C2.5: descendant (caller below target) denied")


def test_c2_unrelated_denied() -> None:
    req = _req(role="pm", relationship="unrelated", is_primary=False)
    assert lifecycle_authority_rule(req) is False, "C2: unrelated should be DENIED"
    print("PASS C2.6: unrelated denied")


def test_c2_peer_lifecycle_denied_subcode_in_literal() -> None:
    """PEER_LIFECYCLE_DENIED must be in PermissionSubCode Literal (type checker + runtime)."""
    # Access the string directly to confirm it is part of the Literal's __args__
    import typing
    args = typing.get_args(PermissionSubCode)
    assert "PEER_LIFECYCLE_DENIED" in args, (
        f"PEER_LIFECYCLE_DENIED not in PermissionSubCode args: {args}"
    )
    assert "CREW_OP_SELF_ONLY" in args, (
        f"CREW_OP_SELF_ONLY not in PermissionSubCode args: {args}"
    )
    print("PASS C2.7: PEER_LIFECYCLE_DENIED + CREW_OP_SELF_ONLY in PermissionSubCode")


# ---------------------------------------------------------------------------
# REVERT-PROVE (LC-T32 mandatory): prove the §2.6 change actually denies what
# it must, and that the OLD rule would have allowed it.
# ---------------------------------------------------------------------------

def test_revert_prove_primary_cross_session() -> None:
    """REVERT-PROVE: old crew_errand_rule ALLOWS primary cross-session create;
    new crew_create_self_only_rule DENIES it. This test would FAIL if someone
    reverted create ops back to crew_errand_rule."""
    req = _req(role="pm", relationship="ancestor", is_primary=True, is_direct_parent=True)

    # Old rule would have allowed this (is_primary=True branch)
    assert crew_errand_rule(req) is True, (
        "REVERT-PROVE setup: crew_errand_rule must ALLOW primary cross-session create"
    )
    # New rule denies it (self-only)
    assert crew_create_self_only_rule(req) is False, (
        "REVERT-PROVE: crew_create_self_only_rule must DENY primary cross-session create"
    )
    print("PASS REVERT-PROVE: old rule allows, new rule denies primary cross-session create")


def test_revert_prove_lifecycle_bidirectional() -> None:
    """REVERT-PROVE (bidirectional): proves lifecycle_authority_rule cannot silently invert
    the ancestor/descendant direction.

    (a) relationship=='ancestor' (caller IS ancestor of target → acting DOWN-tree on a
        descendant) MUST be PERMITTED.
    (b) relationship=='descendant' (caller IS descendant of target → acting UP-tree on
        caller's own ancestor) MUST be DENIED.

    If someone inverts the predicate (swaps ancestor↔descendant), BOTH assertions fail.
    """
    # (a) acting down-tree on own descendant → PERMIT
    req_down = _req(role="pm", relationship="ancestor", is_primary=False)
    assert lifecycle_authority_rule(req_down) is True, (
        "REVERT-PROVE-lifecycle(a): acting down-tree (ancestor) must be PERMITTED"
    )
    # (b) acting up-tree on own ancestor → DENY
    req_up = _req(role="pm", relationship="descendant", is_primary=False)
    assert lifecycle_authority_rule(req_up) is False, (
        "REVERT-PROVE-lifecycle(b): acting up-tree (descendant) must be DENIED"
    )
    print(
        "PASS REVERT-PROVE-lifecycle: "
        "down-tree (ancestor) PERMITTED; up-tree (descendant) DENIED"
    )


def test_revert_prove_registry_create_ops_use_new_rule() -> None:
    """REVERT-PROVE: create ops use crew_create_self_only_rule, not crew_errand_rule."""
    for op in ("create_crew", "spawn_crew", "spawn_crewmate"):
        predicate, sub_code, rule_class = OP_RULE_REGISTRY[op]
        assert predicate is crew_create_self_only_rule, (
            f"REVERT-PROVE: {op} must use crew_create_self_only_rule; "
            f"got {predicate.__name__!r}"
        )
        assert sub_code == "CREW_OP_SELF_ONLY", (
            f"REVERT-PROVE: {op} sub_code must be CREW_OP_SELF_ONLY; got {sub_code!r}"
        )
        assert rule_class == "errand", (
            f"REVERT-PROVE: {op} rule_class must stay 'errand'; got {rule_class!r}"
        )
    print("PASS REVERT-PROVE: all 3 create ops routed through crew_create_self_only_rule")


# ---------------------------------------------------------------------------
# 25-op regression: all registry entries have the expected predicate + sub_code
# ---------------------------------------------------------------------------

_AP = "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY"
_EDP = "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY"

_EXPECTED_REGISTRY: dict[str, tuple[object, str, str]] = {
    # Read ops
    "get_session_state": (read_rule, "READ_NOT_PERMITTED", "read"),
    "tail_command": (read_rule, "READ_NOT_PERMITTED", "read"),
    "mcp_resource_sessions_read": (read_rule, "READ_NOT_PERMITTED", "read"),
    # Action ops
    "close_session": (action_rule, _AP, "action"),
    "interrupt_session": (action_rule, _AP, "action"),
    "compact_session": (action_rule, _AP, "action"),
    "run_command": (action_rule, _AP, "action"),
    "yield_session": (action_rule, _AP, "action"),
    # Errand ops
    "kill_errand": (errand_rule, _EDP, "errand"),
    "compact_errand": (errand_rule, _EDP, "errand"),
    "tail_errand_output": (errand_rule, _EDP, "errand"),
    "dispatch_errand": (errand_rule, "ERRAND_RECURSION_DENIED", "errand"),
    # Crew CREATE ops — §2.6 intentional delta (new rule)
    "create_crew": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    "spawn_crew": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    "spawn_crewmate": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    # Crew TARGET ops — unchanged (keep crew_errand_rule)
    "clear_crewmate": (crew_errand_rule, _EDP, "errand"),
    "kill_crewmate": (crew_errand_rule, _EDP, "errand"),
    "dismiss_crew": (crew_errand_rule, _EDP, "errand"),
    "kill_crew": (crew_errand_rule, _EDP, "errand"),
    # Admin ops
    "heartbeat": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    "yield_session__primary": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    "claim_session": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    # Break-glass ops
    "reclaim_session": (break_glass_rule, "BREAK_GLASS_REQUIRES_TOKEN", "break_glass"),
    "force_release_primary": (break_glass_rule, "BREAK_GLASS_REQUIRES_TOKEN", "break_glass"),
    # Fast-path: predicate identity check skipped (closure over lazy imports)
    "send_message_effective_sender": (
        None, "SIBLING_PM_IMPERSONATION_FORBIDDEN", "action"
    ),
    # Track D D2: primary-aux ops (3 new entries)
    "spawn_primary_aux": (
        primary_aux_spawn_rule, "PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY", "admin"
    ),
    "spawn_pm_session": (primary_aux_depth_rule, "PRIMARY_AUX_DEPTH_DENIED", "admin"),
    "spawn_tl_session": (primary_aux_depth_rule, "PRIMARY_AUX_DEPTH_DENIED", "admin"),
    # Phase 7: crew status observation tool (1 new entry)
    "artemis_crew_status": (action_rule, _AP, "action"),
    # Phase 8 Track-A: lifecycle + scheduling + send-keys (7 new entries — total 36)
    "artemis_self_wake": (action_rule, _AP, "action"),
    "artemis_schedule_message": (action_rule, _AP, "action"),
    "artemis_view_scheduled": (read_rule, "READ_NOT_PERMITTED", "read"),
    "artemis_cancel_schedule": (errand_rule, _EDP, "errand"),
    "artemis_relaunch": (lifecycle_authority_rule, "PEER_LIFECYCLE_DENIED", "action"),
    "artemis_close": (lifecycle_authority_rule, "PEER_LIFECYCLE_DENIED", "action"),
    "artemis_send_keys": (action_rule, _AP, "action"),
}


def test_25op_regression() -> None:
    """All 36 OP_RULE_REGISTRY entries have expected predicate + sub_code + rule_class.

    Baseline 25 ops (Track C) + 3 Track D D2 ops + 1 Phase 7 op + 7 Phase 8 Track-A ops.
    Track C delta: create_crew/spawn_crew/spawn_crewmate use crew_create_self_only_rule.
    Track D delta: spawn_primary_aux/spawn_pm_session/spawn_tl_session added (admin class).
    Phase 7 delta: artemis_crew_status added (action class).
    Phase 8 Track-A delta: 7 lifecycle/scheduling/send-keys ops added.
    """
    assert len(OP_RULE_REGISTRY) == 36, (
        f"Expected 36 ops in OP_RULE_REGISTRY, got {len(OP_RULE_REGISTRY)}: "
        f"{sorted(OP_RULE_REGISTRY)}"
    )
    assert set(OP_RULE_REGISTRY) == set(_EXPECTED_REGISTRY), (
        f"Registry op set mismatch.\n"
        f"Extra: {set(OP_RULE_REGISTRY) - set(_EXPECTED_REGISTRY)}\n"
        f"Missing: {set(_EXPECTED_REGISTRY) - set(OP_RULE_REGISTRY)}"
    )

    failures: list[str] = []
    for op, (exp_pred, exp_sub, exp_class) in _EXPECTED_REGISTRY.items():
        actual_pred, actual_sub, actual_class = OP_RULE_REGISTRY[op]
        if exp_pred is not None and actual_pred is not exp_pred:
            failures.append(
                f"  {op}: predicate expected {exp_pred.__name__!r}, "  # type: ignore[union-attr]
                f"got {actual_pred.__name__!r}"
            )
        if actual_sub != exp_sub:
            failures.append(
                f"  {op}: sub_code expected {exp_sub!r}, got {actual_sub!r}"
            )
        if actual_class != exp_class:
            failures.append(
                f"  {op}: rule_class expected {exp_class!r}, got {actual_class!r}"
            )

    if failures:
        print("FAIL 25-op regression:")
        for f in failures:
            print(f)
        raise SystemExit(1)

    print(f"PASS 25-op regression: all {len(OP_RULE_REGISTRY)} ops match expected table")


# ---------------------------------------------------------------------------
# Track D D2: primary-aux spawn + depth rules
# ---------------------------------------------------------------------------

def test_d2_spawn_primary_aux_primary_allowed() -> None:
    """spawn_primary_aux: primary (is_primary=True) is ALLOWED."""
    req = _req(role="pm", relationship="ancestor", is_primary=True)
    assert primary_aux_spawn_rule(req) is True, (
        "D2: primary should be ALLOWED to spawn primary-aux"
    )
    print("PASS D2.1: primary allowed to spawn primary-aux")


def test_d2_spawn_primary_aux_non_primary_denied() -> None:
    """spawn_primary_aux: non-primary is DENIED."""
    req = _req(role="pm", relationship="ancestor", is_primary=False)
    assert primary_aux_spawn_rule(req) is False, (
        "D2: non-primary should be DENIED spawning primary-aux"
    )
    print("PASS D2.2: non-primary denied to spawn primary-aux")


def test_d2_primary_aux_spawn_pm_denied() -> None:
    """spawn_pm_session: primary-aux caller is DENIED (depth bound)."""
    req = _req(role="primary-aux", relationship="ancestor", is_primary=False)
    assert primary_aux_depth_rule(req) is False, (
        "D2: primary-aux should be DENIED spawning PM session"
    )
    print("PASS D2.3: primary-aux denied spawning PM session")


def test_d2_primary_aux_spawn_tl_denied() -> None:
    """spawn_tl_session: primary-aux caller is DENIED (depth bound)."""
    req = _req(role="primary-aux", relationship="ancestor", is_primary=False)
    assert primary_aux_depth_rule(req) is False, (
        "D2: primary-aux should be DENIED spawning TL session"
    )
    print("PASS D2.4: primary-aux denied spawning TL session")


def test_d2_primary_caller_spawn_pm_allowed() -> None:
    """spawn_pm_session: primary (is_primary=True) and not primary-aux → ALLOWED."""
    req = _req(role="pm", relationship="ancestor", is_primary=True)
    assert primary_aux_depth_rule(req) is True, (
        "D2: primary (non-aux) should be ALLOWED to spawn PM session"
    )
    print("PASS D2.5: primary (non-aux) allowed spawning PM session")


def test_d2_revert_prove_depth_rule() -> None:
    """REVERT-PROVE (LC-T32) Track D: admin_rule ALLOWS primary-aux with is_primary=True;
    primary_aux_depth_rule DENIES all primary-aux callers regardless of is_primary.

    This test fails if spawn_pm_session/spawn_tl_session revert to admin_rule —
    proving the depth-bound predicate is load-bearing for primary-aux containment.
    """
    # Scenario: primary-aux caller that somehow has is_primary=True (edge case)
    req = _req(role="primary-aux", relationship="ancestor", is_primary=True)

    # admin_rule (reverted) would ALLOW (is_primary=True)
    assert admin_rule(req) is True, (
        "REVERT-PROVE setup: admin_rule must ALLOW is_primary=True caller"
    )
    # primary_aux_depth_rule (current) must DENY (role=primary-aux overrides is_primary)
    assert primary_aux_depth_rule(req) is False, (
        "REVERT-PROVE: primary_aux_depth_rule must DENY primary-aux caller"
        " even with is_primary=True"
    )
    print(
        "PASS REVERT-PROVE D2: admin_rule allows; primary_aux_depth_rule denies"
        " primary-aux caller regardless of is_primary"
    )


def test_d2_registry_ops_use_correct_predicates() -> None:
    """REVERT-PROVE: Track D ops are registered with correct predicates."""
    # spawn_primary_aux uses primary_aux_spawn_rule
    pred, sub, cls = OP_RULE_REGISTRY["spawn_primary_aux"]
    assert pred is primary_aux_spawn_rule, (
        f"spawn_primary_aux must use primary_aux_spawn_rule; got {pred.__name__!r}"
    )
    assert sub == "PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY"
    assert cls == "admin"

    # spawn_pm_session uses primary_aux_depth_rule
    pred, sub, cls = OP_RULE_REGISTRY["spawn_pm_session"]
    assert pred is primary_aux_depth_rule, (
        f"spawn_pm_session must use primary_aux_depth_rule; got {pred.__name__!r}"
    )
    assert sub == "PRIMARY_AUX_DEPTH_DENIED"
    assert cls == "admin"

    # spawn_tl_session uses primary_aux_depth_rule
    pred, sub, cls = OP_RULE_REGISTRY["spawn_tl_session"]
    assert pred is primary_aux_depth_rule, (
        f"spawn_tl_session must use primary_aux_depth_rule; got {pred.__name__!r}"
    )
    assert sub == "PRIMARY_AUX_DEPTH_DENIED"
    assert cls == "admin"

    print("PASS D2 registry: all 3 Track D ops use correct predicates + sub_codes")


def test_d2_new_subcodes_in_literal() -> None:
    """PRIMARY_AUX_* sub-codes must be in PermissionSubCode Literal."""
    import typing
    args = typing.get_args(PermissionSubCode)
    assert "PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY" in args, (
        f"PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY not in PermissionSubCode: {args}"
    )
    assert "PRIMARY_AUX_DEPTH_DENIED" in args, (
        f"PRIMARY_AUX_DEPTH_DENIED not in PermissionSubCode: {args}"
    )
    print("PASS D2: PRIMARY_AUX_* sub-codes present in PermissionSubCode Literal")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def _run_all() -> None:
    test_c1_self_allowed()
    test_c1_primary_cross_session_denied()
    test_c1_primary_direct_parent_denied()
    test_c1_peer_denied()
    test_c1_errand_role_denied()
    test_c1_crew_role_denied()
    test_c1_crewmate_role_denied()
    test_c1_ancestor_non_primary_denied()

    test_c2_self_allowed()
    test_c2_ancestor_allowed()
    test_c2_primary_allowed()
    test_c2_peer_denied()
    test_c2_descendant_denied()
    test_c2_unrelated_denied()
    test_c2_peer_lifecycle_denied_subcode_in_literal()

    test_revert_prove_primary_cross_session()
    test_revert_prove_lifecycle_bidirectional()
    test_revert_prove_registry_create_ops_use_new_rule()

    test_25op_regression()

    # Track D D2: primary-aux spawn + depth
    test_d2_spawn_primary_aux_primary_allowed()
    test_d2_spawn_primary_aux_non_primary_denied()
    test_d2_primary_aux_spawn_pm_denied()
    test_d2_primary_aux_spawn_tl_denied()
    test_d2_primary_caller_spawn_pm_allowed()
    test_d2_revert_prove_depth_rule()
    test_d2_registry_ops_use_correct_predicates()
    test_d2_new_subcodes_in_literal()

    print("\nPASS: all rules_phase2 tests")


if __name__ == "__main__":
    _run_all()
