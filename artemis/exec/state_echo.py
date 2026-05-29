"""POSIX-portable state-echo command block and result parser.

STATE_ECHO_BLOCK is sealed verbatim — the exact printf strings are the CR-C
item-3 acceptance gate (W4's verification harness runs them in both bash and
zsh). Do NOT modify.

Portability notes:
- printf "%s\\n" "$x" is POSIX-portable. echo has divergent -e semantics in
  bash vs zsh; printf is the only safe choice.
- $PWD is set by both bash and zsh in interactive shells (no fork needed).
- env | sha256sum | cut -d' ' -f1 strips the trailing '  -' token from
  sha256sum output to yield a bare 64-char hex hash.
- sha256sum is Linux-only (Argus v1 targets Linux-only CI).
  macOS equivalent: shasum -a 256. This is a documented v1 limitation.
- Raw env contents are never logged — only the 64-char hash. Env may contain
  sensitive values (tokens, API keys).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

STATE_ECHO_BLOCK: str = (
    'printf "__ARTEMIS_PWD=%s\\n" "$PWD"\n'
    'printf "__ARTEMIS_ENVHASH=%s\\n" "$(env | sha256sum | cut -d\' \' -f1)"\n'
)
"""Sealed POSIX-portable state-echo block. Appended after the user's command
and before the closing sentinel in queue.py's per-command dispatch. Verbatim
per brief §4 File 2 and CR-C item-3. Do NOT modify."""

_PWD_RE = re.compile(r"^__ARTEMIS_PWD=(.+)$", re.MULTILINE)
_ENVHASH_RE = re.compile(r"^__ARTEMIS_ENVHASH=([0-9a-f]{64})$", re.MULTILINE)


@dataclass(frozen=True)
class StateEchoResult:
    pwd: str       # absolute path from $PWD
    env_hash: str  # 64-char lowercase hex sha256 of env output


def parse_state_echo(captured_region: str) -> StateEchoResult:
    """Extract __ARTEMIS_PWD and __ARTEMIS_ENVHASH from a captured region.

    Order-agnostic and tolerant of intervening lines (command output, other
    markers). Extracts the FIRST match for each marker. Raises ValueError if
    either marker is absent — caller treats that as a capture failure.

    The raw env value is never surfaced — only the 64-char hash is returned.
    """
    pwd_match = _PWD_RE.search(captured_region)
    if pwd_match is None:
        raise ValueError("__ARTEMIS_PWD marker absent from captured region")

    envhash_match = _ENVHASH_RE.search(captured_region)
    if envhash_match is None:
        raise ValueError("__ARTEMIS_ENVHASH marker absent from captured region")

    return StateEchoResult(
        pwd=pwd_match.group(1),
        env_hash=envhash_match.group(1),
    )
