"""Pure-function launch-command assembler for Argus agent launches.

Consumes LaunchSpec (W1 argus/daemon/launch_spec_consumer.py) +
LaunchInvocationContext → LaunchCommand dataclass.

A3 sealed: LaunchInvocationContext EXPLICITLY EXCLUDES parent_id.
parent_id resolves from _caller_context_var at call-time (II.7 W2 wireup;
see argus/daemon/mcp_server.py:73). It is NEVER a function parameter here.

Pure-function contract:
  - No file I/O.
  - No subprocess spawn.
  - No tmux interaction.
W4 lifespan layer handles all side effects: token mint, file writes, tmux.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from artemis.daemon.launch_spec_consumer import LaunchSpec

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VALID_ROLES: frozenset[str] = frozenset({"CEO", "PM", "TL", "WORKER", "SENTINEL"})

# Canonical agent_id regex per memo §2.6 + II.7 ACL layer. Shared with
# Artemis mcp__artemis__hermes_* tool-arg validation and Hermes-side router.
_AGENT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}[a-z0-9]$")

# Schema version this module was authored against.
# A7: mismatch emits a warning and continues; never refuses (liberal-by-default
# per memo §2.6:236 — future spec bumps must NOT crash Argus consumers).
_SUPPORTED_SCHEMA_VERSION = "v1"


# ---------------------------------------------------------------------------
# LaunchInvocationContext — A3 sealed typed context
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LaunchInvocationContext:
    """Typed context for generate_launch_command.

    EXPLICITLY EXCLUDES parent_id (sealed pattern per rules.py:16).
    parent_id resolves from _caller_context_var triple (II.7 W2 wireup),
    NOT from this context. DO NOT ADD parent_id here.

    Fields:
        workdir: Absolute path for this agent's CC working directory.
            Substituted into spec.filesystem.workdir template ({workdir}).
        extra_env: Additional env vars merged into LaunchCommand.env on top
            of the spec-derived base (HERMES_DATA_DIR). Caller wins on conflict.
        sidecar_data_dir: Explicit sidecar data dir path. When empty, derived
            from spec.filesystem.sidecar_data_dir_template + agent_id.
        session_id: Claude session ID for --session-id arg. When empty,
            generator emits a fresh UUID. Must be set for deterministic output.
    """

    workdir: str
    extra_env: dict[str, str] = field(default_factory=dict)
    # empty → derived from spec.filesystem.sidecar_data_dir_template
    sidecar_data_dir: str = ""
    # empty → generator emits a fresh UUID per call (non-deterministic)
    session_id: str = ""
    # NOTE: parent_id intentionally absent. DO NOT ADD.


# ---------------------------------------------------------------------------
# LaunchCommand — structured output
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LaunchCommand:
    """Structured launch invocation produced by generate_launch_command.

    Caller (W4 lifespan) drives side effects:
      1. Evaluate precondition_checks.
      2. Mint token (spec.token_mint.command_template with resolved parent_arg).
      3. Write mcp_config_content → workdir/.mcp.json.
      4. Write hooks_config_content → workdir/.claude/settings.local.json.
      5. Resolve {TOKEN} placeholder in mcp_config_content post-mint.
      6. Launch: tmux new-window -c workdir <command> <args...>

    Fields:
        command: Base executable (e.g. "claude").
        args: Launch arguments (channel flag + arg + --session-id + session_id).
        env: Subprocess env additions (HERMES_DATA_DIR + extra_env).
        mcp_config_content: .mcp.json content dict.
            TOKEN placeholder intentionally left intact — W4 fills post-mint.
        hooks_config_content: settings.local.json content dict.
        workdir: CC working directory (ctx.workdir substituted into spec template).
        tmux_session: Tmux session name (e.g. "claude").
        tmux_window: Tmux window name (agent_id from window_template).
        session_id: UUID string for --session-id arg.
        precondition_checks: Ordered list of runtime check descriptors for W4.
    """

    command: str                               # e.g. "claude"
    args: list[str]                            # e.g. ["--dangerously-...", "server:hermes", ...]
    env: dict[str, str]                        # subprocess env additions
    mcp_config_content: dict[str, Any]         # .mcp.json; {TOKEN} placeholder intact
    hooks_config_content: dict[str, Any]       # settings.local.json
    workdir: str                               # CC working directory
    tmux_session: str                          # e.g. "claude"
    tmux_window: str                           # agent_id value (from window_template)
    session_id: str                            # for --session-id launch arg
    precondition_checks: list[dict[str, str]]  # runtime evaluation by W4


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------


def _validate_role(role: str) -> None:
    """Raise ValueError if role is not in the 5-element valid set."""
    if role not in _VALID_ROLES:
        raise ValueError(f"Invalid role: {role!r}; expected one of {sorted(_VALID_ROLES)}")


def _validate_agent_id(agent_id: str) -> None:
    """Raise ValueError if agent_id does not match canonical format."""
    if not _AGENT_ID_RE.match(agent_id):
        raise ValueError(f"Invalid agent_id format: {agent_id!r}")


# ---------------------------------------------------------------------------
# Template substitution helpers
# ---------------------------------------------------------------------------


def _sub_str(template: str, mapping: dict[str, str]) -> str:
    """Substitute {KEY} placeholders in a flat string template.

    Returns a str always (not Any). Use for workdir, tmux_window,
    sidecar_data_dir, and precondition target substitutions.
    """
    result = template
    for placeholder, value in mapping.items():
        result = result.replace(f"{{{placeholder}}}", value)
    return result


def _substitute_placeholders(d: Any, mapping: dict[str, str]) -> Any:
    """Recursively substitute {KEY} placeholders in a nested dict/list/str.

    Non-str leaf values (int, bool, None, etc.) are returned unchanged.
    Use for mcp_config.content_template and hooks_config.content_template.
    """
    if isinstance(d, dict):
        return {k: _substitute_placeholders(v, mapping) for k, v in d.items()}
    if isinstance(d, list):
        return [_substitute_placeholders(item, mapping) for item in d]
    if isinstance(d, str):
        return _sub_str(d, mapping)
    return d


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def generate_launch_command(
    spec: LaunchSpec,
    role: str,
    agent_id: str,
    ctx: LaunchInvocationContext,
) -> LaunchCommand:
    """Pure-function launch-command assembly.

    NO file I/O. NO subprocess spawn. NO tmux interaction.
    Caller (W4 lifespan) handles all side effects.

    Args:
        spec: LaunchSpec from W1 hermes://launch-spec/v1 consumer.
        role: Agent role — one of CEO/PM/TL/WORKER/SENTINEL.
        agent_id: Agent identifier; must match r'^[a-z][a-z0-9-]{0,62}[a-z0-9]$'.
        ctx: LaunchInvocationContext (EXCLUDES parent_id per A3 sealed).

    Returns:
        LaunchCommand with all placeholders substituted except {TOKEN},
        which W4 fills post-mint.

    Raises:
        ValueError: role not in _VALID_ROLES OR agent_id format invalid.

    Note on schema_version: spec.schema_version is str (not Literal["v1"])
    per A7 liberal-by-default semantics. A mismatch warns and continues;
    never raises (future spec bumps must not crash Argus consumers).

    Note on determinism: output is fully deterministic when ctx.session_id
    is set. With empty session_id a fresh UUID is generated per call, making
    repeated calls with otherwise-identical inputs produce different outputs.
    """
    _validate_role(role)
    _validate_agent_id(agent_id)

    # A7: warn-not-raise on schema version mismatch.
    if spec.schema_version != _SUPPORTED_SCHEMA_VERSION:
        _log.warning(
            "generate_launch_command: spec.schema_version=%r; supported=%r;"
            " proceeding (liberal-by-default per memo §2.6:236)",
            spec.schema_version,
            _SUPPORTED_SCHEMA_VERSION,
        )

    # --- Resolve scalar context values ---

    # Sidecar data dir: ctx takes precedence over spec template derivation.
    sidecar_data_dir: str = (
        ctx.sidecar_data_dir
        if ctx.sidecar_data_dir
        else _sub_str(spec.filesystem.sidecar_data_dir_template, {"agent_id": agent_id})
    )

    # Session id: use ctx value or emit a fresh UUID.
    session_id: str = ctx.session_id if ctx.session_id else str(uuid.uuid4())

    # Workdir: substitute {workdir} placeholder in spec filesystem template.
    workdir: str = _sub_str(spec.filesystem.workdir, {"workdir": ctx.workdir})

    # Tmux window: substitute {agent_id} placeholder in window_template.
    tmux_window: str = _sub_str(spec.tmux.window_template, {"agent_id": agent_id})

    # --- Build MCP config content ---
    # {TOKEN} left as-is — W4 fills post-token-mint (60s expiry one-shot).
    mcp_config_content: dict[str, Any] = _substitute_placeholders(
        spec.mcp_config.content_template,
        {
            "AGENT_ID": agent_id,
            "ROLE": role,
            "SIDECAR_DATA_DIR": sidecar_data_dir,
        },
    )

    # --- Build hooks config content ---
    # {SIDECAR_DATA_DIR} is the sole placeholder; python_binary_path already
    # embedded at Hermes install-time as a literal string in content_template.
    hooks_config_content: dict[str, Any] = _substitute_placeholders(
        spec.hooks_config.content_template,
        {"SIDECAR_DATA_DIR": sidecar_data_dir},
    )

    # --- Build launch args ---
    args: list[str] = [
        spec.claude_launch.channel_flag,   # --dangerously-load-development-channels
        spec.claude_launch.channel_arg,    # server:hermes
        "--session-id",
        session_id,
    ]

    # --- Build env ---
    # HERMES_DATA_DIR is the spec-derived base; ctx.extra_env merges on top.
    # Caller wins on key conflict (extra_env takes precedence).
    env: dict[str, str] = {"HERMES_DATA_DIR": sidecar_data_dir, **ctx.extra_env}

    # --- Build precondition checks ---
    # Runtime layer (W4) evaluates these in order; severity="fail" aborts launch.
    agent_sub: dict[str, str] = {
        "agent_id": agent_id,
        "role": role,
        "workdir": workdir,
    }
    precondition_checks: list[dict[str, str]] = [
        {
            "name": pc.name,
            "check_kind": pc.check_kind,
            "target": _sub_str(pc.target_template, agent_sub),
            "severity": pc.severity,
        }
        for pc in spec.preconditions
    ]

    return LaunchCommand(
        command=spec.claude_launch.base_command,
        args=args,
        env=env,
        mcp_config_content=mcp_config_content,
        hooks_config_content=hooks_config_content,
        workdir=workdir,
        tmux_session=spec.tmux.session,
        tmux_window=tmux_window,
        session_id=session_id,
        precondition_checks=precondition_checks,
    )
