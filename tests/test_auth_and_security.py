"""Phase 02 + CR-03 tests: admin-only auth lifecycle, non-admin rejection, rate limit, CSRF, cross-hospital scope, no secret exposure."""

from __future__ import annotations

import json

from tests.conftest import ensure_scoped_admin, login_as


def test_unauthenticated_requests_denied(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/hospitals").status_code == 401
    assert client.get("/api/v1/audit").status_code == 401
    assert client.get("/api/v1/ai/status").status_code == 401
    assert client.get("/api/v1/dashboard/overview").status_code == 401
    assert client.get("/api/v1/ambulances").status_code == 401
    assert client.get("/api/v1/emergency").status_code == 401
    assert client.get("/api/v1/agents/executions").status_code == 401
    body = client.get("/api/v1/auth/me").json()
    assert set(body.keys()) >= {"code", "message", "field_errors", "request_id"}


def test_legacy_non_admin_logins_strictly_rejected(client):
    for legacy in ("dr.sender", "dr.receiver", "dr.hospa", "mgr.beds", "ic.reviewer"):
        r = client.post("/api/v1/auth/login", json={"username": legacy, "password": "CareIQ@Demo2026!"})
        assert r.status_code == 403, f"Legacy account {legacy} must be blocked under CR-03 admin-only login!"
        assert r.json()["code"] == "ADMIN_ONLY_ACCESS"

    # Public demo-accounts endpoint must NOT leak usernames or passwords
    da = client.get("/api/v1/auth/demo-accounts").json()
    assert da["admin_only"] is True
    assert da["accounts"] == []


def test_login_logout_session_lifecycle(client):
    me = login_as(client, "admin.careiq")
    assert me["user"]["username"] == "admin.careiq"
    assert "admin" in me["role_names"]
    assert me["admin_only_mode"] is True
    assert "csrf_token" in me and len(me["csrf_token"]) >= 20
    assert "password" not in json.dumps(me).lower()

    resp_me = client.get("/api/v1/auth/me")
    assert resp_me.status_code == 200

    # Logout without CSRF must be blocked (403)
    saved_csrf = client.headers.pop("X-CSRF-Token", None)
    assert client.post("/api/v1/auth/logout").status_code == 403

    # Logout with valid CSRF succeeds and revokes session
    client.headers["X-CSRF-Token"] = saved_csrf
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_wrong_credentials_and_rate_limiting(client):
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"username": "admin.careiq", "password": "WrongPassword!"})
        assert r.status_code == 401
        assert r.json()["code"] == "INVALID_CREDENTIALS"

    # 6th attempt must be rate-limited (429)
    r6 = client.post("/api/v1/auth/login", json={"username": "admin.careiq", "password": "WrongPassword!"})
    assert r6.status_code == 429
    assert r6.json()["code"] == "RATE_LIMITED"


def test_rbac_and_cross_hospital_scope(client):
    # Scoped admin limited to hosp-rural-01 cannot access hosp-spec-b resources
    ensure_scoped_admin("admin.rural.only", ["hosp-rural-01"])
    login_as(client, "admin.rural.only")
    assert client.get("/api/v1/clinicians?hospital_id=hosp-spec-b").status_code == 403
    r_forb = client.post(
        "/api/v1/admin/users",
        json={
            "username": "rogue.user",
            "display_name": "Rogue",
            "email": "rogue@demo.careiq.local",
            "password": "VeryLongPassword!2026",
            "role": "bed_manager",
            "hospital_id": "hosp-dist-c",
        },
    )
    assert r_forb.status_code == 403

    # Full demo admin can read users and update settings in scope
    login_as(client, "admin.careiq")
    assert client.get("/api/v1/admin/users").status_code == 200
    r_ok = client.put(
        "/api/v1/settings/bed_policy",
        json={"value": {"cleaning_minutes_default": 40, "reservation_ttl_minutes": 180, "availability_stale_minutes": 120, "shortage_buffer_ratio": 0.9, "watch_utilization_ratio": 0.8}, "reason": "demo policy update"},
    )
    assert r_ok.status_code == 200


def test_ai_status_never_exposes_api_key(client):
    login_as(client, "admin.careiq")
    resp = client.get("/api/v1/ai/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["active_mode"] == "MANUAL_TEMPLATE"
    assert body["configured"] is False
    assert "gemini_api_key" not in json.dumps(body).lower()
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("X-Request-ID")
