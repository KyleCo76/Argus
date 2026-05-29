"""artemis.ctl.rotate_break_glass — artemis-ctl rotate-break-glass CLI.

Per plan §Phase-D line 466 + Sub-TL Primary-Lock brief.
Auto-discovered by artemis.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys

_log = logging.getLogger(__name__)


def _best_effort_zeroize(buf: bytes) -> None:
    """Attempt to overwrite buf via ctypes.memset. Defense-in-depth only."""
    import ctypes

    try:
        size = len(buf)
        addr = ctypes.cast(ctypes.c_char_p(buf), ctypes.c_void_p).value
        if addr is not None:
            ctypes.memset(addr, 0, size)
    except Exception:
        pass


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "rotate-break-glass",
        help="Break-glass-auth: mint new token + invalidate previous",
    )
    p.add_argument("--by-agent-id", required=True, help="Caller agent_id")
    p.add_argument(
        "--token",
        default=None,
        help="CURRENT active break-glass token (hex). If omitted, prompts via getpass.",
    )


async def run(args: argparse.Namespace) -> int:
    from artemis.ctl._auth import verify_aletheia_key_from_env
    try:
        verify_aletheia_key_from_env()
    except Exception as exc:
        _log.warning("rotate-break-glass: auth denied: %s", exc)
        return 4  # EXIT_AUTH_DENIED (LC-T21)

    import getpass

    from artemis.lifecycle.break_glass import rotate_break_glass, verify_break_glass_token

    current_token: str = (
        args.token
        if args.token is not None
        else getpass.getpass("Current break-glass token: ")
    )

    if not verify_break_glass_token(current_token):
        _log.warning(
            "auth denied for caller=%s subcommand=rotate-break-glass",
            args.by_agent_id,
        )
        del current_token
        return 1

    del current_token  # not needed beyond verify

    new_id, new_token_bytes = await rotate_break_glass(args.by_agent_id)

    new_hex = new_token_bytes.hex()
    # ONE-TIME STDOUT DISPLAY for admin TTY capture — not a log call.
    sys.stdout.write(f"NEW TOKEN (id={new_id}): {new_hex}\n")
    sys.stdout.write(
        "(Capture this NOW — it will not be displayed again. "
        "Plaintext also written to /etc/artemis/break-glass.token "
        "mode 0400.)\n"
    )
    sys.stdout.flush()

    _best_effort_zeroize(new_token_bytes)
    del new_token_bytes
    del new_hex

    _log.info(
        "break-glass token rotated by caller=%s new_id=%s",
        args.by_agent_id,
        new_id,
    )
    return 0
