"""artemis.send_keys.handoff — write large payloads to disk + prune expired handoffs.

Mirrors argus/exec/bash_handler.py _HANDOFF_DIR / prune_handoffs pattern (Wave-3 precedent).
Canonical base: ~/.artemis/handoffs/ (distinct from ~/.artemis/bash-handoffs/).
Pointer file= field uses relative filename only; recipient resolves against this base.
"""

from __future__ import annotations

import logging
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from artemis.errors import RejectError
from artemis.send_keys.validator import validate_send_payload

_log = logging.getLogger(__name__)

_HANDOFF_DIR: Final[Path] = Path("~/.artemis/handoffs").expanduser()
HANDOFF_TTL_SECONDS: Final[int] = 7 * 86400  # 7d; matches bash-handoffs

# Typed vocabulary for handoff-layer rejection reasons (YELLOW-C).
HandoffReason = Literal["handoff_pointer_overflow"]


@dataclass(frozen=True, slots=True)
class HandoffResult:
    handoff_file: Path        # absolute path
    pointer_text: str         # ≤300 chars, no real CR — passes validate_send_payload
    original_size_chars: int


def _ensure_handoff_dir() -> None:
    # mkdir + chmod mirrors bash_handler._ensure_handoff_dir exactly:
    # chmod after mkdir re-asserts 0o700 even if dir pre-existed with wrong perms.
    _HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    _HANDOFF_DIR.chmod(0o700)


def _make_pointer_preview(payload: str, max_escaped_chars: int = 150) -> str:
    r"""Escape-aware truncation: guarantees len(result) <= max_escaped_chars.

    \n/\r become literal 2-char sequences; other chars are 1-char. Output
    contains NO real CR (pointer must obey validate_send_payload).
    """
    out: list[str] = []
    used = 0
    for c in payload:
        if c == "\n":
            esc = "\\n"
        elif c == "\r":
            esc = "\\r"
        else:
            esc = c
        if used + len(esc) > max_escaped_chars:
            break
        out.append(esc)
        used += len(esc)
    return "".join(out)


def write_handoff(payload: str, *, sender_id: str, recipient_id: str) -> HandoffResult:
    """Write payload verbatim to a new handoff file; return HandoffResult.

    Uses secrets.token_hex(16) for the filename (32 hex chars; cryptographically
    random; equivalent to uuid4().hex in length and uniqueness).
    Canonical base dir: ~/.artemis/handoffs/ (documented in module docstring).

    Defense-in-depth: pointer_text is validated BEFORE writing to disk; raises
    RejectError(reason='handoff_pointer_overflow') if the pointer itself exceeds
    300 chars (surfaces a contract bug at write time; no orphan file on overflow).
    """
    _ensure_handoff_dir()

    fname = secrets.token_hex(16) + ".txt"
    handoff_file = _HANDOFF_DIR / fname

    # ── construct pointer FIRST (γ: relative filename + α-light escape-aware preview) ──
    pointer_preview = _make_pointer_preview(payload, max_escaped_chars=150)
    pointer_text = (
        f"[ARGUS-HANDOFF] file={handoff_file.name}"   # γ: relative filename only
        f" size={len(payload)}"
        f" sender={sender_id}"
        f" preview={pointer_preview}"
    )

    # ── YELLOW-A: validate pointer BEFORE writing file (no orphan on overflow) ──
    ptr_vr = validate_send_payload(pointer_text)
    if not ptr_vr.ok:
        reason: HandoffReason = "handoff_pointer_overflow"
        raise RejectError(
            reason=reason,
            human_message=(
                f"Constructed handoff pointer text failed validation"
                f" (reason={ptr_vr.reason!r}, len={len(pointer_text)})."
                f" This indicates a contract bug: sender_id or path bloated the pointer."
            ),
            correction_hint=(
                "Shorten sender_id or ensure the handoff dir path stays short."
            ),
        )

    # ── only now write to disk (pointer validated; no file-leak path) ──
    handoff_file.write_text(payload, encoding="utf-8")
    # ── YELLOW-B: chmod 0o600 on the file (mirror bash_handler._write_handoff precedent) ──
    handoff_file.chmod(0o600)

    _log.debug(
        "send_keys: write_handoff sender=%s recipient=%s file=%s",
        sender_id, recipient_id, handoff_file,
    )
    return HandoffResult(
        handoff_file=handoff_file,
        pointer_text=pointer_text,
        original_size_chars=len(payload),
    )


async def prune_handoffs() -> int:
    """Delete handoff files older than HANDOFF_TTL_SECONDS. Returns count deleted.

    Mirrors argus/exec/bash_handler.py:prune_handoffs exception-handling shape:
    per-file OSError is silently skipped; overall count and log emitted at end.
    """
    cutoff = time.time() - HANDOFF_TTL_SECONDS
    deleted = 0
    if _HANDOFF_DIR.exists():
        for f in _HANDOFF_DIR.iterdir():
            if f.suffix == ".txt":
                try:
                    if f.stat().st_mtime < cutoff:
                        f.unlink()
                        deleted += 1
                except OSError:
                    pass
    _log.info("send_keys: pruned %d handoff file(s)", deleted)
    return deleted
