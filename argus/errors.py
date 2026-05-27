"""Argus V3 core error shapes.

Pure module — do NOT import audit/daemon code here (avoids plugin→core circular-import
inversion). Audit writes for rejections happen at the call site.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RejectError(Exception):
    reason: str           # machine-readable code, e.g. "crew_not_owned_by_caller"
    human_message: str    # what went wrong
    correction_hint: str  # how to correct it
