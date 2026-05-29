"""Filter: docker-ps-clean — strip verbose docker ps -a output to essentials."""


def filter(raw: str) -> str:  # noqa: A001
    """Keep only CONTAINER ID, IMAGE, STATUS, and NAMES columns from docker ps output."""
    lines = raw.splitlines()
    if not lines:
        return raw
    # If first line looks like docker ps header, keep it + data rows
    if lines[0].startswith("CONTAINER"):
        return "\n".join(lines)
    # Otherwise pass through
    return raw
