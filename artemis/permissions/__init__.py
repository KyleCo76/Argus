"""Argus Phase E — Cross-Session Permissions.

Router-level cross-session permission enforcement layer. Five rule classes
apply (Read / Action / Errand / Admin / Break-glass). Permission semantics:
CEO-sees-all-transitively, PM-sees-self+descendants+peers, with explicit
carve-outs for errand-targeted ops + admin operations.

Public surface:
  - artemis.permissions.router_gate.RouterGate (W3): the sealed-Protocol
    integration entry — every MCP request, hook POST, and plugin-forwarded
    call passes through this.
  - artemis.permissions.caller_context: HMAC sign/verify on F's sealed
    CallerContext TypedDict.
  - artemis.permissions.ancestor_walk: iterative depth-bounded relationship
    resolution.
  - artemis.permissions.rules (W2): the 5 rule predicates (op-type dispatch).
  - artemis.permissions.denial (W2): PERMISSION_DENIED + audit log writes.

See docs/plans/designs/argus-plan.md §Phase-E for the full design.
"""
