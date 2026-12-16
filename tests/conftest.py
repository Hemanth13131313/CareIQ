"""Shared pytest fixtures using an isolated temporary SQLite database (never touches runtime data/careiq.db)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory, init_db_runtime
from app.core.schema_triggers import install_audit_triggers
from seed import DEMO_PASSWORD_DEFAULT, seed_database


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_careiq.db"
    upload_dir = tmp_path / "uploads"
    backup_dir = tmp_path / "backups"
    upload_dir.mkdir()
    backup_dir.mkdir()

    monkeypatch.setenv("CAREIQ_DB_PATH", str(db_file))
    monkeypatch.setenv("CAREIQ_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("CAREIQ_BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("CAREIQ_DEMO_MODE", "true")
    monkeypatch.setenv("DEMO_REFERENCE_DATE", "2026-12-15")
    monkeypatch.setenv("GEMINI_API_KEY", "")  # Tests never hit real external API
    monkeypatch.setenv("CAREIQ_COOKIE_SECURE", "false")

    get_settings.cache_clear()
    settings = get_settings()
    engine = init_db_runtime(settings.database_url)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        install_audit_triggers(conn)

    factory = get_session_factory()
    with factory() as db:
        seed_database(db)

    from app.security.auth import ai_rate_limiter, login_rate_limiter

    login_rate_limiter._buckets.clear()
    ai_rate_limiter._buckets.clear()

    yield {"db_file": db_file, "upload_dir": upload_dir, "backup_dir": backup_dir, "engine": engine}

    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def db_session(isolated_env):
    factory = get_session_factory()
    with factory() as db:
        yield db


@pytest.fixture()
def client(isolated_env):
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


def login_as(client: TestClient, username: str, password: str = DEMO_PASSWORD_DEFAULT) -> dict:
    # CR-03: In admin-only login mode, legacy non-admin usernames are disabled.
    # For legacy clinical workflow tests, callers pass "admin.careiq" directly OR
    # provision a hospital-scoped test admin via ensure_scoped_admin(...) to test
    # cross-hospital isolation rigorously.
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    data = resp.json()
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    return data


def ensure_scoped_admin(username: str, hospital_ids: list[str], password: str = DEMO_PASSWORD_DEFAULT) -> str:
    """Create a hospital-scoped test administrator inside the isolated test DB."""
    from app.models import User, UserRole
    from app.security.passwords import hash_password
    from app.core.database import utc_iso

    with get_session_factory()() as db:
        u = db.query(User).filter(User.username == username).first()
        if u is None:
            u = User(
                username=username,
                display_name=f"Scoped Test Admin ({username})",
                email=f"{username}@test.careiq.local",
                password_hash=hash_password(password),
                is_active=True,
                is_demo_account=True,
                created_at_utc=utc_iso(),
            )
            db.add(u)
            db.flush()
        for hid in hospital_ids:
            exists = (
                db.query(UserRole)
                .filter(UserRole.user_id == u.id, UserRole.role == "admin", UserRole.hospital_id == hid)
                .first()
            )
            if exists is None:
                db.add(UserRole(id=f"ur-{u.id}-admin-{hid}", user_id=u.id, role="admin", hospital_id=hid))
        db.commit()
        return u.id
