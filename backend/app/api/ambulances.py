"""Admin-protected Ambulance Driver Directory & Assignment API (CR-04)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import (
    Ambulance,
    AmbulanceAssignment,
    EmergencyCase,
    EmergencyStatusHistory,
    Hospital,
    Referral,
)
from app.security.auth import AuthenticatedUser, require_roles
from app.services.audit import record_audit_event
from app.services.cr_helpers import create_notification, validate_phone

router = APIRouter(prefix="/api/v1/ambulances", tags=["ambulances"])


class AmbulanceCreateRequest(BaseModel):
    driver_code: str = Field(min_length=3, max_length=40)
    driver_name: str = Field(min_length=2, max_length=160)
    primary_phone: str = Field(min_length=7, max_length=40)
    alt_phone: str | None = Field(default=None, max_length=40)
    vehicle_reg_no: str = Field(min_length=3, max_length=40)
    service_provider: str = Field(min_length=2, max_length=160)
    hospital_id: str | None = Field(default=None, max_length=64)
    service_area: str = Field(min_length=2, max_length=160)
    city_or_district: str = Field(min_length=2, max_length=120)
    ambulance_type: str = Field(default="BLS", pattern="^(BLS|ALS|PATIENT_TRANSPORT|CRITICAL_CARE|OTHER)$")
    availability_status: str = Field(
        default="UNKNOWN",
        pattern="^(AVAILABLE|ASSIGNED|ON_TRIP|UNAVAILABLE|UNDER_MAINTENANCE|UNKNOWN)$",
    )
    is_publicly_listed: bool = False
    is_synthetic_demo: bool = True
    admin_notes: str | None = Field(default=None, max_length=600)


class AmbulanceUpdateRequest(AmbulanceCreateRequest):
    version: int | None = None


class AmbulanceStatusRequest(BaseModel):
    availability_status: str = Field(
        pattern="^(AVAILABLE|ASSIGNED|ON_TRIP|UNAVAILABLE|UNDER_MAINTENANCE|UNKNOWN)$"
    )
    admin_notes: str | None = Field(default=None, max_length=600)


class AmbulanceAssignRequest(BaseModel):
    emergency_case_id: str | None = Field(default=None, max_length=64)
    referral_id: str | None = Field(default=None, max_length=64)
    dispatch_confirmed: bool = False
    notes: str | None = Field(default=None, max_length=600)
    on_behalf_of_clinician: str | None = Field(default=None, max_length=160)


class AssignmentStatusRequest(BaseModel):
    status: str = Field(pattern="^(ON_TRIP|COMPLETED|CANCELLED)$")
    dispatch_confirmed: bool | None = None
    notes: str | None = Field(default=None, max_length=600)


def _serialize_assignment(a: AmbulanceAssignment, amb_code_map: dict[str, str]) -> dict:
    return {
        "id": a.id,
        "ambulance_id": a.ambulance_id,
        "driver_code": amb_code_map.get(a.ambulance_id, a.ambulance_id),
        "emergency_case_id": a.emergency_case_id,
        "referral_id": a.referral_id,
        "status": a.status,
        "assigned_by_admin_id": a.assigned_by_admin_id,
        "dispatch_confirmed": a.dispatch_confirmed,
        "notes": a.notes,
        "assigned_at_utc": a.assigned_at_utc,
        "updated_at_utc": a.updated_at_utc,
        "closed_at_utc": a.closed_at_utc,
    }


def _serialize_ambulance(a: Ambulance, hosp_map: dict[str, str], active_asg: AmbulanceAssignment | None = None) -> dict:
    return {
        "id": a.id,
        "driver_code": a.driver_code,
        "driver_name": a.driver_name,
        "primary_phone": a.primary_phone,
        "alt_phone": a.alt_phone,
        "vehicle_reg_no": a.vehicle_reg_no,
        "service_provider": a.service_provider,
        "hospital_id": a.hospital_id,
        "hospital_name": hosp_map.get(a.hospital_id or "", None),
        "service_area": a.service_area,
        "city_or_district": a.city_or_district,
        "ambulance_type": a.ambulance_type,
        "availability_status": a.availability_status,
        "is_publicly_listed": a.is_publicly_listed,
        "is_active": a.is_active,
        "is_synthetic_demo": a.is_synthetic_demo,
        "admin_notes": a.admin_notes,
        "last_availability_update_utc": a.last_availability_update_utc,
        "active_assignment": (
            {
                "id": active_asg.id,
                "status": active_asg.status,
                "emergency_case_id": active_asg.emergency_case_id,
                "referral_id": active_asg.referral_id,
                "dispatch_confirmed": active_asg.dispatch_confirmed,
                "assigned_at_utc": active_asg.assigned_at_utc,
            }
            if active_asg
            else None
        ),
        "version": a.version,
        "created_at_utc": a.created_at_utc,
        "updated_at_utc": a.updated_at_utc,
    }


@router.get("")
def list_ambulances(
    q: str | None = Query(default=None),
    service_area: str | None = Query(default=None),
    availability_status: str | None = Query(default=None),
    ambulance_type: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Ambulance)
    if not include_inactive:
        query = query.filter(Ambulance.is_active.is_(True))
    if service_area and service_area.strip():
        query = query.filter(Ambulance.service_area.ilike(f"%{service_area.strip()}%"))
    if availability_status and availability_status != "ALL":
        query = query.filter(Ambulance.availability_status == availability_status)
    if ambulance_type and ambulance_type != "ALL":
        query = query.filter(Ambulance.ambulance_type == ambulance_type)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Ambulance.driver_name.ilike(like),
                Ambulance.driver_code.ilike(like),
                Ambulance.primary_phone.ilike(like),
                Ambulance.vehicle_reg_no.ilike(like),
                Ambulance.service_provider.ilike(like),
            )
        )
    rows = query.order_by(Ambulance.driver_code.asc()).all()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    active_map = {
        a.ambulance_id: a
        for a in db.query(AmbulanceAssignment).filter(AmbulanceAssignment.status.in_(["ACTIVE", "ON_TRIP"])).all()
    }
    return {
        "items": [_serialize_ambulance(r, hosp_map, active_map.get(r.id)) for r in rows],
        "total": len(rows),
        "note": "Manual availability records — verify timestamp before dispatch. Synthetic demo phones are non-dialable placeholders.",
    }


@router.get("/assignments/history")
def list_all_assignments(
    ambulance_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(AmbulanceAssignment)
    if ambulance_id:
        q = q.filter(AmbulanceAssignment.ambulance_id == ambulance_id)
    if status and status != "ALL":
        q = q.filter(AmbulanceAssignment.status == status)
    rows = q.order_by(AmbulanceAssignment.assigned_at_utc.desc()).limit(limit).all()
    code_map = {a.id: a.driver_code for a in db.query(Ambulance).all()}
    return {"items": [_serialize_assignment(r, code_map) for r in rows]}


@router.post("", status_code=201)
def create_ambulance(
    payload: AmbulanceCreateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    dcode = payload.driver_code.strip().upper()
    vreg = payload.vehicle_reg_no.strip().upper()
    if db.query(Ambulance).filter(or_(Ambulance.driver_code == dcode, Ambulance.vehicle_reg_no == vreg)).first():
        raise CareIQError("DUPLICATE_AMBULANCE", "An ambulance with this driver ID or vehicle registration already exists.", 409)
    p1 = validate_phone(payload.primary_phone, "Primary contact number")
    p2 = validate_phone(payload.alt_phone, "Alternative contact number") if payload.alt_phone and payload.alt_phone.strip() else None
    if payload.hospital_id and db.get(Hospital, payload.hospital_id) is None:
        raise CareIQError("INVALID_HOSPITAL", "Associated hospital not found.", 422)
    now = utc_iso()
    amb = Ambulance(
        driver_code=dcode,
        driver_name=payload.driver_name.strip(),
        primary_phone=p1,
        alt_phone=p2,
        vehicle_reg_no=vreg,
        service_provider=payload.service_provider.strip(),
        hospital_id=payload.hospital_id,
        service_area=payload.service_area.strip(),
        city_or_district=payload.city_or_district.strip(),
        ambulance_type=payload.ambulance_type,
        availability_status=payload.availability_status,
        is_publicly_listed=payload.is_publicly_listed,
        is_active=True,
        is_synthetic_demo=payload.is_synthetic_demo,
        admin_notes=(payload.admin_notes or "").strip() or None,
        last_availability_update_utc=now,
        created_at_utc=now,
        updated_at_utc=now,
    )
    db.add(amb)
    db.flush()
    record_audit_event(
        db,
        entity_type="ambulance",
        entity_id=amb.id,
        event_type="AMBULANCE_CREATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=amb.hospital_id or auth.primary_hospital_id,
        diff={"driver_code": dcode, "vehicle_reg_no": vreg, "ambulance_type": amb.ambulance_type},
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"ambulance": _serialize_ambulance(amb, hosp_map)}


@router.put("/{ambulance_id}")
def update_ambulance(
    ambulance_id: str,
    payload: AmbulanceUpdateRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    amb = db.get(Ambulance, ambulance_id)
    if amb is None:
        raise CareIQError("NOT_FOUND", "Ambulance record not found.", 404)
    if payload.version is not None and amb.version != payload.version:
        raise CareIQError("STALE_VERSION", "This ambulance record was modified elsewhere. Refresh and retry.", 409)
    dcode = payload.driver_code.strip().upper()
    vreg = payload.vehicle_reg_no.strip().upper()
    dup = (
        db.query(Ambulance)
        .filter(Ambulance.id != ambulance_id, or_(Ambulance.driver_code == dcode, Ambulance.vehicle_reg_no == vreg))
        .first()
    )
    if dup is not None:
        raise CareIQError("DUPLICATE_AMBULANCE", "Another record already uses that driver ID or vehicle registration.", 409)
    p1 = validate_phone(payload.primary_phone, "Primary contact number")
    p2 = validate_phone(payload.alt_phone, "Alternative contact number") if payload.alt_phone and payload.alt_phone.strip() else None
    if payload.hospital_id and db.get(Hospital, payload.hospital_id) is None:
        raise CareIQError("INVALID_HOSPITAL", "Associated hospital not found.", 422)
    now = utc_iso()
    amb.driver_code = dcode
    amb.driver_name = payload.driver_name.strip()
    amb.primary_phone = p1
    amb.alt_phone = p2
    amb.vehicle_reg_no = vreg
    amb.service_provider = payload.service_provider.strip()
    amb.hospital_id = payload.hospital_id
    amb.service_area = payload.service_area.strip()
    amb.city_or_district = payload.city_or_district.strip()
    amb.ambulance_type = payload.ambulance_type
    if amb.availability_status != payload.availability_status:
        amb.availability_status = payload.availability_status
        amb.last_availability_update_utc = now
    amb.is_publicly_listed = payload.is_publicly_listed
    amb.is_synthetic_demo = payload.is_synthetic_demo
    amb.admin_notes = (payload.admin_notes or "").strip() or None
    amb.updated_at_utc = now
    amb.version += 1
    record_audit_event(
        db,
        entity_type="ambulance",
        entity_id=amb.id,
        event_type="AMBULANCE_UPDATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=amb.hospital_id or auth.primary_hospital_id,
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    active_asg = db.query(AmbulanceAssignment).filter(AmbulanceAssignment.ambulance_id == amb.id, AmbulanceAssignment.status.in_(["ACTIVE", "ON_TRIP"])).first()
    return {"ambulance": _serialize_ambulance(amb, hosp_map, active_asg)}


@router.patch("/{ambulance_id}/status")
def update_ambulance_status(
    ambulance_id: str,
    payload: AmbulanceStatusRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    amb = db.get(Ambulance, ambulance_id)
    if amb is None:
        raise CareIQError("NOT_FOUND", "Ambulance record not found.", 404)
    active = (
        db.query(AmbulanceAssignment)
        .filter(AmbulanceAssignment.ambulance_id == amb.id, AmbulanceAssignment.status.in_(["ACTIVE", "ON_TRIP"]))
        .first()
    )
    if active is not None and payload.availability_status == "AVAILABLE":
        raise CareIQError(
            "ACTIVE_ASSIGNMENT_EXISTS",
            "Complete or cancel the active trip assignment before marking this ambulance AVAILABLE.",
            409,
        )
    now = utc_iso()
    prev = amb.availability_status
    amb.availability_status = payload.availability_status
    if payload.admin_notes is not None:
        amb.admin_notes = payload.admin_notes.strip() or None
    amb.last_availability_update_utc = now
    amb.updated_at_utc = now
    amb.version += 1
    record_audit_event(
        db,
        entity_type="ambulance",
        entity_id=amb.id,
        event_type="AMBULANCE_STATUS_CHANGED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=amb.hospital_id or auth.primary_hospital_id,
        diff={"from": prev, "to": amb.availability_status},
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"ambulance": _serialize_ambulance(amb, hosp_map, active)}


@router.patch("/{ambulance_id}/toggle-active")
def toggle_ambulance_active(
    ambulance_id: str,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    amb = db.get(Ambulance, ambulance_id)
    if amb is None:
        raise CareIQError("NOT_FOUND", "Ambulance record not found.", 404)
    if amb.is_active:
        active = (
            db.query(AmbulanceAssignment)
            .filter(AmbulanceAssignment.ambulance_id == amb.id, AmbulanceAssignment.status.in_(["ACTIVE", "ON_TRIP"]))
            .first()
        )
        if active is not None:
            raise CareIQError("ACTIVE_ASSIGNMENT_EXISTS", "Cannot deactivate an ambulance with an active trip.", 409)
    amb.is_active = not amb.is_active
    amb.updated_at_utc = utc_iso()
    amb.version += 1
    record_audit_event(
        db,
        entity_type="ambulance",
        entity_id=amb.id,
        event_type="AMBULANCE_ACTIVATED" if amb.is_active else "AMBULANCE_DEACTIVATED",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=amb.hospital_id or auth.primary_hospital_id,
    )
    db.commit()
    hosp_map = {h.id: h.name for h in db.query(Hospital).all()}
    return {"ambulance": _serialize_ambulance(amb, hosp_map)}


@router.post("/{ambulance_id}/assign", status_code=201)
def assign_ambulance(
    ambulance_id: str,
    payload: AmbulanceAssignRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Atomically assign an ambulance to an emergency case or referral.

    Uses SQLite BEGIN IMMEDIATE + partial unique index uq_ambulance_active_assignment
    to prevent concurrent double-booking.
    """
    if not payload.emergency_case_id and not payload.referral_id:
        raise CareIQError("TARGET_REQUIRED", "Provide an emergency_case_id or referral_id to assign.", 422)

    bind = db.get_bind()
    if bind.dialect.name == "sqlite":
        try:
            db.execute(text("BEGIN IMMEDIATE"))
        except Exception:
            db.rollback()
            raise CareIQError("AMBULANCE_CONFLICT", "Concurrent assignment conflict; please retry.", 409)

    try:
        amb = db.get(Ambulance, ambulance_id)
        if amb is None or not amb.is_active:
            raise CareIQError("NOT_FOUND", "Active ambulance record not found.", 404)
        if amb.availability_status in ("UNAVAILABLE", "UNDER_MAINTENANCE", "ASSIGNED", "ON_TRIP"):
            raise CareIQError(
                "AMBULANCE_UNAVAILABLE",
                f"Ambulance {amb.driver_code} is currently {amb.availability_status} and cannot be assigned.",
                409,
            )
        existing_active = (
            db.query(AmbulanceAssignment)
            .filter(AmbulanceAssignment.ambulance_id == amb.id, AmbulanceAssignment.status.in_(["ACTIVE", "ON_TRIP"]))
            .first()
        )
        if existing_active is not None:
            raise CareIQError(
                "AMBULANCE_ALREADY_ASSIGNED",
                f"Ambulance {amb.driver_code} already has an active trip assignment.",
                409,
            )

        ecase = None
        if payload.emergency_case_id:
            ecase = db.get(EmergencyCase, payload.emergency_case_id)
            if ecase is None:
                raise CareIQError("NOT_FOUND", "Emergency case not found.", 404)
            if ecase.status in ("CLOSED", "CANCELLED"):
                raise CareIQError("EMERGENCY_CLOSED", f"Cannot assign an ambulance to a {ecase.status} emergency case.", 409)
        if payload.referral_id and db.get(Referral, payload.referral_id) is None:
            raise CareIQError("NOT_FOUND", "Referral not found.", 404)

        now = utc_iso()
        asg = AmbulanceAssignment(
            ambulance_id=amb.id,
            emergency_case_id=payload.emergency_case_id,
            referral_id=payload.referral_id,
            status="ACTIVE",
            assigned_by_admin_id=auth.id,
            dispatch_confirmed=payload.dispatch_confirmed,
            notes=(payload.notes or "").strip() or None,
            assigned_at_utc=now,
            updated_at_utc=now,
        )
        db.add(asg)
        db.flush()

        amb.availability_status = "ASSIGNED"
        amb.last_availability_update_utc = now
        amb.updated_at_utc = now
        amb.version += 1

        if ecase is not None:
            prev_status = ecase.status
            ecase.assigned_ambulance_id = amb.id
            if ecase.status in ("CREATED", "UNDER_REVIEW", "AMBULANCE_UNAVAILABLE", "ADDITIONAL_INFO_REQUIRED", "REOPENED"):
                ecase.status = "AMBULANCE_ASSIGNED"
            ecase.last_note = (
                f"Ambulance {amb.driver_code} assigned ({'dispatch confirmed' if payload.dispatch_confirmed else 'assignment recorded — dispatch NOT yet confirmed'})."
            )
            ecase.updated_at_utc = now
            ecase.version += 1
            if prev_status != ecase.status:
                db.add(
                    EmergencyStatusHistory(
                        emergency_case_id=ecase.id,
                        from_status=prev_status,
                        to_status=ecase.status,
                        actor_admin_id=auth.id,
                        responsible_clinician_name=payload.on_behalf_of_clinician,
                        notes=ecase.last_note,
                        created_at_utc=now,
                    )
                )

        create_notification(
            db,
            category="AMBULANCE",
            severity="INFO",
            title=f"Ambulance Assigned: {amb.driver_code}",
            message=f"Assigned to {'emergency ' + ecase.case_code if ecase else 'referral ' + str(payload.referral_id)}. Dispatch confirmed: {payload.dispatch_confirmed}.",
            entity_type="ambulance_assignment",
            entity_id=asg.id,
            action_url="/admin/ambulances",
        )
        record_audit_event(
            db,
            entity_type="ambulance_assignment",
            entity_id=asg.id,
            event_type="AMBULANCE_ASSIGNED",
            actor_id=auth.id,
            actor_role="admin",
            hospital_id=amb.hospital_id or auth.primary_hospital_id,
            on_behalf_of_clinician=payload.on_behalf_of_clinician,
            diff={
                "ambulance_id": amb.id,
                "driver_code": amb.driver_code,
                "emergency_case_id": payload.emergency_case_id,
                "referral_id": payload.referral_id,
                "dispatch_confirmed": payload.dispatch_confirmed,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise CareIQError(
            "AMBULANCE_ALREADY_ASSIGNED",
            "Concurrent assignment blocked: this ambulance is already assigned to an active trip.",
            409,
        ) from exc
    except Exception:
        db.rollback()
        raise

    return {"assignment": _serialize_assignment(asg, {amb.id: amb.driver_code})}


@router.patch("/assignments/{assignment_id}/status")
def update_assignment_status(
    assignment_id: str,
    payload: AssignmentStatusRequest,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    asg = db.get(AmbulanceAssignment, assignment_id)
    if asg is None:
        raise CareIQError("NOT_FOUND", "Assignment not found.", 404)
    if asg.status in ("COMPLETED", "CANCELLED"):
        raise CareIQError("ASSIGNMENT_CLOSED", f"Assignment is already {asg.status}.", 409)
    amb = db.get(Ambulance, asg.ambulance_id)
    now = utc_iso()
    prev = asg.status
    asg.status = payload.status
    if payload.dispatch_confirmed is not None:
        asg.dispatch_confirmed = payload.dispatch_confirmed
    if payload.notes:
        asg.notes = payload.notes.strip()
    asg.updated_at_utc = now

    if amb is not None:
        if payload.status == "ON_TRIP":
            amb.availability_status = "ON_TRIP"
        else:
            asg.closed_at_utc = now
            amb.availability_status = "AVAILABLE" if amb.is_active else "UNAVAILABLE"
        amb.last_availability_update_utc = now
        amb.updated_at_utc = now
        amb.version += 1

    if payload.status == "CANCELLED" and asg.emergency_case_id and amb is not None:
        ecase = db.get(EmergencyCase, asg.emergency_case_id)
        if ecase is not None and ecase.assigned_ambulance_id == amb.id:
            ecase.assigned_ambulance_id = None
            ecase.last_note = f"Ambulance {amb.driver_code} assignment cancelled." + (f" Reason: {payload.notes.strip()}" if payload.notes else "")
            ecase.updated_at_utc = now
            ecase.version += 1
            db.add(
                EmergencyStatusHistory(
                    emergency_case_id=ecase.id,
                    from_status=ecase.status,
                    to_status=ecase.status,
                    actor_admin_id=auth.id,
                    notes=ecase.last_note,
                    created_at_utc=now,
                )
            )

    record_audit_event(
        db,
        entity_type="ambulance_assignment",
        entity_id=asg.id,
        event_type=f"AMBULANCE_TRIP_{payload.status}",
        actor_id=auth.id,
        actor_role="admin",
        hospital_id=amb.hospital_id if amb else auth.primary_hospital_id,
        diff={"from": prev, "to": payload.status, "dispatch_confirmed": asg.dispatch_confirmed},
    )
    db.commit()
    return {"assignment": _serialize_assignment(asg, {amb.id: amb.driver_code} if amb else {})}
