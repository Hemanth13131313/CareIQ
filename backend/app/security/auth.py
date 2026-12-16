"""Server-side opaque session authentication, CSRF verification, RBAC, and login rate limiting."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utc_iso, utc_now
from app.core.errors import CareIQError
from app.models import Referral, User, UserRole, UserSession
from app.security.tokens import constant_time_equals, generate_csrf_token, generate_session_token, hash_token

SESSION_COOKIE_NAME = "careiq_session"
CSRF_COOKIE_NAME = "careiq_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class AuthenticatedUser:
    user: User
    session: UserSession
    roles: tuple[tuple[str, str], ...]  # (role, hospital_id)

    @property
    def id(self) -> str:
        return self.user.id

    @property
    def role_names(self) -> set[str]:
        return {r for r, _ in self.roles}

    @property
    def hospital_ids(self) -> set[str]:
        return {h for _, h in self.roles}

    @property
    def primary_hospital_id(self) -> str:
        if not self.roles:
            return ""
        # Deterministic primary hospital selection for multi-hospital admins (prefer flagship hosp-spec-b)
        hosp_ids = [h for _, h in self.roles]
        if "hosp-spec-b" in hosp_ids:
            return "hosp-spec-b"
        return sorted(hosp_ids)[0]

    @property
    def primary_role(self) -> str:
        return self.roles[0][0] if self.roles else ""

    @property
    def is_admin(self) -> bool:
        return any(r == "admin" for r, _ in self.roles)

    def has_role(self, role: str, hospital_id: str | None = None) -> bool:
        if hospital_id is None:
            return any(r == role for r, _ in self.roles)
        return any(r == role and h == hospital_id for r, h in self.roles)

    def has_any_role(self, allowed: set[str], hospital_id: str | None = None) -> bool:
        if hospital_id is None:
            return any(r in allowed for r, _ in self.roles)
        return any(r in allowed and h == hospital_id for r, h in self.roles)

    def can_access_hospital(self, hospital_id: str) -> bool:
        return hospital_id in self.hospital_ids


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window limiter (per-key login & AI rate limits)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, max_events: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_events:
                return False
            dq.append(now)
            return True

    def is_limited(self, key: str, max_events: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            return len(dq) >= max_events

    def record(self, key: str) -> None:
        with self._lock:
            self._buckets[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)


login_rate_limiter = SlidingWindowRateLimiter()
ai_rate_limiter = SlidingWindowRateLimiter()
public_rate_limiter = SlidingWindowRateLimiter()


def create_user_session(db: Session, user: User) -> tuple[str, UserSession]:
    settings = get_settings()
    raw_token = generate_session_token()
    csrf = generate_csrf_token()
    expires = utc_now() + timedelta(hours=settings.careiq_session_ttl_hours)
    sess = UserSession(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        csrf_token=csrf,
        expires_at_utc=utc_iso(expires),
        created_at_utc=utc_iso(),
        last_seen_utc=utc_iso(),
    )
    db.add(sess)
    db.flush()
    return raw_token, sess


def _parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def get_current_user(request: Request, db: Session = Depends(get_db)) -> AuthenticatedUser:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise CareIQError("UNAUTHORIZED", "Authentication required. Please sign in.", 401)
    token_hash = hash_token(raw_token)
    sess = db.query(UserSession).filter(UserSession.token_hash == token_hash).first()
    if sess is None or sess.revoked_at_utc is not None:
        raise CareIQError("UNAUTHORIZED", "Session is invalid or signed out.", 401)
    if _parse_iso(sess.expires_at_utc) <= utc_now():
        sess.revoked_at_utc = utc_iso()
        db.commit()
        raise CareIQError("SESSION_EXPIRED", "Session has expired. Please sign in again.", 401)

    user = db.query(User).filter(User.id == sess.user_id).first()
    if user is None or not user.is_active:
        raise CareIQError("UNAUTHORIZED", "Account is inactive or unavailable.", 401)

    if request.method.upper() in _MUTATING_METHODS:
        header_csrf = request.headers.get(CSRF_HEADER_NAME, "")
        if not header_csrf or not constant_time_equals(header_csrf, sess.csrf_token):
            raise CareIQError("CSRF_FAILED", "Missing or invalid CSRF token.", 403)

    role_rows = db.query(UserRole).filter(UserRole.user_id == user.id).all()
    roles = tuple((r.role, r.hospital_id) for r in role_rows)
    if not roles:
        raise CareIQError("FORBIDDEN", "No hospital role is assigned to this account.", 403)
    if not any(r == "admin" for r, _ in roles):
        raise CareIQError(
            "ADMIN_ONLY_ACCESS",
            "Only authorized CareIQ administrators may access the protected application.",
            403,
        )

    sess.last_seen_utc = utc_iso()
    db.commit()
    return AuthenticatedUser(user=user, session=sess, roles=roles)


def require_roles(*allowed_roles: str):
    allowed = set(allowed_roles)

    def _checker(auth: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        # CR-03: In admin-only mode, authenticated admins operate CareIQ clinical
        # workflows on behalf of identified clinicians/hospitals (audited via
        # on_behalf_of_clinician / on_behalf_of_hospital_id), while hospital scope
        # checks remain enforced inside each endpoint.
        if auth.has_any_role(allowed) or ("admin" in allowed or auth.is_admin):
            if "admin" in allowed and not auth.is_admin:
                raise CareIQError("FORBIDDEN", "Administrator privileges are required.", 403)
            return auth
        raise CareIQError(
            "FORBIDDEN",
            f"This action requires one of roles: {', '.join(sorted(allowed))}.",
            403,
        )

    return _checker


def require_hospital_access(auth: AuthenticatedUser, hospital_id: str) -> None:
    if not auth.can_access_hospital(hospital_id):
        raise CareIQError("FORBIDDEN", "You do not have access to this hospital's resources.", 403)


def can_view_patient(db: Session, auth: AuthenticatedUser, patient_id: str, origin_hospital_id: str) -> bool:
    """Allow origin hospital staff OR authorized counterparty on a referral for this patient."""
    if auth.can_access_hospital(origin_hospital_id):
        return True
    shared_ref = (
        db.query(Referral)
        .filter(
            Referral.patient_id == patient_id,
            (
                Referral.sending_hospital_id.in_(list(auth.hospital_ids))
                | Referral.receiving_hospital_id.in_(list(auth.hospital_ids))
            ),
            Referral.state.notin_(["DRAFT"]),
        )
        .first()
    )
    return shared_ref is not None


def serialize_auth_me(auth: AuthenticatedUser, db: Session) -> dict:
    from app.models import Hospital

    hospital_map = {h.id: {"id": h.id, "code": h.code, "name": h.name, "level": h.level} for h in db.query(Hospital).all()}
    settings = get_settings()
    return {
        "user": {
            "id": auth.user.id,
            "username": auth.user.username,
            "display_name": auth.user.display_name,
            "email": auth.user.email,
            "department_code": auth.user.department_code,
            "is_demo_account": auth.user.is_demo_account,
        },
        "roles": [
            {
                "role": role,
                "hospital_id": hosp_id,
                "hospital": hospital_map.get(hosp_id),
            }
            for role, hosp_id in auth.roles
        ],
        "role_names": sorted(auth.role_names),
        "hospital_ids": sorted(auth.hospital_ids),
        "primary_hospital_id": auth.primary_hospital_id,
        "csrf_token": auth.session.csrf_token,
        "demo_mode": settings.careiq_demo_mode,
        "demo_reference_date": settings.demo_reference_date,
        "admin_only_mode": True,
        "academic_admin_operated_workflows": True,
    }
