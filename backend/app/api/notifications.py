"""Admin-protected Notifications Center API (CR-01 / CR-05)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db, utc_iso
from app.core.errors import CareIQError
from app.models import Notification
from app.security.auth import AuthenticatedUser, require_roles

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    _auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(Notification)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    rows = q.order_by(Notification.created_at_utc.desc()).limit(limit).all()
    unread_count = db.query(Notification).filter(Notification.is_read.is_(False)).count()
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "category": n.category,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "entity_type": n.entity_type,
                "entity_id": n.entity_id,
                "action_url": n.action_url,
                "is_read": n.is_read,
                "read_at_utc": n.read_at_utc,
                "created_at_utc": n.created_at_utc,
            }
            for n in rows
        ],
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    ntf = db.get(Notification, notification_id)
    if ntf is None:
        raise CareIQError("NOT_FOUND", "Notification not found.", 404)
    ntf.is_read = True
    ntf.read_by_admin_id = auth.id
    ntf.read_at_utc = utc_iso()
    db.commit()
    return {"id": ntf.id, "is_read": True}


@router.post("/read-all")
def mark_all_notifications_read(
    auth: AuthenticatedUser = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    now = utc_iso()
    updated = (
        db.query(Notification)
        .filter(Notification.is_read.is_(False))
        .update({"is_read": True, "read_by_admin_id": auth.id, "read_at_utc": now})
    )
    db.commit()
    return {"marked_read": updated}
