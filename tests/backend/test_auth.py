"""JWT authentication tests: HS256 signing, /auth/login, /auth/me, and AUTH_REQUIRED."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.auth import JWTError, create_access_token, verify_access_token
from backend.app.config import Settings
from backend.app.main import create_app


def test_jwt_roundtrip_and_expiry() -> None:
    token, expires_in = create_access_token("Rusiru", "test-secret", expires_minutes=10, now=1000)
    assert expires_in == 600
    payload = verify_access_token(token, "test-secret", now=1500)
    assert payload["sub"] == "Rusiru"
    assert payload["exp"] == 1600

    with pytest.raises(JWTError, match="expired"):
        verify_access_token(token, "test-secret", now=1600)
    with pytest.raises(JWTError, match="signature"):
        verify_access_token(token, "wrong-secret", now=1500)
    with pytest.raises(JWTError, match="three"):
        verify_access_token("not-a-jwt", "test-secret", now=1500)


def test_auth_login_me_and_protected_endpoints(tmp_path: Path, registry: object) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'auth.db'}",
        jobs_dir=tmp_path / "jobs",
        jwt_secret="unit-test-secret",
        auth_required=True,
        rate_limit_enabled=False,
    )
    app = create_app(settings=settings, registry=registry)  # type: ignore[arg-type]
    with TestClient(app) as client:
        # Protected route rejects missing token when AUTH_REQUIRED=true
        r = client.get("/api/v1/models")
        assert r.status_code == 401

        # Wrong password -> 401
        bad = client.post("/api/v1/auth/login", json={"username": "Rusiru", "password": "wrong"})
        assert bad.status_code == 401

        # Valid login -> signed HS256 JWT
        ok = client.post(
            "/api/v1/auth/login", json={"username": "Rusiru", "password": "Rusiru@123"}
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["token_type"] == "bearer"
        assert body["username"] == "Rusiru"
        token = body["access_token"]
        assert token.count(".") == 2

        # /auth/me verifies the JWT
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["username"] == "Rusiru"

        # Protected route succeeds with valid Bearer JWT
        allowed = client.get("/api/v1/models", headers={"Authorization": f"Bearer {token}"})
        assert allowed.status_code == 200

        # Tampered JWT -> 401
        tampered = client.get(
            "/api/v1/models", headers={"Authorization": f"Bearer {token}tampered"}
        )
        assert tampered.status_code == 401


def test_account_scoped_saved_reports_crud_and_isolation(tmp_path: Path, registry: object) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'reports.db'}",
        jobs_dir=tmp_path / "jobs",
        jwt_secret="unit-test-secret",
        rate_limit_enabled=False,
    )
    app = create_app(settings=settings, registry=registry)  # type: ignore[arg-type]
    with TestClient(app) as client:
        # Unauthenticated -> 401
        assert client.get("/api/v1/reports").status_code == 401

        login = client.post(
            "/api/v1/auth/login", json={"username": "Rusiru", "password": "Rusiru@123"}
        )
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Save a patient report and a batch report for Rusiru
        r1 = client.put(
            "/api/v1/reports/rep-p1",
            headers=headers,
            json={"kind": "patient", "saved": False, "payload": {"patientName": "demo-P1"}},
        )
        assert r1.status_code == 200
        assert r1.json()["username"] == "Rusiru"

        r2 = client.put(
            "/api/v1/reports/batch-001",
            headers=headers,
            json={"kind": "batch", "saved": True, "payload": {"datasetName": "people.csv"}},
        )
        assert r2.status_code == 200

        # List all, patient only, batch only
        assert len(client.get("/api/v1/reports", headers=headers).json()["items"]) == 2
        assert len(client.get("/api/v1/reports?kind=patient", headers=headers).json()["items"]) == 1
        assert len(client.get("/api/v1/reports?kind=batch", headers=headers).json()["items"]) == 1

        # Another account's JWT cannot read, overwrite, patch, or delete Rusiru's reports
        other_token, _ = create_access_token("OtherUser", "unit-test-secret")
        other_headers = {"Authorization": f"Bearer {other_token}"}
        assert client.get("/api/v1/reports", headers=other_headers).json()["items"] == []
        assert (
            client.put(
                "/api/v1/reports/rep-p1",
                headers=other_headers,
                json={"kind": "patient", "saved": True, "payload": {}},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/v1/reports/rep-p1", headers=other_headers, json={"saved": True}
            ).status_code
            == 404
        )
        assert client.delete("/api/v1/reports/rep-p1", headers=other_headers).status_code == 404

        # Patch saved flag and delete as Rusiru
        patched = client.patch("/api/v1/reports/rep-p1", headers=headers, json={"saved": True})
        assert patched.status_code == 200
        assert patched.json()["saved"] is True

        deleted = client.delete("/api/v1/reports/rep-p1", headers=headers)
        assert deleted.status_code == 204
        assert len(client.get("/api/v1/reports", headers=headers).json()["items"]) == 1
