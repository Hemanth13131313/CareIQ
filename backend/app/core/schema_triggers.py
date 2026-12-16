"""Append-only integrity triggers for audit_events (SQLite and PostgreSQL)."""

from __future__ import annotations

from sqlalchemy import Connection, text

SQLITE_AUDIT_TRIGGERS = [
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

POSTGRES_AUDIT_TRIGGERS = [
    """
    CREATE OR REPLACE FUNCTION careiq_prevent_audit_mutation()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'audit_events is append-only; % is prohibited', TG_OP;
    END;
    $$ LANGUAGE plpgsql;
    """,
    "DROP TRIGGER IF EXISTS trg_audit_events_no_update ON audit_events;",
    """
    CREATE TRIGGER trg_audit_events_no_update
    BEFORE UPDATE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION careiq_prevent_audit_mutation();
    """,
    "DROP TRIGGER IF EXISTS trg_audit_events_no_delete ON audit_events;",
    """
    CREATE TRIGGER trg_audit_events_no_delete
    BEFORE DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION careiq_prevent_audit_mutation();
    """,
]


def install_audit_triggers(conn: Connection) -> None:
    if conn.dialect.name == "sqlite":
        for stmt in SQLITE_AUDIT_TRIGGERS:
            conn.execute(text(stmt))
    elif conn.dialect.name == "postgresql":
        for stmt in POSTGRES_AUDIT_TRIGGERS:
            conn.execute(text(stmt))
