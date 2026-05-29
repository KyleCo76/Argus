"""artemis.ctl.init — `artemis-ctl init` (Phase 10 Track B).

Bootstraps a fresh Artemis install: creates the ~/.artemis/ config-root tree,
ensures the DB exists + Phase-1 migrations applied, optionally mints the
primary-bootstrap token (60s TTL), and runs the Phase-5 statusline install
with a settings.json backup. Idempotent except the token mint. Plan L1063.
Auto-discovered by artemis.ctl.__init__._discover_subcommands (name 'init').
"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
from pathlib import Path

_log = logging.getLogger(__name__)

# Canonical ~/.artemis/ subtree. Enumerated by grepping codebase for
# ~/.artemis/<subdir> and _resolve_argus_config_root() consumers.
_CONFIG_SUBDIRS: tuple[str, ...] = (
    "backups",
    "bash-handoffs",
    "filters",
    "handoffs",
    "plugins/workforce",
    "sessions",
    "state",
)

# V2 legacy data dir default (argus.daemon.server._resolve_db_path before rename;
# confirmed via argus-v2-livetest/env.sh comment: "prod ~/.local/share/argus/argus.db").
_V2_LEGACY_DATA_DIR_DEFAULT = Path.home() / ".local" / "share" / "argus"

# Sentinel written to config root after V2 migration check completes.
# Prevents re-copy on subsequent init runs and protects established V3 installs.
# The ctl dispatcher calls get_db() before run() executes, creating the V3 DB file,
# so db_path.exists() is always True inside run() — file-existence alone cannot
# distinguish "fresh dispatcher-created DB" from "established install".
# Sentinel makes the distinction explicit and idempotent.
_V2_MIGRATE_DONE_SENTINEL = ".v2-migrated"


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "init",
        help="Bootstrap a fresh Artemis install "
        "(config tree, DB+migrations, primary-bootstrap token, statusline).",
    )
    p.add_argument(
        "--by-agent-id",
        default=None,
        help="Caller agent_id for the primary-bootstrap token mint. Omit to skip the mint.",
    )
    p.add_argument(
        "--skip-statusline",
        action="store_true",
        help="Skip the Phase-5 statusline install.",
    )
    p.add_argument(
        "--force-token",
        action="store_true",
        help="Mint the primary-bootstrap token even if a live primary exists.",
    )
    p.add_argument(
        "--skip-v2-migrate",
        action="store_true",
        help="Skip the V2→V3 DB copy-if-absent step.",
    )


async def run(args: argparse.Namespace) -> int:
    from artemis.config import _resolve_argus_config_root  # noqa: PLC0415
    from artemis.daemon.server import _resolve_db_path  # noqa: PLC0415
    from artemis.db import get_db  # noqa: PLC0415

    # 1. Config tree (~/.artemis/ + subdirs)
    root = _resolve_argus_config_root()
    root.mkdir(parents=True, exist_ok=True)
    for sub in _CONFIG_SUBDIRS:
        (root / sub).mkdir(parents=True, exist_ok=True)

    db_path = _resolve_db_path()

    # 2. V2→V3 DB migration: copy-if-absent from V2 data dir.
    #    V2 wrote to ~/.local/share/argus/argus.db; V3 reads ~/.local/share/artemis/artemis.db.
    #    ARGUS_DATA_DIR env var overrides the V2 source dir (mirrors V2 resolver).
    #
    #    Architecture note: the ctl dispatcher calls get_db() before run() executes,
    #    so the V3 DB file always exists by this point — db_path.exists() cannot
    #    distinguish "fresh dispatcher-created DB" from "established install".
    #    We use a sentinel file (.v2-migrated in config root) instead:
    #      absent  → first run: copy if V2 present, then write sentinel
    #      present → established install: skip copy unconditionally
    if not args.skip_v2_migrate:
        migrate_sentinel = root / _V2_MIGRATE_DONE_SENTINEL
        if migrate_sentinel.exists():
            _log.debug("init: V2 migration already done (sentinel present); skipping")
        else:
            v2_data_dir = Path(os.environ.get("ARGUS_DATA_DIR", str(_V2_LEGACY_DATA_DIR_DEFAULT)))
            v2_src = v2_data_dir / "argus.db"
            if v2_src.exists():
                # Close the dispatcher-primed V3 DB connection before overwriting its
                # files. The dispatcher created an empty schema-only V3; copying V2
                # content in its place is safe. We reopen after copy.
                import artemis.db as _artemis_db  # noqa: PLC0415

                if _artemis_db._DB is not None:
                    await _artemis_db._DB._conn.close()
                    _artemis_db._DB = None
                # Copy .db + WAL/SHM sidecars. This fleet routinely kill-9s (kill_agent
                # op-gap doctrine), so V2 DB may have un-checkpointed WAL data. A bare
                # .db copy silently drops it; 3-file copy lets SQLite replay WAL on open.
                db_path.parent.mkdir(parents=True, exist_ok=True)
                for suffix in ("", "-wal", "-shm"):
                    src = Path(str(v2_src) + suffix)
                    if src.exists():
                        shutil.copy2(str(src), str(db_path) + suffix)
                _log.info(
                    "init: V2→V3 DB copied (incl. WAL sidecars) %s → %s", v2_src, db_path
                )
                print(
                    f"init: V2→V3 migration: copied {v2_src} "
                    f"(+WAL sidecars if present) → {db_path}"
                )
                # Re-open V3 with V2 data; additive migrations applied on open.
                await get_db(db_path=str(db_path))
            else:
                _log.debug("init: no V2 DB at %s; skipping migration", v2_src)
            migrate_sentinel.touch()  # sentinel written regardless (check is done)

    # 3. DB + migrations (idempotent; dispatcher already primed get_db)
    await get_db(db_path=str(db_path))
    print(f"init: config root {root} ready; db {db_path} migrated")

    # 4. Statusline (Phase 5) — idempotent
    if not args.skip_statusline:
        from artemis.budget.statusline import augment_statusline  # noqa: PLC0415

        wrapper_path, backup_path = augment_statusline()
        print(
            f"init: statusline wrapper {wrapper_path}"
            + (
                f" (settings backed up to {backup_path})"
                if backup_path
                else " (no backup needed)"
            )
        )

    # 5. Primary-bootstrap token (LAST; non-fatal on live-primary reject)
    if args.by_agent_id:
        from artemis.errors import RejectError  # noqa: PLC0415
        from artemis.lifecycle.primary_bootstrap import mint_bootstrap_token  # noqa: PLC0415

        try:
            token_hex, expires_at = await mint_bootstrap_token(
                by_agent_id=args.by_agent_id, force=args.force_token
            )
            print(f"init: primary-bootstrap token (expires_at={expires_at}):\n{token_hex}")
        except RejectError as exc:
            if getattr(exc, "reason", None) == "primary_already_registered":
                _log.warning("init: token mint skipped — %s", exc)
                print(
                    "init: NOTE token not minted — a live primary exists "
                    "(re-run with --force-token to override)"
                )
            else:
                raise

    return 0
