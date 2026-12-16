"""Unified private file storage adapter: Vercel Blob (private) or local filesystem."""

from __future__ import annotations

import os
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import CareIQError


def is_blob_storage_enabled() -> bool:
    """Return True when Vercel Blob credentials (token or OIDC store ID) are configured."""
    return bool(os.getenv("BLOB_READ_WRITE_TOKEN", "").strip() or os.getenv("BLOB_STORE_ID", "").strip())


def storage_backend_name() -> str:
    return "vercel_blob" if is_blob_storage_enabled() else "local_fs"


def _validate_key(storage_key: str) -> str:
    if not storage_key or "/" in storage_key or "\\" in storage_key or ".." in storage_key or "\x00" in storage_key:
        raise CareIQError("INVALID_STORAGE_KEY", "Invalid document storage identifier.", 400)
    return storage_key


def _validate_subdir(subdir: str) -> str:
    cleaned = subdir.strip("/")
    if not cleaned:
        return ""
    if "\\" in cleaned or ".." in cleaned or "\x00" in cleaned:
        raise CareIQError("INVALID_STORAGE_KEY", "Invalid storage subdirectory.", 400)
    return cleaned


def _blob_pathname(storage_key: str, subdir: str = "") -> str:
    key = _validate_key(storage_key)
    sub = _validate_subdir(subdir)
    return f"{sub}/{key}" if sub else key


def _local_root(subdir: str = "") -> Path:
    sub = _validate_subdir(subdir)
    base = get_settings().upload_dir.resolve()
    return (base / sub).resolve() if sub else base


def put_stored_bytes(
    storage_key: str,
    content: bytes,
    *,
    content_type: str = "application/octet-stream",
    subdir: str = "",
) -> None:
    if is_blob_storage_enabled():
        from vercel.blob import sync as blob

        pathname = _blob_pathname(storage_key, subdir)
        blob.put_blob(
            pathname,
            content,
            access="private",
            content_type=content_type,
            allow_overwrite=True,
        )
        return

    key = _validate_key(storage_key)
    root = _local_root(subdir)
    root.mkdir(parents=True, exist_ok=True)
    dest = (root / key).resolve()
    if not str(dest).startswith(str(root) + os.sep):
        raise CareIQError("PATH_TRAVERSAL_BLOCKED", "Resolved storage path escaped upload directory.", 400)
    dest.write_bytes(content)


def get_stored_bytes(storage_key: str, *, subdir: str = "") -> bytes:
    if is_blob_storage_enabled():
        from vercel.blob import sync as blob

        pathname = _blob_pathname(storage_key, subdir)
        try:
            result = blob.get_blob(pathname, access="private")
            return result.body
        except Exception as exc:
            err_name = type(exc).__name__
            if "NotFound" in err_name or "404" in str(exc):
                raise CareIQError("NOT_FOUND", "Stored document file not found.", 404) from exc
            raise CareIQError("STORAGE_ERROR", "Unable to retrieve stored document.", 502) from exc

    key = _validate_key(storage_key)
    root = _local_root(subdir)
    target = (root / key).resolve()
    if not str(target).startswith(str(root) + os.sep) or not target.is_file():
        raise CareIQError("NOT_FOUND", "Stored document file not found.", 404)
    return target.read_bytes()


def delete_stored_bytes(storage_key: str | None, *, subdir: str = "") -> None:
    if not storage_key:
        return
    if is_blob_storage_enabled():
        from vercel.blob import sync as blob

        try:
            blob.delete_blob(_blob_pathname(storage_key, subdir))
        except Exception:
            pass
        return

    try:
        key = _validate_key(storage_key)
        root = _local_root(subdir)
        target = (root / key).resolve()
        if target.is_relative_to(root) and target.is_file():
            target.unlink()
    except Exception:
        pass
