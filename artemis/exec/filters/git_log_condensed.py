"""Filter: git-log-condensed — condense verbose git log to one line per commit."""

import re

_COMMIT_RE = re.compile(r"^commit ([0-9a-f]{7,40})")
_AUTHOR_DATE_RE = re.compile(r"^(Author|Date):\s+")
_BLANK_RE = re.compile(r"^\s*$")


def filter(raw: str) -> str:  # noqa: A001
    """Convert full git log blocks to <hash> <subject> format."""
    lines = raw.splitlines()
    out = []
    i = 0
    while i < len(lines):
        m = _COMMIT_RE.match(lines[i])
        if m:
            short = m.group(1)[:7]
            # Skip Author/Date lines
            j = i + 1
            while j < len(lines) and _AUTHOR_DATE_RE.match(lines[j]):
                j += 1
            # Skip blank line before message
            while j < len(lines) and _BLANK_RE.match(lines[j]):
                j += 1
            subject = lines[j].strip() if j < len(lines) else ""
            out.append(f"{short} {subject}")
            # Advance past this commit block
            i = j + 1
            while i < len(lines) and not _COMMIT_RE.match(lines[i]):
                i += 1
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)
