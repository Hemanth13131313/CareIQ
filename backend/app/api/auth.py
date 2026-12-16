"""Authentication & session endpoints (login/logout/me)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utc_iso, utc_now
from app.core.errors import CareIQError
from app.models import Hospital, User
from app.security.auth import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    create_user_session,
    get_current_user,
    login_rate_limiter,
    serialize_auth_me,
)
from app.security.passwords import hash_password, verify_password
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_DUMMY_HASH = hash_password("dummy-timing-shield-never-matches")


def _parse_iso_utc(val: str):
    from datetime import datetime, timezone

    dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    username = payload.username.strip().lower()
    rate_key = f"{client_ip}:{username}"

    if login_rate_limiter.is_limited(
        rate_key,
        settings.careiq_login_rate_limit_attempts,
        settings.careiq_login_rate_limit_window_seconds,
    ):
        raise CareIQError(
            "RATE_LIMITED",
            "Too many failed login attempts. Please wait 15 minutes before trying again.",
            429,
        )

    user = db.query(User).filter((User.username == username) | (User.email == username)).first()
    if user is not None and user.locked_until_utc and _parse_iso_utc(user.locked_until_utc) > utc_now():
        raise CareIQError(
            "RATE_LIMITED",
            "Account is temporarily locked due to repeated failed login attempts. Please wait before retrying.",
            429,
        )

    pw_ok = verify_password(payload.password, user.password_hash) if user is not None else verify_password(payload.password, _DUMMY_HASH) and False
    if user is None or not pw_ok:
        login_rate_limiter.record(rate_key)
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= settings.careiq_login_rate_limit_attempts:
                user.locked_until_utc = utc_iso(
                    utc_now() + timedelta(seconds=settings.careiq_login_rate_limit_window_seconds)
                )
            first_role = user.roles[0] if user.roles else None
            record_audit_event(
                db,
                entity_type="auth",
                entity_id=user.id,
                event_type="LOGIN_FAILED",
                actor_id=user.id,
                hospital_id=first_role.hospital_id if first_role else None,
                reason="Invalid credentials",
                diff={"username": username, "client_ip": client_ip},
            )
            db.commit()
        raise CareIQError("INVALID_CREDENTIALS", "Invalid administrator email/username or password.", 401)

    from app.models import UserRole

    role_rows = db.query(UserRole).filter(UserRole.user_id == user.id).all()
    if not user.is_active or not any(r.role == "admin" for r in role_rows):
        login_rate_limiter.record(rate_key)
        first_role = role_rows[0] if role_rows else None
        record_audit_event(
            db,
            entity_type="auth",
            entity_id=user.id,
            event_type="LOGIN_DENIED_NON_ADMIN",
            actor_id=user.id,
            actor_role=first_role.role if first_role else None,
            hospital_id=first_role.hospital_id if first_role else None,
            reason="Non-admin or disabled legacy account attempted login (CR-03 admin-only policy)",
            diff={"username": username, "client_ip": client_ip},
        )
        db.commit()
        raise CareIQError(
            "ADMIN_ONLY_ACCESS",
            "Only authorized CareIQ administrators can sign in. Legacy non-admin logins are disabled.",
            403,
        )

    if user.is_demo_account and not settings.careiq_demo_mode:
        raise CareIQError("FORBIDDEN", "Demo accounts are disabled outside demo mode.", 403)

    # Clear failed attempts and reset limiter on success
    login_rate_limiter.reset(rate_key)
    user.failed_login_count = 0
    user.locked_until_utc = None

    raw_token, sess = create_user_session(db, user)
    record_audit_event(
        db,
        entity_type="auth",
        entity_id=user.id,
        event_type="LOGIN_SUCCEEDED",
        actor_id=user.id,
        actor_role="admin",
        hospital_id=role_rows[0].hospital_id if role_rows else None,
        diff={"username": username},
    )
    db.commit()

    max_age = settings.careiq_session_ttl_hours * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=settings.careiq_cookie_secure,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=sess.csrf_token,
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=settings.careiq_cookie_secure,
        path="/",
    )

    auth = AuthenticatedUser(user=user, session=sess, roles=tuple((r.role, r.hospital_id) for r in role_rows))
    return serialize_auth_me(auth, db)


@router.post("/logout")
def logout(response: Response, auth: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    auth.session.revoked_at_utc = utc_iso()
    record_audit_event(
        db,
        entity_type="auth",
        entity_id=auth.user.id,
        event_type="LOGOUT",
        actor_id=auth.user.id,
        actor_role=auth.primary_role,
        hospital_id=auth.primary_hospital_id,
    )
    db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"status": "signed_out"}


@router.get("/me")
def me(auth: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return serialize_auth_me(auth, db)


@router.get("/demo-accounts")
def demo_accounts() -> dict:
    """CR-03: Public multi-role demo account listing is disabled; admin-only access."""
    settings = get_settings()
    return {
        "demo_mode": settings.careiq_demo_mode,
        "admin_only": True,
        "note": (
            "Only authorized CareIQ administrator accounts may sign in. "
            "Public registration does not create login credentials. "
            "Local demo administrator setup details are documented in README.md."
        ),
        "accounts": [],
    }
