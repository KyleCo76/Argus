"""argus.send_keys tests — validator + handoff + daily-wire registration.

Cells:
  V1  ok=True short payload
  V2  ok=True at exactly 300 chars (boundary)
  V3  ok=False at 301 chars (too long)
  V4  ok=False reason=send_payload_has_carriage_returns — \\n variant
  V5  ok=False reason=send_payload_has_carriage_returns — \\r variant
  V6  ok=False reason=send_payload_has_carriage_returns — \\r\\n variant
  V7  CR rule takes priority over length when both fail
  V8  Preview escaping: \\n→\\\\n and \\r→\\\\r; 200-char bounded; no real CR
  V9  ok=True still populates preview (escaped first 200 chars)
  H1  write_handoff creates file with payload verbatim; returns absolute Path
  H2  _HANDOFF_DIR is mode 0o700 after creation
  H3  Pointer text matches exact format
  H4  Defense-in-depth: long sender_id bloats pointer → RejectError(handoff_pointer_overflow)
  H5  prune_handoffs: deletes expired, keeps fresh, returns correct count
  D1  Daily-wire: send_keys prune task is registered in daemon lifespan startup

Run: .venv/bin/python argus/send_keys/send_keys_test.py
"""

from __future__ import annotations

import asyncio
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

# ── Helpers ───────────────────────────────────────────────────────────────────

def _run(label: str, coro_or_val: object) -> None:
    if asyncio.iscoroutine(coro_or_val):
        asyncio.run(coro_or_val)  # type: ignore[arg-type]
    print(f"PASS {label}")


# ── V1: ok=True short payload ─────────────────────────────────────────────────

def _v1() -> None:
    from argus.send_keys.validator import validate_send_payload

    result = validate_send_payload("hello world")
    assert result.ok is True, f"expected ok=True; got {result}"
    assert result.reason is None
    assert result.preview == "hello world"


_run("V1 ok=True short payload", _v1())


# ── V2: ok=True at exactly 300 chars ─────────────────────────────────────────

def _v2() -> None:
    from argus.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

    payload = "x" * MAX_PAYLOAD_CHARS  # exactly 300
    result = validate_send_payload(payload)
    assert result.ok is True, f"expected ok=True at boundary; got {result}"
    assert result.reason is None


_run("V2 ok=True at exactly 300 chars", _v2())


# ── V3: ok=False at 301 chars ─────────────────────────────────────────────────

def _v3() -> None:
    from argus.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

    payload = "x" * (MAX_PAYLOAD_CHARS + 1)
    result = validate_send_payload(payload)
    assert result.ok is False, f"expected ok=False; got {result}"
    assert result.reason == "send_payload_too_long"


_run("V3 ok=False at 301 chars", _v3())


# ── V4: CR rule — \\n variant ─────────────────────────────────────────────────

def _v4() -> None:
    from argus.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\nline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V4 CR rule newline variant", _v4())


# ── V5: CR rule — \\r variant ─────────────────────────────────────────────────

def _v5() -> None:
    from argus.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\rline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V5 CR rule carriage-return variant", _v5())


# ── V6: CR rule — \\r\\n variant ──────────────────────────────────────────────

def _v6() -> None:
    from argus.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\r\nline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V6 CR rule CRLF variant", _v6())


# ── V7: CR rule takes priority when both rules fail ───────────────────────────

def _v7() -> None:
    from argus.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

    # 400 chars with embedded newline — both length AND CR violated
    payload = "x" * (MAX_PAYLOAD_CHARS + 100) + "\n"
    result = validate_send_payload(payload)
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns", (
        f"expected CR rule to win; got {result.reason!r}"
    )


_run("V7 CR rule wins over length when both fail", _v7())


# ── V8: Preview escaping + 200-char bound + no real CR ───────────────────────

def _v8() -> None:
    from argus.send_keys.validator import validate_send_payload

    raw = "a\nb\rc" + "x" * 300  # has CRs + length > 200
    result = validate_send_payload(raw)
    # preview = raw[:200] with \n→\\n and \r→\\r; input is 200-char-bounded,
    # but escaped output may exceed 200 chars (each CR adds 1 char).
    assert "\n" not in result.preview, "preview must not contain real newline"
    assert "\r" not in result.preview, "preview must not contain real carriage-return"
    # Input slice was 200 chars; after escaping 2 CRs → +2 chars ⇒ max 202
    assert len(result.preview) <= 202, f"preview unexpectedly long: {len(result.preview)}"
    assert "\\n" in result.preview, "preview should contain literal \\n"
    assert "\\r" in result.preview, "preview should contain literal \\r"


_run("V8 preview escaping + 200-char bound + no real CR", _v8())


# ── V9: ok=True still populates preview ──────────────────────────────────────

def _v9() -> None:
    from argus.send_keys.validator import validate_send_payload

    payload = "short clean"
    result = validate_send_payload(payload)
    assert result.ok is True
    assert result.preview == "short clean", f"expected preview populated; got {result.preview!r}"


_run("V9 ok=True populates preview", _v9())


# ── H1: write_handoff creates file verbatim; returns absolute Path ────────────

async def _h1() -> None:
    import argus.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            payload = "test payload content"
            result = hm.write_handoff(payload, sender_id="agent-a", recipient_id="agent-b")

        assert result.handoff_file.is_absolute(), "handoff_file must be absolute"
        assert result.handoff_file.exists(), "handoff file must exist"
        assert result.handoff_file.read_text(encoding="utf-8") == payload, (
            "file content must match payload verbatim"
        )
        assert result.original_size_chars == len(payload)


_run("H1 write_handoff creates file verbatim + absolute Path", _h1())


# ── H2: _HANDOFF_DIR is mode 0o700 after creation ────────────────────────────

async def _h2() -> None:
    import argus.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            hm.write_handoff("payload", sender_id="a", recipient_id="b")
        mode = fake_dir.stat().st_mode & 0o777
        assert mode == 0o700, f"expected 0o700; got {oct(mode)}"


_run("H2 _HANDOFF_DIR mode 0o700", _h2())


# ── H3: Pointer text matches exact format ────────────────────────────────────

async def _h3() -> None:
    import argus.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            payload = "hello world"
            result = hm.write_handoff(payload, sender_id="sid", recipient_id="rid")

        ptr = result.pointer_text
        assert ptr.startswith("[ARGUS-HANDOFF] file="), f"bad prefix: {ptr!r}"
        assert f" size={len(payload)} " in ptr, f"size field missing: {ptr!r}"
        assert " sender=sid " in ptr, f"sender field missing: {ptr!r}"
        assert " preview=" in ptr, f"preview field missing: {ptr!r}"
        # pointer must itself pass the validator (no CR, ≤300)
        from argus.send_keys.validator import validate_send_payload
        vr = validate_send_payload(ptr)
        assert vr.ok is True, f"pointer_text failed validation: {vr}"


_run("H3 pointer text exact format + self-validates", _h3())


# ── H4: Overflow pointer → RejectError(reason='handoff_pointer_overflow') ─────

async def _h4() -> None:
    import argus.send_keys.handoff as hm
    from argus.errors import RejectError

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        # Synthesize a sender_id so long the pointer exceeds 300 chars.
        long_sender_id = "x" * 300
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            try:
                hm.write_handoff("hi", sender_id=long_sender_id, recipient_id="rid")
                raise AssertionError("expected RejectError; none raised")
            except RejectError as e:
                assert e.reason == "handoff_pointer_overflow", (
                    f"wrong reason: {e.reason!r}"
                )


_run("H4 defense-in-depth overflow raises RejectError(handoff_pointer_overflow)", _h4())


# ── H5: prune_handoffs deletes expired, keeps fresh, returns correct count ────

async def _h5() -> None:
    import argus.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        fake_dir.mkdir()
        old_file = fake_dir / "old.txt"
        new_file = fake_dir / "new.txt"
        old_file.write_text("old content", encoding="utf-8")
        new_file.write_text("new content", encoding="utf-8")

        now = time.time()
        os.utime(old_file, (now - 8 * 86400, now - 8 * 86400))  # 8 days old

        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            deleted = await hm.prune_handoffs()

        assert deleted == 1, f"expected 1 deleted; got {deleted}"
        assert not old_file.exists(), "old file must be deleted"
        assert new_file.exists(), "new file must be kept"


_run("H5 prune_handoffs TTL: deletes old, keeps new, correct count", _h5())


# ── D1: Daily-wire — send_keys prune task is registered in daemon lifespan ────

def _d1() -> None:
    """Verify the send_keys prune task wiring in server.py lifespan startup.

    Grep-checks that the expected task name 'send-keys-handoff-prune-daily'
    and import alias '_sk_prune_handoffs' are present in server.py source.
    """
    import inspect

    import argus.daemon.server as srv

    src = inspect.getsource(srv)
    assert "send-keys-handoff-prune-daily" in src, (
        "send_keys daily task not found in server.py"
    )
    assert "_sk_prune_handoffs" in src, (
        "_sk_prune_handoffs import alias not found in server.py (LC-T19 alias)"
    )
    assert "_send_keys_prune_task" in src, (
        "_send_keys_prune_task variable not found in server.py"
    )


_run("D1 daily-wire: send_keys prune task registered in server.py lifespan", _d1())


# ── Import contract (cross-TL) ────────────────────────────────────────────────

def _import_contract() -> None:
    from argus.send_keys.handoff import (  # noqa: F401
        HANDOFF_TTL_SECONDS,
        HandoffResult,
        prune_handoffs,
        write_handoff,
    )
    from argus.send_keys.validator import (  # noqa: F401
        MAX_PAYLOAD_CHARS,
        ValidationReason,
        ValidationResult,
        validate_send_payload,
    )


_run("IMPORT CONTRACT: all TL-HP-required symbols resolve", _import_contract())


print("\nPASS: all 15 cells (V1–V9, H1–H5, D1, import-contract)")
