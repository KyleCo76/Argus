"""artemis.send_keys tests — validator + handoff + daily-wire registration.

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
  H3  Pointer text: relative file=, preview ≤150 escaped chars, total ≤300
  H4  Defense-in-depth: long sender_id overflows even with γ+α-light → RejectError
  H5  prune_handoffs: deletes expired, keeps fresh, returns correct count
  H6  Realistic scenario: UUID sender/recipient + 350-char payload → pointer ≤300 + validates ok
  H7  YELLOW-A no-file-leak: overflow raises RejectError + no orphan file on disk
  H8  YELLOW-B chmod 0o600: handoff file has mode 0o600 after write
  H9  Escape-aware preview bound: all-newlines payload → preview ≤150 chars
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
    from artemis.send_keys.validator import validate_send_payload

    result = validate_send_payload("hello world")
    assert result.ok is True, f"expected ok=True; got {result}"
    assert result.reason is None
    assert result.preview == "hello world"


_run("V1 ok=True short payload", _v1())


# ── V2: ok=True at exactly 300 chars ─────────────────────────────────────────

def _v2() -> None:
    from artemis.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

    payload = "x" * MAX_PAYLOAD_CHARS  # exactly 300
    result = validate_send_payload(payload)
    assert result.ok is True, f"expected ok=True at boundary; got {result}"
    assert result.reason is None


_run("V2 ok=True at exactly 300 chars", _v2())


# ── V3: ok=False at 301 chars ─────────────────────────────────────────────────

def _v3() -> None:
    from artemis.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

    payload = "x" * (MAX_PAYLOAD_CHARS + 1)
    result = validate_send_payload(payload)
    assert result.ok is False, f"expected ok=False; got {result}"
    assert result.reason == "send_payload_too_long"


_run("V3 ok=False at 301 chars", _v3())


# ── V4: CR rule — \\n variant ─────────────────────────────────────────────────

def _v4() -> None:
    from artemis.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\nline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V4 CR rule newline variant", _v4())


# ── V5: CR rule — \\r variant ─────────────────────────────────────────────────

def _v5() -> None:
    from artemis.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\rline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V5 CR rule carriage-return variant", _v5())


# ── V6: CR rule — \\r\\n variant ──────────────────────────────────────────────

def _v6() -> None:
    from artemis.send_keys.validator import validate_send_payload

    result = validate_send_payload("line1\r\nline2")
    assert result.ok is False
    assert result.reason == "send_payload_has_carriage_returns"


_run("V6 CR rule CRLF variant", _v6())


# ── V7: CR rule takes priority when both rules fail ───────────────────────────

def _v7() -> None:
    from artemis.send_keys.validator import MAX_PAYLOAD_CHARS, validate_send_payload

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
    from artemis.send_keys.validator import validate_send_payload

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
    from artemis.send_keys.validator import validate_send_payload

    payload = "short clean"
    result = validate_send_payload(payload)
    assert result.ok is True
    assert result.preview == "short clean", f"expected preview populated; got {result.preview!r}"


_run("V9 ok=True populates preview", _v9())


# ── H1: write_handoff creates file verbatim; returns absolute Path ────────────

async def _h1() -> None:
    import artemis.send_keys.handoff as hm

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
    import artemis.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            hm.write_handoff("payload", sender_id="a", recipient_id="b")
        mode = fake_dir.stat().st_mode & 0o777
        assert mode == 0o700, f"expected 0o700; got {oct(mode)}"


_run("H2 _HANDOFF_DIR mode 0o700", _h2())


# ── H3: Pointer text: relative file=, preview ≤150 escaped chars, total ≤300 ──

async def _h3() -> None:
    import artemis.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            payload = "hello world"
            result = hm.write_handoff(payload, sender_id="sid", recipient_id="rid")

        ptr = result.pointer_text

        # Basic structure
        assert ptr.startswith("[ARGUS-HANDOFF] file="), f"bad prefix: {ptr!r}"
        assert f" size={len(payload)} " in ptr, f"size field missing: {ptr!r}"
        assert " sender=sid " in ptr, f"sender field missing: {ptr!r}"
        assert " preview=" in ptr, f"preview field missing: {ptr!r}"

        # γ: file= must be relative filename only (no path separator)
        file_value = ptr.split("file=")[1].split(" ")[0]
        assert "/" not in file_value, f"file= must be relative (no /): {file_value!r}"
        assert file_value.endswith(".txt"), f"file= must end in .txt: {file_value!r}"

        # α-light: preview part (everything after " preview=") must be ≤150 escaped chars
        preview_part = ptr.split(" preview=", 1)[1]
        assert len(preview_part) <= 150, (
            f"preview too long ({len(preview_part)} chars): {preview_part!r}"
        )

        # Total pointer ≤300
        assert len(ptr) <= 300, f"pointer too long ({len(ptr)} chars): {ptr!r}"

        # pointer must itself pass the validator (no CR, ≤300)
        from artemis.send_keys.validator import validate_send_payload
        vr = validate_send_payload(ptr)
        assert vr.ok is True, f"pointer_text failed validation: {vr}"


_run("H3 pointer text: relative file=, preview ≤150, total ≤300, self-validates", _h3())


# ── H4: Defense-in-depth NON-VACUOUS — overflow even with γ+α-light ───────────

async def _h4() -> None:
    import artemis.send_keys.handoff as hm
    from artemis.errors import RejectError

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        # Even with γ (relative filename ~36 chars) + α-light (preview ≤150 chars),
        # a 300-char sender_id bloats the pointer to ~550+ chars → defense fires.
        # Non-vacuity: removing validate_send_payload(pointer_text) in write_handoff
        # would allow this oversized pointer through silently → H4 FAILS.
        long_sender_id = "x" * 300
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            try:
                hm.write_handoff("hi", sender_id=long_sender_id, recipient_id="rid")
                raise AssertionError("expected RejectError; none raised")
            except RejectError as e:
                assert e.reason == "handoff_pointer_overflow", (
                    f"wrong reason: {e.reason!r}"
                )


_run("H4 defense-in-depth: overflows even with γ+α-light → RejectError", _h4())


# ── H5: prune_handoffs deletes expired, keeps fresh, returns correct count ────

async def _h5() -> None:
    import artemis.send_keys.handoff as hm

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


# ── H6: Realistic scenario — UUID sender/recipient + 350-char payload ─────────

async def _h6() -> None:
    """Regression: UUID-shape sender_id + 350-char payload returns cleanly (no overflow)."""
    import artemis.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            result = hm.write_handoff(
                "A" * 350,
                sender_id="550e8400-e29b-41d4-a716-446655440000",  # 36-char UUID
                recipient_id="6ba7b810-9dad-11d1-80b4-00c04fd430c8",
            )

        ptr = result.pointer_text
        assert len(ptr) <= 300, f"pointer too long ({len(ptr)} chars): {ptr!r}"
        assert result.handoff_file.exists(), "handoff file must exist"
        from artemis.send_keys.validator import validate_send_payload
        vr = validate_send_payload(ptr)
        assert vr.ok is True, f"pointer_text failed validation: {vr}"


_run("H6 realistic scenario: UUID sender + 350-char payload → pointer ≤300 + validates ok", _h6())


# ── H7: YELLOW-A no-file-leak — RejectError raised + no orphan file on disk ───

async def _h7() -> None:
    """YELLOW-A: validates pointer BEFORE writing; no orphan file left on overflow."""
    import artemis.send_keys.handoff as hm
    from artemis.errors import RejectError

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        long_sender_id = "x" * 300  # guaranteed overflow
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            try:
                hm.write_handoff("hi", sender_id=long_sender_id, recipient_id="rid")
                raise AssertionError("expected RejectError; none raised")
            except RejectError as e:
                assert e.reason == "handoff_pointer_overflow"
                # Dir may have been created by _ensure_handoff_dir, but NO .txt file
                txt_files = list(fake_dir.glob("*.txt")) if fake_dir.exists() else []
                assert len(txt_files) == 0, (
                    f"YELLOW-A FAIL: orphan file(s) on disk after RejectError: {txt_files}"
                )
    # Revert-prove (documented in report): if write_text were called BEFORE validate,
    # the file would exist on disk when RejectError is raised → this assertion fails.


_run("H7 YELLOW-A no-file-leak: RejectError + no orphan file on disk", _h7())


# ── H8: YELLOW-B chmod 0o600 — handoff file has mode 0o600 after write ────────

async def _h8() -> None:
    import artemis.send_keys.handoff as hm

    with tempfile.TemporaryDirectory() as tmpdir:
        fake_dir = Path(tmpdir) / "handoffs"
        with patch.object(hm, "_HANDOFF_DIR", fake_dir):
            result = hm.write_handoff("test payload", sender_id="a", recipient_id="b")
        actual = oct(result.handoff_file.stat().st_mode & 0o777)
        assert actual == "0o600", f"expected 0o600; got {actual}"


_run("H8 YELLOW-B chmod 0o600: handoff file mode is 0o600", _h8())


# ── H9: Escape-aware preview bound — all-newlines payload ─────────────────────

def _h9() -> None:
    """_make_pointer_preview guarantees ≤150 regardless of newline density."""
    import artemis.send_keys.handoff as hm

    # All newlines: each becomes \\n (2 chars). 500 newlines → 75 fit in 150 chars.
    result = hm._make_pointer_preview("\n" * 500)
    assert len(result) <= 150, f"expected ≤150; got {len(result)}"
    assert "\n" not in result, "preview must not contain real newline"
    # Verify expected content: 75 \\n sequences = 150 chars
    assert result == "\\n" * 75, (
        f"expected 75 literal \\\\n sequences; got {result!r}"
    )


_run("H9 escape-aware preview bound: all-newlines → ≤150 chars", _h9())


# ── D1: Daily-wire — send_keys prune task is registered in daemon lifespan ────

def _d1() -> None:
    """Verify the send_keys prune task wiring in server.py lifespan startup.

    Grep-checks that the expected task name 'send-keys-handoff-prune-daily'
    and import alias '_sk_prune_handoffs' are present in server.py source.
    """
    import inspect

    import artemis.daemon.server as srv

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
    from artemis.errors import RejectError  # noqa: F401
    from artemis.send_keys.handoff import (  # noqa: F401
        HANDOFF_TTL_SECONDS,
        HandoffReason,
        HandoffResult,
        prune_handoffs,
        write_handoff,
    )
    from artemis.send_keys.validator import (  # noqa: F401
        MAX_PAYLOAD_CHARS,
        ValidationReason,
        ValidationResult,
        validate_send_payload,
    )


_run("IMPORT CONTRACT: all TL-HP-required symbols resolve", _import_contract())


print("\nPASS: all 19 cells (V1–V9, H1–H9, D1, import-contract)")
