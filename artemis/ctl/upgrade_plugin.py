"""upgrade-plugin subcommand for artemis-ctl.

Usage: artemis-ctl upgrade-plugin <plugin_id> --manifest <path>
       [--plugins-dir <path>] [--grace-seconds <float>]

Exit codes:
  0 — upgrade succeeded; old manifest backup deleted
  1 — upgrade failed; automatic rollback performed; inspect logs
  2 — invalid input (manifest validation failure, plugin not HEALTHY, unknown plugin)
  3 — supervisor unavailable
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys

from pydantic import ValidationError

from artemis.plugin.manifest import dump_manifest, load_manifest
from artemis.plugin.state_machine import PluginState
from artemis.plugin.supervisor import PluginSupervisor


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "upgrade-plugin",
        help="Upgrade a plugin manifest with automatic rollback on verify failure.",
    )
    p.add_argument("plugin_id", help="Plugin identifier (manifest [plugin].name)")
    p.add_argument(
        "--manifest",
        dest="new_manifest",
        required=True,
        metavar="PATH",
        help="Path to the new artemis-plugin.toml",
    )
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
    new_manifest_path = pathlib.Path(args.new_manifest)
    plugins_dir = pathlib.Path(args.plugins_dir)
    grace_seconds: float = args.grace_seconds

    # Step 1: Validate new manifest before any side effects.
    try:
        new_manifest = load_manifest(new_manifest_path)
    except FileNotFoundError:
        print(f"error: manifest not found: {new_manifest_path}", file=sys.stderr)
        return 2
    except (ValidationError, Exception) as exc:
        print(f"error: invalid manifest: {exc}", file=sys.stderr)
        return 2

    # Supervisor is injected by the verification harness (or future daemon-connect
    # code). Production wiring to a running daemon via UDS is out of Phase A scope.
    supervisor: PluginSupervisor | None = getattr(args, "supervisor", None)
    if supervisor is None:
        print(
            "error: no supervisor available; daemon-attached artemis-ctl not yet implemented",
            file=sys.stderr,
        )
        return 3

    # Step 3: Verify plugin is HEALTHY before touching any files.
    try:
        state = supervisor.get_state(plugin_id)
    except KeyError:
        print(f"error: plugin {plugin_id!r} not known to supervisor", file=sys.stderr)
        return 2
    if state != PluginState.HEALTHY:
        print(
            f"error: plugin {plugin_id!r} is in state {state.value!r}; expected healthy",
            file=sys.stderr,
        )
        return 2

    plugin_dir = plugins_dir / plugin_id
    manifest_path = plugin_dir / "artemis-plugin.toml"
    backup_path = plugin_dir / ".artemis-plugin.toml.backup"

    # Steps 4-5: Read current manifest and write backup BEFORE touching active manifest.
    try:
        current_manifest = load_manifest(manifest_path)
    except Exception as exc:
        print(f"error: cannot read current manifest at {manifest_path}: {exc}", file=sys.stderr)
        return 2
    dump_manifest(current_manifest, backup_path)

    # Step 6: Atomically replace active manifest with new version.
    dump_manifest(new_manifest, manifest_path)

    # Step 7: Restart plugin under the new manifest.
    await supervisor.restart_plugin(plugin_id, grace_seconds=grace_seconds)

    # Step 8: Poll for HEALTHY up to (spawning_timeout + 1s slack).
    timeout_seconds = new_manifest.lifecycle.spawning_timeout_seconds + 1
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_seconds
    while loop.time() < deadline:
        state = supervisor.get_state(plugin_id)
        if state == PluginState.HEALTHY:
            break
        await asyncio.sleep(0.1)

    state = supervisor.get_state(plugin_id)

    # Step 9a: Upgrade succeeded.
    if state == PluginState.HEALTHY:
        backup_path.unlink(missing_ok=True)
        print(
            f"upgrade-plugin: {plugin_id!r} upgraded successfully"
            f" to version {new_manifest.plugin.version}"
        )
        return 0

    # Step 9b: Upgrade failed — automatic rollback.
    print(
        f"upgrade-plugin: {plugin_id!r} did not reach healthy after upgrade"
        f" (state={state.value!r}); initiating automatic rollback",
        file=sys.stderr,
    )
    try:
        # Atomic rename: .backup → artemis-plugin.toml (consumes the backup file).
        backup_path.replace(manifest_path)
    except Exception as exc:
        print(f"error: rollback file restore failed: {exc}", file=sys.stderr)
        return 1
    try:
        await supervisor.restart_plugin(plugin_id)
    except Exception as exc:
        print(f"error: rollback restart failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"upgrade-plugin: automatic rollback complete for {plugin_id!r};"
        " plugin restored to previous version",
        file=sys.stderr,
    )
    return 1
