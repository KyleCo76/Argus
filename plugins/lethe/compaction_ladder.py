"""Lethe config parser, threshold comparator, and alert dispatcher.

Config root: ~/.artemis/plugins/lethe/
  compaction-ladder.yaml          — global thresholds + templates
  sessions/<name>/compaction-ladder.yaml — per-session override (merged on top)
  state.json                      — persisted last-seen-threshold state

Threshold crossing: new_pct >= threshold AND prior_pct < threshold (rising-edge only).
Throttle: one alert per (session, threshold) per daemon session-lifetime (in-memory)
          + state.json persists across restarts so already-fired thresholds aren't re-fired.
"""
from __future__ import annotations

import json
import logging
import os
import pathlib
from dataclasses import dataclass, field
from typing import Any

import yaml

from artemis.errors import RejectError

_log = logging.getLogger(__name__)

_DEFAULT_THRESHOLDS: list[int] = [50, 70, 80, 90, 95]
DEFAULT_CONFIG_DIR = pathlib.Path.home() / ".artemis" / "plugins" / "lethe"
_LADDER_FILENAME = "compaction-ladder.yaml"
STATE_FILENAME = "state.json"


# ── Config model ──────────────────────────────────────────────────────────────


@dataclass
class LadderConfig:
    """Parsed ladder configuration for one session (global merged with per-session)."""
    thresholds: list[int] = field(default_factory=lambda: list(_DEFAULT_THRESHOLDS))
    disabled: bool = False
    alert_template: str = (
        "Context at {pct}% (threshold {threshold}%). "
        "Consider /compact to reclaim context."
    )

    @classmethod
    def defaults(cls) -> "LadderConfig":
        return cls()


def _parse_ladder_yaml(path: pathlib.Path) -> dict[str, Any]:
    """Read + parse YAML; return empty dict on missing file or parse error."""
    if not path.exists():
        return {}
    try:
        with open(path) as fh:
            data = yaml.safe_load(fh) or {}
        if not isinstance(data, dict):
            raise RejectError(
                reason="bad_config_shape",
                human_message=f"Lethe config at {path} must be a YAML mapping",
                correction_hint="Top-level must be a dict, not a list or scalar.",
            )
        return data
    except RejectError:
        raise
    except Exception as exc:
        raise RejectError(
            reason="config_parse_error",
            human_message=f"Lethe config parse failed at {path}: {exc}",
            correction_hint="Check YAML syntax.",
        ) from exc


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Shallow merge: override keys win."""
    return {**base, **override}


def _dict_to_config(data: dict[str, Any]) -> LadderConfig:
    """Convert raw dict to LadderConfig, validating field types."""
    cfg = LadderConfig()
    if "thresholds" in data:
        raw = data["thresholds"]
        if not isinstance(raw, list) or not all(isinstance(t, (int, float)) for t in raw):
            raise RejectError(
                reason="bad_thresholds",
                human_message="'thresholds' must be a list of numbers",
                correction_hint="Example: thresholds: [50, 70, 80, 90, 95]",
            )
        cfg.thresholds = sorted(int(t) for t in raw)
    if "disabled" in data:
        cfg.disabled = bool(data["disabled"])
    if "alert_template" in data:
        tmpl = data["alert_template"]
        if not isinstance(tmpl, str):
            raise RejectError(
                reason="bad_alert_template",
                human_message="'alert_template' must be a string",
                correction_hint="Use a string with {pct} and {threshold} placeholders.",
            )
        cfg.alert_template = tmpl
    return cfg


# ── Config loader ─────────────────────────────────────────────────────────────


class ConfigLoader:
    """Loads and caches per-session LadderConfig from disk.

    bad config → RejectError (informational log at caller); falls back to
    last-known-good in _cache or defaults if no prior good config.
    """

    def __init__(self, config_dir: pathlib.Path = DEFAULT_CONFIG_DIR) -> None:
        self._config_dir = config_dir
        self._last_good_global: dict[str, Any] = {}
        self._cache: dict[str, LadderConfig] = {}

    def reload(self) -> None:
        """Re-read global config; per-session configs lazy-loaded on next access."""
        try:
            global_data = _parse_ladder_yaml(self._config_dir / _LADDER_FILENAME)
            self._last_good_global = global_data
        except RejectError as exc:
            _log.warning(
                "lethe: global config reload failed — %s; keeping last-known-good",
                exc.human_message,
            )
        # Invalidate per-session cache so next access re-reads with updated global.
        self._cache.clear()

    def get(self, session_name: str | None) -> LadderConfig:
        """Return merged LadderConfig for session_name (None = global only)."""
        cache_key = session_name or ""
        if cache_key in self._cache:
            return self._cache[cache_key]

        global_data = dict(self._last_good_global)

        per_session_data: dict[str, Any] = {}
        if session_name:
            per_session_path = (
                self._config_dir / "sessions" / session_name / _LADDER_FILENAME
            )
            try:
                per_session_data = _parse_ladder_yaml(per_session_path)
            except RejectError as exc:
                _log.warning(
                    "lethe: per-session config for %r failed — %s; using global",
                    session_name,
                    exc.human_message,
                )

        merged = _merge(global_data, per_session_data)
        try:
            cfg = _dict_to_config(merged)
        except RejectError as exc:
            _log.warning(
                "lethe: config validation failed for session %r — %s; using defaults",
                session_name,
                exc.human_message,
            )
            cfg = LadderConfig.defaults()

        self._cache[cache_key] = cfg
        return cfg

    def invalidate_session(self, session_name: str) -> None:
        self._cache.pop(session_name, None)
        self._cache.pop("", None)


# ── Threshold state (persist across restarts) ─────────────────────────────────


class ThresholdState:
    """Tracks which (session, threshold) pairs have already fired alerts.

    In-memory: set of (session, threshold) tuples.
    Persisted: ~/.artemis/plugins/lethe/state.json for restart recovery.
    """

    def __init__(self, state_path: pathlib.Path) -> None:
        self._path = state_path
        self._fired: set[tuple[str, int]] = set()
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            with open(self._path) as fh:
                raw = json.load(fh)
            entries = raw.get("fired", [])
            self._fired = {(e["session"], e["threshold"]) for e in entries}
            _log.debug("lethe: state loaded (%d fired entries)", len(self._fired))
        except Exception as exc:
            _log.warning("lethe: state load failed (%s); starting fresh", exc)
            self._fired = set()

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = str(self._path) + ".tmp"
            entries = [{"session": s, "threshold": t} for s, t in sorted(self._fired)]
            with open(tmp, "w") as fh:
                json.dump({"fired": entries}, fh)
            os.replace(tmp, str(self._path))
        except Exception as exc:
            _log.warning("lethe: state save failed (%s); in-memory state intact", exc)

    def has_fired(self, session: str, threshold: int) -> bool:
        return (session, threshold) in self._fired

    def mark_fired(self, session: str, threshold: int) -> None:
        self._fired.add((session, threshold))
        self._save()

    def reset_session(self, session: str) -> None:
        self._fired = {(s, t) for s, t in self._fired if s != session}
        self._save()


# ── Threshold crossing check ──────────────────────────────────────────────────


def find_crossings(
    new_pct: float,
    prior_pct: float,
    thresholds: list[int],
) -> list[int]:
    """Return thresholds crossed on RISING edge: new >= t AND prior < t."""
    return [t for t in thresholds if new_pct >= t > prior_pct]


# ── Alert dispatcher ──────────────────────────────────────────────────────────


class AlertDispatcher:
    """Combines ConfigLoader + ThresholdState to dispatch threshold-crossing alerts.

    The send_fn is an async callable matching artemis_hermes_send_internal's
    positional args (recipient, content) with keyword args pre-bound by the caller.
    """

    def __init__(
        self,
        config_loader: ConfigLoader,
        threshold_state: ThresholdState,
        send_fn: Any,  # async (recipient, content, *, sender, **kwargs) -> SendResult
    ) -> None:
        self._config_loader = config_loader
        self._threshold_state = threshold_state
        self._send_fn = send_fn
        # in-memory prior pct per session
        self._prior_pct: dict[str, float] = {}
        # opt-out set (session names)
        self._disabled_sessions: set[str] = set()

    def disable_session(self, session_name: str) -> None:
        self._disabled_sessions.add(session_name)

    def enable_session(self, session_name: str) -> None:
        self._disabled_sessions.discard(session_name)
        self._threshold_state.reset_session(session_name)

    async def handle_ctx_changed(
        self,
        session_name: str,
        new_pct: float,
    ) -> None:
        """Process one ctx_changed event for a session."""
        cfg = self._config_loader.get(session_name)

        if cfg.disabled or session_name in self._disabled_sessions:
            return

        prior_pct = self._prior_pct.get(session_name, 0.0)
        crossings = find_crossings(new_pct, prior_pct, cfg.thresholds)
        self._prior_pct[session_name] = new_pct

        for threshold in crossings:
            if self._threshold_state.has_fired(session_name, threshold):
                continue

            content = cfg.alert_template.format(pct=int(new_pct), threshold=threshold)
            try:
                await self._send_fn(
                    recipient=f"#{session_name}",
                    content=content,
                )
                self._threshold_state.mark_fired(session_name, threshold)
                _log.info(
                    "lethe: alert sent — session=%r threshold=%d pct=%.1f",
                    session_name, threshold, new_pct,
                )
            except Exception as exc:
                _log.warning(
                    "lethe: alert send failed — session=%r threshold=%d: %s",
                    session_name, threshold, exc,
                )
