"""Hermes plugin tool re-export shim — 12 tool function skeletons (V3 Phase P).

P-W2 owns: send_message + read_message + routing intercept + attribution.
P-W4 (kill/spawn) + P-W5 (9 internal tools) slot into the broker/conns seam
established here — leave their stubs intact.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
import subprocess
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn, Protocol

from pydantic import BaseModel

from artemis.errors import RejectError
from artemis.exec.session_safety import KillResult, LaunchResult, ReadinessCheck
from artemis.permissions.ancestor_walk import Relationship
from artemis.permissions.rules import PermissionResult, ResolvedRequest, evaluate
from artemis.plugin.argus_internal_signals import _write_audit_row
from artemis.plugin.hermes_name_resolver import (
    AgentId,
    resolve_address,
)
from artemis.plugin.hermes_name_resolver import (
    deregister_name as _resolver_deregister_name,
)
from artemis.plugin.hermes_name_resolver import (
    register_name as _resolver_register_name,
)
from artemis.send_keys.handoff import write_handoff
from artemis.send_keys.validator import validate_send_payload
from plugins.hermes.hermes_client import (
    HermesBrokerClient,
    LiveHermesTransport,
    ReadResult,
    SendResult,
    SendState,
)

_log = logging.getLogger(__name__)

_acl_warning_emitted = False  # emit II.7 ACL gate warning once per process (CEO A2)

# Inert placeholder for the ResolvedRequest.relationship field on the effective_sender path.
# _effective_sender_predicate ignores relationship/is_primary/is_direct_parent/break_glass —
# it decides exclusively via HierarchyResolver(caller_agent_id, effective_sender_target).
# See comms/2026-05-27-tl-argus-19-item1-premise-finding.md for the full evidence chain.
# DO NOT read this value as a live gate input; the field is required by the ResolvedRequest
# shape (RouterGate uses it for session-targeted ops) but inert here.
_RELATIONSHIP_UNUSED: Relationship = "unrelated"

_STUB: dict[str, str] = {
    "status": "not_wired",
    "detail": "P-W stub; pending worker implementation",
}


# ---------------------------------------------------------------------------
# Broker acquisition seam (P-W2 owns; P-W4/P-W5 consume)
# ---------------------------------------------------------------------------

# Env var names for the broker-secret file loader (Deliverable A, #55).
_ENV_BROKER_SECRET_PATH: str = "ARTEMIS_BROKER_SECRET_PATH"
"""Override the broker-secret file path (test isolation / ops override)."""


def _load_broker_secret() -> str:
    """Load the Hermes broker secret from a file; fail LOUD on any error.

    Resolution order (mirrors load_hmac_key pattern):
      1. ARTEMIS_BROKER_SECRET_PATH env var (test isolation / ops override).
      2. Canonical default: ${HERMES_CONFIG_DIR:-~/.hermes}/broker-secret
         (matches Hermes's mint location — honors HERMES_CONFIG_DIR).

    Returns:
      The raw secret string (trailing whitespace/newline stripped).

    Raises:
      RejectError(reason="hermes_broker_secret_unset"): file absent, empty
        after strip, or unreadable. Correction hint names the FILE mechanism.

    Security: logs only the path and a short hash-prefix of the value —
      NEVER the value itself. No ambient HERMES_BROKER_SECRET env fallback
      (that path is removed; #55 root-cause fix).

    No module-level cache: get_broker() is not a hot-loop; skipping cache
      keeps ARTEMIS_BROKER_SECRET_PATH overrides in tests trivially correct.
    """
    env_path = os.environ.get(_ENV_BROKER_SECRET_PATH)
    if env_path:
        path = Path(env_path)
    else:
        hermes_config_dir = os.environ.get("HERMES_CONFIG_DIR", str(Path.home() / ".hermes"))
        path = Path(hermes_config_dir) / "broker-secret"

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RejectError(
            reason="hermes_broker_secret_unset",
            human_message=(
                f"Hermes broker-secret file not found or unreadable at {path}. "
                "Run 'hermes ensure-broker-secret' to provision it, or set "
                "ARTEMIS_BROKER_SECRET_PATH to the correct file path."
            ),
            correction_hint=(
                "The Hermes broker secret is sourced from a file, not ambient env. "
                "Set ARTEMIS_BROKER_SECRET_PATH or ensure "
                "${HERMES_CONFIG_DIR:-~/.hermes}/broker-secret exists (0600). "
                "The daemon SOURCES the canonical broker-secret file; it does not "
                "read HERMES_BROKER_SECRET from ambient env."
            ),
        ) from exc

    secret = raw.strip()
    if not secret:
        raise RejectError(
            reason="hermes_broker_secret_unset",
            human_message=(
                f"Hermes broker-secret file at {path} is empty or contains only whitespace. "
                "Run 'hermes ensure-broker-secret' to provision it."
            ),
            correction_hint=(
                "The broker-secret file must contain a non-empty raw value. "
                "Set ARTEMIS_BROKER_SECRET_PATH or re-provision via "
                "'hermes ensure-broker-secret'."
            ),
        )

    # Log path + short hash-prefix only — NEVER the value itself (security constraint).
    _hash_prefix = hashlib.sha256(secret.encode()).hexdigest()[:8]
    _log.info("broker-secret loaded from %s (sha256-prefix=%s)", path, _hash_prefix)
    return secret


# Test injection point: replace with HermesBrokerClient(FakeHermesTransport()) in tests.
_broker_override: HermesBrokerClient | None = None


def get_broker() -> HermesBrokerClient:
    """Return the process broker client.

    Production: LiveHermesTransport wired via HERMES_SERVER_URL + file-sourced
      broker secret (ARTEMIS_BROKER_SECRET_PATH or canonical ~/.hermes/broker-secret).
    Tests: inject via _broker_override before calling send_message/read_message.
    """
    if _broker_override is not None:
        return _broker_override
    url = os.environ.get("HERMES_SERVER_URL", "http://127.0.0.1:9876/mcp")
    secret = _load_broker_secret()  # raises RejectError on absent/empty/unreadable
    return HermesBrokerClient(LiveHermesTransport(base_url=url, broker_secret=secret))


# ---------------------------------------------------------------------------
# DB-connection seam for resolve_address
# ---------------------------------------------------------------------------
# Decision: hermes_names + sessions + claimed_sessions all live in the SAME
# artemis.db (single-file architecture confirmed by migration list). Production
# opens one short-lived sync sqlite3 connection and passes it for both
# hermes_conn and sessions_conn. wf_conn=None (workforce optional).
# Tests inject an in-memory sqlite3 connection via _resolver_conns_override.


@dataclass
class _ResolverConns:
    hermes_conn: sqlite3.Connection
    sessions_conn: sqlite3.Connection
    wf_conn: sqlite3.Connection | None


# Test injection point: set to _ResolverConns wrapping sqlite3.connect(":memory:").
_resolver_conns_override: _ResolverConns | None = None


def get_resolver_conns() -> _ResolverConns:
    """Return DB connections for resolve_address.

    Production: short-lived sqlite3 connection to artemis.db (same file as
    get_db(); all hermes_names/sessions/claimed_sessions tables co-located).
    The connection is owned by the caller and must be closed after use.
    Tests: inject via _resolver_conns_override (in-memory, caller owns lifecycle).
    """
    if _resolver_conns_override is not None:
        return _resolver_conns_override
    # lazy import: avoids importing daemon modules at plugin module-load time
    from artemis.daemon.hierarchy_resolver import _resolve_argus_db_path  # noqa: PLC0415

    path = str(_resolve_argus_db_path())
    conn = sqlite3.connect(path)
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


# ---------------------------------------------------------------------------
# P-W4: spawn / kill seams — emit, SpawnPrimitives, SpawnSetup
# ---------------------------------------------------------------------------

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


async def _default_emit(event_name: str, payload: dict[str, Any]) -> None:
    _log.info("hermes.event name=%s payload=%s", event_name, payload)


# Test injection point: replace with a capturing async callable in tests.
_emit_override: EmitFn | None = None


def get_emit_fn() -> EmitFn:
    if _emit_override is not None:
        return _emit_override
    return _default_emit


@dataclass(frozen=True)
class LaunchSpec:
    """Pre-verify launch parameters produced by issue_launch."""

    session_id: str
    pane: str  # tmux target (session:window[.pane])
    workdir: Path
    hermes_id: AgentId
    correlation_token: str


class SpawnPrimitives(Protocol):
    """FROZEN v1.1 Phase-6 seam: {verify_launch, process_tree_sigkill}.

    Production impl: artemis.exec.session_safety (Phase 6, concurrent build).
    Tests inject FakeSpawnPrimitives.
    """

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult: ...

    async def process_tree_sigkill(
        self,
        pane: str,
        *,
        session_id: str | None = None,
    ) -> KillResult: ...


class _LoudSpawnPrimitives:
    """LOUD stub: raises RejectError until Phase 6 wires the real impl."""

    def _reject(self) -> NoReturn:
        raise RejectError(
            reason="phase6_primitives_not_built",
            human_message=(
                "Phase 6 (session_safety) primitives not yet wired. "
                "Inject SpawnPrimitives via _spawn_primitives_override for tests."
            ),
            correction_hint=(
                "Phase 6 (tl-argus) must build and wire process_tree_sigkill / verify_launch."
            ),
        )

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult:
        self._reject()

    async def process_tree_sigkill(
        self,
        pane: str,
        *,
        session_id: str | None = None,
    ) -> KillResult:
        self._reject()


class _SessionSafetyAdapter:
    """Thin adapter: delegates SpawnPrimitives to artemis.exec.session_safety functions (F2).

    Production default once session_safety is available. Uses module-attribute dispatch
    so tests can monkeypatch artemis.exec.session_safety.{verify_launch,process_tree_sigkill}.
    """

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult:
        import artemis.exec.session_safety as _ss  # noqa: PLC0415
        return await _ss.verify_launch(
            session_id, pane=pane, workdir=workdir, timeout_s=timeout_s, readiness=readiness
        )

    async def process_tree_sigkill(
        self,
        pane: str,
        *,
        session_id: str | None = None,
    ) -> KillResult:
        import artemis.exec.session_safety as _ss  # noqa: PLC0415
        return await _ss.process_tree_sigkill(pane, session_id=session_id)


# Test injection point: replace with FakeSpawnPrimitives in tests.
_spawn_primitives_override: SpawnPrimitives | None = None


def get_spawn_primitives() -> SpawnPrimitives:
    """Return the Phase-6 primitive seam.

    Production: _SessionSafetyAdapter (delegates to artemis.exec.session_safety).
    Fallback: _LoudSpawnPrimitives if session_safety is unavailable.
    Tests: inject via _spawn_primitives_override.
    """
    if _spawn_primitives_override is not None:
        return _spawn_primitives_override
    try:
        import artemis.exec.session_safety  # noqa: PLC0415, F401
        return _SessionSafetyAdapter()
    except ImportError:
        _log.warning(
            "get_spawn_primitives: artemis.exec.session_safety unavailable; using LOUD stub"
        )
        return _LoudSpawnPrimitives()


class SpawnSetup(Protocol):
    """Pre-verify launch step: tmux new-window + workdir + config.

    Not in FROZEN interface; injectable so tests bypass real subprocess calls.
    """

    async def issue_launch(
        self,
        agent_id: AgentId,
        role: str,
        parent_id: AgentId | None,
    ) -> LaunchSpec: ...


class _LoudSpawnSetup:
    """LOUD stub: raises RejectError until spawn launch is wired (Phase 6 concurrent)."""

    async def issue_launch(
        self,
        agent_id: AgentId,
        role: str,
        parent_id: AgentId | None,
    ) -> LaunchSpec:
        raise RejectError(
            reason="phase6_primitives_not_built",
            human_message=(
                "Hermes spawn launch setup not yet wired (Phase 6 concurrent). "
                "Inject SpawnSetup via _spawn_setup_override for tests."
            ),
            correction_hint="Phase 6 (tl-argus) must build and wire the tmux spawn launch path.",
        )


# Production base path for worker workdirs (patchable in tests via _SPAWN_REPO_ROOT).
_SPAWN_REPO_ROOT: Path = Path("/home/claude/Projects/kyle-projects/argus")

# Path to HERMES_SERVER_URL default — same default as get_broker().
_HERMES_SERVER_URL_DEFAULT: str = "http://127.0.0.1:9876/mcp"

_CLAUDEMD_EXCLUDES: list[str] = [
    "/home/claude/Projects/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/tl-hermes-plugin/CLAUDE.md",
]


# Brick-wall CLAUDE.md template — placed in every spawned session's workdir
# BEFORE launch (CEO directive 2026-05-28; H6 near-miss). Without this, a CC
# session under ~/Projects/claude-projects/ inherits ancestor CLAUDE.md (CEO
# instructions), starts CEO-bootstrap, and may claim live CEO Aletheia → safety
# incident. Canonical: comms/2026-05-28-brick-wall-claude-md-template.md.
# Template stored as a co-located .md data file (verbatim copy of
# ~/Projects/claude-projects/hermes-h6-2-1-153/CLAUDE.md), loaded once at module
# import; .format(workdir=..., agent_id=...) is applied at write-time.
_BRICK_WALL_CLAUDE_MD_TEMPLATE: str = (
    Path(__file__).parent / "brick_wall_template.md"
).read_text(encoding="utf-8")


def _verify_brick_wall_or_raise(claude_md_path: Path, agent_id: AgentId) -> None:
    """Pre-spawn verify: CLAUDE.md present + contains BRICK-WALL marker (CEO 2026-05-28).

    Mandatory check per the brick-wall template's "How to verify before spawn" section:
        test -f "$TEST_DIR/CLAUDE.md" && grep -q "BRICK-WALL" "$TEST_DIR/CLAUDE.md"
    Missing or non-brick-wall → abort spawn (fail loud). Without the brick-wall a
    spawned CC session inherits ancestor CLAUDE.md (CEO instructions), starts
    CEO-bootstrap, and may claim live CEO Aletheia — a safety incident (H6 near-miss).

    Raises:
        RejectError(reason="brick_wall_claude_md_missing"): CLAUDE.md file absent.
        RejectError(reason="brick_wall_claude_md_malformed"): "BRICK-WALL" marker absent.
    """
    if not claude_md_path.is_file():
        raise RejectError(
            reason="brick_wall_claude_md_missing",
            human_message=(
                f"brick-wall CLAUDE.md missing at {claude_md_path} for agent {agent_id!r}; "
                "refusing to spawn (would inherit ancestor CLAUDE.md → contamination)."
            ),
            correction_hint=(
                "_LiveSpawnSetup must write the brick-wall CLAUDE.md before tmux new-window. "
                "See comms/2026-05-28-brick-wall-claude-md-template.md (CEO directive 2026-05-28)."
            ),
        )
    if "BRICK-WALL" not in claude_md_path.read_text(encoding="utf-8"):
        raise RejectError(
            reason="brick_wall_claude_md_malformed",
            human_message=(
                f"CLAUDE.md at {claude_md_path} for agent {agent_id!r} does not contain "
                "the 'BRICK-WALL' marker; refusing to spawn."
            ),
            correction_hint=(
                "Required marker per template §'How to verify before spawn'. "
                "See comms/2026-05-28-brick-wall-claude-md-template.md."
            ),
        )


class _LiveSpawnSetup:
    """Production spawn-setup: tmux new-window + workdir + .mcp.json + CLAUDE.md.

    Single-token invariant (AGREED ask-3): ONE T = secrets.token_hex(16) is BOTH
    LaunchSpec.correlation_token AND ?ht=T in .mcp.json. broker.register(..., T) then
    resolves identity by the same token — round-trip holds by construction.
    """

    async def issue_launch(
        self,
        agent_id: AgentId,
        role: str,
        parent_id: AgentId | None,
    ) -> LaunchSpec:
        # Step 1: single-token T — the single-token invariant (AGREED ask-3).
        # T is BOTH LaunchSpec.correlation_token AND ?ht=T in .mcp.json.
        T = secrets.token_hex(16)  # noqa: N806  (single-char name matches AGREED notation)

        session_id = str(uuid.uuid4())
        workdir = _SPAWN_REPO_ROOT / str(agent_id)
        # §A α env-lever (spawn-taxonomy-ii-w1): ARTEMIS_SPAWN_TMUX_SESSION overrides the
        # tmux session target. Default "claude" preserves prod behavior exactly; the E2E
        # harness sets it to "artemis-e2e". preflight.sh ABORTs if unset/empty/"claude".
        # NOT the security/HMAC gate (≠ fork (I) mcp_server.py:585) — isolation seam only.
        _tmux_sess = os.environ.get("ARTEMIS_SPAWN_TMUX_SESSION", "claude")
        pane = f"{_tmux_sess}:{agent_id}"
        hermes_id: AgentId = str(agent_id)  # V3: hermes_id IS agent_id (both UUIDs)

        if workdir.exists():
            raise RejectError(
                reason="spawn_workdir_collision",
                human_message=f"workdir {workdir} already exists; cannot spawn {agent_id!r}.",
                correction_hint=(
                    "Tear down the previous workdir or choose a different agent_id. "
                    "LC-T34: spawn teardown removes workdir; if it persists, clean manually."
                ),
            )

        # Create workdir and .claude/ config
        (workdir / ".claude").mkdir(parents=True)

        # PRE-TRUST: bypassPermissions skips the "trust this folder?" dialog (banked doctrine).
        (workdir / ".claude" / "settings.json").write_text(
            json.dumps({"permissions": {"defaultMode": "bypassPermissions"}}),
            encoding="utf-8",
        )
        (workdir / ".claude" / "settings.local.json").write_text(
            json.dumps({"claudeMdExcludes": _CLAUDEMD_EXCLUDES}),
            encoding="utf-8",
        )

        # Write .mcp.json: channel-conn URL with ?ht=T (single-token invariant).
        # 0o600: correlation token is per-session credential; owner-only read.
        server_url = os.environ.get("HERMES_SERVER_URL", _HERMES_SERVER_URL_DEFAULT)
        mcp_json = {"mcpServers": {"hermes": {"type": "http", "url": f"{server_url}?ht={T}"}}}
        mcp_json_path = workdir / ".mcp.json"
        mcp_json_path.write_text(json.dumps(mcp_json), encoding="utf-8")
        os.chmod(mcp_json_path, 0o600)

        # Brick-wall CLAUDE.md (CEO directive 2026-05-28 — H6 near-miss). MUST be in
        # place BEFORE the CC session launches, else it inherits ancestor CLAUDE.md
        # (CEO instructions) and may claim live CEO Aletheia → safety incident.
        claude_md_path = workdir / "CLAUDE.md"
        claude_md_path.write_text(
            _BRICK_WALL_CLAUDE_MD_TEMPLATE.format(workdir=workdir, agent_id=agent_id),
            encoding="utf-8",
        )

        # MANDATORY pre-spawn VERIFY: fail loud if brick-wall missing/malformed
        # (template §"How to verify before spawn"). Defense-in-depth — catches future
        # refactors that might skip or weaken the brick-wall write.
        _verify_brick_wall_or_raise(claude_md_path, agent_id)

        # Register BEFORE spawn: server _async_bind on CC's ?ht=T connect requires T in
        # session_registry at connect-time; no retroactive bind (D1 binding-race).
        broker = get_broker()
        await broker.register(session_id, hermes_id, T)

        # Launch the worker pane.
        # DEPENDENCY NOTE: verify_launch (artemis.exec.session_safety) does NOT send the
        # triple-Enter dialog dismiss. bypassPermissions pre-trusts the folder so the
        # "trust folder?" dialog is skipped, but a new settings.json warning dialog may
        # appear in older CC versions. TL-Argus must ensure verify_launch sends Enter
        # (or an equivalent dismiss) before pane_ready polling begins.
        subprocess.run(
            [
                "tmux",
                "new-window",
                "-d",
                "-t",
                f"{_tmux_sess}:",
                "-n",
                str(agent_id),
                "-c",
                str(workdir),
                # AGREED Phase-2 A1 (PM-Hermes H6=PASS on CC 2.1.153): the channel-wake
                # patch loads via --dangerously-load-development-channels server:hermes.
                # Without it the CHANNEL session won't receive server wake-push.
                (
                    "claude --model sonnet "
                    "--dangerously-load-development-channels server:hermes "
                    f"--session-id {session_id}"
                ),
            ],
            check=True,
        )

        # Post-launch: dismiss CC 2.1.153 channels-flag confirmation dialog. Option 1
        # ("I am using this for local development") is default-highlighted; Enter alone
        # confirms. Two Enters spaced for resilience (mirrors launcher triple-Enter).
        # pm-artemis path-a (C-i) Fix (I) post-RUN-3 diagnostic: without dismiss, the
        # spawned CC sits at the dialog → channel-conn never established → no wakes land.
        await asyncio.sleep(5.0)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"], check=False)
        await asyncio.sleep(2.0)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"], check=False)

        return LaunchSpec(
            session_id=session_id,
            pane=pane,
            workdir=workdir,
            hermes_id=hermes_id,
            correlation_token=T,
        )


# Test injection point: replace with FakeSpawnSetup in tests.
_spawn_setup_override: SpawnSetup | None = None


def get_spawn_setup() -> SpawnSetup:
    """Return the spawn-setup (issue_launch) seam.

    Production: _LiveSpawnSetup — writes workdir + .claude/{settings.json,settings.local.json}
        + .mcp.json (0o600, channel-conn ?ht=T) + brick-wall CLAUDE.md (CEO 2026-05-28),
        runs the mandatory pre-spawn brick-wall verify (fail-loud), then tmux new-window
        with `claude --model sonnet --dangerously-load-development-channels server:hermes
        --session-id <id>`. Returns LaunchSpec with the single-token T as correlation_token.
    Fallback: _LoudSpawnSetup (raises RejectError on issue_launch). Not expected in practice.
    Tests: inject via _spawn_setup_override (FakeSpawnSetup, etc.).
    """
    if _spawn_setup_override is not None:
        return _spawn_setup_override
    return _LiveSpawnSetup()


# ---------------------------------------------------------------------------
# Audit DB seam (for audit_query)
# ---------------------------------------------------------------------------

# Test injection point: set to an in-memory sqlite3 connection with audit_log schema.
_audit_conn_override: sqlite3.Connection | None = None


def _get_audit_conn() -> tuple[sqlite3.Connection, bool]:
    """Return (conn, caller_owns_conn). Production opens artemis.db; tests inject override."""
    if _audit_conn_override is not None:
        return _audit_conn_override, False
    # lazy import: avoids importing daemon modules at plugin module-load time
    from artemis.daemon.hierarchy_resolver import _resolve_argus_db_path  # noqa: PLC0415

    return sqlite3.connect(str(_resolve_argus_db_path())), True


# ---------------------------------------------------------------------------
# Budget seam (Phase 5 — NOT built; LOUD stub until tl-argus lands)
# ---------------------------------------------------------------------------


class BudgetProvider(Protocol):
    """Phase 5 injectable seam for budget_report / budget_set.

    Production impl: tl-argus Phase 5. Until then, the LOUD stub raises RejectError.
    Tests inject a FakeBudgetProvider via _budget_provider_override.
    """

    async def report(self, scope: str) -> dict[str, Any]: ...

    async def set_limit(self, scope: str, limit: int) -> dict[str, Any]: ...


class _LoudBudgetProvider:
    """LOUD stub: raises RejectError until Phase 5 wires the real impl."""

    def _reject(self) -> NoReturn:
        raise RejectError(
            reason="budget_not_built",
            human_message=(
                "Phase 5 budget module is not yet built. "
                "Inject BudgetProvider via _budget_provider_override for tests."
            ),
            correction_hint="Phase 5 (tl-argus) must build and wire the budget module.",
        )

    async def report(self, scope: str) -> dict[str, Any]:
        self._reject()

    async def set_limit(self, scope: str, limit: int) -> dict[str, Any]:
        self._reject()


# Test injection point: replace with FakeBudgetProvider in tests.
_budget_provider_override: BudgetProvider | None = None


def get_budget_provider() -> BudgetProvider:
    """Return the injectable Phase-5 budget seam (LOUD stub until Phase 5 lands)."""
    if _budget_provider_override is not None:
        return _budget_provider_override
    return _LoudBudgetProvider()


# --- Pydantic input models (used in main.py via .model_json_schema() for MCP inputSchema) ---


class SendMessageInput(BaseModel):
    target: str
    payload: str
    effective_sender: AgentId | None = None  # II.7 ACL gate; None → self-attribution


class ReadMessageInput(BaseModel):
    message_id: str


class AckMessageInput(BaseModel):
    message_id: str


class ListAgentsInput(BaseModel):
    active_only: bool = True


class SpawnInput(BaseModel):
    agent_id: AgentId
    role: str
    parent_id: AgentId | None = None


class KillAgentInput(BaseModel):
    agent_id: AgentId


class DlqListInput(BaseModel):
    limit: int = 100


class AuditQueryInput(BaseModel):
    filter_spec: dict[str, Any]


class BudgetReportInput(BaseModel):
    scope: str


class BudgetSetInput(BaseModel):
    scope: str
    limit: int


class RegisterNameInput(BaseModel):
    name: str
    agent_id: AgentId


class DeregisterNameInput(BaseModel):
    name: str


# --- Tool implementations ---


async def send_message(
    target: str,
    payload: str,
    effective_sender: AgentId | None = None,
) -> dict[str, Any]:
    # lazy import: avoids circular dep — mcp_server may load hermes plugin at startup;
    # promote to top-level when plugin→daemon dep direction stabilizes (post-P-W2)
    from artemis.daemon.mcp_server import _caller_context_var  # noqa: PLC0415

    caller_ctx = _caller_context_var.get()
    if caller_ctx is None:
        return {"error": "acl_unavailable", "message": "caller context not bound"}

    # Attribution trust root: sender ALWAYS from caller_ctx.agent_id (#60-B / AGREED §3).
    # No caller-supplied field can override this — there is no path to the broker except
    # through this function, and this function reads only caller_ctx.agent_id here.
    sender_uuid: str = caller_ctx.agent_id

    # ACL gate for effective_sender cross-attribution (II.7, preserved from V2).
    # Self-impersonation (effective_sender == caller_agent_id or None) bypasses the gate —
    # semantically a no-op; no privilege escalation possible.
    if effective_sender is not None and effective_sender != caller_ctx.agent_id:
        global _acl_warning_emitted
        if not _acl_warning_emitted:
            _log.warning("II.7 ACL gate + audit row active (effective_sender cross-attribution)")
            _acl_warning_emitted = True

        from artemis._interfaces import CallerContext  # noqa: PLC0415

        cc: CallerContext = {
            "caller_session_id": caller_ctx.session_id,
            "caller_role": caller_ctx.role,
            "target_plugin_id": "hermes",
            "issued_at": time.time(),
            "hmac_signature": "",  # Phase E stub; not enforced pre-E
        }
        # NOTE: relationship/_RELATIONSHIP_UNUSED/is_primary/is_direct_parent/
        # break_glass_token_present are INERT on this path — _effective_sender_predicate
        # decides via HierarchyResolver; these fields are required by the ResolvedRequest
        # shape but ignored. Do NOT treat them as live gate inputs. See _RELATIONSHIP_UNUSED.
        request = ResolvedRequest(
            op_name="send_message_effective_sender",
            caller_context=cc,
            target_agent_id=effective_sender,
            relationship=_RELATIONSHIP_UNUSED,
            is_primary=False,
            is_direct_parent=False,
            break_glass_token_present=False,
            caller_agent_id=caller_ctx.agent_id,
            effective_sender_target=effective_sender,
        )
        permission: PermissionResult = evaluate(request)
        if not permission.allowed:
            if permission.sub_code == "SIBLING_PM_IMPERSONATION_FORBIDDEN":
                return {
                    "error": permission.sub_code,
                    "message": "sibling-PM impersonation forbidden",
                }
            return {
                "error": "effective_sender_acl_denied",
                "sub_code": permission.sub_code,
            }
        # Gate passed: deliver AS effective_sender so audit↔delivery stay consistent (#60-B).
        sender_uuid = effective_sender

    # Routing intercept: #name → agent_id (AGREED §2 send_message row).
    # RejectError on unresolvable target → hermes.message.rejected (canonical name §2.3).
    emit = get_emit_fn()
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        resolved = resolve_address(
            conns.hermes_conn,
            conns.sessions_conn,
            conns.wf_conn,
            caller_ctx.agent_id,
            target,
        )
    except RejectError:
        await emit("hermes.message.rejected", {"target": target, "sender": sender_uuid})
        raise
    finally:
        if _owns_conn:
            conns.hermes_conn.close()

    if isinstance(resolved, dict):
        # Informational response (#ceo gap-window — primary not yet registered)
        return resolved

    recipient_uuid: str = resolved

    # Emit requested before broker.send (canonical lifecycle — §2.3 hold-eligible)
    await emit("hermes.message.requested", {"sender": sender_uuid, "recipient": recipient_uuid})

    # Phase-8 Track-C: validate payload; oversize/malformed → auto-handoff (plan L899-901)
    vr = validate_send_payload(payload)
    if not vr.ok:
        hr = write_handoff(payload, sender_id=str(sender_uuid), recipient_id=str(recipient_uuid))
        await get_broker().send(sender_uuid, recipient_uuid, hr.pointer_text)
        return {
            "status": "delivered_via_handoff",
            "handoff_file": str(hr.handoff_file),
            "original_size_chars": hr.original_size_chars,
            "pointer_delivered_to": str(recipient_uuid),
        }

    # Deliver via broker (sender_uuid always from caller_ctx — attribution enforced above)
    broker = get_broker()
    result: SendResult = await broker.send(sender_uuid, recipient_uuid, payload)

    # Emit succeeded / failed based on Hermes send_state (AGREED §1.1)
    if result.send_state == SendState.ack:
        await emit(
            "hermes.message.succeeded",
            {"msg_id": result.msg_id, "recipient": recipient_uuid},
        )
    elif result.send_state == SendState.failed:
        await emit(
            "hermes.message.failed",
            {"msg_id": result.msg_id, "recipient": recipient_uuid},
        )

    # Audit row — written post-broker-call per W1 §F.3 BINDING
    _write_audit_row(
        ts=int(time.time()),
        source="argus_fastpath",
        agent_id=caller_ctx.agent_id,
        plugin_id="hermes",
        event_type="send_message_effective_sender" if effective_sender else "send_message",
        details=json.dumps({"target": target}),
        actor_role=caller_ctx.role,
        effective_sender=effective_sender,
        final_effective_sender_at_recipient=(
            effective_sender if effective_sender else caller_ctx.agent_id
        ),
    )

    return result.model_dump()


async def read_message(message_id: str) -> dict[str, Any]:
    broker = get_broker()
    result: ReadResult = await broker.read(message_id)
    await get_emit_fn()("hermes.message.read", {"message_id": message_id})
    return result.model_dump()


async def ack_message(message_id: str) -> dict[str, Any]:
    # FOLD: reading IS the ack in V3 (AGREED §2 ack_message row — no distinct recipient-ack)
    broker = get_broker()
    result: ReadResult = await broker.read(message_id)
    await get_emit_fn()("hermes.message.read", {"message_id": message_id})
    return result.model_dump()


async def list_agents(active_only: bool = True) -> list[dict[str, Any]]:
    # Argus session-registry domain (NOT Hermes). Queries claimed_sessions + hermes_names.
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        sql = """
            SELECT cs.claimed_by_agent_id, hn.canonical_name, cs.status, cs.parent_agent_id
            FROM claimed_sessions cs
            LEFT JOIN hermes_names hn
                ON hn.agent_id = cs.claimed_by_agent_id AND hn.deregistered_at IS NULL
        """
        if active_only:
            sql += " WHERE cs.status = 'active'"
        rows = conns.sessions_conn.execute(sql).fetchall()
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    agents = []
    for agent_id, name, status, parent_id in rows:
        entry: dict[str, Any] = {"agent_id": agent_id, "status": status}
        if name is not None:
            entry["name"] = name
        if parent_id is not None:
            entry["parent_id"] = parent_id
        agents.append(entry)
    return agents


async def spawn(
    agent_id: AgentId,
    role: str,
    parent_id: AgentId | None = None,
) -> dict[str, Any]:
    """Launch a new Hermes-connected agent session, verify it, register it.

    Caller contract (AGREED §5 + FROZEN v1.1):
      issue_launch → verify_launch(readiness=BOTH, keys on connection_active)
      verified=True  → hermes.spawn.succeeded + argus.session.registered
      verified=False → hermes.spawn.failed + argus.session.launch_failed
                       + process_tree_sigkill self-clean + workdir/registry teardown (LC-T34)

    Invariant: hermes.spawn.succeeded is emitted ONLY after verified=True.
    broker.register is called inside issue_launch (H6-recipe: register BEFORE spawn).
    """
    emit = get_emit_fn()
    setup = get_spawn_setup()
    primitives = get_spawn_primitives()

    # Authority-gate / firehose interposition point (hold-eligible per canonical table §2.3)
    await emit("hermes.spawn.requested", {"agent_id": str(agent_id), "role": role})

    # Issue launch: tmux new-window + workdir + launch config (stubbed until Phase 6)
    spec: LaunchSpec = await setup.issue_launch(agent_id, role, parent_id)

    # Verify launch — readiness=BOTH keys on connection_active (AGREED §5 / FROZEN v1.1)
    result: LaunchResult = await primitives.verify_launch(
        spec.session_id,
        pane=spec.pane,
        workdir=spec.workdir,
        timeout_s=15.0,
        readiness=ReadinessCheck.BOTH,
    )

    if result.verified:
        await emit(
            "hermes.spawn.succeeded",
            {
                "agent_id": str(agent_id),
                "session_id": spec.session_id,
                "signal_seen": result.signal_seen,
            },
        )
        await emit(
            "argus.session.registered",
            {"agent_id": str(agent_id), "session_id": spec.session_id},
        )
        return {
            "status": "ok",
            "session_id": spec.session_id,
            "hermes_id": str(spec.hermes_id),
        }

    # Failure path: LOUD + self-clean + teardown-parity (LC-T34, no zombie)
    _log.error(
        "spawn: verify_launch failed agent_id=%s session_id=%s reason=%s",
        agent_id,
        spec.session_id,
        result.reason,
    )
    await emit(
        "hermes.spawn.failed",
        {
            "agent_id": str(agent_id),
            "session_id": spec.session_id,
            "reason": result.reason,
        },
    )
    await emit(
        "argus.session.launch_failed",
        {"agent_id": str(agent_id), "session_id": spec.session_id},
    )

    # Self-clean: SIGKILL tree (PA-1 — primitive, not bare op)
    await primitives.process_tree_sigkill(spec.pane, session_id=spec.session_id)

    # Teardown-parity: remove workdir + claimed_sessions row (LC-T34)
    if spec.workdir.exists():
        try:
            shutil.rmtree(spec.workdir)
        except OSError:
            _log.warning("spawn: failed to remove workdir %s", spec.workdir, exc_info=True)

    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        conns.sessions_conn.execute(
            "DELETE FROM claimed_sessions WHERE claimed_by_agent_id = ?",
            (str(agent_id),),
        )
        conns.sessions_conn.commit()
    except Exception:
        _log.warning(
            "spawn: failed to remove claimed_sessions row for %s", agent_id, exc_info=True
        )
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    raise RejectError(
        reason="spawn_verify_failed",
        human_message=f"Launch verification failed for agent {agent_id!r}: {result.reason}",
        correction_hint=(
            "Inspect verify_launch reason; check pane health and Hermes connection_active."
        ),
    )


async def kill_agent(agent_id: AgentId) -> dict[str, Any]:
    """Kill an agent session via process_tree_sigkill (PA-1: NOT a bare op).

    Routing: claimed_sessions.tmux_session_name → process_tree_sigkill(pane)
    Events: hermes.kill.requested (before) → hermes.kill.succeeded + argus.session.deregistered
            (on failure) → hermes.kill.failed
    No orphan PID guarantee: process_tree_sigkill is the evidence (V2 bare-op defect fix).
    """
    emit = get_emit_fn()
    await emit("hermes.kill.requested", {"agent_id": str(agent_id)})

    # Resolve pane from claimed_sessions (claimed_by_agent_id → tmux_session_name)
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        row = conns.sessions_conn.execute(
            "SELECT tmux_session_name FROM claimed_sessions"
            " WHERE claimed_by_agent_id = ? AND status = 'active'",
            (str(agent_id),),
        ).fetchone()
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    if row is None:
        await emit("hermes.kill.failed", {"agent_id": str(agent_id), "reason": "agent_not_found"})
        raise RejectError(
            reason="agent_not_found",
            human_message=f"No active session for agent {agent_id!r} in claimed_sessions",
            correction_hint="Check that the agent is registered and its status is 'active'.",
        )

    pane: str = row[0]
    primitives = get_spawn_primitives()

    # Route to process_tree_sigkill (PA-1: NOT a bare admin-socket kill op)
    try:
        kill_result: KillResult = await primitives.process_tree_sigkill(
            pane, session_id=str(agent_id)
        )
    except Exception as exc:
        _log.error("kill_agent: process_tree_sigkill failed agent_id=%s: %s", agent_id, exc)
        await emit(
            "hermes.kill.failed",
            {"agent_id": str(agent_id), "pane": pane, "reason": str(exc)},
        )
        if isinstance(exc, RejectError):
            raise
        raise RejectError(
            reason="kill_failed",
            human_message=f"process_tree_sigkill failed for agent {agent_id!r}: {exc}",
            correction_hint="Check that the pane exists and the process tree is accessible.",
        ) from exc

    # Confirmed teardown: no orphan PID (process_tree_sigkill guarantee)
    await emit(
        "hermes.kill.succeeded",
        {
            "agent_id": str(agent_id),
            "pane": pane,
            "killed_pids": kill_result.killed_pids,
            "window_killed": kill_result.window_killed,
        },
    )
    await emit("argus.session.deregistered", {"agent_id": str(agent_id)})

    # Teardown-parity: remove the claimed_sessions row so list_agents + future kills are correct
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        conns.sessions_conn.execute(
            "DELETE FROM claimed_sessions WHERE claimed_by_agent_id = ?",
            (str(agent_id),),
        )
        conns.sessions_conn.commit()
    except Exception:
        _log.warning(
            "kill_agent: failed to remove claimed_sessions row for %s", agent_id, exc_info=True
        )
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    return {
        "status": "ok",
        "killed_pids": kill_result.killed_pids,
        "window_killed": kill_result.window_killed,
    }


async def dlq_list(limit: int = 100) -> list[dict[str, Any]]:
    # Hermes-owned DLQ keyed by CALLER's sender_uuid (AGREED §2 dlq_list row).
    # Plugin does friendly-name presentation only — no divergent failed-send view.
    from artemis.daemon.mcp_server import _caller_context_var  # noqa: PLC0415

    caller_ctx = _caller_context_var.get()
    if caller_ctx is None:
        return [{"error": "acl_unavailable", "message": "caller context not bound"}]

    broker = get_broker()
    rows = await broker.dlq(caller_ctx.agent_id, limit=limit)

    # Friendly-name presentation: resolve recipient_uuid → canonical_name if registered
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        entries = []
        for row in rows:
            entry = row.model_dump()
            name_row = conns.hermes_conn.execute(
                "SELECT canonical_name FROM hermes_names"
                " WHERE agent_id = ? AND deregistered_at IS NULL LIMIT 1",
                (str(row.recipient_uuid),),
            ).fetchone()
            if name_row is not None:
                entry["recipient_name"] = name_row[0]
            entries.append(entry)
    finally:
        if _owns_conn:
            conns.hermes_conn.close()

    return entries


async def audit_query(filter_spec: dict[str, Any]) -> list[dict[str, Any]]:
    # Query audit_log (Argus/Core domain). filter_spec keys: agent_id, event_type,
    # source, plugin_id, ts_from, ts_to, limit (default 100).
    limit = int(filter_spec.get("limit", 100))
    conditions: list[str] = []
    params: list[Any] = []

    for col in ("agent_id", "event_type", "source", "plugin_id"):
        val = filter_spec.get(col)
        if val is not None:
            conditions.append(f"{col} = ?")
            params.append(val)
    if "ts_from" in filter_spec:
        conditions.append("ts >= ?")
        params.append(filter_spec["ts_from"])
    if "ts_to" in filter_spec:
        conditions.append("ts <= ?")
        params.append(filter_spec["ts_to"])

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = (
        f"SELECT id, ts, source, agent_id, plugin_id, event_type, details"
        f" FROM audit_log{where} ORDER BY id DESC LIMIT ?"
    )
    params.append(limit)

    conn, owns = _get_audit_conn()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        if owns:
            conn.close()

    return [
        {
            "id": r[0],
            "ts": r[1],
            "source": r[2],
            "agent_id": r[3],
            "plugin_id": r[4],
            "event_type": r[5],
            "details": r[6],
        }
        for r in rows
    ]


async def budget_report(scope: str) -> dict[str, Any]:
    return await get_budget_provider().report(scope)


async def budget_set(scope: str, limit: int) -> dict[str, Any]:
    return await get_budget_provider().set_limit(scope, limit)


async def register_name(name: str, agent_id: AgentId) -> dict[str, Any]:
    # Names live in the resolver (Hermes stays pure-UUID — AGREED §2 / V3 constraint)
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        return _resolver_register_name(conns.hermes_conn, name, str(agent_id))
    finally:
        if _owns_conn:
            conns.hermes_conn.close()


async def deregister_name(name: str) -> dict[str, Any]:
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        return _resolver_deregister_name(conns.hermes_conn, name)
    finally:
        if _owns_conn:
            conns.hermes_conn.close()
