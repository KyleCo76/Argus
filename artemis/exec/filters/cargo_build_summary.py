"""Filter: cargo-build-summary — keep only errors, warnings, and the final summary."""

import re

_NOISE_RE = re.compile(r"^\s+Compiling\s+|^\s+Downloading\s+|^\s+Updating\s+")
_KEEP_RE = re.compile(r"error|warning|Finished|Compiling .* (error|warning)", re.IGNORECASE)


def filter(raw: str) -> str:  # noqa: A001
    """Suppress per-crate Compiling lines; keep errors/warnings/Finished."""
    lines = raw.splitlines(keepends=True)
    kept = []
    for ln in lines:
        if _NOISE_RE.match(ln) and not _KEEP_RE.search(ln):
            continue
        kept.append(ln)
    return "".join(kept) if kept else raw
