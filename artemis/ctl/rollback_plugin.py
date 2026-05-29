"""rollback-plugin subcommand for artemis-ctl.

Usage: artemis-ctl rollback-plugin <plugin_id>
       [--plugins-dir <path>] [--grace-seconds <float>]

Exit codes:
  0 — rollback succeeded; plugin healthy on previous manifest
  1 — rollback failed; manual recovery needed; .preupgrade-rollback preserved
  2 — invalid input (no backup available, plugin in transitional state)
  3 — supervisor unavailable
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys

from artemis.plugin.manifest import load_manifest
from artemis.plugin.state_machine import PluginState
from artemis.plugin.supervisor import PluginSupervisor

# Transitional states where rollback is unsafe: wait for auto-recovery to finish.
_TRANSITIONAL_STATES: frozenset[PluginState] = frozenset({
    PluginState.SPAWNING,
    PluginState.DRAINING,
    PluginState.FAILED_BACKOFF,
})


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "rollback-plugin",
        help="Restore a plugin to the last backed-up manifest.",
    )
    p.add_argument("plugin_id", help="Plugin identifier (manifest [plugin].name)")
    p.add_argument(
        "--plugins-dir",
        default="/etc/artemis/plugins.d",
        metavar="PATH",
        help="Root directory containing plugin subdirectories (default: /etc/artemis/plugins.d)",
    )
    p.add_argument(
        "--grace-seconds",
        type=float,
        default=5.0,
        metavar="SECS",
        help="Drain grace period in seconds (default: 5.0)",
    )


async def run(args: argparse.Namespace) -> int:
    plugin_id: str = args.plugin_id
    plugins_dir = pathlib.Path(args.plugins_dir)
    grace_seconds: float = args.grace_seconds

    plugin_dir = plugins_dir / plugin_id
    manifest_path = plugin_dir / "artemis-plugin.toml"
    backup_path = plugin_dir / ".artemis-plugin.toml.backup"
    preupgrade_path = plugin_dir / ".artemis-plugin.toml.preupgrade-rollback"

    # Step 1: Backup must exist — no backup means nothing to roll back to.
    if not backup_path.exists():
        print(
            f"error: no backup available for {plugin_id!r}; nothing to rollback",
            file=sys.stderr,
        )
        return 2

    # Supervisor injected by harness or future daemon-connect code.
    supervisor: PluginSupervisor | None = getattr(args, "supervisor", None)
    if supervisor is None:
        print(
            "error: no supervisor available; daemon-attached artemis-ctl not yet implemented",
            file=sys.stderr,
        )
        return 3

    # Step 2: Refuse rollback while plugin is in a transitional state.
    try:
        state = supervisor.get_state(plugin_id)
    except KeyError:
        print(f"error: plugin {plugin_id!r} not known to supervisor", file=sys.stderr)
        return 2
    if state in _TRANSITIONAL_STATES:
        print(
            f"error: plugin {plugin_id!r} is in transitional state {state.value!r};"
            " wait for completion or use break-glass before rolling back",
            file=sys.stderr,
        )
        return 2

    # Step 3: Validate backup manifest before touching the active manifest.
    try:
        backup_manifest = load_manifest(backup_path)
    except Exception as exc:
        print(f"error: backup manifest is invalid: {exc}", file=sys.stderr)
        return 2

    # Step 4: Two-phase atomic swap.
    #   Phase A: artemis-plugin.toml → .preupgrade-rollback (preserve post-upgrade state)
    #   Phase B: .backup → artemis-plugin.toml (restore pre-upgrade state)
    try:
        manifest_path.replace(preupgrade_path)
        backup_path.replace(manifest_path)
    except Exception as exc:
        print(f"error: manifest swap failed: {exc}", file=sys.stderr)
        return 2

    # Step 5: Restart or start plugin under the restored manifest.
    if state == PluginState.HEALTHY:
        await supervisor.restart_plugin(plugin_id, grace_seconds=grace_seconds)
    else:
        # DEAD or DISABLED: start directly (no drain needed).
        await supervisor.start_plugin(plugin_id)

    # Step 6: Poll for HEALTHY up to (spawning_timeout + 1s slack).
    timeout_seconds = backup_manifest.lifecycle.spawning_timeout_seconds + 1
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_seconds
    while loop.time() < deadline:
        state = supervisor.get_state(plugin_id)
        if state == PluginState.HEALTHY:
            break
        await asyncio.sleep(0.1)

    state = supervisor.get_state(plugin_id)

    # Step 7a: Rollback succeeded.
    if state == PluginState.HEALTHY:
        try:
            preupgrade_path.unlink(missing_ok=True)
        except Exception:
            pass  # Forensic cleanup is best-effort; not fatal.
        print(
            f"rollback-plugin: {plugin_id!r} rolled back successfully"
            f" to version {backup_manifest.plugin.version}"
        )
        return 0

    # Step 7b: Rollback failed — keep preupgrade state for operator forensics.
    print(
        f"rollback-plugin: {plugin_id!r} did not reach healthy after rollback"
        f" (state={state.value!r}); manual recovery needed;"
        f" post-upgrade manifest preserved at {preupgrade_path}",
        file=sys.stderr,
    )
    return 1
