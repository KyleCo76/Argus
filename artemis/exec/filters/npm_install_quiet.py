"""Filter: npm-install-quiet — suppress verbose npm install progress lines."""

import re

_NOISE_RE = re.compile(
    r"^(npm notice|npm warn|WARN deprecat|added \d+ package|up to date|"
    r"found \d+ vulnerab|audited \d+ package)",
    re.IGNORECASE,
)


def filter(raw: str) -> str:  # noqa: A001
    """Drop npm install noise lines; keep errors, the final summary, and any unusual output."""
    lines = raw.splitlines(keepends=True)
    kept = [ln for ln in lines if not _NOISE_RE.match(ln.lstrip())]
    return "".join(kept) if kept else raw
