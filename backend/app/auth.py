"""Minimal RFC 7519 HS256 JWT helper using Python's standard library only.

No third-party dependency is required, keeping ``requirements-lock.txt`` and the container
runtime minimal. Tokens are signed with HMAC-SHA256 using ``Settings.jwt_secret``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


class JWTError(ValueError):
    """Raised when a JWT is malformed, has an invalid signature, or has expired."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + pad)
    except Exception as exc:
        raise JWTError("Malformed base64url segment") from exc


def create_access_token(
    subject: str,
    secret: str,
    expires_minutes: int = 480,
    now: int | None = None,
) -> tuple[str, int]:
    """Return ``(jwt_token, expires_in_seconds)`` signed with HS256."""
    issued = int(time.time()) if now is None else now
    expires_in = max(60, int(expires_minutes) * 60)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": subject, "iat": issued, "exp": issued + expires_in}
    h_seg = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_seg}.{p_seg}.{_b64url_encode(sig)}", expires_in


def verify_access_token(token: str, secret: str, now: int | None = None) -> dict[str, Any]:
    """Verify an HS256 JWT signature and ``exp`` claim; return its payload dict."""
    parts = token.split(".")
    if len(parts) != 3:
        raise JWTError("Token must have three dot-separated segments")
    h_seg, p_seg, s_seg = parts
    try:
        header = json.loads(_b64url_decode(h_seg).decode("utf-8"))
    except Exception as exc:
        raise JWTError("Invalid JWT header") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise JWTError("Unsupported JWT algorithm")

    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(s_seg)
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise JWTError("Invalid JWT signature")

    try:
        payload = json.loads(_b64url_decode(p_seg).decode("utf-8"))
    except Exception as exc:
        raise JWTError("Invalid JWT payload") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("sub"), str):
        raise JWTError("JWT payload missing subject")

    exp = payload.get("exp")
    current = int(time.time()) if now is None else now
    if not isinstance(exp, int) or exp <= current:
        raise JWTError("JWT has expired")
    return payload


__all__ = ["JWTError", "create_access_token", "verify_access_token"]
