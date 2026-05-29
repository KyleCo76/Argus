"""Five sealed permission rule classes — Phase E core.

The router gate (W3) dispatches each MCP request through the op-type →
rule-class registry below. Each rule class is a sync predicate over a
resolved caller-context (caller_context + relationship + is_primary +
target_agent_id + claim_ids). Returns True to allow, False to deny.

Sealed invariants (do NOT relax without TL + PM coordination):
  - 5 rule classes ONLY. No 6th class. No merging.
  - Op-type → rule-class dispatch table SEALED (OP_RULE_REGISTRY below).
  - Each predicate is sync, side-effect-free, constant-time on the happy
    path (no I/O; consumes pre-resolved relationship from W1's ancestor
    walk).
  - Rule predicate sub-codes match the table at §4 of the worker brief —
    these are part of the MCP error contract surfaced to callers.
  - `parent_agent_id` is NEVER a function parameter — relationship is
    derived from caller_session_id + target_agent_id; the gate's W3
    layer infers the chain via registry walk + W1's ancestor_walk.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Final, Literal, Optional

from artemis._interfaces import CallerContext
from artemis.permissions.ancestor_walk import Relationship

_log = logging.getLogger(__name__)

# ----------------------------------------------------------------------------
# Rule class identifiers (sealed; matches plan §Phase-E lines 565-570)
# ----------------------------------------------------------------------------

RuleClass = Literal["read", "action", "errand", "admin", "break_glass"]


# ----------------------------------------------------------------------------
# Sub-code enum (sealed; matches §4 brief table; surfaced to callers)
# ----------------------------------------------------------------------------

PermissionSubCode = Literal[
    "READ_NOT_PERMITTED",
    "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY",
    "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
    "ERRAND_RECURSION_DENIED",
    "ADMIN_REQUIRES_PRIMARY",
    "BREAK_GLASS_REQUIRES_TOKEN",
    "SIBLING_PM_IMPERSONATION_FORBIDDEN",   # II.7 W2: effective_sender Fast-Path ACL
    "CREW_OP_SELF_ONLY",                    # §2.6 C1: create ops are self-scoped only
    "PEER_LIFECYCLE_DENIED",                # §2.6 C2: lifecycle authority rejects peer callers
    "PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY",    # Track D D2: only primary may spawn primary-aux
    "PRIMARY_AUX_DEPTH_DENIED",             # Track D D2: primary-aux may not spawn PM/TL/sub-TL
]


# ----------------------------------------------------------------------------
# Resolved request shape — what the gate passes into each predicate
# ----------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ResolvedRequest:
    """Everything a rule predicate needs to decide. Built by W3 from the
    raw CallerContext + ancestor_walk + registry lookups.

    Fields:
      - caller_context: F's sealed wire-shape CallerContext (immutable).
      - target_agent_id: the session id the caller wants to act on/read.
        For non-session-targeted ops (admin, break-glass), this may be
        the caller's own session id or a sentinel value.
      - relationship: caller↔target relationship resolved by W1's
        ancestor_walk.resolve_relationship().
      - is_primary: True iff caller is the daemon's primary CC session.
        Resolved by W3 from registry (W3 sets the bit; W2 consumes it).
      - is_direct_parent: True iff caller is target's IMMEDIATE parent
        (relationship == 'ancestor' AND target's parent_id == caller).
        Resolved by W3.
      - break_glass_token_present: True iff the request carries a valid
        break-glass token (W3 verifies; W2 consumes the bit).
    """

    caller_context: CallerContext
    target_agent_id: str
    relationship: Relationship
    is_primary: bool
    is_direct_parent: bool
    break_glass_token_present: bool
    # II.7 W2: effective_sender ACL fields; W4 populates for send_message_effective_sender op
    caller_agent_id: str = field(default="<unknown>")
    effective_sender_target: str = field(default="")
    # II.7 W3: op name for standalone evaluate() dispatch; "" = not set
    op_name: str = field(default="")


# ----------------------------------------------------------------------------
# Rule predicates (5 SEALED classes — each takes ResolvedRequest → bool)
# ----------------------------------------------------------------------------

def read_rule(req: ResolvedRequest) -> bool:
    """Read ops: ancestor OR peer OR primary."""
    return (
        req.is_primary
        or req.relationship in ("ancestor", "self")
        or req.relationship == "peer"
    )


def action_rule(req: ResolvedRequest) -> bool:
    """Action ops: ancestor OR primary. Peers DENIED (deliberate guardrail)."""
    return req.is_primary or req.relationship in ("ancestor", "self")


def errand_rule(req: ResolvedRequest) -> bool:
    """Errand-targeted ops: direct parent OR primary. Siblings + grandparents
    + peer-read all DENIED. Errand callers denied (recursion guardrail; CR-H MA1)."""
    if req.caller_context["caller_role"] == "errand":
        return False
    return req.is_primary or req.is_direct_parent or req.relationship == "self"


def crew_errand_rule(req: ResolvedRequest) -> bool:
    """Crew/Crewmate lifecycle ops: deny {errand, crew, crewmate} callers
    (recursion guardrail, R-I-3 default-DENY, pm-argus 2026-05-20).
    Direct parent or primary allowed. errand_rule is NOT extended so that
    dispatch_errand remains accessible to crew/crewmate callers (R-I-3)."""
    if req.caller_context["caller_role"] in {"errand", "crew", "crewmate"}:
        return False
    return req.is_primary or req.is_direct_parent or req.relationship == "self"


def crew_create_self_only_rule(req: ResolvedRequest) -> bool:
    """Crew CREATE ops: self-scoped only (§2.6 C1).

    No session — including primary — may create/spawn into another session's
    crew. The calling session is implicitly the owner. Deny {errand,crew,
    crewmate} callers (recursion guardrail), then allow ONLY relationship=='self'.
    Deliberately removes the is_primary and is_direct_parent allowances that
    crew_errand_rule has — this is the intentional §2.6 behavior change.
    """
    if req.caller_context["caller_role"] in {"errand", "crew", "crewmate"}:
        return False
    return req.relationship == "self"


def lifecycle_authority_rule(req: ResolvedRequest) -> bool:
    """Lifecycle authority predicate for artemis_relaunch / artemis_close (Phase 8 wires).

    Relationship semantics (IMPORTANT — easy to invert):
      'ancestor' = caller IS ancestor of target → target is caller's descendant → ALLOW.
      'descendant' = caller IS below target → target is caller's ancestor → DENY.

    Allow: self, ancestor (target is caller's descendant), is_primary (wholesale).
    Deny: peer (PEER_LIFECYCLE_DENIED), descendant (target above caller), unrelated.

    Primary-only artemis_close exception: primary may close ANY orphaned crew or
    crewmate regardless of tree position (not limited to descendants). This exception
    applies to close only, NOT to create/spawn. Since is_primary → True already covers
    wholesale, Phase 8 passes is_artemis_close context via the op_name in ResolvedRequest
    ('artemis_close') — no additional parameter needed here; the primary-wholesale branch
    subsumes the narrow close exception without extra logic.
    """
    if req.is_primary:
        return True
    # ancestor = caller IS above target → target is caller's descendant → permitted
    if req.relationship in ("self", "ancestor"):
        return True
    # peer → PEER_LIFECYCLE_DENIED; descendant/unrelated → denied
    return False


def admin_rule(req: ResolvedRequest) -> bool:
    """Admin / lifecycle-sensitive ops: primary-only."""
    return req.is_primary


def primary_aux_spawn_rule(req: ResolvedRequest) -> bool:
    """spawn_primary_aux op: ONLY the primary may spawn a primary-aux session (D2).

    admin-class: primary-only. Kept separate from admin_rule for semantic clarity
    and future primary-aux-specific invariant additions.
    """
    return req.is_primary


def primary_aux_depth_rule(req: ResolvedRequest) -> bool:
    """PM/TL/sub-TL spawn ops: denied if caller is primary-aux (D2 tree-depth bound).

    primary-aux may spawn workers/crews/crewmates but NOT high-tier sessions.
    Non-primary-aux callers: primary-only (admin-class semantics).

    REVERT-PROVE target: using admin_rule here would allow a primary-aux caller
    with is_primary=True to spawn PMs/TLs; primary_aux_depth_rule denies ALL
    primary-aux callers regardless of is_primary.
    """
    if req.caller_context["caller_role"] == "primary-aux":
        return False
    return req.is_primary


def break_glass_rule(req: ResolvedRequest) -> bool:
    """Break-glass: token-auth bypasses agent-hierarchy entirely. Audit
    log records every use (W3's denial path is bypassed when token is
    present + valid, so the AUDIT record on success is W3's responsibility;
    if the token is missing/invalid, this predicate returns False and
    the standard denial path fires)."""
    return req.break_glass_token_present


def _effective_sender_predicate(req: ResolvedRequest) -> bool:
    """ACL check for send_message effective_sender — L2 Fast-Path ACL.

    caller_agent_id from req.caller_agent_id (W4 populates from _CallerContext).
    proposed_effective_sender from req.effective_sender_target.
    HierarchyResolver constructed per-call (sync; depth ≤ 4 per hierarchy).
    """
    # lazy-import: breaks permissions/↔daemon/ circular load;
    # promote to top-level when permissions/→daemon/ dependency direction stabilizes
    from artemis.daemon.hierarchy_resolver import HierarchyResolver  # noqa: PLC0415
    from artemis.permissions.effective_sender_rule import effective_sender_allowed  # noqa: PLC0415
    return effective_sender_allowed(
        caller_agent_id=req.caller_agent_id,
        caller_role=req.caller_context["caller_role"],
        proposed_effective_sender=req.effective_sender_target,
        hierarchy_resolver=HierarchyResolver(),
    )


# ----------------------------------------------------------------------------
# Op-type → (rule_predicate, sub_code) registry (SEALED dispatch table)
# ----------------------------------------------------------------------------

RulePredicate = Callable[[ResolvedRequest], bool]

OP_RULE_REGISTRY: Final[
    dict[str, tuple[RulePredicate, PermissionSubCode, RuleClass]]
] = {
    # ── Read ops ──────────────────────────────────────────────────────────
    "get_session_state": (read_rule, "READ_NOT_PERMITTED", "read"),
    "tail_command": (read_rule, "READ_NOT_PERMITTED", "read"),
    "mcp_resource_sessions_read": (read_rule, "READ_NOT_PERMITTED", "read"),
    # ── Action ops ────────────────────────────────────────────────────────
    "close_session": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    "interrupt_session": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    "compact_session": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    "run_command": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    "yield_session": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    # ── Errand ops ────────────────────────────────────────────────────────
    "kill_errand": (
        errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    "compact_errand": (
        errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    "tail_errand_output": (
        errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    # Errand CREATE op (Workforce-dispatched at plugins/workforce/dispatch.py:199;
    # caller's session_id IS the parent of the errand-to-be-dispatched per
    # dispatch.py:212-227 — parent_agent_id INFERRED from caller's
    # X-Artemis-Agent-Id header, NEVER a tool argument). W3 target-self-default
    # (router_gate.py:316-334) means relationship='self' at gate-check time;
    # errand_rule allows self → any non-errand caller can dispatch own errand.
    # Errand callers denied via recursion guardrail in errand_rule (CR-H MA1).
    "dispatch_errand": (
        errand_rule,
        "ERRAND_RECURSION_DENIED",
        "errand",
    ),
    # ── Crew/Crewmate ops (reuse "errand" rule_class; sealed 5-class invariant) ─
    # CREATE ops: §2.6 self-only — no session (including primary) may create/spawn
    # into another session's crew. crew_create_self_only_rule replaces
    # crew_errand_rule here; the 4 TARGET ops below keep crew_errand_rule.
    "create_crew": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    "spawn_crew": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    "spawn_crewmate": (crew_create_self_only_rule, "CREW_OP_SELF_ONLY", "errand"),
    # Target ops: direct-parent or primary; same role-deny set (R-I-3).
    "clear_crewmate": (
        crew_errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    "kill_crewmate": (
        crew_errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    "dismiss_crew": (
        crew_errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    "kill_crew": (
        crew_errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    # ── Admin ops ─────────────────────────────────────────────────────────
    "heartbeat": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    "yield_session__primary": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    "claim_session": (admin_rule, "ADMIN_REQUIRES_PRIMARY", "admin"),
    # ── Break-glass ops ───────────────────────────────────────────────────
    "reclaim_session": (break_glass_rule, "BREAK_GLASS_REQUIRES_TOKEN", "break_glass"),
    "force_release_primary": (
        break_glass_rule,
        "BREAK_GLASS_REQUIRES_TOKEN",
        "break_glass",
    ),
    # ── II.7 Fast-Path ACL (send-as-other identity) ───────────────────────
    "send_message_effective_sender": (
        _effective_sender_predicate,
        "SIBLING_PM_IMPERSONATION_FORBIDDEN",
        "action",
    ),
    # ── Phase 2 Track D: primary-aux ops ─────────────────────────────────
    # spawn_primary_aux: only primary may designate a primary-aux session.
    "spawn_primary_aux": (
        primary_aux_spawn_rule,
        "PRIMARY_AUX_SPAWN_ONLY_BY_PRIMARY",
        "admin",
    ),
    # PM/TL/sub-TL spawn ops: denied if caller is primary-aux (depth bounded).
    "spawn_pm_session": (primary_aux_depth_rule, "PRIMARY_AUX_DEPTH_DENIED", "admin"),
    "spawn_tl_session": (primary_aux_depth_rule, "PRIMARY_AUX_DEPTH_DENIED", "admin"),
    # ── Phase 7: crew status observation tool ─────────────────────────────
    # Gate allows ancestor/self/primary; ownership enforced inline via SQL
    # (SELECT crews WHERE name=? AND parent_id=caller). Self-relationship
    # resolves because RouterGate v1 defaults target_agent_id=caller_session_id.
    "artemis_crew_status": (action_rule, "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
    # ── Phase 8 Track-A: lifecycle + scheduling + send-keys tools ─────────
    # Scheduling (action class): ancestor/self/primary allowed; peers denied.
    "artemis_self_wake": (
        action_rule,
        "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY",
        "action",
    ),
    "artemis_schedule_message": (
        action_rule,
        "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY",
        "action",
    ),
    # Caller-scoped read: caller reads own schedules; read_rule allows self.
    "artemis_view_scheduled": (read_rule, "READ_NOT_PERMITTED", "read"),
    # Cancel: errand-class — direct parent or primary; errand callers denied.
    "artemis_cancel_schedule": (
        errand_rule,
        "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY",
        "errand",
    ),
    # Lifecycle (action class): lifecycle_authority_rule — self/ancestor/primary;
    # peer → PEER_LIFECYCLE_DENIED; descendant/unrelated denied.
    "artemis_relaunch": (
        lifecycle_authority_rule,
        "PEER_LIFECYCLE_DENIED",
        "action",
    ),
    "artemis_close": (
        lifecycle_authority_rule,
        "PEER_LIFECYCLE_DENIED",
        "action",
    ),
    # Send-keys (action class): ancestor/self/primary allowed; peers denied.
    "artemis_send_keys": (
        action_rule,
        "ACTION_REQUIRES_ANCESTOR_OR_PRIMARY",
        "action",
    ),
}
"""Sealed op-type → (predicate, sub_code, rule_class) dispatch (36 ops).

W3 looks up ops by name; unknown op names get a default-deny via the
fallback in W3 (NOT in this module — registry-miss is W3's concern).

yield_session disambiguation: "yield_session" maps to action_rule (the
normal session-yield path, accessible to ancestors + primary). The admin
primary-yield variant uses the key "yield_session__primary" (admin_rule,
primary-only). W3 selects the key based on caller context at dispatch.

dispatch_errand semantic: errand CREATE op (Workforce plugin); caller's
session_id IS the parent of the errand-to-be-dispatched (parent_agent_id
INFERRED from header per Kyle Note #3, NEVER tool arg). errand_rule
allows under self-relationship branch (W3 target-self-default at v1) OR
primary.

Phase 2 Track D additions (3 ops, admin class):
  spawn_primary_aux — only primary may designate a primary-aux session.
  spawn_pm_session  — denied if caller is primary-aux (depth bound).
  spawn_tl_session  — denied if caller is primary-aux (depth bound)."""


def lookup_op(op_name: str) -> tuple[RulePredicate, PermissionSubCode, RuleClass] | None:
    """Return the dispatch tuple for op_name, or None if not registered.

    W3 handles None as default-deny (unknown op → denied with a
    `UNKNOWN_OP` sub-code; that sub-code lives in W3, not W2)."""
    return OP_RULE_REGISTRY.get(op_name)


# ----------------------------------------------------------------------------
# Standalone Fast-Path evaluator (II.7 W3) — for ops that bypass RouterGate
# ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PermissionResult:
    """Result of a standalone evaluate() call."""

    allowed: bool
    sub_code: Optional[PermissionSubCode] = None


def evaluate(request: ResolvedRequest) -> PermissionResult:
    """Standalone ACL evaluator for Fast-Path checks that bypass RouterGate.

    W3 uses for send_message_effective_sender; RouterGate.check() remains
    authoritative for all session-targeted ops. Returns PermissionResult with
    allowed=True or allowed=False + sub_code on denial.
    """
    entry = lookup_op(request.op_name)
    if entry is None:
        return PermissionResult(allowed=False, sub_code=None)
    predicate, sub_code, _ = entry
    allowed = predicate(request)
    return PermissionResult(allowed=allowed, sub_code=sub_code if not allowed else None)
