"""Phase 01 tests: clean schema, FK/check/unique enforcement, append-only audit, idempotent seed, health."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import Base, create_careiq_engine, get_session_factory
from app.core.schema_triggers import install_audit_triggers
from app.models import AuditEvent, Bed, Hospital, Patient, User
from app.security.passwords import hash_password, verify_password
from seed import seed_database


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db_ok"] is True
    assert "api_key" not in json.dumps(body).lower()
    assert "secret" not in json.dumps(body).lower()


def test_idempotent_seed_no_duplicates(db_session):
    before_hosp = db_session.query(Hospital).count()
    before_beds = db_session.query(Bed).count()
    before_patients = db_session.query(Patient).count()
    before_users = db_session.query(User).count()

    seed_database(db_session)

    assert db_session.query(Hospital).count() == before_hosp == 4
    assert db_session.query(Bed).count() == before_beds
    assert db_session.query(Patient).count() == before_patients == 12
    assert db_session.query(User).count() == before_users == 6
    # Verify PDF p. 11 Hospital B exact 100-bed setup (15 AVAILABLE)
    hosp_b_total = db_session.query(Bed).filter(Bed.hospital_id == "hosp-spec-b").count()
    hosp_b_avail = db_session.query(Bed).filter(Bed.hospital_id == "hosp-spec-b", Bed.status == "AVAILABLE").count()
    assert hosp_b_total == 100
    assert hosp_b_avail == 15
    # Verify Hospital A has 0 available ICU beds (PDF p. 5 & 14)
    hosp_a_icu_avail = db_session.query(Bed).filter(
        Bed.hospital_id == "hosp-dist-a", Bed.bed_type == "ICU", Bed.status == "AVAILABLE"
    ).count()
    assert hosp_a_icu_avail == 0


def test_foreign_key_and_check_constraints_enforced(db_session):
    # Invalid FK must fail
    bad_patient = Patient(
        id="pat-bad-fk",
        mrn="SYN-BAD-1",
        full_name="Ghost",
        age=40,
        sex="M",
        is_synthetic=True,
        origin_hospital_id="non-existent-hosp",
        created_by_id="usr-sender",
    )
    db_session.add(bad_patient)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Non-synthetic patient must be blocked by CHECK constraint
    non_synth = Patient(
        id="pat-real-blocked",
        mrn="SYN-BAD-2",
        full_name="Blocked Real",
        age=40,
        sex="M",
        is_synthetic=False,
        origin_hospital_id="hosp-rural-01",
        created_by_id="usr-sender",
    )
    db_session.add(non_synth)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_audit_events_are_append_only(db_session):
    ev = AuditEvent(
        id="aud-immutable-test",
        entity_type="test",
        entity_id="1",
        event_type="CREATED",
        sanitized_diff_json="{}",
    )
    db_session.add(ev)
    db_session.commit()

    with pytest.raises(IntegrityError):
        db_session.execute(text("UPDATE audit_events SET event_type = 'TAMPERED' WHERE id = 'aud-immutable-test'"))
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.execute(text("DELETE FROM audit_events WHERE id = 'aud-immutable-test'"))
        db_session.commit()
    db_session.rollback()


def test_persistence_across_engine_restart(tmp_path: Path):
    db_file = tmp_path / "restart_test.db"
    eng1 = create_careiq_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(eng1)
    with eng1.begin() as conn:
        install_audit_triggers(conn)
    with eng1.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO hospitals (id, code, name, level, address, latitude, longitude, "
                "distance_km_from_rural, has_emergency, has_icu, has_isolation, is_demo, "
                "last_updated_utc, created_at_utc) VALUES "
                "('h1', 'H1', 'Restart Test Hosp', 'LOCAL', '', 0, 0, 0, 0, 0, 0, 1, '2026-12-15T00:00:00Z', '2026-12-15T00:00:00Z')"
            )
        )
    eng1.dispose()

    eng2 = create_careiq_engine(f"sqlite:///{db_file.as_posix()}")
    with eng2.connect() as conn:
        name = conn.execute(text("SELECT name FROM hospitals WHERE id = 'h1'")).scalar()
        fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
        jm = conn.execute(text("PRAGMA journal_mode")).scalar()
    eng2.dispose()

    assert name == "Restart Test Hosp"
    assert fk == 1
    assert jm.lower() == "wal"


def test_password_hashing_scrypt():
    hashed = hash_password("StrongTestPass!2026")
    assert hashed.startswith("scrypt$")
    assert verify_password("StrongTestPass!2026", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("StrongTestPass!2026", "corrupt") is False
