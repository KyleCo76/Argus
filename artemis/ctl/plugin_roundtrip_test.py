"""Bare-Python smoke for plugin upgrade/rollback round-trip — 4 cells, no pytest.

Run: .venv/bin/python -m artemis.ctl.plugin_roundtrip_test
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys
import tempfile

from artemis.ctl import rollback_plugin, upgrade_plugin
from artemis.plugin.manifest import dump_manifest, load_manifest
from artemis.plugin.state_machine import PluginState

# v0.1.0 reference manifest at repo root.
_SRC = pathlib.Path(__file__).parent.parent.parent / "artemis-plugin.toml"


class _FakeSupervisor:
    """get_state raises KeyError on unknown; restart/start flip state synchronously."""

    def __init__(
        self,
        plugin_id: str,
        state: PluginState = PluginState.HEALTHY,
        *,
        restart_to: PluginState = PluginState.HEALTHY,
    ) -> None:
        self._state: dict[str, PluginState] = {plugin_id: state}
        self._restart_to = restart_to

    def get_state(self, plugin_id: str) -> PluginState:
        return self._state[plugin_id]  # KeyError → ctl exit 2

    async def restart_plugin(self, plugin_id: str, *, grace_seconds: float = 5.0) -> None:
        self._state[plugin_id] = self._restart_to

    async def start_plugin(self, plugin_id: str) -> None:
        self._state[plugin_id] = self._restart_to


def _ns(**kw: object) -> argparse.Namespace:
    n = argparse.Namespace()
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def main() -> int:
    base = load_manifest(_SRC)
    pid: str = base.plugin.name  # "argus-reference-stub" — read from toml, not guessed

    rc = 0

    with tempfile.TemporaryDirectory(prefix="plugin-roundtrip-") as _tmp:
        tmp = pathlib.Path(_tmp)
        plugins_dir = tmp / "plugins"
        plugins_dir.mkdir()
        mfst_dir = tmp / "manifests"
        mfst_dir.mkdir()

        plugin_dir = plugins_dir / pid
        plugin_dir.mkdir()
        manifest_path = plugin_dir / "artemis-plugin.toml"
        backup_path = plugin_dir / ".artemis-plugin.toml.backup"
        preupgrade_path = plugin_dir / ".artemis-plugin.toml.preupgrade-rollback"

        # Establish active v0.1.0
        dump_manifest(base, manifest_path)

        # v0.2.0 manifest for happy-path cells
        v02 = base.model_copy(
            update={"plugin": base.plugin.model_copy(update={"version": "0.2.0"})}
        )
        v02_path = mfst_dir / "v0.2.0.toml"
        dump_manifest(v02, v02_path)

        # ── Cell 1: happy upgrade ─────────────────────────────────────────────
        result = asyncio.run(
            upgrade_plugin.run(
                _ns(
                    plugin_id=pid,
                    new_manifest=str(v02_path),
                    plugins_dir=str(plugins_dir),
                    grace_seconds=0.0,
                    supervisor=_FakeSupervisor(pid),
                )
            )
        )
        active_ver = load_manifest(manifest_path).plugin.version
        ok = result == 0 and active_ver == "0.2.0" and not backup_path.exists()
        print(
            f"{'PASS' if ok else 'FAIL'} cell 1: happy upgrade"
            f" rc={result} ver={active_ver} backup_gone={not backup_path.exists()}",
            flush=True,
        )
        if not ok:
            rc = 1

        # ── Cell 2: rollback leg ──────────────────────────────────────────────
        dump_manifest(base, backup_path)  # re-establish .backup = v0.1.0
        result = asyncio.run(
            rollback_plugin.run(
                _ns(
                    plugin_id=pid,
                    plugins_dir=str(plugins_dir),
                    grace_seconds=0.0,
                    supervisor=_FakeSupervisor(pid),
                )
            )
        )
        active_ver = load_manifest(manifest_path).plugin.version
        ok = (
            result == 0
            and active_ver == "0.1.0"
            and not backup_path.exists()
            and not preupgrade_path.exists()
        )
        print(
            f"{'PASS' if ok else 'FAIL'} cell 2: rollback"
            f" rc={result} ver={active_ver}"
            f" backup_gone={not backup_path.exists()}"
            f" preupgrade_gone={not preupgrade_path.exists()}",
            flush=True,
        )
        if not ok:
            rc = 1

        # ── Cell 3: failed-upgrade auto-rollback ──────────────────────────────
        # spawning_timeout_seconds=5 (minimum) bounds the poll to ~6s.
        v02_fail = base.model_copy(
            update={
                "plugin": base.plugin.model_copy(update={"version": "0.2.0"}),
                "lifecycle": base.lifecycle.model_copy(
                    update={"spawning_timeout_seconds": 5}
                ),
            }
        )
        v02_fail_path = mfst_dir / "v0.2.0-fail.toml"
        dump_manifest(v02_fail, v02_fail_path)
        print("cell 3: failed upgrade — poll times out (~6s)...", flush=True)
        result = asyncio.run(
            upgrade_plugin.run(
                _ns(
                    plugin_id=pid,
                    new_manifest=str(v02_fail_path),
                    plugins_dir=str(plugins_dir),
                    grace_seconds=0.0,
                    supervisor=_FakeSupervisor(pid, restart_to=PluginState.DEAD),
                )
            )
        )
        active_ver = load_manifest(manifest_path).plugin.version
        ok = result == 1 and active_ver == "0.1.0" and not backup_path.exists()
        print(
            f"{'PASS' if ok else 'FAIL'} cell 3: failed-upgrade auto-rollback"
            f" rc={result} ver={active_ver} backup_gone={not backup_path.exists()}",
            flush=True,
        )
        if not ok:
            rc = 1

        # ── Cell 4: guard branches ────────────────────────────────────────────
        # 4a: rollback with no backup → exit 2 (backup consumed by Cell 3 auto-rollback)
        result = asyncio.run(
            rollback_plugin.run(
                _ns(
                    plugin_id=pid,
                    plugins_dir=str(plugins_dir),
                    grace_seconds=0.0,
                    supervisor=_FakeSupervisor(pid),
                )
            )
        )
        ok = result == 2
        print(
            f"{'PASS' if ok else 'FAIL'} cell 4a: rollback-no-backup"
            f" rc={result} (expect 2)",
            flush=True,
        )
        if not ok:
            rc = 1

        # 4b: upgrade unknown plugin_id (KeyError from get_state) → exit 2
        result = asyncio.run(
            upgrade_plugin.run(
                _ns(
                    plugin_id="no-such-plugin",
                    new_manifest=str(v02_path),
                    plugins_dir=str(plugins_dir),
                    grace_seconds=0.0,
                    supervisor=_FakeSupervisor(pid),  # knows pid, not "no-such-plugin"
                )
            )
        )
        ok = result == 2
        print(
            f"{'PASS' if ok else 'FAIL'} cell 4b: upgrade-unknown-plugin"
            f" rc={result} (expect 2)",
            flush=True,
        )
        if not ok:
            rc = 1

        # 4c: rollback while state in transitional states → exit 2
        dump_manifest(base, backup_path)  # backup required to reach the state check
        for tr_state in (
            PluginState.SPAWNING,
            PluginState.DRAINING,
            PluginState.FAILED_BACKOFF,
        ):
            result = asyncio.run(
                rollback_plugin.run(
                    _ns(
                        plugin_id=pid,
                        plugins_dir=str(plugins_dir),
                        grace_seconds=0.0,
                        supervisor=_FakeSupervisor(pid, tr_state),
                    )
                )
            )
            ok = result == 2
            status = "PASS" if ok else "FAIL"
            print(
                f"{status} cell 4c: rollback-transitional-{tr_state.value}"
                f" rc={result} (expect 2)",
                flush=True,
            )
            if not ok:
                rc = 1

    return rc


if __name__ == "__main__":
    sys.exit(main())
