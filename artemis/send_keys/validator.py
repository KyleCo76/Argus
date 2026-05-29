"""artemis.send_keys.validator — pure payload validator shared by hermes_message + artemis_send_keys.

Rule-check order (IF both rules fail, CR rule is reported — it is checked first):
  1. CR/newline check: any \\n or \\r → reason='send_payload_has_carriage_returns'.
  2. Length check: len(payload) > MAX_PAYLOAD_CHARS → reason='send_payload_too_long'.

Pure: no I/O, no side effects, synchronous.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

MAX_PAYLOAD_CHARS: Final[int] = 300

ValidationReason = Literal[
    "send_payload_too_long",
    "send_payload_has_carriage_returns",
]


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    reason: ValidationReason | None  # None iff ok=True
    preview: str  # payload[:200] with \n→\\n and \r→\\r; never contains real CR


def validate_send_payload(payload: str) -> ValidationResult:
    """Validate payload for send_keys or hermes_message delivery.

    Returns ValidationResult with ok=True when payload is short and CR-free.
    Preview is always populated (escaped first 200 chars) — useful for audit/display.
    """
    preview = payload[:200].replace("\n", "\\n").replace("\r", "\\r")

    # Rule 1 (checked first): no newlines or carriage returns
    if "\n" in payload or "\r" in payload:
        return ValidationResult(
            ok=False, reason="send_payload_has_carriage_returns", preview=preview
        )

    # Rule 2: length bound
    if len(payload) > MAX_PAYLOAD_CHARS:
        return ValidationResult(ok=False, reason="send_payload_too_long", preview=preview)

    return ValidationResult(ok=True, reason=None, preview=preview)
