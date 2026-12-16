"""Explicit safe demo dataset reset script (refuses to run when CAREIQ_DEMO_MODE=false)."""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core.config import get_settings
from app.core.database import Base, get_session_factory, init_db_runtime
from app.core.schema_triggers import install_audit_triggers
from seed import seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset ONLY the synthetic demo SQLite database.")
    parser.add_argument("--confirm-demo-reset", action="store_true", help="Explicit confirmation flag.")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.careiq_demo_mode:
        print("REFUSED: CAREIQ_DEMO_MODE is false. Reset is forbidden on non-demo databases.", file=sys.stderr)
        sys.exit(2)
    if not args.confirm_demo_reset:
        print("REFUSED: Pass --confirm-demo-reset to confirm resetting the synthetic demo database.", file=sys.stderr)
        sys.exit(2)

    settings.ensure_runtime_dirs()
    if settings.db_path.exists():
        import sqlite3
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_file = settings.backup_dir / f"pre_reset_{stamp}.db"
        src_c = sqlite3.connect(str(settings.db_path))
        dst_c = sqlite3.connect(str(backup_file))
        try:
            src_c.backup(dst_c)
        finally:
            dst_c.close()
            src_c.close()
        print(f"WAL-safe online backup written to: {backup_file}")
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(settings.db_path) + suffix)
            if p.exists():
                p.unlink()

    from alembic import command
    from alembic.config import Config
    import os

    os.environ["CAREIQ_ALEMBIC_URL"] = settings.database_url
    alembic_cfg = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(Path(__file__).resolve().parent / "migrations"))
    command.upgrade(alembic_cfg, "head")
    init_db_runtime(settings.database_url)
    with get_session_factory()() as db:
        counts = seed_database(db)
    print("Demo database reset and re-seeded successfully:", counts)


if __name__ == "__main__":
    main()
