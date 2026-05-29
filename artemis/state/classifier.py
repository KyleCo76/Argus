"""Pure stateless 4-way pane classifier for Argus Phase B.

Classifies a pane within a claimed tmux session into one of 4 sealed labels:
- present:cc-managed     — Claude Code process detected + Argus hooks responding
- present:user-interactive — Shell process detected (bash / zsh / fish / sh / dash)
- present:rogue          — Claude Code process detected without Argus hooks responding
                           (SECURITY SIGNAL — State-Observer at B/W5 will direct-notify
                           CEO per inviolable §5 emergency-override path; this module
                           is the DECIDER, not the EMITTER)
- present:unknown        — Unclassifiable; includes panes outside any claimed session

The classifier is stateless. Each classify() call is pure — no DB, no subprocess,
no HTTP, no module-level mutable state. State-Observer (Phase B/W5) handles all
I/O and applies temporal hysteresis (e.g., suppress rogue alerts for the first N
seconds after a claimed CC session spawns).

False positives are preferred over silent un-hooked sessions per inviolable §5
("False positives are preferred over silent un-hooked CC sessions in v1"). A
claimed CC session with zero recent hook events classifies as `present:rogue`
even if it is brand-new — temporal hysteresis at B/W5 dampens the transient.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# CC process: detected via the `claude` binary in process_command.
# (Subject to future expansion if CC's binary name changes; v1 sealed as 'claude'.)
_CC_PROCESS_NAME: str = "claude"

# Shell processes: matched by process_command equality.
_SHELL_PROCESS_NAMES: frozenset[str] = frozenset({
    "bash", "zsh", "fish", "sh", "dash",
})


class PaneClassification(StrEnum):
    """Sealed 4-way pane classification per plan §B line 270.

    StrEnum (Python 3.11+) so the value strings match the wire format
    `present:cc-managed` / etc.; consumers can serialize directly.
    """

    cc_managed = "present:cc-managed"
    user_interactive = "present:user-interactive"
    rogue = "present:rogue"
    unknown = "present:unknown"


@dataclass(frozen=True)
class PaneObservation:
    """Input snapshot to PaneClassifier.classify().

    State-Observer (Phase B/W5) assembles this from:
      - `ps -t <pane_tty>` for process_command / process_argv
      - The bounded asyncio.Queue from artemis/hooks/post_endpoint.py
        for recent_hook_event_count (events with matching pane_tty
        observed within an observer-defined window, e.g., last 10s)
      - ClaimManager.is_claimed(tmux_session_name) for is_in_claimed_session

    YOU (the classifier) do not perform that assembly; you receive the
    PaneObservation and return a PaneClassification."""

    pane_tty: str
    """The tmux pane TTY (e.g., '/dev/pts/12'). Identification only;
    classifier does not look this up anywhere."""

    process_command: str | None
    """Foreground process command at the pane (e.g., 'claude', 'bash',
    'vim'). None if ps -t produced no usable result (e.g., zombie pane)."""

    process_argv: list[str] | None
    """Full argv of the foreground process. Reserved for future
    classification refinement (e.g., distinguishing `claude` CC from
    a `claude`-named user binary by argv); v1 classifier does not use
    argv, but the field is present so PaneObservation is stable."""

    recent_hook_event_count: int
    """Count of hook events observed at this pane_tty within
    State-Observer's recency window (window length is an Observer-side
    concern; v1 default 10s). 0 means the pane has not emitted any hook
    event in the window."""

    is_in_claimed_session: bool
    """Result of ClaimManager.is_claimed(tmux_session_name) for this
    pane's parent session. False means classifier returns `unknown`
    regardless of process state — Argus does not classify outside its
    governance scope."""


class PaneClassifier:
    """Pure stateless classifier. Construct once; reuse classify() freely.

    Future plugin extension point (Phase F+): subclasses or composition may
    register additional classification rules. v1 is sealed at the 4 states
    above.
    """

    def classify(self, observation: PaneObservation) -> PaneClassification:
        """Return the classification label for the observation.

        Decision tree (sealed at v1):
          1. If NOT in claimed session → `present:unknown` (outside scope).
          2. If process_command == 'claude':
               - recent_hook_event_count > 0 → `present:cc-managed`
               - recent_hook_event_count == 0 → `present:rogue` (security signal)
          3. If process_command in shell set → `present:user-interactive`.
          4. Else → `present:unknown` (vim, editor, etc.; not a target for v1 observation).
        """
        if not observation.is_in_claimed_session:
            return PaneClassification.unknown

        cmd = observation.process_command

        if cmd == _CC_PROCESS_NAME:
            if observation.recent_hook_event_count > 0:
                return PaneClassification.cc_managed
            return PaneClassification.rogue

        if cmd in _SHELL_PROCESS_NAMES:
            return PaneClassification.user_interactive

        return PaneClassification.unknown
