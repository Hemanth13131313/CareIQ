"""Interactive local administrator setup and password recovery utility for CareIQ.

Usage (from project root):
    backend\.venv\Scripts\python.exe scripts\setup_admin.py
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.database import get_session_factory, init_db_runtime, utc_iso  # noqa: E402
from app.models import Hospital, User, UserRole  # noqa: E402
from app.security.passwords import hash_password  # noqa: E402


def _ensure_admin_roles(db, user_id: str) -> None:
    hospitals = db.execute(select(Hospital.id)).scalars().all()
    if not hospitals:
        hospitals = [None]
    for hid in hospitals:
        exists = db.execute(
            select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.role == "admin",
                UserRole.hospital_id == hid,
            )
        ).scalar_one_or_none()
        if exists is None:
            db.add(UserRole(id=f"ur-{user_id}-admin-{hid or 'global'}", user_id=user_id, role="admin", hospital_id=hid))


def main() -> int:
    print("=== CareIQ Local Administrator Setup & Password Update ===")
    print("Passwords are entered privately (hidden) and hashed with scrypt before saving.\n")

    username = input("Administrator username [admin.careiq]: ").strip() or "admin.careiq"
    display_name = input("Display name [CareIQ Administrator]: ").strip() or "CareIQ Administrator"
    email = input(f"Email [{username}@careiq.local]: ").strip() or f"{username}@careiq.local"

    pw1 = getpass.getpass("New password (minimum 12 characters): ")
    if len(pw1) < 12:
        print("[ERROR] Password must be at least 12 characters long.")
        return 1
    pw2 = getpass.getpass("Confirm new password: ")
    if pw1 != pw2:
        print("[ERROR] Passwords do not match.")
        return 1

    init_db_runtime()
    session_factory = get_session_factory()
    with session_factory() as db:
        user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
        if user is None:
            user = User(
                username=username,
                display_name=display_name,
                email=email,
                password_hash=hash_password(pw1),
                is_active=True,
                is_demo_account=False,
                failed_login_count=0,
                locked_until_utc=None,
                created_at_utc=utc_iso(),
            )
            db.add(user)
            db.flush()
            _ensure_admin_roles(db, user.id)
            action = "Created"
        else:
            user.password_hash = hash_password(pw1)
            user.is_active = True
            user.failed_login_count = 0
            user.locked_until_utc = None
            _ensure_admin_roles(db, user.id)
            action = "Updated password and unlocked"
        db.commit()

    print(f"\n[OK] {action} administrator account '{username}'.")
    print("Restart CareIQ if needed, then sign in at http://127.0.0.1:8000/admin/login")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
