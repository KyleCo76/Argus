"""State-Observer for Argus Phase B.

Consumes hook events from the HookEvent queue, correlates with ps -t for
liveness ground truth, drives PaneClassifier, and closes CR-B items:
  3 — state_diverged correlation (>5s ps↔hook disagreement → StateDivergedEvent)
  8 — present:rogue Notifier path (Protocol-injected; v1 _LogOnlyNotifier default)
  9 — daemon-restart reconciliation (reconcile_on_daemon_restart)

Single-task asyncio consumer: all per-pane module-level state is safe to
mutate without locks under cooperative scheduling.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from pydantic import TypeAdapter

from artemis._interfaces import Database, HookSemantic, PsLiveness, StateDivergedEvent
from artemis.claim.manager import ClaimManager
from artemis.hooks.post_endpoint import HookEvent, get_hook_event_queue
from artemis.state.classifier import PaneClassification, PaneClassifier, PaneObservation

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

_SQL_RESOLVE_SESSION = (
    "SELECT tmux_session_name FROM claimed_sessions "
    "WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1"
)
_SQL_INSERT_STATE_EVENT = (
    "INSERT INTO session_state_events "
    "(agent_id, pane_tty, event_type, source, payload, observed_at, inserted_at) "
    "VALUES (?, ?, 'state_diverged', 'hook', ?, ?, ?)"
)
_SQL_INSERT_AUDIT = (
    "INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details) "
    "VALUES (?, 'core', ?, NULL, ?, ?)"
)

# ---------------------------------------------------------------------------
# Module-level state (safe under single-task asyncio consumer; no locks needed)
# ---------------------------------------------------------------------------

_DIVERGED_EVENT_TA: TypeAdapter[StateDivergedEvent] = TypeAdapter(StateDivergedEvent)

_PER_PANE_HOOK_EVENT_HISTORY: dict[str, deque[datetime]] = {}
"""Sliding window of hook event timestamps per pane_tty. deque maxlen=100."""


@dataclass
class _DivergenceState:
    """Per-pane tracker for the >5s divergence emission-once discipline."""

    started_at: datetime
    last_ps_liveness: PsLiveness
    last_hook_semantic: HookSemantic
    emitted: bool = False


_PER_PANE_DIVERGENCE_TRACKER: dict[str, _DivergenceState] = {}
"""Per-pane divergence tracker. Entry cleared when ps↔hook re-converge."""


# ---------------------------------------------------------------------------
# Notifier Protocol + v1 default
# ---------------------------------------------------------------------------


class Notifier(Protocol):
    """Out-of-band emergency-signal sink for present:rogue + critical events.

    v1 default implementation: _LogOnlyNotifier (WARN log + audit_log INSERT).
    Phase G plugs in _HermesNotifier with real mcp__hermes__send_message calls
    to ceo-1 (urgency=urgent) + parallel CC pm-argus. This protocol exists to
    decouple State-Observer from Phase G's not-yet-built Hermes wiring.
    """

    async def notify_rogue(
        self,
        *,
        agent_id: str,
        pane_tty: str,
        observed_at: datetime,
        process_command: str | None,
    ) -> None:
        """Fired when PaneClassifier returns present:rogue for a pane within
        a claimed session. Sealed emergency-override path per inviolable §5.
        Implementations must NOT raise; failures must be logged + swallowed
        (security signal MUST NOT crash the observer).
        """
        ...


class _LogOnlyNotifier:
    """v1 default Notifier. Writes WARN log + audit_log INSERT.
    Never raises (catches + logs all internal exceptions)."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def notify_rogue(
        self,
        *,
        agent_id: str,
        pane_tty: str,
        observed_at: datetime,
        process_command: str | None,
    ) -> None:
        try:
            _log.warning(
                "present:rogue detected — agent_id=%s pane_tty=%s process=%s",
                agent_id,
                pane_tty,
                process_command,
            )
            details = json.dumps({
                "pane_tty": pane_tty,
                "observed_at_iso": observed_at.isoformat(),
                "process_command": process_command,
            })
            await self._db.execute(
                _SQL_INSERT_AUDIT,
                (int(observed_at.timestamp()), agent_id, "present_rogue_detected", details),
            )
        except Exception:
            _log.exception("_LogOnlyNotifier.notify_rogue internal error; swallowing")


# ---------------------------------------------------------------------------
# Private ps helpers
# ---------------------------------------------------------------------------


def _run_ps(pane_tty: str) -> str:
    """Synchronous ps -t wrapper; run via asyncio.to_thread."""
    tty = pane_tty.removeprefix("/dev/")
    result = subprocess.run(
        ["ps", "-t", tty, "-o", "pid,stat,comm,args", "--no-headers"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout


def _extract_foreground_process(ps_output: str) -> tuple[str | None, list[str] | None]:
    """Return (comm, argv) of the pane's foreground process.

    Parses ps -t output (pid,stat,comm,args --no-headers). The foreground
    process has '+' in STAT and is not a zombie. Returns (None, None) if
    no foreground process is found or on parse error.
    """
    for line in ps_output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 3)
        if len(parts) < 3:
            continue
        stat = parts[1]
        if "+" in stat and not stat.startswith("Z"):
            comm = parts[2]
            args_str = parts[3] if len(parts) > 3 else comm
            return comm, args_str.split()
    return None, None


def _determine_ps_liveness(ps_output: str) -> PsLiveness:
    """Derive PsLiveness from ps -t output.

    Returns 'alive' if a foreground non-zombie process is found,
    'zombie' if only zombie processes are present, 'dead' otherwise.
    """
    has_zombie = False
    for line in ps_output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 2)
        if len(parts) < 2:
            continue
        stat = parts[1]
        if "+" in stat and not stat.startswith("Z"):
            return "alive"
        if stat.startswith("Z"):
            has_zombie = True
    return "zombie" if has_zombie else "dead"


def _tmux_has_session(name: str) -> bool:
    """Return True if `tmux has-session -t <name>` exits 0."""
    result = subprocess.run(
        ["tmux", "has-session", "-t", name],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


# ---------------------------------------------------------------------------
# Private DB helper
# ---------------------------------------------------------------------------


async def _resolve_tmux_session_for_agent(db: Database, agent_id: str) -> str | None:
    """Return the active tmux_session_name for agent_id, or None.

    v1: one active claim per agent; LIMIT 1 enforces this in queries.
    Returns None if no active claim exists for this agent.
    """
    row = await db.fetch_one(_SQL_RESOLVE_SESSION, (agent_id,))
    return str(row[0]) if row is not None else None


# ---------------------------------------------------------------------------
# StateObserver
# ---------------------------------------------------------------------------


class StateObserver:
    """Continuously consumes the hook event queue + ps -t correlation pump.

    Lifecycle:
      - Instantiated in daemon lifespan startup.
      - start() launches an asyncio.Task running _consume_loop().
      - stop() sets a shutdown flag + cancels the task.

    Constructor injection:
      db: Database — for session_state_events INSERT + audit_log INSERT
      claim_manager: ClaimManager — is_claimed + mark_vanished
      classifier: PaneClassifier — pane classification
      notifier: Notifier — emergency signal sink; default _LogOnlyNotifier(db)
      hook_event_queue: asyncio.Queue[HookEvent] — set via configure()
                        OR auto-fetched via get_hook_event_queue() at start()
      divergence_window_s: float = 5.0 — inviolable #4 threshold
      ps_recency_window_s: float = 10.0 — "recent hook events" window for PaneObservation
    """

    def __init__(
        self,
        *,
        db: Database,
        claim_manager: ClaimManager,
        classifier: PaneClassifier,
        notifier: Notifier | None = None,
        divergence_window_s: float = 5.0,
        ps_recency_window_s: float = 10.0,
    ) -> None:
        self._db = db
        self._claim_manager = claim_manager
        self._classifier = classifier
        self._notifier: Notifier = (
            notifier if notifier is not None else _LogOnlyNotifier(db)
        )
        self._divergence_window_s = divergence_window_s
        self._ps_recency_window_s = ps_recency_window_s
        self._shutdown: bool = False
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Lazy-create the asyncio.Task running _consume_loop. Idempotent
        (returns immediately if already started)."""
        if self._task is not None and not self._task.done():
            return
        self._shutdown = False
        self._task = asyncio.create_task(
            self._consume_loop(), name="state-observer-consume"
        )

    async def stop(self) -> None:
        """Set shutdown flag + cancel the consume task. Idempotent."""
        self._shutdown = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self._task = None

    async def _consume_loop(self) -> None:
        """Main loop. Pulls HookEvent from queue; processes each via
        _process_event. Catches Exception per iteration (don't crash the
        observer on a single bad event); logs + continues."""
        queue = get_hook_event_queue()
        while not self._shutdown:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            try:
                await self._process_event(event)
            except Exception:
                _log.exception(
                    "error processing hook event agent_id=%s event_type=%s",
                    event.agent_id,
                    event.event_type,
                )

    async def _process_event(self, event: HookEvent) -> None:
        """Process a single hook event.

        1. Resolve + verify active claim for event.agent_id; drop if unclaimed.
        2. Run ps -t pane_tty to determine liveness + foreground process.
        3. Update per-pane hook event history; count recent events for PaneObservation.
        4. Classify via PaneClassifier; fire Notifier on present:rogue.
        5. Track ps↔hook divergence; emit StateDivergedEvent once per contiguous
           span when disagreement exceeds divergence_window_s.
        """
        tmux_session = await _resolve_tmux_session_for_agent(self._db, event.agent_id)
        if tmux_session is None:
            return

        if not await self._claim_manager.is_claimed(tmux_session):
            return

        now = datetime.now(UTC)

        # Per-pane hook event history (sliding window, maxlen=100)
        history = _PER_PANE_HOOK_EVENT_HISTORY.setdefault(
            event.pane_tty, deque(maxlen=100)
        )
        history.append(event.observed_at)
        recency_cutoff = now - timedelta(seconds=self._ps_recency_window_s)
        recent_count = sum(1 for t in history if t >= recency_cutoff)

        # ps -t liveness + foreground process (blocking; offloaded to thread)
        ps_output = await asyncio.to_thread(_run_ps, event.pane_tty)
        process_command, process_argv = _extract_foreground_process(ps_output)
        ps_liveness = _determine_ps_liveness(ps_output)

        if ps_liveness == "dead":
            await self._claim_manager.mark_vanished(tmux_session)

        observation = PaneObservation(
            pane_tty=event.pane_tty,
            process_command=process_command,
            process_argv=process_argv,
            recent_hook_event_count=recent_count,
            is_in_claimed_session=True,
        )

        classification = self._classifier.classify(observation)

        if classification == PaneClassification.rogue:
            await self._notifier.notify_rogue(
                agent_id=event.agent_id,
                pane_tty=event.pane_tty,
                observed_at=event.observed_at,
                process_command=process_command,
            )

        # Divergence tracking: hook event arrived (session semantically active)
        # but ps says dead/zombie — record disagreement; emit once per contiguous span.
        hook_semantic: HookSemantic = event.event_type

        if ps_liveness in ("dead", "zombie"):
            tracker = _PER_PANE_DIVERGENCE_TRACKER.get(event.pane_tty)
            if tracker is None:
                _PER_PANE_DIVERGENCE_TRACKER[event.pane_tty] = _DivergenceState(
                    started_at=now,
                    last_ps_liveness=ps_liveness,
                    last_hook_semantic=hook_semantic,
                )
            else:
                tracker.last_ps_liveness = ps_liveness
                tracker.last_hook_semantic = hook_semantic
                if not tracker.emitted:
                    duration = (now - tracker.started_at).total_seconds()
                    if duration >= self._divergence_window_s:
                        await self._emit_state_diverged(
                            agent_id=event.agent_id,
                            pane_tty=event.pane_tty,
                            observed_at=now,
                            ps_liveness=ps_liveness,
                            hook_semantic=hook_semantic,
                            tracker=tracker,
                        )
        else:
            # States re-converged; clear tracker so next divergence starts fresh.
            _PER_PANE_DIVERGENCE_TRACKER.pop(event.pane_tty, None)

    async def _emit_state_diverged(
        self,
        *,
        agent_id: str,
        pane_tty: str,
        observed_at: datetime,
        ps_liveness: PsLiveness,
        hook_semantic: HookSemantic,
        tracker: _DivergenceState,
    ) -> None:
        """Persist StateDivergedEvent + mark tracker.emitted = True.

        source='hook': observer is driven by the hook event pipeline.
        Called at most once per contiguous divergence span per pane.
        """
        duration = (observed_at - tracker.started_at).total_seconds()
        ev = StateDivergedEvent(
            event_type="state_diverged",
            agent_id=agent_id,
            pane_tty=pane_tty,
            observed_at=observed_at,
            source="hook",
            ps_liveness=ps_liveness,
            hook_semantic=hook_semantic,
            divergence_started_at=tracker.started_at,
            divergence_duration_s=duration,
        )
        payload_json = _DIVERGED_EVENT_TA.dump_json(ev).decode()
        ts = int(observed_at.timestamp())
        await self._db.execute(
            _SQL_INSERT_STATE_EVENT,
            (agent_id, pane_tty, payload_json, ts, ts),
        )
        tracker.emitted = True
        _log.warning(
            "StateDivergedEvent emitted: agent_id=%s pane_tty=%s duration_s=%.1f",
            agent_id,
            pane_tty,
            duration,
        )


# ---------------------------------------------------------------------------
# reconcile_on_daemon_restart
# ---------------------------------------------------------------------------


async def reconcile_on_daemon_restart(
    db: Database, claim_manager: ClaimManager
) -> None:
    """Walk claim_manager.list_active(); for each claim, verify the tmux
    session is still alive (`tmux has-session -t <name>` via asyncio.to_thread).
    If dead: call claim_manager.mark_vanished(name).

    Emit one audit_log row per claim:
      source='core', event_type='daemon_restarted',
      agent_id=claim.claimed_by_agent_id (may be NULL if synthetic),
      details=JSON({tmux_session_name, prior_status, post_check_status,
                    reconciled_at}).

    Called once from server.py lifespan startup (path-a follow-up wiring
    by tl-sessions + pm-argus; NOT your concern). Idempotent.
    """
    active_claims = await claim_manager.list_active()
    reconciled_at = datetime.now(UTC)

    for claim in active_claims:
        alive = await asyncio.to_thread(_tmux_has_session, claim.tmux_session_name)
        post_status = "active" if alive else "vanished"

        if not alive:
            await claim_manager.mark_vanished(claim.tmux_session_name)

        details = json.dumps({
            "tmux_session_name": claim.tmux_session_name,
            "prior_status": claim.status,
            "post_check_status": post_status,
            "reconciled_at": reconciled_at.isoformat(),
        })
        await db.execute(
            _SQL_INSERT_AUDIT,
            (
                int(reconciled_at.timestamp()),
                claim.claimed_by_agent_id,
                "daemon_restarted",
                details,
            ),
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


async def start_state_observer(
    *,
    db: Database,
    claim_manager: ClaimManager,
    classifier: PaneClassifier,
    notifier: Notifier | None = None,
) -> StateObserver:
    """Factory: build + start a StateObserver. Caller (server.py lifespan)
    holds the returned reference for stop() at shutdown.

    notifier=None → uses _LogOnlyNotifier(db). Phase G will pass a real
    Hermes-firing notifier; THIS WORKER'S SCOPE is the LogOnly default.
    """
    observer = StateObserver(
        db=db,
        claim_manager=claim_manager,
        classifier=classifier,
        notifier=notifier,
    )
    await observer.start()
    return observer
