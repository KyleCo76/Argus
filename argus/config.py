"""Per-subsystem config loader for Argus V3.

Reads YAML files from the config root (~/.argus/ or ARGUS_CONFIG_DIR env var).
Missing file → subsystem defaults; partial file → merge (key absent → default).
Phase 1 ships minimal default key-sets; Phases 4/5/6 own the full key-sets.

Usage:
    from argus.config import get, reload_all
    sentinel_cfg = get("sentinel")
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

_log = logging.getLogger(__name__)


def _resolve_argus_config_root() -> Path:
    """Return the config root path (~/.argus/ or ARGUS_CONFIG_DIR override)."""
    if env_dir := os.environ.get("ARGUS_CONFIG_DIR"):
        return Path(env_dir)
    return Path("~/.argus").expanduser()


# Per-subsystem default dicts — Phase 1 minimal stubs; full key-sets owned by Phases 4/5/6.
_SENTINEL_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "check_interval_seconds": 30,
}

_BUDGET_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "warn_threshold_pct": 80,
    "hard_threshold_pct": 95,
}

_BASH_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "default_timeout_seconds": 120,
    "max_output_lines": 500,
    # Phase 6: heavy-command throttle
    "heavy_concurrent_cap": 2,
    "heavy_commands": [],  # empty → bash_handler uses _DEFAULT_HEAVY_PATTERNS
    "handoff_ttl_seconds": 86400,
    "queue_ping_interval_minutes": 10,
    # Phase 6: bare-Bash-deny toggle for primary session
    "built_in_disabled": {
        "primary_override": False,
    },
}

_EVENT_BUS_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "max_queue_size": 1000,
}

# Subsystem name → (yaml filename, defaults dict)
_SUBSYSTEMS: dict[str, tuple[str, dict[str, Any]]] = {
    "sentinel":  ("sentinel.yaml",  _SENTINEL_DEFAULTS),
    "budget":    ("budget.yaml",    _BUDGET_DEFAULTS),
    "bash":      ("bash.yaml",      _BASH_DEFAULTS),
    "event_bus": ("event-bus.yaml", _EVENT_BUS_DEFAULTS),
}

# Module-level resolved config state — populated by load_all() / reload_all()
_resolved: dict[str, dict[str, Any]] = {}


def _load_subsystem(filename: str, defaults: dict[str, Any]) -> dict[str, Any]:
    """Read one subsystem YAML file; merge with defaults (missing/partial → defaults fill in)."""
    path = _resolve_argus_config_root() / filename
    if not path.exists():
        _log.debug("config: %s not found; using defaults", path)
        return dict(defaults)
    try:
        with path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh) or {}
        merged = {**defaults, **loaded}
        _log.debug("config: loaded %s (%d keys)", path, len(merged))
        return merged
    except Exception as exc:
        _log.warning("config: failed to read %s (%s); using defaults", path, exc)
        return dict(defaults)


def load_all() -> None:
    """Load all subsystem configs from disk into module-level _resolved state."""
    global _resolved
    _resolved = {
        name: _load_subsystem(filename, defaults)
        for name, (filename, defaults) in _SUBSYSTEMS.items()
    }
    _log.info("config: all subsystem configs loaded")


def reload_all() -> dict[str, dict[str, Any]]:
    """Re-read all subsystem config files without daemon restart.

    Returns the freshly resolved config for all subsystems so callers
    (e.g. artemis_config_reload tool handler) can log/audit the result.
    """
    load_all()
    _broadcast_reload_hook()
    return dict(_resolved)


def get(subsystem: str) -> dict[str, Any]:
    """Return resolved config dict for a subsystem; auto-loads on first call."""
    if not _resolved:
        load_all()
    return dict(_resolved.get(subsystem, {}))


def _broadcast_reload_hook() -> None:
    """Stub broadcast hook — no-op in Phase 1.

    Phase 2 event-bus router will replace this with a real fan-out that delivers
    a reload signal to all registered plugins via the internal event bus. At that
    point, wire: emit_event("config.reloaded", {"subsystems": list(_SUBSYSTEMS)}).
    """
