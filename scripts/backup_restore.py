"""Safe SQLite online backup & full-bundle ZIP backup/restore helper (DB + uploads + models + config template).

NEVER includes .env or credentials inside backup bundles!
Preserves backward compatibility with single-file .db backup/restore.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import APP_VERSION
from app.core.config import get_settings

FORBIDDEN_SECRET_NAMES = {".env", ".env.local", ".env.production", "secrets.json", "id_rsa"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_zip_member(member_name: str) -> None:
    if not member_name or member_name.startswith(("/", "\\")) or ".." in member_name.replace("\\", "/").split("/"):
        raise RuntimeError(f"Unsafe zip member path blocked: {member_name}")
    if ":" in member_name:
        raise RuntimeError(f"Drive-letter path blocked in zip: {member_name}")
    base = Path(member_name).name.lower()
    if base in FORBIDDEN_SECRET_NAMES:
        raise RuntimeError(f"Secret file name disallowed in bundle: {member_name}")


def backup_sqlite(source_db: Path, dest_db: Path) -> dict:
    if not source_db.exists():
        raise FileNotFoundError(f"Source database not found: {source_db}")
    dest_db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(source_db))
    dst = sqlite3.connect(str(dest_db))
    try:
        src.backup(dst)
        integrity = dst.execute("PRAGMA integrity_check;").fetchone()[0]
        table_count = dst.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table';").fetchone()[0]
    finally:
        dst.close()
        src.close()
    return {"backup_path": str(dest_db), "integrity_check": integrity, "table_count": table_count, "size_bytes": dest_db.stat().st_size}


def restore_sqlite(backup_db: Path, target_db: Path) -> dict:
    if not backup_db.exists():
        raise FileNotFoundError(f"Backup database not found: {backup_db}")
    check_conn = sqlite3.connect(str(backup_db))
    try:
        integrity = check_conn.execute("PRAGMA integrity_check;").fetchone()[0]
    finally:
        check_conn.close()
    if integrity != "ok":
        raise RuntimeError(f"Backup integrity check failed: {integrity}")

    target_db.parent.mkdir(parents=True, exist_ok=True)
    if target_db.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safety = target_db.with_name(f"{target_db.stem}_pre_restore_{stamp}.db")
        backup_sqlite(target_db, safety)

    src = sqlite3.connect(str(backup_db))
    dst = sqlite3.connect(str(target_db))
    try:
        src.backup(dst)
        post_integrity = dst.execute("PRAGMA integrity_check;").fetchone()[0]
        patients = dst.execute("SELECT COUNT(*) FROM patients;").fetchone()[0]
        beds = dst.execute("SELECT COUNT(*) FROM beds;").fetchone()[0]
        docs = dst.execute("SELECT COUNT(*) FROM documents;").fetchone()[0]
    finally:
        dst.close()
        src.close()
    return {"restored_to": str(target_db), "integrity_check": post_integrity, "patients": patients, "beds": beds, "documents": docs}


def backup_bundle(
    *,
    source_db: Path,
    upload_dir: Path,
    models_dir: Path,
    out_zip: Path,
    env_template: Path | None = None,
) -> dict:
    """Create an integrity-manifested ZIP bundle covering DB, uploads, models, and .env.example template ONLY."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []

    with tempfile.TemporaryDirectory() as td:
        snap_db = Path(td) / "careiq.db"
        db_info = backup_sqlite(source_db, snap_db)
        if db_info["integrity_check"] != "ok":
            raise RuntimeError(f"Snapshot integrity failed: {db_info['integrity_check']}")

        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            def _add(file_path: Path, arcname: str) -> None:
                _safe_zip_member(arcname)
                if file_path.name.lower() in FORBIDDEN_SECRET_NAMES:
                    return
                zf.write(file_path, arcname=arcname)
                entries.append({"path": arcname, "size_bytes": file_path.stat().st_size, "sha256": _sha256_file(file_path)})

            _add(snap_db, "db/careiq.db")

            if upload_dir.is_dir():
                for fp in sorted(upload_dir.rglob("*")):
                    if fp.is_file():
                        rel = fp.relative_to(upload_dir).as_posix()
                        _add(fp, f"uploads/{rel}")

            if models_dir.is_dir():
                for fp in sorted(models_dir.glob("*")):
                    if fp.is_file() and fp.suffix.lower() in {".joblib", ".json"}:
                        _add(fp, f"models/{fp.name}")

            if env_template is not None and env_template.is_file() and env_template.name.lower() == ".env.example":
                _add(env_template, "config/.env.example")

            conn = sqlite3.connect(str(snap_db))
            try:
                counts = {
                    "patients": conn.execute("SELECT COUNT(*) FROM patients;").fetchone()[0],
                    "beds": conn.execute("SELECT COUNT(*) FROM beds;").fetchone()[0],
                    "documents": conn.execute("SELECT COUNT(*) FROM documents;").fetchone()[0],
                }
                doc_keys = [r[0] for r in conn.execute("SELECT storage_key FROM documents;").fetchall()]
            finally:
                conn.close()

            stored_upload_names = {e["path"].split("/", 1)[1] for e in entries if e["path"].startswith("uploads/")}
            missing_upload_refs = sorted([k for k in doc_keys if k not in stored_upload_names])

            manifest = {
                "bundle_format": "careiq-backup-bundle-v1",
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "app_version": APP_VERSION,
                "secrets_included": False,
                "db_integrity_check": db_info["integrity_check"],
                "db_counts": counts,
                "missing_document_files_at_backup": missing_upload_refs,
                "file_count": len(entries),
                "files": entries,
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    return {
        "bundle_path": str(out_zip),
        "bundle_size_bytes": out_zip.stat().st_size,
        "file_count": len(entries),
        "db_counts": manifest["db_counts"],
        "secrets_included": False,
        "missing_document_files_at_backup": manifest["missing_document_files_at_backup"],
    }


def restore_bundle(
    *,
    bundle_zip: Path,
    target_db: Path,
    target_upload_dir: Path,
    target_models_dir: Path | None = None,
) -> dict:
    """Verify SHA-256 checksums for EVERY member before restoring DB, uploads, and optional models."""
    if not bundle_zip.is_file():
        raise FileNotFoundError(f"Backup bundle not found: {bundle_zip}")

    with zipfile.ZipFile(bundle_zip, "r") as zf:
        names = zf.namelist()
        for nm in names:
            _safe_zip_member(nm)
        if "manifest.json" not in names or "db/careiq.db" not in names:
            raise RuntimeError("Invalid bundle: missing manifest.json or db/careiq.db")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        if manifest.get("secrets_included"):
            raise RuntimeError("Refusing bundle flagged as containing secrets.")

        # Verify every listed file's SHA-256 BEFORE mutating targets
        for entry in manifest["files"]:
            arc = entry["path"]
            _safe_zip_member(arc)
            data = zf.read(arc)
            digest = hashlib.sha256(data).hexdigest()
            if digest != entry["sha256"]:
                raise RuntimeError(f"Checksum mismatch for {arc}: expected {entry['sha256']}, got {digest}")

        with tempfile.TemporaryDirectory() as td:
            tmp_db = Path(td) / "careiq.db"
            tmp_db.write_bytes(zf.read("db/careiq.db"))
            db_res = restore_sqlite(tmp_db, target_db)

            target_upload_dir.mkdir(parents=True, exist_ok=True)
            restored_uploads = 0
            for entry in manifest["files"]:
                arc = entry["path"]
                if arc.startswith("uploads/"):
                    rel = arc.split("/", 1)[1]
                    dest = (target_upload_dir / rel).resolve()
                    dest.relative_to(target_upload_dir.resolve())
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(arc))
                    restored_uploads += 1

            restored_models = 0
            if target_models_dir is not None:
                target_models_dir.mkdir(parents=True, exist_ok=True)
                for entry in manifest["files"]:
                    arc = entry["path"]
                    if arc.startswith("models/"):
                        rel = arc.split("/", 1)[1]
                        dest = (target_models_dir / rel).resolve()
                        dest.relative_to(target_models_dir.resolve())
                        dest.write_bytes(zf.read(arc))
                        restored_models += 1

    # Verify DB document references point to restored files on disk
    conn = sqlite3.connect(str(target_db))
    try:
        doc_keys = [r[0] for r in conn.execute("SELECT storage_key FROM documents;").fetchall()]
    finally:
        conn.close()
    linked_ok = sum(1 for k in doc_keys if (target_upload_dir / k).is_file())
    missing_after = sorted([k for k in doc_keys if not (target_upload_dir / k).is_file()])

    return {
        **db_res,
        "restored_uploads": restored_uploads,
        "restored_models": restored_models,
        "document_rows_total": len(doc_keys),
        "document_files_linked_ok": linked_ok,
        "document_files_missing": missing_after,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CareIQ SQLite & Full-Bundle Backup/Restore")
    sub = parser.add_subparsers(dest="cmd", required=True)

    bp = sub.add_parser("backup")
    bp.add_argument("--source", default=None)
    bp.add_argument("--out", default=None)

    rp = sub.add_parser("restore")
    rp.add_argument("--backup", required=True)
    rp.add_argument("--target", required=True)

    bbp = sub.add_parser("backup-bundle")
    bbp.add_argument("--source-db", default=None)
    bbp.add_argument("--uploads-dir", default=None)
    bbp.add_argument("--models-dir", default=None)
    bbp.add_argument("--out", default=None)

    rbp = sub.add_parser("restore-bundle")
    rbp.add_argument("--bundle", required=True)
    rbp.add_argument("--target-db", required=True)
    rbp.add_argument("--target-uploads", required=True)
    rbp.add_argument("--target-models", default=None)

    args = parser.parse_args()
    settings = get_settings()
    if args.cmd == "backup":
        src = Path(args.source) if args.source else settings.db_path
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        dst = Path(args.out) if args.out else settings.backup_dir / f"careiq_backup_{stamp}.db"
        print(json.dumps(backup_sqlite(src, dst), indent=2))
    elif args.cmd == "restore":
        print(json.dumps(restore_sqlite(Path(args.backup), Path(args.target)), indent=2))
    elif args.cmd == "backup-bundle":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_zip = Path(args.out) if args.out else settings.backup_dir / f"careiq_bundle_{stamp}.zip"
        res = backup_bundle(
            source_db=Path(args.source_db) if args.source_db else settings.db_path,
            upload_dir=Path(args.uploads_dir) if args.uploads_dir else settings.upload_dir,
            models_dir=Path(args.models_dir) if args.models_dir else (ROOT / "models"),
            out_zip=out_zip,
            env_template=ROOT / ".env.example",
        )
        print(json.dumps(res, indent=2))
    else:
        res = restore_bundle(
            bundle_zip=Path(args.bundle),
            target_db=Path(args.target_db),
            target_upload_dir=Path(args.target_uploads),
            target_models_dir=Path(args.target_models) if args.target_models else None,
        )
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
