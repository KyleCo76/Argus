"""Per-subsystem config loader for Argus V3.

Reads YAML files from the config root (~/.artemis/ or ARTEMIS_CONFIG_DIR env var).
Missing file → subsystem defaults; partial file → merge (key absent → default).
Phase 1 ships minimal default key-sets; Phases 4/5/6 own the full key-sets.

Usage:
    from artemis.config import get, reload_all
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
    """Return the config root path (~/.artemis/ or ARTEMIS_CONFIG_DIR override)."""
    if env_dir := os.environ.get("ARTEMIS_CONFIG_DIR"):
        return Path(env_dir)
    return Path("~/.artemis").expanduser()


# Per-subsystem default dicts — Phase 1 minimal stubs; full key-sets owned by Phases 4/5/6.
_SENTINEL_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    # ~15s cycle (port layer1-loop.sh cadence)
    "check_interval_seconds": 15,
    # Role 4: foundation check every N cycles (default 10 ≈ every 150s)
    "foundation_check_every": 10,
    # Role 1 — permission-prompt force-submit (ported from layer1-check.sh)
    "repeat_permission_count": 3,
    "repeat_permission_window_sec": 300,
    # Role 2 — tag-driven send-keys (ported from inject-tags.conf + v2.8 knobs)
    "tags": ["#SEND-KEYS", "#HERMES", "#USAGE-ALERT"],
    "tag_cooldown_sec": 30,
    "tag_hash_backoff_threshold": 4,    # unchanged injects before prediction-text backoff
    "tag_hash_backoff_cooldown_sec": 120,  # 2-cycle backoff cooldown
    # Role 3 — crashed-shell recovery
    "crashed_shell_cooldown_sec": 1800,  # 30-min success cooldown
    "primary_respawn_window_min": 15,    # short-circuit window
    "primary_respawn_max": 3,            # stop after N primary respawns in window
    # Skip: session/window/pane names that all pane-touching roles ignore
    "skip_targets": [],
    # Tmux session to monitor (default: claude)
    "tmux_session": "claude",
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
