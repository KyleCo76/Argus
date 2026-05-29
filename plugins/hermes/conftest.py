"""conftest.py — stub artemis.send_keys.* when TL-Argus modules absent.

Lets the full plugin test suite import tool_shim.py (which has real top-level
artemis.send_keys.{validator,handoff} imports) before TL-Argus's Phase-8 Track-C
package lands. No-op once the real package is importable.
"""
from __future__ import annotations

import importlib.util
import sys
import types
from dataclasses import dataclass
from pathlib import Path


def _inject_send_keys_stubs() -> None:
    if importlib.util.find_spec("artemis.send_keys") is not None:
        return  # real package present — skip injection

    @dataclass(frozen=True, slots=True)
    class ValidationResult:
        ok: bool
        reason: str | None
        preview: str

    @dataclass(frozen=True, slots=True)
    class HandoffResult:
        handoff_file: Path
        pointer_text: str
        original_size_chars: int

    def _validate_send_payload(payload: str) -> ValidationResult:
        return ValidationResult(ok=True, reason=None, preview=payload[:200])

    def _write_handoff(payload: str, *, sender_id: str, recipient_id: str) -> HandoffResult:
        _ = sender_id, recipient_id  # stub: params unused; must match production signature
        return HandoffResult(
            handoff_file=Path("/tmp/stub-handoff.txt"),
            pointer_text="[ARGUS-HANDOFF] stub pointer",
            original_size_chars=len(payload),
        )

    pkg = types.ModuleType("artemis.send_keys")
    validator_mod = types.ModuleType("artemis.send_keys.validator")
    validator_mod.ValidationResult = ValidationResult  # type: ignore[attr-defined]
    validator_mod.validate_send_payload = _validate_send_payload  # type: ignore[attr-defined]
    validator_mod._IS_STUB = True  # type: ignore[attr-defined]

    handoff_mod = types.ModuleType("artemis.send_keys.handoff")
    handoff_mod.HandoffResult = HandoffResult  # type: ignore[attr-defined]
    handoff_mod.write_handoff = _write_handoff  # type: ignore[attr-defined]
    handoff_mod._IS_STUB = True  # type: ignore[attr-defined]

    sys.modules.setdefault("artemis.send_keys", pkg)
    sys.modules.setdefault("artemis.send_keys.validator", validator_mod)
    sys.modules.setdefault("artemis.send_keys.handoff", handoff_mod)


_inject_send_keys_stubs()
