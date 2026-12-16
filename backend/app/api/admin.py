"""Hospital directory, settings, admin users, and append-only audit API."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import AuditEvent, Department, Hospital, SystemSetting, User, UserRole, Ward
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from app.security.passwords import hash_password
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1", tags=["admin"])


@router.get("/hospitals")
def list_hospitals(
    _auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    hospitals = db.query(Hospital).order_by(Hospital.distance_km_from_rural.asc()).all()
    items = []
    for h in hospitals:
        depts = db.query(Department).filter(Department.hospital_id == h.id, Department.is_active.is_(True)).all()
        wards = db.query(Ward).filter(Ward.hospital_id == h.id).all()
        items.append(
            {
                "id": h.id,
                "code": h.code,
                "name": h.name,
                "level": h.level,
                "address": h.address,
                "distance_km_from_rural": h.distance_km_from_rural,
                "has_emergency": h.has_emergency,
                "has_icu": h.has_icu,
                "has_isolation": h.has_isolation,
                "is_demo": h.is_demo,
                "last_updated_utc": h.last_updated_utc,
                "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in depts],
                "wards": [
                    {
                        "id": w.id,
                        "code": w.code,
                        "name": w.name,
                        "bed_type": w.bed_type,
                        "department_id": w.department_id,
                        "floor": w.floor,
                        "protected_emergency_count": w.protected_emergency_count,
                        "protected_isolation_count": w.protected_isolation_count,
                    }
                    for w in wards
                ],
            }
        )
    return {"items": items, "total": len(items)}


class HospitalCreateUpdateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=3, max_length=200)
    level: str = Field(pattern="^(LOCAL|DISTRICT|SPECIALIST)$")
    address: str = Field(min_length=3, max_length=400)
    distance_km_from_rural: float = Field(default=0.0, ge=0.0, le=5000.0)
    has_emergency: bool = False
    has_icu: bool = False
    has_isolation: bool = False


@router.post("/hospitals", status_code=201)
def create_hospital(
    payload: HospitalCreateUpdateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    code = payload.code.strip().upper()
    if db.query(Hospital).filter(Hospital.code == code).first():
        raise CareIQError("DUPLICATE_HOSPITAL", f"Hospital code '{code}' already exists.", 409)
    h = Hospital(
        code=code,
        name=payload.name.strip(),
        level=payload.level,
        address=payload.address.strip(),
        distance_km_from_rural=payload.distance_km_from_rural,
        has_emergency=payload.has_emergency,
        has_icu=payload.has_icu,
        has_isolation=payload.has_isolation,
        is_demo=True,
        last_updated_utc=utc_iso(),
    )
    db.add(h)
    db.flush()
    db.add(UserRole(id=f"ur-{auth.id}-admin-{h.id}", user_id=auth.id, role="admin", hospital_id=h.id))
    record_audit_event(
        db,
        entity_type="hospital",
        entity_id=h.id,
        event_type="HOSPITAL_CREATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=h.id,
        diff={"code": h.code, "name": h.name, "level": h.level},
    )
    db.commit()
    return {"id": h.id, "code": h.code, "name": h.name, "level": h.level}


@router.put("/hospitals/{hospital_id}")
def update_hospital(
    hospital_id: str,
    payload: HospitalCreateUpdateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    h = db.get(Hospital, hospital_id)
    if h is None:
        raise CareIQError("NOT_FOUND", "Hospital not found.", 404)
    code = payload.code.strip().upper()
    dup = db.query(Hospital).filter(Hospital.code == code, Hospital.id != hospital_id).first()
    if dup is not None:
        raise CareIQError("DUPLICATE_HOSPITAL", f"Another hospital uses code '{code}'.", 409)
    h.code = code
    h.name = payload.name.strip()
    h.level = payload.level
    h.address = payload.address.strip()
    h.distance_km_from_rural = payload.distance_km_from_rural
    h.has_emergency = payload.has_emergency
    h.has_icu = payload.has_icu
    h.has_isolation = payload.has_isolation
    h.last_updated_utc = utc_iso()
    record_audit_event(
        db,
        entity_type="hospital",
        entity_id=h.id,
        event_type="HOSPITAL_UPDATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=h.id,
        diff={"code": h.code, "name": h.name, "level": h.level},
    )
    db.commit()
    return {"id": h.id, "code": h.code, "name": h.name, "level": h.level}


@router.get("/settings")
def get_settings_list(
    _auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    return {
        "items": [
            {
                "key": r.key,
                "value": json.loads(r.value_json),
                "description": r.description,
                "updated_at_utc": r.updated_at_utc,
            }
            for r in rows
        ],
        "notice": "All thresholds are illustrative synthetic configurations, NOT clinical standards.",
    }


class UpdateSettingRequest(BaseModel):
    value: Any
    reason: str = Field(min_length=3, max_length=300)


@router.put("/settings/{key}")
def update_setting(
    key: str,
    payload: UpdateSettingRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(SystemSetting, key)
    if row is None:
        raise CareIQError("NOT_FOUND", f"Setting '{key}' not found.", 404)
    old_val = json.loads(row.value_json)
    if type(payload.value) is not type(old_val):
        raise CareIQError("VALIDATION_ERROR", f"Setting '{key}' requires value type {type(old_val).__name__}.", 422)
    if isinstance(old_val, dict):
        unknown_keys = set(payload.value.keys()) - set(old_val.keys())
        if unknown_keys:
            raise CareIQError("VALIDATION_ERROR", f"Unknown keys for '{key}': {', '.join(sorted(unknown_keys))}.", 422)
        for k, v in payload.value.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0:
                raise CareIQError("VALIDATION_ERROR", f"Threshold '{k}' must be non-negative.", 422)
    row.value_json = json.dumps(payload.value)
    row.updated_by_id = auth.id
    row.updated_at_utc = utc_iso()
    record_audit_event(
        db,
        entity_type="setting",
        entity_id=key,
        event_type="SETTING_UPDATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=auth.primary_hospital_id,
        reason=payload.reason,
        diff={"old": old_val, "new": payload.value},
    )
    db.commit()
    return {"key": row.key, "value": payload.value, "updated_at_utc": row.updated_at_utc}


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    display_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=10, max_length=200)
    department_code: str | None = None
    role: str = Field(pattern="^(sending_clinician|receiving_clinician|bed_manager|discharge_clinician|infection_reviewer|admin)$")
    hospital_id: str


@router.get("/admin/users")
def list_users(
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    users = db.query(User).order_by(User.username.asc()).all()
    items = []
    for u in users:
        roles = [{"role": r.role, "hospital_id": r.hospital_id} for r in u.roles]
        if any(r["hospital_id"] in auth.hospital_ids for r in roles) or not roles:
            items.append(
                {
                    "id": u.id,
                    "username": u.username,
                    "display_name": u.display_name,
                    "email": u.email,
                    "department_code": u.department_code,
                    "is_active": u.is_active,
                    "is_demo_account": u.is_demo_account,
                    "roles": roles,
                }
            )
    return {"items": items, "total": len(items)}


@router.post("/admin/users", status_code=201)
def create_user(
    payload: CreateUserRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    if payload.hospital_id not in auth.hospital_ids:
        raise CareIQError("FORBIDDEN", "Cannot assign users to a hospital outside your admin scope.", 403)
    hosp = db.get(Hospital, payload.hospital_id)
    if hosp is None:
        raise CareIQError("NOT_FOUND", "Hospital not found.", 404)
    uname = payload.username.strip().lower()
    if db.query(User).filter((User.username == uname) | (User.email == payload.email.strip().lower())).first():
        raise CareIQError("CONFLICT", "Username or email already exists.", 409)
    user = User(
        username=uname,
        display_name=payload.display_name.strip(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        department_code=payload.department_code,
        is_active=True,
        is_demo_account=False,
        created_at_utc=utc_iso(),
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role=payload.role, hospital_id=payload.hospital_id))
    record_audit_event(
        db,
        entity_type="user",
        entity_id=user.id,
        event_type="USER_CREATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=payload.hospital_id,
        diff={"username": uname, "role": payload.role, "hospital_id": payload.hospital_id},
    )
    db.commit()
    return {"id": user.id, "username": user.username, "role": payload.role, "hospital_id": payload.hospital_id}


@router.get("/clinicians")
def list_clinicians(
    hospital_id: str | None = None,
    department_code: str | None = None,
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target_h = hospital_id or auth.primary_hospital_id
    if not auth.can_access_hospital(target_h):
        raise CareIQError("FORBIDDEN", "Not authorized for requested hospital clinicians.", 403)
    users = (
        db.query(User)
        .join(UserRole, UserRole.user_id == User.id)
        .filter(
            UserRole.hospital_id == target_h,
            User.is_active.is_(True),
            UserRole.role.in_(["sending_clinician", "receiving_clinician", "discharge_clinician", "infection_reviewer"]),
        )
        .distinct()
        .all()
    )
    items = [
        {
            "id": u.id,
            "username": u.username,
            "display_name": u.display_name,
            "department_code": u.department_code,
        }
        for u in users
        if not department_code or u.department_code == department_code or u.department_code is None
    ]
    return {"items": items, "total": len(items)}


@router.get("/audit")
def list_audit_events(
    entity_type: str | None = None,
    entity_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    auth: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(AuditEvent)
    if not auth.has_role("admin"):
        q = q.filter(AuditEvent.hospital_id.in_(list(auth.hospital_ids)))
    else:
        q = q.filter(
            (AuditEvent.hospital_id.in_(list(auth.hospital_ids))) | (AuditEvent.hospital_id.is_(None))
        )
    if entity_type:
        q = q.filter(AuditEvent.entity_type == entity_type)
    if entity_id:
        q = q.filter(AuditEvent.entity_id == entity_id)
    total = q.count()
    rows = (
        q.order_by(AuditEvent.created_at_utc.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "actor_id": r.actor_id,
                "actor_role": r.actor_role,
                "hospital_id": r.hospital_id,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "event_type": r.event_type,
                "reason": r.reason,
                "request_id": r.request_id,
                "sanitized_diff": json.loads(r.sanitized_diff_json or "{}"),
                "created_at_utc": r.created_at_utc,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
