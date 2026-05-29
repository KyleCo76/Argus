"""Fast-Path ACL for send_message effective_sender identity (L2 defense layer).

Implements effective_sender_allowed() per W1 joint-design memo §C.1-§C.2
(commit beb262a; CEO §13 APPROVED). Registered in OP_RULE_REGISTRY under
op-name "send_message_effective_sender".

Defense layer: L2 Argus Fast-Path — rejects forbidden role-tier impersonation
BEFORE any IPC to Hermes router. See memo §H for full defense-in-depth table.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    # lazy-imported at call site to break permissions/↔daemon/ circular load;
    # promote to top-level when permissions/→daemon/ dependency direction stabilizes
    from artemis.daemon.hierarchy_resolver import HierarchyResolver

SIBLING_PM_IMPERSONATION_FORBIDDEN = "SIBLING_PM_IMPERSONATION_FORBIDDEN"

CallerRole = Literal["ceo", "pm", "tl", "worker", "errand", "unknown"]


def effective_sender_allowed(
    caller_agent_id: str,
    caller_role: str,
    proposed_effective_sender: str,  # pre-validated as AgentId format before this call
    hierarchy_resolver: "HierarchyResolver",
) -> bool:
    """Return True if caller may send-as proposed_effective_sender; False otherwise.

    See W1 joint-design memo §C.2 (commit beb262a) for canonical spec.
    """
    if caller_role == "ceo":
        return True  # CEO may impersonate any agent_id

    if caller_role == "pm":
        # CEO §13 Observation 4: sibling-PM DENY MUST be EXPLICIT in rule body
        # — not emergent from allowed_set membership
        if hierarchy_resolver.is_sibling_pm(caller_agent_id, proposed_effective_sender):
            return False  # EXPLICIT DENY — error code: SIBLING_PM_IMPERSONATION_FORBIDDEN
        return (
            proposed_effective_sender == caller_agent_id
            or hierarchy_resolver.is_descendant(proposed_effective_sender, caller_agent_id)
        )

    if caller_role == "tl":
        return (
            proposed_effective_sender == caller_agent_id
            or hierarchy_resolver.is_descendant(proposed_effective_sender, caller_agent_id)
        )

    if caller_role == "worker":
        return proposed_effective_sender == caller_agent_id  # self-only (no-op impersonation)

    return False  # errand, unknown, or unrecognized role → deny all
