"""hermes_seam.py — Hermes isolation seam contract.

The Artemis-side harness invokes Hermes stressors (H-S1..H-S8) via this seam.
PM-Hermes supplies:
  - E2E_HERMES_URL: isolated Hermes server at port 9898 (NOT live 9876/8765; #55 re-run#18)
  - E2E_HERMES_DRIVER: path to PM-Hermes's broker-side driver script

This module defines the contract and provides a stub that raises NotImplementedError
until PM-Hermes wires the driver. Artemis-side stressors (A-S rows) import from
this module to coordinate timing with Hermes-side operations.

CONTRACT (PM-Hermes must implement):
  - E2E_HERMES_URL env var: HTTP base URL of isolated Hermes server (e.g. http://127.0.0.1:9898)
  - E2E_HERMES_DRIVER env var: path to PM-Hermes broker driver script/module
  - H-S6 evict: server-side SSE eviction of e2e-wk-a's connection. The harness
    calls hermes_seam.evict_session("e2e-wk-a") to trigger it. PM-Hermes driver
    closes the SSE connection server-side; the child process stays alive to reconnect.
  - Broker driver exposes: start_hermes(), stop_hermes(), evict_session(name),
    send_wake(agent_name, payload), query_inbox(agent_name)

BUILD NOTE: This module is BUILT but the Hermes-side is NOT implemented here.
All H-S rows (H-S1..H-S8) are driven by PM-Hermes's driver. Artemis-side stressors
coordinate timing via the functions below.

TODO(PM-Hermes): implement the driver at E2E_HERMES_DRIVER and fill in the
     functions below, OR supply a drop-in replacement module at this path.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

_HERMES_URL = os.environ.get("E2E_HERMES_URL", "http://127.0.0.1:9898")
_HERMES_DRIVER = os.environ.get("E2E_HERMES_DRIVER", "")


class HermesSeamError(RuntimeError):
    """Raised when the Hermes seam is not wired (PM-Hermes driver not set)."""


def _require_driver() -> Path:
    if not _HERMES_DRIVER:
        raise HermesSeamError(
            "E2E_HERMES_DRIVER is not set. PM-Hermes must supply the broker-side driver "
            "at a known path before H-S rows can run. Set E2E_HERMES_DRIVER=<path>."
        )
    driver = Path(_HERMES_DRIVER)
    if not driver.exists():
        raise HermesSeamError(
            f"E2E_HERMES_DRIVER={_HERMES_DRIVER} does not exist. "
            "PM-Hermes must supply the broker-side driver."
        )
    return driver


def hermes_url() -> str:
    """Return the isolated Hermes server URL."""
    return _HERMES_URL


def hermes_is_up(timeout_s: float = 5.0) -> bool:
    """Return True if the isolated Hermes server responds on E2E_HERMES_URL."""
    try:
        import urllib.request
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"{_HERMES_URL}/health", timeout=1) as r:
                    return r.status == 200
            except Exception:
                time.sleep(0.5)
        return False
    except Exception:
        return False


def evict_session(agent_name: str) -> None:
    """H-S6: Server-side SSE eviction of agent_name's connection.

    Instructs PM-Hermes driver to close agent_name's bound SSE connection
    server-side. The child PROCESS stays alive to reconnect + pull inbox.
    """
    driver = _require_driver()
    result = subprocess.run(
        [str(driver), "evict", agent_name],
        capture_output=True,
        text=True,
        timeout=10.0,
    )
    if result.returncode != 0:
        raise HermesSeamError(
            f"Hermes driver evict failed for {agent_name}: {result.stderr}"
        )


def send_wake(agent_name: str, payload: dict[str, object]) -> None:
    """H-S5: Send a wake-push to agent_name via PM-Hermes broker."""
    import json as _json
    driver = _require_driver()
    result = subprocess.run(
        [str(driver), "wake", agent_name, _json.dumps(payload)],
        capture_output=True,
        text=True,
        timeout=10.0,
    )
    if result.returncode != 0:
        raise HermesSeamError(
            f"Hermes driver wake failed for {agent_name}: {result.stderr}"
        )


def query_inbox(agent_name: str) -> list[dict[str, object]]:
    """Pull inbox messages for agent_name via PM-Hermes broker."""
    import json as _json
    driver = _require_driver()
    result = subprocess.run(
        [str(driver), "inbox", agent_name],
        capture_output=True,
        text=True,
        timeout=10.0,
    )
    if result.returncode != 0:
        raise HermesSeamError(
            f"Hermes driver inbox query failed for {agent_name}: {result.stderr}"
        )
    return list(_json.loads(result.stdout))
