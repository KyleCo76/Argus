"""Argus-side MCP consumer for hermes://launch-spec/v1 + dry_run_launch admin RPC.

Provides LaunchSpec Pydantic mirror, get_launch_spec accessor with in-process cache
keyed on (version, session_epoch), and dry_run_launch_admin_rpc accessor. Exposes
_invalidate_cache hook for W3 drift_detector reactive invalidation.

Wire-format: admin-socket command="dry_run_launch" (SNAKE_CASE per hermes 6d7d276
wiring.py:2633). NOT kebab "dry-run-launch" — that is the deferred CLI subcommand.

LC-T1: all paths in this module are absolute from /.
LC-T16: dry_run_launch wire-format corrected at pre-flight (brief-authoring kebab error).
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Literal, Protocol

from mcp.client.session import ClientSession
from pydantic import AnyUrl, BaseModel, ConfigDict, ValidationError

from artemis.hermes.admin_socket_client import AdminSocketClientImpl

_log = logging.getLogger(__name__)

_HERMES_PLUGIN_ID: str = "hermes"

# A5: substrings that flag a dict key or loc segment as token-bearing.
_SENSITIVE_SUBSTRINGS: tuple[str, ...] = ("TOKEN", "SECRET", "API_KEY")


# ============================================================================
# Session-provider Protocol — structural duck-typing; avoids direct import of
# PluginAggregatorImpl and satisfies pyright for mock injection in tests.
# ============================================================================


class _SessionProvider(Protocol):
    _sessions: dict[str, Any]


# ============================================================================
# LaunchSpec Pydantic mirror — 1:1 with hermes LaunchSpecV1 (PR #42 c37e15b)
# Differences from Hermes-side model (intentional):
#   - extra="forbid" added to every sub-model (DRAFT-2 §2.1 + A6)
#   - schema_version: str not Literal["v1"] — A7 liberal-by-default semantics
# ============================================================================


class IdentityFields(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    agent_id: str
    role: Literal["CEO", "PM", "TL", "WORKER", "SENTINEL"]
    parent_id: str = "ceo-1"


class FilesystemLayout(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workdir: str
    key_file_template: str = "$HOME/.aletheia/keys/{agent_id}.key"
    session_file_template: str = "$HOME/.{agent_id}-session-id"
    prompt_file_template: str = "/tmp/{agent_id}-initial-prompt.txt"
    sidecar_data_dir_template: str = "/run/hermes/{agent_id}"


class TmuxConvention(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    session: str = "claude"
    window_template: str = "{agent_id}"


class PreCondition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    check_kind: Literal[
        "path_exists", "process_active", "no_existing_sidecar", "no_existing_tmux_window"
    ]
    target_template: str
    severity: Literal["fail", "warn"] = "fail"


class TokenMint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    command_template: str = "orchestrator-ctl spawn {agent_id} {role}{parent_arg}"
    parent_arg_template: str = " --parent-id {parent_id}"
    token_jsonpath: str = "$.token"
    expiry_seconds: int = 60


class MCPConfigTemplate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path_template: str = "{workdir}/.mcp.json"
    content_template: dict[str, Any]


class HooksConfigTemplate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path_template: str = "{workdir}/.claude/settings.local.json"
    content_template: dict[str, Any]
    python_binary_path: str


class ClaudeLaunch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    base_command: str = "claude"
    channel_flag: str = "--dangerously-load-development-channels"
    channel_arg: str = "server:hermes"
    session_mode: Literal["resume", "fresh"] = "resume"
    initial_prompt_inline: bool = False


class Verification(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wait_seconds_post_launch: int = 15
    check_command: str = "orchestrator-ctl agent-list"
    expected_status: Literal["ACTIVE"] = "ACTIVE"


class LaunchSpec(BaseModel):
    """Argus-side mirror of Hermes LaunchSpecV1 (PR #42 c37e15b)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # str not Literal["v1"]: enables A7 liberal-by-default warn-on-mismatch semantics
    # so future spec bumps (v2, v3) do NOT crash Argus consumers.
    schema_version: str = "v1"
    deprecation_date: date | None = None
    successor_version: str | None = None
    identity: IdentityFields | None = None
    filesystem: FilesystemLayout
    tmux: TmuxConvention
    preconditions: list[PreCondition]
    token_mint: TokenMint
    mcp_config: MCPConfigTemplate
    hooks_config: HooksConfigTemplate
    claude_launch: ClaudeLaunch
    verification: Verification


# ============================================================================
# A5 scrub helpers — token-no-log enforcement
# ============================================================================


def _loc_is_sensitive(loc: tuple[int | str, ...]) -> bool:
    """True if any loc segment names a token/secret field."""
    for part in loc:
        if isinstance(part, str):
            upper = part.upper()
            if any(sub in upper for sub in _SENSITIVE_SUBSTRINGS):
                return True
    return False


def _scrub_dict(d: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact token-bearing values in a dict."""
    out: dict[str, Any] = {}
    for k, v in d.items():
        if any(sub in str(k).upper() for sub in _SENSITIVE_SUBSTRINGS):
            out[k] = "<REDACTED>"
        elif isinstance(v, dict):
            out[k] = _scrub_dict(v)
        else:
            out[k] = v
    return out


# ============================================================================
# LaunchSpecConsumer
# ============================================================================


class LaunchSpecConsumer:
    """MCP client wrapper for hermes://launch-spec/v1 + dry_run_launch admin RPC.

    Thread-safety: NOT thread-safe; single-asyncio-loop use only.
    Lifecycle: construct in daemon lifespan (W4 wires); no start/stop needed.
    Cache: in-process dict[(version, session_epoch) -> LaunchSpec].
    """

    def __init__(
        self,
        aggregator: _SessionProvider,
        admin_client: AdminSocketClientImpl,
        plugin_id: str = _HERMES_PLUGIN_ID,
    ) -> None:
        self._aggregator = aggregator
        self._admin_client = admin_client
        self._plugin_id = plugin_id
        # Cache key: (version_string, id(session)).
        # id(session) changes when the hermes plugin session is recreated after
        # a plugin restart. id() reuse risk is theoretical; W3 reactive
        # invalidation (via _invalidate_cache) corrects any false cache hit.
        self._cache: dict[tuple[str, int], LaunchSpec] = {}

    # === session helpers ===

    def _get_session(self) -> ClientSession | None:
        return self._aggregator._sessions.get(self._plugin_id)  # type: ignore[return-value]

    def _get_session_epoch(self) -> int:
        session = self._get_session()
        return id(session) if session is not None else 0

    # === cache ===

    def _invalidate_cache(self) -> None:
        """Clear in-process cache. W3 drift_detector calls this on spec change signal."""
        self._cache.clear()

    # === parse-fail scrubber (A5) ===

    def _scrub_validation_error(self, exc: ValidationError) -> str:
        parts: list[str] = []
        for error in exc.errors():
            loc: tuple[int | str, ...] = error.get("loc", ())  # type: ignore[assignment]
            msg: str = error.get("msg", "")
            inp: Any = error.get("input", "")
            if _loc_is_sensitive(loc):
                inp = "<REDACTED>"
            elif isinstance(inp, dict):
                inp = _scrub_dict(inp)
            parts.append(f"loc={loc!r} msg={msg!r} input={inp!r}")
        return "; ".join(parts)

    # === public accessors ===

    async def get_launch_spec(self, version: str = "v1") -> LaunchSpec | None:
        """Fetch hermes://launch-spec/{version} via the hermes plugin MCP session.

        Returns None on session unavailable or parse failure (log scrubbed, A5).
        Cache hit returns the cached spec without re-fetching.
        """
        epoch = self._get_session_epoch()
        cache_key = (version, epoch)
        if cache_key in self._cache:
            return self._cache[cache_key]

        session = self._get_session()
        if session is None:
            _log.warning(
                "get_launch_spec: plugin %r session unavailable", self._plugin_id
            )
            return None

        try:
            result = await session.read_resource(AnyUrl(f"hermes://launch-spec/{version}"))
        except Exception as exc:
            _log.error("get_launch_spec: read_resource raised: %s", exc)
            return None

        if not result.contents:
            _log.error("get_launch_spec: empty contents for version=%r", version)
            return None

        content = result.contents[0]
        json_str: str | None = getattr(content, "text", None)
        if json_str is None:
            _log.error("get_launch_spec: non-text content for version=%r", version)
            return None

        try:
            spec = LaunchSpec.model_validate_json(json_str)
        except ValidationError as exc:
            scrubbed = self._scrub_validation_error(exc)
            _log.error("launch_spec parse failed: %s", scrubbed)
            return None

        # A7: version mismatch → warn; never refuse (liberal-by-default per memo §2.6:236)
        if spec.schema_version != version:
            _log.warning(
                "LaunchSpec version mismatch: requested=%r got=%r;"
                " proceeding (liberal-by-default per memo §2.6:236)",
                version,
                spec.schema_version,
            )

        self._cache[cache_key] = spec
        return spec

    async def dry_run_launch_admin_rpc(
        self,
        agent_id: str,
        role: str,
        parent_id: str = "ceo-1",
        workdir: str | None = None,
    ) -> dict[str, Any] | None:
        """Invoke dry_run_launch admin RPC via admin-socket-client.

        Returns response dict on any status ('ok' OR 'error' including pre-restart
        'No handler matched'). Returns None ONLY on socket exception.
        """
        try:
            return await self._admin_client.dry_run_launch(
                agent_id=agent_id,
                role=role,
                parent_id=parent_id,
                workdir=workdir,
            )
        except Exception as exc:
            _log.error("dry_run_launch_admin_rpc: admin-socket raised: %s", exc)
            return None
