"""Periodic drift-detector: scans the operator's .claude/settings.json for
missing Argus matcher groups, re-injects on drift, and persists a
HooksDriftedEvent to session_state_events for observability.

OPERATOR-SCOPED (single settings.json + single Argus install path = ONE scan
per timer tick). No per-claim iteration. v2 concern: monitored_paths list.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from artemis._interfaces import Database, HookContributionEntry, HooksDriftedEvent
from artemis.hooks.injector import inject_hooks, scan_for_drift

log = logging.getLogger(__name__)

_SQL_INSERT_EVENT = (
    "INSERT INTO session_state_events"
    " (agent_id, pane_tty, event_type, source, payload, observed_at, inserted_at)"
    " VALUES (?, ?, ?, ?, ?, ?, ?)"
)


class DriftDetector:
    """Periodically scans an operator-wide .claude/settings.json for missing
    Argus matcher groups; re-injects on drift; persists HooksDriftedEvent.

    Lifecycle:
      - Instantiated in daemon lifespan startup.
      - start() launches an asyncio.Task running _scan_loop().
      - stop() sets a shutdown flag + cancels the task.

    Constructor injection:
      db: Database — for session_state_events INSERT
      settings_path: Path — path to operator's .claude/settings.json
                     (caller resolves; e.g., $HOME/.claude/settings.json)
      artemis_project_dir: Path — artemis install root (where hooks/artemis-*.sh lives)
      scan_interval_s: float = 60.0 — seconds between scans (v1 default)
      plugin_snapshot_provider: optional zero-arg callable returning the current
                                plugin contributions snapshot per event_key.
                                Provided by daemon lifespan as
                                consumer.get_state_snapshot where consumer is the
                                _PluginContributionConsumer instance registered with
                                F.4's HookContributionAggregator. If None, drift
                                detector is plugin-unaware (v1 backward-compat default).
    """

    def __init__(
        self,
        *,
        db: Database,
        settings_path: Path,
        artemis_project_dir: Path,
        scan_interval_s: float = 60.0,
        plugin_snapshot_provider: (
            Callable[[], dict[str, list[HookContributionEntry]]] | None
        ) = None,
    ) -> None:
        self._db = db
        self._settings_path = settings_path
        self._artemis_project_dir = artemis_project_dir
        self._scan_interval_s = scan_interval_s
        self._plugin_snapshot_provider = plugin_snapshot_provider
        self._stopped = False
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Lazy-create the asyncio.Task running _scan_loop. Idempotent."""
        if self._task is not None and not self._task.done():
            return
        self._stopped = False
        self._task = asyncio.create_task(self._scan_loop(), name="drift-detector")

    async def stop(self) -> None:
        """Set shutdown flag + cancel the task. Idempotent."""
        self._stopped = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _scan_loop(self) -> None:
        while not self._stopped:
            try:
                await self._scan_once()
            except Exception:
                log.exception("drift scan failed")
                continue
            await asyncio.sleep(self._scan_interval_s)

    async def _scan_once(self) -> None:
        plugin_snapshot: dict[str, list[HookContributionEntry]] | None = None
        if self._plugin_snapshot_provider is not None:
            plugin_snapshot = self._plugin_snapshot_provider()

        report = scan_for_drift(
            self._settings_path,
            self._artemis_project_dir,
            plugin_snapshot=plugin_snapshot,
        )

        canonical_drift = bool(report.missing_matcher_groups)
        plugin_drift = bool(report.missing_plugin_groups)
        if not (canonical_drift or plugin_drift):
            return

        inject_hooks(
            self._settings_path,
            self._artemis_project_dir,
            plugin_entries_by_event_key=plugin_snapshot,
        )

        if plugin_drift:
            log.warning(
                "plugin hook groups drifted + re-injected; missing plugins per event: %s",
                report.missing_plugin_groups,
            )

        if not canonical_drift:
            return

        now = datetime.now(timezone.utc)
        event = HooksDriftedEvent(
            event_type="hooks_drifted",
            agent_id="artemis-system",
            pane_tty=None,
            observed_at=now,
            source="drift-scan",
            missing_matcher_groups=report.missing_matcher_groups,
            reinjected=True,
            reinjected_at=now,
        )

        payload = event.model_dump_json()
        observed_at_epoch = int(now.timestamp())
        inserted_at_epoch = int(datetime.now(timezone.utc).timestamp())

        await self._db.execute(
            _SQL_INSERT_EVENT,
            (
                "artemis-system",
                None,
                "hooks_drifted",
                "drift-scan",
                payload,
                observed_at_epoch,
                inserted_at_epoch,
            ),
        )

        log.info(
            "hooks drifted + re-injected; missing keys: %s",
            report.missing_matcher_groups,
        )


async def start_drift_detector(
    *,
    db: Database,
    settings_path: Path,
    artemis_project_dir: Path,
    scan_interval_s: float = 60.0,
    plugin_snapshot_provider: Callable[[], dict[str, list[HookContributionEntry]]] | None = None,
) -> DriftDetector:
    """Factory: build + start a DriftDetector. Caller (server.py lifespan)
    holds the returned reference for stop() at shutdown.

    settings_path + artemis_project_dir caller-resolved (server.py lifespan
    reads from env vars or defaults; outside this module's concern).

    plugin_snapshot_provider (optional, default None): a zero-arg callable
    returning the current plugin contributions snapshot per event_key.
    Provided by daemon lifespan as `consumer.get_state_snapshot` where
    consumer is the _PluginContributionConsumer instance registered with
    F.4's HookContributionAggregator. If None, drift detector is plugin-
    unaware (v1 backward-compat default).
    """
    detector = DriftDetector(
        db=db,
        settings_path=settings_path,
        artemis_project_dir=artemis_project_dir,
        scan_interval_s=scan_interval_s,
        plugin_snapshot_provider=plugin_snapshot_provider,
    )
    await detector.start()
    return detector
