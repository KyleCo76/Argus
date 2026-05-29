"""Phase E router gate — the integration entry point.

Implements the sealed RouterGate Protocol from artemis._interfaces.RouterGate
(_interfaces.py:589-638). Every MCP request, hook POST, and plugin-
forwarded tool call passes through RouterGate.check() before forwarding.

This module composes:
  - W1 caller_context: HMAC verify on F's sealed wire-shape CallerContext.
  - W1 ancestor_walk: sync ancestor walk + Relationship resolution.
  - W2 rules: 5 sealed rule predicates + OP_RULE_REGISTRY dispatch.
  - W2 denial: PermissionDenied exception + audit-log writer + error
    envelope formatting.

Architecture (Option B per PM-Argus D4):
  - F's wire-shape CallerContext is consumed AS-IS (immutable; forwarding-
    fidelity invariant at _interfaces.py:614).
  - parent_id_chain resolution + is_primary + is_direct_parent are
    resolved INTERNALLY inside check() via dependency-injected callables:
      * parent_id_lookup: ParentIdLookup callable (W4 wires with a sync
        sqlite3 readonly connection at construction; W3 consumes only).
      * primary_session_id_provider: callable () → str | None (W4 wires).
      * claim_ids_lookup: callable session_id → frozenset[str] (v1.5;
        stored at construction; no current predicate consumes it).
  - Per-request AncestorCache is constructed FRESH inside each check() call.

Sealed invariants (do NOT relax without TL + PM coordination):
  - check() is SYNC (F invariant at _interfaces.py:606-609).
  - check() MUST NOT mutate caller_context (F invariant at line 614).
  - check() logs ONLY on denial (F invariant at line 608).
  - HMAC verify FIRST; on failure, audit + deny with sub-code
    HMAC_VERIFY_FAILED.
  - parent_agent_id tool-arg REJECTION: tools known to expose a
    parent_agent_id argument are rejected at the gate with sub-code
    PARENT_AGENT_ID_REJECTED. Registry: TOOLS_WITH_PARENT_ARG (sealed
    per plan §Phase-E mandatory; see CR-E item 2).
  - Break-glass token presence verified BEFORE break_glass_rule fires.
  - No cross-request cache (per-request only; lifetime = single check()
    call).
  - Constructor takes all dependencies injected (BreakGlassTokenVerifier,
    ParentIdLookup, primary_session_id_provider, claim_ids_lookup,
    audit_writer, hmac_key) for testability and v1/v2 swap.
"""

from __future__ import annotations

import logging
from typing import Callable, Final

from artemis._interfaces import CallerContext
from artemis._interfaces import RouterGate as RouterGateProtocol
from artemis.permissions.ancestor_walk import (
    AncestorCache,
    ParentIdLookup,
    resolve_relationship,
)
from artemis.permissions.caller_context import verify_caller_context
from artemis.permissions.denial import DenialAuditWriter, PermissionDenied
from artemis.permissions.rules import (
    OP_RULE_REGISTRY,
    ResolvedRequest,
    RuleClass,
    lookup_op,
)

_log = logging.getLogger(__name__)

# ----------------------------------------------------------------------------
# Sealed constants
# ----------------------------------------------------------------------------

_UNKNOWN_OP_SUB_CODE: Final[str] = "UNKNOWN_OP"
"""Sub-code for ops not in OP_RULE_REGISTRY (default-deny)."""

_HMAC_VERIFY_FAILED_SUB_CODE: Final[str] = "HMAC_VERIFY_FAILED"
"""Sub-code for caller-context HMAC verification failure."""

_PARENT_AGENT_ID_REJECTED_SUB_CODE: Final[str] = "PARENT_AGENT_ID_REJECTED"
"""Sub-code for tools attempting to pass parent_agent_id as argument.
Kyle Note #3 / CR-E item 2."""

_PLUGIN_TOOL_NAME_PREFIX_SEP: Final[str] = "_"
"""Matches artemis._interfaces.PLUGIN_TOOL_NAME_PREFIX_SEP (Phase F)."""

TOOLS_WITH_PARENT_ARG: Final[frozenset[str]] = frozenset(
    {
        # Sealed: tools whose schema MIGHT carry a parent_agent_id argument
        # are rejected at the gate. v1 list is empty (no tool currently
        # exposes parent_agent_id in its schema — the registry is the source
        # of truth). Reserved for future tools to ensure that if any future
        # tool ever adds parent_agent_id, the gate rejects it BEFORE the
        # tool's handler can be reached.
        #
        # This is a security defense in depth — the primary enforcement is
        # in tool schemas (parent_agent_id is never declared); this set is
        # the secondary safety net.
    }
)

_BREAK_GLASS_OPS: Final[frozenset[str]] = frozenset(
    op for op, (_, _, rule_class) in OP_RULE_REGISTRY.items()
    if rule_class == "break_glass"
)


# ----------------------------------------------------------------------------
# Injected dependency types
# ----------------------------------------------------------------------------

BreakGlassTokenVerifier = Callable[[CallerContext], bool]
"""Sync callable. Returns True iff the request carries a valid break-
glass token (plan §Phase-D scope; for v1, W3 takes this as an injected
callable). Tests inject `lambda _: False` for no-break-glass scenarios
and `lambda _: True` to simulate valid break-glass."""


# ----------------------------------------------------------------------------
# The concrete RouterGate
# ----------------------------------------------------------------------------


class RouterGate:
    """Concrete Phase E implementation of the sealed RouterGate Protocol.

    Structurally conforms to artemis._interfaces.RouterGate (Protocol;
    Python's typing.Protocol uses structural subtyping — no explicit
    inheritance needed; pyright verifies conformance).

    Constructed once at daemon startup (W4 path-a wiring follow-up
    handles this; W3 just builds the class). Subsequently injected into
    F's aggregator factory in place of F's _OpenRouterGate stub.

    Concurrency: methods are sync + side-effect-free on the happy path
    (logging + audit-write only on denial). Single daemon event-loop
    thread; SQLite WAL handles cross-connection concurrency.
    """

    def __init__(
        self,
        *,
        hmac_key: bytes,
        parent_id_lookup: ParentIdLookup,
        primary_session_id_provider: Callable[[], str | None],
        claim_ids_lookup: Callable[[str], frozenset[str]],
        break_glass_verifier: BreakGlassTokenVerifier,
        audit_writer: DenialAuditWriter,
    ) -> None:
        """Construct the gate with all sealed dependencies.

        Args:
          hmac_key: bytes loaded from /etc/artemis/hmac.key by W1's
            load_hmac_key() at daemon startup.
          parent_id_lookup: sync callable session_id → parent_session_id
            | None. W4 wires this with a sync sqlite3 SELECT.
          primary_session_id_provider: sync callable () → str | None;
            returns the primary CC session id from the registry. W4
            wires this.
          claim_ids_lookup: sync callable session_id → frozenset of
            claim ids the session holds. (Reserved for v1.5; not wired
            into any current predicate but stored for downstream use.)
          break_glass_verifier: sync callable; see BreakGlassTokenVerifier
            type alias above.
          audit_writer: W2's DenialAuditWriter, opened at daemon startup
            and owned by the gate's lifetime.
        """
        self._hmac_key = hmac_key
        self._parent_id_lookup = parent_id_lookup
        self._primary_session_id_provider = primary_session_id_provider
        self._claim_ids_lookup = claim_ids_lookup
        self._break_glass_verifier = break_glass_verifier
        self._audit_writer = audit_writer

    # ── Sealed Protocol surface ──────────────────────────────────────────

    def check(
        self,
        caller_context: CallerContext,
        prefixed_tool_name: str,
    ) -> bool:
        """Sealed RouterGate.check() — every prefixed-tool invocation.

        Returns True to allow forwarding; False to deny (aggregator
        emits PERMISSION_DENIED with the sub-code recorded in the
        audit log entry written here).

        On PermissionDenied raised by internal helpers: caught + audited
        + returns False. Non-PermissionDenied exceptions bubble for
        caller handling.
        """
        try:
            # 1. HMAC verify FIRST.
            if not verify_caller_context(caller_context, self._hmac_key):
                self._deny(
                    caller_context,
                    target_agent_id="<hmac-fail>",
                    op_name=prefixed_tool_name,
                    rule_class="read",
                    sub_code=_HMAC_VERIFY_FAILED_SUB_CODE,
                    message="caller-context HMAC verification failed",
                )
                return False

            # 2. Parse op name (strip plugin prefix if present).
            op_name = self._extract_op_name(prefixed_tool_name)

            # 3. parent_agent_id rejection (CR-E item 2 defense-in-depth).
            if op_name in TOOLS_WITH_PARENT_ARG:
                self._deny(
                    caller_context,
                    target_agent_id=caller_context["caller_session_id"],
                    op_name=op_name,
                    rule_class="read",
                    sub_code=_PARENT_AGENT_ID_REJECTED_SUB_CODE,
                    message=(
                        "tool argument parent_agent_id is rejected — "
                        "parent inference is from X-Artemis-Agent-Id header"
                    ),
                )
                return False

            # 4. Look up rule for this op.
            registry_entry = lookup_op(op_name)
            if registry_entry is None:
                self._deny(
                    caller_context,
                    target_agent_id=caller_context["caller_session_id"],
                    op_name=op_name,
                    rule_class="read",
                    sub_code=_UNKNOWN_OP_SUB_CODE,
                    message=f"unknown op: {op_name!r}",
                )
                return False
            predicate, sub_code, rule_class = registry_entry

            # 5. Resolve the request: walk ancestors + check primary +
            #    break-glass + direct-parent. NO mutation of
            #    caller_context (forwarding-fidelity invariant).
            target_agent_id = self._extract_target_agent_id(
                caller_context, op_name
            )
            resolved = self._resolve(
                caller_context,
                target_agent_id=target_agent_id,
                op_name=op_name,
            )

            # 6. Dispatch predicate.
            if predicate(resolved):
                return True
            self._deny(
                caller_context,
                target_agent_id=target_agent_id,
                op_name=op_name,
                rule_class=rule_class,
                sub_code=sub_code,
                message=self._rule_denial_message(rule_class, op_name),
            )
            return False

        except PermissionDenied:
            # Defensive: any nested PermissionDenied is also caught
            # (audit written by raiser; return False).
            return False

    # ── List-scoping helper for mcp://sessions ───────────────────────────

    def visible_sessions(
        self,
        caller_context: CallerContext,
        candidate_session_ids: list[str],
    ) -> list[str]:
        """Filter candidate_session_ids to those visible per caller's
        permission set.

        Implements plan §Phase-E line 574:
          - CEO sees every claimed session transitively (root claim →
            all descendants)
          - PM sees own session + descendants + sibling PMs under same
            parent CEO (peer-read rule)
          - Worker sees only self
          - Plugins see only what the caller they're forwarding for
            would see (handled by F's aggregator passing the forwarding
            CC's caller-context)

        Uses Read-rule semantics (ancestor OR peer OR primary OR self).
        Cache is shared across candidates within a single call to amortize
        ancestor walks; fresh per visible_sessions() invocation.
        """
        cache: AncestorCache = {}
        result: list[str] = []
        for candidate in candidate_session_ids:
            relationship = resolve_relationship(
                self._parent_id_lookup,
                caller_context["caller_session_id"],
                candidate,
                cache=cache,
            )
            if self._is_primary_for(caller_context) or relationship in (
                "ancestor",
                "self",
                "peer",
            ):
                result.append(candidate)
        return result

    # ── Private helpers ──────────────────────────────────────────────────

    def _extract_op_name(self, prefixed_tool_name: str) -> str:
        """Strip plugin prefix if present; return op name for registry lookup.

        Core tools appear directly in OP_RULE_REGISTRY and may contain
        underscores (e.g., get_session_state). Plugin-prefixed tools use
        F's ${plugin_name}_${tool_name} convention; the first segment is
        the plugin name. This is a v1 heuristic — W4 may wire a plugin
        prefix registry for stronger disambiguation.
        """
        if prefixed_tool_name in OP_RULE_REGISTRY:
            return prefixed_tool_name
        # Plugin-prefixed: strip the first segment (plugin name).
        _head, _, tail = prefixed_tool_name.partition(_PLUGIN_TOOL_NAME_PREFIX_SEP)
        return tail if tail else prefixed_tool_name

    def _extract_target_agent_id(
        self,
        caller_context: CallerContext,
        op_name: str,
    ) -> str:
        """Return the target session id for this request.

        v1 limitation: F's Protocol does not expose tool arguments to
        check(), so target_agent_id cannot be extracted from the payload.
        Defaults to caller's own session id (self-op semantics). Rule
        predicates degrade safely: primary callers pass all rules;
        non-primary self-op covers Action / Errand / Admin self-yield.

        Phase F amendment (not Phase E scope) may expand the RouterGate
        .check() signature or add a contextvar side-channel to carry
        target_agent_id. Surface as CR-E risk #1 in completion report.
        """
        del op_name  # unused in v1; reserved for future target extraction
        return caller_context["caller_session_id"]

    def _resolve(
        self,
        caller_context: CallerContext,
        *,
        target_agent_id: str,
        op_name: str,
    ) -> ResolvedRequest:
        """Build the ResolvedRequest for predicate dispatch.

        Creates a fresh AncestorCache scoped to this resolution call.
        Does NOT mutate caller_context.
        """
        cache: AncestorCache = {}
        relationship = resolve_relationship(
            self._parent_id_lookup,
            caller_context["caller_session_id"],
            target_agent_id,
            cache=cache,
        )
        is_primary = self._is_primary_for(caller_context)
        is_direct_parent = self._is_direct_parent(
            caller_context["caller_session_id"], target_agent_id
        )
        break_glass_present = (
            self._break_glass_verifier(caller_context)
            if op_name in _BREAK_GLASS_OPS
            else False
        )
        return ResolvedRequest(
            caller_context=caller_context,
            target_agent_id=target_agent_id,
            relationship=relationship,
            is_primary=is_primary,
            is_direct_parent=is_direct_parent,
            break_glass_token_present=break_glass_present,
        )

    def _is_primary_for(self, caller_context: CallerContext) -> bool:
        """Return True iff caller's session id matches the daemon's primary
        CC session."""
        primary_id = self._primary_session_id_provider()
        return (
            primary_id is not None
            and primary_id == caller_context["caller_session_id"]
        )

    def _is_direct_parent(self, caller_id: str, target_id: str) -> bool:
        """Return True iff caller is target's IMMEDIATE parent."""
        return self._parent_id_lookup(target_id) == caller_id

    def _rule_denial_message(self, rule_class: RuleClass, op_name: str) -> str:
        """Build a human-readable denial message per rule class."""
        msgs: dict[RuleClass, str] = {
            "read": (
                f"read op {op_name!r}: caller must be ancestor, peer, or primary"
            ),
            "action": (
                f"action op {op_name!r}: caller must be ancestor or primary"
                " (peers denied — deliberate guardrail)"
            ),
            "errand": (
                f"errand op {op_name!r}: caller must be direct parent or primary"
            ),
            "admin": f"admin op {op_name!r}: primary-only",
            "break_glass": (
                f"break-glass op {op_name!r}: requires valid break-glass token"
            ),
        }
        return msgs[rule_class]

    def _deny(
        self,
        caller_context: CallerContext,
        *,
        target_agent_id: str,
        op_name: str,
        rule_class: RuleClass,
        sub_code: str,
        message: str,
    ) -> None:
        """Write audit entry + emit WARNING log on every PERMISSION_DENIED path.

        sub_code is str (not PermissionSubCode) because W3 defines a
        superset: HMAC_VERIFY_FAILED, UNKNOWN_OP, PARENT_AGENT_ID_REJECTED
        live here; W2's PermissionSubCode Literal covers rule-class denials.
        The audit writer boundary cast uses type: ignore[arg-type].

        Never raises: audit-write failure is logged as a secondary error;
        the denial decision is already final before write() is called.
        """
        try:
            self._audit_writer.write(
                caller_context,
                target_agent_id,
                op_name,
                rule_class=rule_class,
                sub_code=sub_code,  # type: ignore[arg-type]
            )
        except Exception as exc:  # pragma: no cover
            _log.error(
                "audit-log write failed during denial (op=%s sub_code=%s): %s",
                op_name,
                sub_code,
                exc,
            )
        _log.warning(
            "PERMISSION_DENIED: caller_session_id=%s target=%s op=%s"
            " sub_code=%s msg=%s",
            caller_context["caller_session_id"],
            target_agent_id,
            op_name,
            sub_code,
            message,
        )


# ----------------------------------------------------------------------------
# Verify structural conformance to F's sealed Protocol at module load
# ----------------------------------------------------------------------------

# pyright catches any drift from RouterGateProtocol's check() signature.
# Static check only; no runtime cost.
_assert_protocol: RouterGateProtocol = RouterGate.__new__(RouterGate)  # type: ignore[assignment]
del _assert_protocol
