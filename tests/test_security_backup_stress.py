"""Phase 12 & 13 tests: backup/restore integrity (A20), secret scan, XSS safety, and 10 full synthetic journeys stress target."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from scripts.backup_restore import backup_sqlite, restore_sqlite
from tests.conftest import ensure_scoped_admin, login_as

ROOT = Path(__file__).resolve().parents[1]


def test_backup_and_restore_into_separate_db(isolated_env, tmp_path: Path):
    src_db = isolated_env["db_file"]
    backup_file = tmp_path / "careiq_backup.db"
    restored_file = tmp_path / "careiq_restored.db"

    binfo = backup_sqlite(src_db, backup_file)
    assert binfo["integrity_check"] == "ok"
    assert binfo["table_count"] >= 25

    rinfo = restore_sqlite(backup_file, restored_file)
    assert rinfo["integrity_check"] == "ok"
    assert rinfo["patients"] == 12
    assert rinfo["beds"] == 139

    conn = sqlite3.connect(str(restored_file))
    try:
        # Confirm append-only trigger survived backup/restore!
        triggers = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()]
        assert "trg_audit_events_no_update" in triggers
        assert "trg_audit_events_no_delete" in triggers
    finally:
        conn.close()


def test_no_hardcoded_api_keys_or_secrets_in_source():
    patterns = [
        re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
        re.compile(r"sk-[0-9A-Za-z]{25,}"),
        re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"),
    ]
    scan_dirs = [ROOT / "backend" / "app", ROOT / "frontend" / "src", ROOT / "scripts", ROOT / "evaluation"]
    for sdir in scan_dirs:
        if not sdir.exists():
            continue
        for f in sdir.rglob("*"):
            if f.is_file() and f.suffix in {".py", ".ts", ".tsx", ".js", ".json", ".css"}:
                txt = f.read_text(encoding="utf-8", errors="ignore")
                for pat in patterns:
                    assert not pat.search(txt), f"Potential secret pattern matched in {f}"


def test_xss_payload_stored_safely_and_no_html_injection_in_api(client):
    login_as(client, "admin.careiq")
    xss = "<script>alert('xss')</script>"
    r = client.post(
        "/api/v1/patients",
        json={"full_name": xss, "age": 33, "sex": "F", "is_synthetic_confirmed": True},
    )
    assert r.status_code == 201
    assert "application/json" in r.headers["content-type"]
    # SQLi probe on patient search must be safely parameterized
    sqli = client.get("/api/v1/patients?search=' OR 1=1 --")
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0


def test_ten_synthetic_referral_journeys_stress_latency(client):
    """Stress check: 10 sequential synthetic referral assess+match+review+send journeys, measuring local latency."""
    ensure_scoped_admin("admin.rural.stress", ["hosp-rural-01"])
    login_as(client, "admin.rural.stress")
    latencies = []
    for i in range(10):
        t0 = time.monotonic()
        pat = client.post(
            "/api/v1/patients",
            json={"full_name": f"Stress Synth Patient {i}", "age": 40 + i, "sex": "M" if i % 2 == 0 else "F", "is_synthetic_confirmed": True},
        )
        assert pat.status_code == 201
        pid = pat.json()["id"]
        enc_id = pat.json()["initial_encounter"]["id"]
        ref = client.post(
            "/api/v1/referrals",
            json={
                "patient_id": pid,
                "encounter_id": enc_id,
                "required_department_code": "CARDIOLOGY",
                "required_care_level": "SPECIALIST",
                "required_bed_type": "ICU",
                "needs_emergency": True,
                "needs_icu": True,
                "intake_snapshot": {"chief_complaint": "Chest pain", "vitals": {"bp": "92/60", "spo2": 89, "hr": 122}, "history": ["HTN"], "allergies": []},
            },
        )
        assert ref.status_code == 201
        rid = ref.json()["id"]
        cands = client.get(f"/api/v1/referrals/{rid}/candidates")
        assert cands.status_code == 200 and cands.json()["recommended_hospital_id"] == "hosp-spec-b"
        rev = client.post(f"/api/v1/referrals/{rid}/review", json={"decision": "APPROVE", "priority_final": "CRITICAL", "receiving_hospital_id": "hosp-spec-b"})
        assert rev.status_code == 200
        sent = client.post(f"/api/v1/referrals/{rid}/send", json={"acknowledge_missing_info": True})
        assert sent.status_code == 200
        latencies.append((time.monotonic() - t0) * 1000)

    avg_ms = sum(latencies) / len(latencies)
    assert avg_ms < 5000, f"Average journey latency unexpectedly high: {avg_ms:.1f}ms"
