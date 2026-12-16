"""SQLite append-only integrity triggers for audit_events."""

from __future__ import annotations

from sqlalchemy import Connection, text

AUDIT_TRIGGERS = [
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_update
    BEFORE UPDATE ON audit_events
    BEGIN
        SELECT RAISE(ABORT, 'audit_events is append-only; UPDATE is prohibited');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_delete
    BEFORE DELETE ON audit_events
    BEGIN
        SELECT RAISE(ABORT, 'audit_events is append-only; DELETE is prohibited');
    END;
    """,
]


def install_audit_triggers(conn: Connection) -> None:
    if conn.dialect.name != "sqlite":
        return
    for stmt in AUDIT_TRIGGERS:
        conn.execute(text(stmt))
