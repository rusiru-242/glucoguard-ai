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
