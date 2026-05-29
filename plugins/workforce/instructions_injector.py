"""Workforce plugin — errand-instruction-injector hook contribution.

Implements `user_prompt_submit_first_fire = "errand-instruction-injector"`
declared in plugins/workforce/artemis-plugin.toml [capabilities.details].

Layer 1 contract (SEALED — DO NOT conflate with Layer 2 or Layer 3):
  This module constructs ONLY Layer 1: the @<abs-path> reference that CC's
  memory-include mechanism resolves to the universal errand template on the
  first user-prompt-submit cycle of each errand pane.

  Layer 2 (ARGUS LAUNCH CONTEXT block with parent_agent_id, errand_id,
  dispatched_at) and Layer 3 (user prompt argument) are built by
  plugins/workforce/dispatch.py (W2 deliverable). Do not add Layer 2 or
  Layer 3 construction here.

Cite: https://code.claude.com/docs/en/memory
"""
from __future__ import annotations

import logging
from pathlib import Path

from artemis._interfaces import HookContributionEntry, HookSemantic

_log = logging.getLogger(__name__)

# Identifier matching manifest [capabilities.details].user_prompt_submit_first_fire.
CONTRIBUTION_ID: str = "errand-instruction-injector"

# CC hook event key this contribution targets (sealed HookSemantic Literal).
CONTRIBUTION_EVENT_KEY: HookSemantic = "UserPromptSubmit"

# Layer 1 universal template — static @<abs-path> reference.
# MUST NOT be generated dynamically; MUST begin with literal '@'.
# CC resolves this via the @<abs-path> memory-include mechanism:
#   https://code.claude.com/docs/en/memory
LAYER_1_REFERENCE: str = (
    "@/home/claude/Projects/kyle-projects/argus/"
    "instructions/errand-instructions.md"
)

_PLUGIN_ID: str = "workforce"
_SCRIPT_LABEL: str = "errand-instructions.sh"


def build_entry(
    artemis_project_dir: Path,
    *,
    priority: int = 50,
) -> HookContributionEntry:
    """Build the HookContributionEntry for the errand-instruction-injector.

    The hook script at the returned command path prepends LAYER_1_REFERENCE
    to the errand pane's first user-prompt-submit cycle. First-fire gating
    (once per errand pane, not every prompt) is enforced by the Phase F.4
    + Phase B pipeline; this entry declares intent only.

    Command path conforms to Option B sub-namespace:
        ${artemis_project_dir}/hooks/artemis-workforce-errand-instructions.sh
    """
    script_path = str(
        artemis_project_dir / "hooks" / f"artemis-{_PLUGIN_ID}-{_SCRIPT_LABEL}"
    )
    _log.debug(
        "instructions_injector: building entry id=%r event_key=%r script=%r",
        CONTRIBUTION_ID,
        CONTRIBUTION_EVENT_KEY,
        script_path,
    )
    entry: HookContributionEntry = {
        "plugin_id": _PLUGIN_ID,
        "priority": priority,
        "matcher": "",
        "hooks": [{"type": "command", "command": script_path}],
    }
    return entry


def build_contributions(
    artemis_project_dir: Path,
    *,
    priority: int = 50,
) -> dict[HookSemantic, list[HookContributionEntry]]:
    """Build the full hook contributions dict for Workforce's F.4 registration.

    Returns the mapping passed to HookContributionAggregator.on_plugin_healthy():
        {"UserPromptSubmit": [errand-instruction-injector HookContributionEntry]}

    Called by path-a wiring (daemon startup) when Workforce transitions to
    healthy; the F.4 aggregator forwards to B's _PluginContributionConsumer,
    which writes the merged settings.json atomically.
    """
    return {CONTRIBUTION_EVENT_KEY: [build_entry(artemis_project_dir, priority=priority)]}
