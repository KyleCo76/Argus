"""Stalled-state machine for Argus Phase D Sub-TL Stalled-Detection.

Tracks per-session state-machine transitions. A session is `stalled` when
the criteria conjunction (a)∧(b)∧(c)∧(d) holds (see _evaluate_criteria).
On transition to stalled: emit `session_stalled` ONCE (Kyle Note #1) +
hand off to AutopsyWriter for snapshot generation. On any subsequent
activity: clear the per-session stalled-flag.

Closes CR-D items:
  4 — session_stalled fires ONCE per state transition (atomic UPDATE)
  5 — role-configurable threshold table + per-session override
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol

from artemis._interfaces import Database, HookSemantic
from artemis.plugin.argus_internal_signals import emit_internal_signal

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Role + threshold table
# ---------------------------------------------------------------------------

Role = Literal["PM", "TL", "Specialist", "Worker", "CEO", "Errand"]

# CEO=None (off — user-controlled; stalled detection would be noise).
# Errand=None (N/A — Phase H Workforce close-on-idle handles it).
_DEFAULT_THRESHOLDS_S: dict[str, int | None] = {
    "PM": 60,
    "TL": 60,
    "Specialist": 60,
    "Worker": 60,
    "CEO": None,
    "Errand": None,
}

# ---------------------------------------------------------------------------
# Role resolver (agent_id prefix/pattern → Role)
# ---------------------------------------------------------------------------

_WORKER_SEGMENT_RE = re.compile(r"-w\d+(?:-|$)")
"""Matches worker-agent IDs containing a -w<N> segment (e.g., sub-tl-X-w1-Y)."""


def _resolve_role(agent_id: str) -> Role:
    """Infer agent role from agent_id naming convention.

    Prefix/pattern precedence (most-specific first):
      ceo-*       → CEO
      errand-*    → Errand
      *-w<N>-*    → Worker  (sub-tl-X-w1-Y style; more specific than sub-tl-)
      sub-tl-*    → Specialist
      tl-*        → TL
      pm-*        → PM
      else        → Worker  (safe default for unknown patterns)
    """
    if agent_id.startswith("ceo-"):
        return "CEO"
    if agent_id.startswith("errand-"):
        return "Errand"
    if _WORKER_SEGMENT_RE.search(agent_id):
        return "Worker"
    if agent_id.startswith("sub-tl-"):
        return "Specialist"
    if agent_id.startswith("tl-"):
        return "TL"
    if agent_id.startswith("pm-"):
        return "PM"
    return "Worker"


# ---------------------------------------------------------------------------
# Injection seams (HookEventLookup, TodoMirror, AutopsyWriter)
# ---------------------------------------------------------------------------


class HookEventLookup(Protocol):
    """Read-only accessor for the latest hook event per agent.

    Path-a Wave-5 wiring (NOT this module's scope) provides the real
    implementation. The real impl extends StateObserver (or adds a parallel
    StalledHookSink) to maintain per-agent (last_hook_type, last_ts) state
    accessible via this Protocol.
    """

    def get_last_hook(self, agent_id: str) -> tuple[HookSemantic, int] | None:
        """Return (event_type, epoch_seconds) of the most recent hook event
        for agent_id, or None if no hook has been observed."""
        ...

    def has_pending_notification(self, agent_id: str) -> bool:
        """Return True if the agent has a Notification event still pending
        (no subsequent PostToolUse/UserPromptSubmit/etc. since it fired)."""
        ...


class TodoMirror(Protocol):
    """Read-only accessor for the TodoWrite mirror per agent.

    Path-a Wave-5 wiring provides the real implementation, which must
    process TodoWrite hook events and maintain per-agent in_progress state.
    """

    def has_in_progress(self, agent_id: str) -> bool:
        """Return True iff agent has ≥1 TodoWrite entry in 'in_progress' status."""
        ...


class AutopsyWriter(Protocol):
    """Handoff seam — W2 (argus/lifecycle/autopsy.py) implements this Protocol.

    StalledDetector calls write_autopsy AFTER emitting session_stalled but
    BEFORE returning from the transition-in path. Post-COMMIT; out-of-band.
    """

    async def write_autopsy(
        self,
        *,
        agent_id: str,
        role: Role,
        threshold_used: int,
        stalled_since: int,
        autopsy_ts: int,
        tmux_window_name: str,
    ) -> str:
        """Generate the autopsy JSON file + emit autopsy_ready event after
        fsync. Returns the absolute autopsy_path. MUST NOT raise — failures
        log + swallow (security signal MUST NOT crash detector)."""
        ...


# v1 default no-op implementations (path-a Wave-5 swaps real impls):


class _NoopHookEventLookup:
    def get_last_hook(self, agent_id: str) -> tuple[HookSemantic, int] | None:
        return None

    def has_pending_notification(self, agent_id: str) -> bool:
        return False


class _NoopTodoMirror:
    def has_in_progress(self, agent_id: str) -> bool:
        return False


class _NoopAutopsyWriter:
    async def write_autopsy(self, **kwargs: object) -> str:
        _log.info("noop autopsy writer; skipping (path-a Wave-5 wires real impl)")
        return ""


# ---------------------------------------------------------------------------
# Session row snapshot
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _SessionRow:
    agent_id: str
    role: Role
    tmux_window_name: str  # from claimed_sessions.tmux_session_name
    stalled_flag: int
    stalled_since: int | None
    parent_agent_id: str | None  # from claimed_sessions; None for root agents


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

_SQL_ACTIVE_SESSIONS = (
    "SELECT s.agent_id, cs.tmux_session_name, s.stalled_flag, s.stalled_since, cs.parent_agent_id "
    "FROM sessions s "
    "JOIN claimed_sessions cs ON cs.claimed_by_agent_id = s.agent_id "
    "WHERE s.status = 'active' AND cs.status = 'active'"
)

_SQL_MARK_STALLED = (
    "UPDATE sessions SET stalled_flag=1, stalled_since=? "
    "WHERE agent_id=? AND stalled_flag=0"
)

_SQL_CHANGES = "SELECT changes()"

_SQL_CLEAR_STALLED = (
    "UPDATE sessions SET stalled_flag=0, stalled_since=NULL WHERE agent_id=?"
)

_SQL_INSERT_AUDIT = (
    "INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details) "
    "VALUES (?, 'core', ?, NULL, 'session_stalled', ?)"
)

_SQL_INSERT_STATE_EVENT = (
    "INSERT INTO session_state_events "
    "(agent_id, pane_tty, event_type, source, payload, observed_at, inserted_at) "
    "VALUES (?, NULL, 'session_stalled', 'drift-scan', ?, ?, ?)"
)


# ---------------------------------------------------------------------------
# StalledDetector
# ---------------------------------------------------------------------------


class StalledDetector:
    """Periodic-tick stalled-state evaluator (Kyle Note #1 once-per-transition).

    Lifecycle:
      - Instantiated in daemon lifespan startup (path-a Wave-5).
      - start() launches an asyncio.Task running _tick_loop().
      - stop() sets a shutdown flag + cancels the task.

    Constructor injection:
      db: Database — sessions SELECT + atomic UPDATE + audit_log + session_state_events
      hook_event_lookup: HookEventLookup — default _NoopHookEventLookup
      todo_mirror: TodoMirror — default _NoopTodoMirror
      autopsy_writer: AutopsyWriter — default _NoopAutopsyWriter
      tick_interval_s: float = 2.0 — re-evaluation period
      default_thresholds_s: dict[str, int | None] — default _DEFAULT_THRESHOLDS_S
    """

    def __init__(
        self,
        *,
        db: Database,
        hook_event_lookup: HookEventLookup | None = None,
        todo_mirror: TodoMirror | None = None,
        autopsy_writer: AutopsyWriter | None = None,
        tick_interval_s: float = 2.0,
        default_thresholds_s: dict[str, int | None] | None = None,
    ) -> None:
        self._db = db
        self._lookup: HookEventLookup = hook_event_lookup or _NoopHookEventLookup()
        self._todos: TodoMirror = todo_mirror or _NoopTodoMirror()
        self._autopsy: AutopsyWriter = autopsy_writer or _NoopAutopsyWriter()
        self._tick_interval_s = tick_interval_s
        self._defaults: dict[str, int | None] = (
            default_thresholds_s if default_thresholds_s is not None
            else dict(_DEFAULT_THRESHOLDS_S)
        )
        self._per_session_overrides: dict[str, int] = {}  # agent_id → threshold_s
        self._shutdown: bool = False
        self._task: asyncio.Task[None] | None = None

    def set_threshold_override(self, agent_id: str, threshold_s: int | None) -> None:
        """In-memory per-session override (CR-D item 5). threshold_s=None removes
        override (reverts to role default). Daemon restart loses overrides —
        acceptable for v1.5 (persistent override is future work)."""
        if threshold_s is None:
            self._per_session_overrides.pop(agent_id, None)
        else:
            self._per_session_overrides[agent_id] = threshold_s

    async def start(self) -> None:
        """Launch asyncio.Task running _tick_loop. Idempotent."""
        if self._task is not None and not self._task.done():
            return
        self._shutdown = False
        self._task = asyncio.create_task(
            self._tick_loop(), name="stalled-detector-tick"
        )

    async def stop(self) -> None:
        """Set shutdown flag + cancel tick task. Idempotent."""
        self._shutdown = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self._task = None

    async def _tick_loop(self) -> None:
        """Main loop. Evaluates all active sessions every tick_interval_s.
        Catches Exception per iteration (don't crash on a single bad session)."""
        while not self._shutdown:
            try:
                await self._evaluate_all_active_sessions()
            except Exception:
                _log.exception("stalled detector tick error; continuing")
            await asyncio.sleep(self._tick_interval_s)

    async def _evaluate_all_active_sessions(self) -> None:
        """Walk active sessions; evaluate each for stalled criteria."""
        now_ts = int(time.time())
        rows = await self._db.fetch_all(_SQL_ACTIVE_SESSIONS)
        for row in rows:
            session = _SessionRow(
                agent_id=str(row[0]),
                role=_resolve_role(str(row[0])),
                tmux_window_name=str(row[1]),
                stalled_flag=int(row[2]),
                stalled_since=int(row[3]) if row[3] is not None else None,
                parent_agent_id=str(row[4]) if row[4] is not None else None,
            )
            try:
                await self._evaluate_session(session, now_ts)
            except Exception:
                _log.exception(
                    "stalled detector session error agent_id=%s; continuing",
                    session.agent_id,
                )

    async def _evaluate_session(self, session: _SessionRow, now_ts: int) -> None:
        """Evaluate a single session's stalled criteria; drive state transitions."""
        threshold_s = self._resolve_threshold(session)
        if threshold_s is None:
            # CEO=off / Errand=N/A — never marks stalled
            return

        last_hook = self._lookup.get_last_hook(session.agent_id)
        pending_notif = self._lookup.has_pending_notification(session.agent_id)
        has_todo = self._todos.has_in_progress(session.agent_id)

        is_stalled = _evaluate_criteria(
            last_hook=last_hook,
            has_in_progress_todo=has_todo,
            has_pending_notification=pending_notif,
            now_ts=now_ts,
            threshold_s=threshold_s,
        )

        if is_stalled and not session.stalled_flag:
            await self._emit_stalled_event(
                session=session,
                now_ts=now_ts,
                threshold_used=threshold_s,
            )
        elif (not is_stalled) and session.stalled_flag:
            await self._clear_stalled_flag(session.agent_id)

    def _resolve_threshold(self, session: _SessionRow) -> int | None:
        """Return effective threshold for session.

        Precedence:
          1. Per-session override (set via set_threshold_override).
          2. Role-default from _defaults table.
        """
        override = self._per_session_overrides.get(session.agent_id)
        if override is not None:
            return override
        return self._defaults.get(session.role)

    async def _emit_stalled_event(
        self,
        *,
        session: _SessionRow,
        now_ts: int,
        threshold_used: int,
    ) -> None:
        """Atomic UPDATE + dual INSERT (audit_log + session_state_events) + autopsy.

        Single transaction:
          1. UPDATE sessions SET stalled_flag=1, stalled_since=:now
             WHERE agent_id=:id AND stalled_flag=0
          2. SELECT changes() — if 0: already stalled; return (no event).
          3. INSERT audit_log (simplified §3 shape)
          4. INSERT session_state_events (SessionStalledEvent-compatible shape)
          5. COMMIT
          6. Await autopsy_writer.write_autopsy() — post-COMMIT; out-of-band.

        NOTE: Database.execute() returns None (not a cursor). rowcount is
        obtained via SQLite changes() function inside the same transaction.
        This preserves atomicity and the once-per-transition guarantee without
        SELECT-then-UPDATE.
        """
        transition_id = str(uuid.uuid4())
        observed_at_iso = datetime.fromtimestamp(now_ts, tz=UTC).isoformat()

        # §3 sealed audit_log details shape
        audit_details = json.dumps(
            {
                "agent_id": session.agent_id,
                "since": now_ts,
                "role": session.role,
                "threshold_used": threshold_used,
            },
            sort_keys=True,
        )

        # SessionStalledEvent-compatible payload for session_state_events
        state_payload = json.dumps(
            {
                "event_type": "session_stalled",
                "agent_id": session.agent_id,
                "pane_tty": None,
                "observed_at": observed_at_iso,
                "source": "drift-scan",
                "stalled_started_at": observed_at_iso,
                "threshold_used_s": threshold_used,
                "transition_id": transition_id,
                "role": session.role,
            },
            sort_keys=True,
        )

        async with self._db.transaction():
            await self._db.execute(_SQL_MARK_STALLED, (now_ts, session.agent_id))
            row = await self._db.fetch_one(_SQL_CHANGES)
            if row is None or int(row[0]) == 0:
                # Already stalled (race or stale tick); once-per-transition gate.
                return

            await self._db.execute(
                _SQL_INSERT_AUDIT,
                (now_ts, session.agent_id, audit_details),
            )
            await self._db.execute(
                _SQL_INSERT_STATE_EVENT,
                (session.agent_id, state_payload, now_ts, now_ts),
            )

        # Post-COMMIT: handoff to W2 autopsy writer (out-of-band).
        try:
            await self._autopsy.write_autopsy(
                agent_id=session.agent_id,
                role=session.role,
                threshold_used=threshold_used,
                stalled_since=now_ts,
                autopsy_ts=now_ts,
                tmux_window_name=session.tmux_window_name,
            )
        except Exception:
            _log.exception(
                "autopsy writer failed for agent_id=%s; stalled event still committed",
                session.agent_id,
            )

        _log.info(
            "session_stalled emitted: agent_id=%s transition_id=%s threshold_used=%d",
            session.agent_id,
            transition_id,
            threshold_used,
        )

        # TODO(v1.6): add event_bus.broadcast("argus.session.stalled", payload) here so
        # the workforce subscriber in server.py receives it.  The broadcast is intentionally
        # absent in v1.5 — only audit_log + session_state_events + emit_internal_signal are
        # written.  server.py §2.3 subscriber uses the canonical "argus.session.stalled" name
        # and documents the gap; Signal A is not silently dead once this emit is wired.

        # II.6 internal signal emission (additive).
        # Falls back to "pm-argus" when parent_agent_id is not populated
        # (root agents + migration NULL backfill).
        signal_target = session.parent_agent_id or "pm-argus"
        signal_payload = json.dumps(
            {
                "agent_id": session.agent_id,
                "transition_id": transition_id,
                "role": session.role,
                "threshold_used": threshold_used,
                "stalled_since": now_ts,
            },
            sort_keys=True,
        )
        try:
            await emit_internal_signal(
                signal_name="session_stalled",
                target=signal_target,
                payload=signal_payload,
                urgency="normal",
            )
        except Exception:
            _log.exception(
                "emit_internal_signal failed for session_stalled agent_id=%s; continuing",
                session.agent_id,
            )

    async def _clear_stalled_flag(self, agent_id: str) -> None:
        """UPDATE sessions SET stalled_flag=0, stalled_since=NULL WHERE agent_id=?.
        Idempotent. Called when criteria conjunction is FALSE during a tick."""
        await self._db.execute(_SQL_CLEAR_STALLED, (agent_id,))


# ---------------------------------------------------------------------------
# Stalled-criteria conjunction (a)∧(b)∧(c)∧(d) — pure function
# ---------------------------------------------------------------------------


def _evaluate_criteria(
    *,
    last_hook: tuple[HookSemantic, int] | None,
    has_in_progress_todo: bool,
    has_pending_notification: bool,
    now_ts: int,
    threshold_s: int,
) -> bool:
    """Return True iff session meets all four stalled criteria:

    (a) Most recent hook event was a Stop.
    (b) At least one TodoWrite entry is in_progress.
    (c) Session is NOT blocked-on-user-input (no pending Notification).
    (d) Idle elapsed since Stop >= threshold_s.
    """
    if last_hook is None:
        return False
    event_type, last_ts = last_hook
    if event_type != "Stop":
        return False
    if not has_in_progress_todo:
        return False
    if has_pending_notification:
        return False
    return (now_ts - last_ts) >= threshold_s
