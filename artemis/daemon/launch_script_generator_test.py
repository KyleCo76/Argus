"""Bare-Python smoke tests for launch_script_generator (II.8 W2).

7-cell suite:
  Cell 1 — 4-role variant assembly
  Cell 2 — Invalid role rejected
  Cell 3 — Invalid agent_id rejected
  Cell 4 — Sealed-invariant introspection (no parent_id in context)
  Cell 5 — Template substitution invariants
  Cell 6 — Determinism (fixed session_id)
  Cell 7 — Extra env merging

Strategy 1 dual-prong: NO pytest. Run via:
    .venv/bin/python -m artemis.daemon.launch_script_generator_test
"""
from __future__ import annotations

import dataclasses
from typing import Any

from artemis.daemon.launch_script_generator import (
    LaunchCommand,
    LaunchInvocationContext,
    generate_launch_command,
)
from artemis.daemon.launch_spec_consumer import (
    ClaudeLaunch,
    FilesystemLayout,
    HooksConfigTemplate,
    LaunchSpec,
    MCPConfigTemplate,
    PreCondition,
    TmuxConvention,
    TokenMint,
    Verification,
)

# ---------------------------------------------------------------------------
# Shared test data (no pytest fixtures)
# ---------------------------------------------------------------------------

_TEST_MCP_CONTENT: dict[str, Any] = {
    "mcpServers": {
        "hermes": {
            "command": "hermes-sidecar",
            "args": [
                "--agent-id",
                "{AGENT_ID}",
                "--role",
                "{ROLE}",
                "--mcp",
                "--data-dir",
                "{SIDECAR_DATA_DIR}",
            ],
            "env": {
                "HERMES_ADMIN_ENDPOINT": "ipc:///run/orchestrator/admin.ipc",
                # TOKEN left as runtime placeholder; W4 fills post-mint.
                "ORCHESTRATOR_REG_TOKEN": "{TOKEN}",
            },
        }
    }
}

_TEST_HOOKS_CONTENT: dict[str, Any] = {
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            "HERMES_DATA_DIR={SIDECAR_DATA_DIR}"
                            " /test/python"
                            " -m orchestrator.hooks.hermes_hook pre_tool_use"
                        ),
                    }
                ],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            "HERMES_DATA_DIR={SIDECAR_DATA_DIR}"
                            " /test/python"
                            " -m orchestrator.hooks.hermes_hook post_tool_use"
                        ),
                    }
                ],
            }
        ],
    }
}


def _build_test_spec() -> LaunchSpec:
    """Construct a minimal LaunchSpec mirroring CURRENT_V1_INSTANCE structure."""
    return LaunchSpec(
        filesystem=FilesystemLayout(workdir="{workdir}"),
        tmux=TmuxConvention(session="claude", window_template="{agent_id}"),
        preconditions=[
            PreCondition(
                name="workdir_exists",
                check_kind="path_exists",
                target_template="{workdir}",
            ),
            PreCondition(
                name="key_file_exists",
                check_kind="path_exists",
                target_template="$HOME/.aletheia/keys/{agent_id}.key",
            ),
            PreCondition(
                name="daemon_active",
                check_kind="process_active",
                target_template="orchestrator-daemon",
            ),
            PreCondition(
                name="no_existing_sidecar",
                check_kind="no_existing_sidecar",
                target_template="{agent_id}",
            ),
            PreCondition(
                name="no_existing_tmux_window",
                check_kind="no_existing_tmux_window",
                target_template="{agent_id}",
            ),
        ],
        token_mint=TokenMint(),
        mcp_config=MCPConfigTemplate(content_template=_TEST_MCP_CONTENT),
        hooks_config=HooksConfigTemplate(
            content_template=_TEST_HOOKS_CONTENT,
            python_binary_path="/test/python",
        ),
        claude_launch=ClaudeLaunch(),
        verification=Verification(),
    )


# ---------------------------------------------------------------------------
# Cell 1 — 4-role variant assembly
# ---------------------------------------------------------------------------


def cell_1_four_role_variants() -> None:
    spec = _build_test_spec()
    for role in ("CEO", "PM", "TL", "WORKER"):
        ctx = LaunchInvocationContext(
            workdir="/tmp/test-w2",
            sidecar_data_dir="/run/hermes/test-agent-w2",
            session_id="test-session-fixed",
        )
        cmd = generate_launch_command(spec, role, "test-agent-w2", ctx)
        assert isinstance(cmd, LaunchCommand), (
            f"role={role}: expected LaunchCommand, got {type(cmd)}"
        )
        assert cmd.command == "claude", (
            f"role={role}: command mismatch: {cmd.command!r}"
        )
        assert "--dangerously-load-development-channels" in cmd.args, (
            f"role={role}: channel flag missing from args: {cmd.args}"
        )
        assert "server:hermes" in cmd.args, (
            f"role={role}: channel_arg missing from args: {cmd.args}"
        )
        assert "HERMES_DATA_DIR" in cmd.env, (
            f"role={role}: HERMES_DATA_DIR missing from env"
        )
        assert cmd.env["HERMES_DATA_DIR"] == "/run/hermes/test-agent-w2", (
            f"role={role}: HERMES_DATA_DIR value wrong: {cmd.env['HERMES_DATA_DIR']!r}"
        )
        assert cmd.tmux_session == "claude", (
            f"role={role}: tmux_session mismatch: {cmd.tmux_session!r}"
        )
        assert cmd.tmux_window == "test-agent-w2", (
            f"role={role}: tmux_window mismatch: {cmd.tmux_window!r}"
        )
    print("  Cell 1 PASS — 4-role variant assembly")


# ---------------------------------------------------------------------------
# Cell 2 — Invalid role rejected
# ---------------------------------------------------------------------------


def cell_2_invalid_role_rejected() -> None:
    spec = _build_test_spec()
    ctx = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        session_id="test-session-fixed",
    )
    try:
        generate_launch_command(spec, "INVALID", "test-agent-w2", ctx)
        raise AssertionError("Expected ValueError for invalid role; none raised")
    except ValueError as exc:
        assert "Invalid role" in str(exc), (
            f"Expected 'Invalid role' in message; got: {exc!r}"
        )
    print("  Cell 2 PASS — invalid role rejected")


# ---------------------------------------------------------------------------
# Cell 3 — Invalid agent_id rejected
# ---------------------------------------------------------------------------


def cell_3_invalid_agent_id_rejected() -> None:
    spec = _build_test_spec()
    ctx = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        session_id="test-session-fixed",
    )
    for bad_id in ("Bad_Agent_ID!", "UPPER", "-starts-dash", "ends-dash-", "a"):
        try:
            generate_launch_command(spec, "WORKER", bad_id, ctx)
            raise AssertionError(
                f"Expected ValueError for agent_id={bad_id!r}; none raised"
            )
        except ValueError as exc:
            assert "Invalid agent_id format" in str(exc), (
                f"agent_id={bad_id!r}: expected 'Invalid agent_id format'; got: {exc!r}"
            )
    print("  Cell 3 PASS — invalid agent_id rejected")


# ---------------------------------------------------------------------------
# Cell 4 — Sealed-invariant introspection
# ---------------------------------------------------------------------------


def cell_4_sealed_invariant_introspection() -> None:
    fields = {f.name for f in dataclasses.fields(LaunchInvocationContext)}
    assert "parent_id" not in fields, (
        f"SEALED VIOLATION: parent_id present in LaunchInvocationContext fields: {fields}"
    )
    assert "parent_agent_id" not in fields, (
        f"SEALED VIOLATION: parent_agent_id present in LaunchInvocationContext fields: {fields}"
    )
    # Also verify the generate_launch_command signature has no parent_id kwarg.
    import inspect
    sig = inspect.signature(generate_launch_command)
    param_names = set(sig.parameters.keys())
    assert "parent_id" not in param_names, (
        f"SEALED VIOLATION: parent_id is a parameter of generate_launch_command: {param_names}"
    )
    assert "parent_agent_id" not in param_names, (
        f"SEALED VIOLATION: parent_agent_id is a parameter of"
        f" generate_launch_command: {param_names}"
    )
    print("  Cell 4 PASS — sealed-invariant introspection (no parent_id)")


# ---------------------------------------------------------------------------
# Cell 5 — Template substitution invariants
# ---------------------------------------------------------------------------


def cell_5_template_substitution_invariants() -> None:
    spec = _build_test_spec()
    ctx = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        sidecar_data_dir="/run/hermes/test-agent-w2",
        session_id="test-session-fixed",
    )
    cmd = generate_launch_command(spec, "WORKER", "test-agent-w2", ctx)

    # MCP args: agent_id value present; {AGENT_ID} literal absent.
    hermes_args: list[str] = cmd.mcp_config_content["mcpServers"]["hermes"]["args"]
    assert "test-agent-w2" in hermes_args, (
        f"agent_id not in MCP args; got: {hermes_args}"
    )
    assert "{AGENT_ID}" not in hermes_args, (
        f"Literal {{AGENT_ID}} still present in MCP args: {hermes_args}"
    )

    # MCP env: TOKEN placeholder intact (W4 fills post-mint).
    hermes_env: dict[str, str] = cmd.mcp_config_content["mcpServers"]["hermes"]["env"]
    assert hermes_env["ORCHESTRATOR_REG_TOKEN"] == "{TOKEN}", (
        f"TOKEN placeholder unexpectedly substituted: {hermes_env['ORCHESTRATOR_REG_TOKEN']!r}"
    )

    # Hooks PreToolUse command: sidecar_data_dir present; {SIDECAR_DATA_DIR} absent.
    pre_cmd: str = (
        cmd.hooks_config_content["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    )
    assert ctx.sidecar_data_dir in pre_cmd, (
        f"sidecar_data_dir not in PreToolUse command; command={pre_cmd!r}"
    )
    assert "{SIDECAR_DATA_DIR}" not in pre_cmd, (
        f"Literal {{SIDECAR_DATA_DIR}} still present in hooks command: {pre_cmd!r}"
    )

    # tmux_window equals agent_id.
    assert cmd.tmux_window == "test-agent-w2", (
        f"tmux_window mismatch: {cmd.tmux_window!r}"
    )

    # workdir resolved correctly.
    assert cmd.workdir == "/tmp/test-w2", (
        f"workdir mismatch: {cmd.workdir!r}"
    )

    # session_id threaded through to args.
    assert "test-session-fixed" in cmd.args, (
        f"session_id not in args: {cmd.args}"
    )

    print("  Cell 5 PASS — template substitution invariants")


# ---------------------------------------------------------------------------
# Cell 6 — Determinism (fixed session_id required)
# ---------------------------------------------------------------------------


def cell_6_determinism() -> None:
    spec = _build_test_spec()
    ctx = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        sidecar_data_dir="/run/hermes/test-agent-w2",
        session_id="fixed-session-for-determinism",
    )
    cmd1 = generate_launch_command(spec, "TL", "test-agent-w2", ctx)
    cmd2 = generate_launch_command(spec, "TL", "test-agent-w2", ctx)
    assert cmd1 == cmd2, (
        f"generate_launch_command is non-deterministic with identical inputs;\n"
        f"args differ: {cmd1.args} vs {cmd2.args}\n"
        f"env differ: {cmd1.env} vs {cmd2.env}"
    )
    print("  Cell 6 PASS — determinism (fixed session_id)")


# ---------------------------------------------------------------------------
# Cell 7 — Extra env merging
# ---------------------------------------------------------------------------


def cell_7_extra_env_merging() -> None:
    spec = _build_test_spec()
    ctx = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        sidecar_data_dir="/run/hermes/test-agent-w2",
        session_id="test-session-fixed",
        extra_env={"CUSTOM_VAR": "value-x", "ANOTHER_VAR": "value-y"},
    )
    cmd = generate_launch_command(spec, "WORKER", "test-agent-w2", ctx)

    # extra_env vars present.
    assert cmd.env.get("CUSTOM_VAR") == "value-x", (
        f"CUSTOM_VAR missing or wrong: {cmd.env.get('CUSTOM_VAR')!r}"
    )
    assert cmd.env.get("ANOTHER_VAR") == "value-y", (
        f"ANOTHER_VAR missing or wrong: {cmd.env.get('ANOTHER_VAR')!r}"
    )

    # Base HERMES_DATA_DIR still present after merge.
    assert "HERMES_DATA_DIR" in cmd.env, (
        f"HERMES_DATA_DIR missing after extra_env merge; env keys: {list(cmd.env)}"
    )
    assert cmd.env["HERMES_DATA_DIR"] == "/run/hermes/test-agent-w2", (
        f"HERMES_DATA_DIR value wrong after merge: {cmd.env['HERMES_DATA_DIR']!r}"
    )

    # extra_env override semantics: caller wins on key conflict.
    ctx_override = LaunchInvocationContext(
        workdir="/tmp/test-w2",
        sidecar_data_dir="/run/hermes/test-agent-w2",
        session_id="test-session-fixed",
        extra_env={"HERMES_DATA_DIR": "/override/path"},
    )
    cmd_override = generate_launch_command(spec, "WORKER", "test-agent-w2", ctx_override)
    assert cmd_override.env["HERMES_DATA_DIR"] == "/override/path", (
        f"extra_env override did not take precedence: {cmd_override.env['HERMES_DATA_DIR']!r}"
    )

    print("  Cell 7 PASS — extra_env merging")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def _run_all_cells() -> None:
    cell_1_four_role_variants()
    cell_2_invalid_role_rejected()
    cell_3_invalid_agent_id_rejected()
    cell_4_sealed_invariant_introspection()
    cell_5_template_substitution_invariants()
    cell_6_determinism()
    cell_7_extra_env_merging()


if __name__ == "__main__":
    _run_all_cells()
    print("=== launch_script_generator smoke: 7/7 PASS ===")
