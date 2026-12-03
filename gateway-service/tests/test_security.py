"""
Unit test cho security.py — JWT decode, public paths, internal path blocking.
"""
import time

import jwt
import pytest

from app import security
from app.security import AuthError, TokenClaims, decode_token, is_internal, is_public

_SECRET = "dev-only-secret-change-me-0123456789-abcdefghijklmnopqrstuvwxyz"
_ALG = "HS256"


def _make_token(sub="user-123", roles=None, exp_delta=3600, secret=_SECRET) -> str:
    payload = {
        "sub": sub,
        "roles": roles or ["ROLE_MENTEE"],
        "email": "test@example.com",
        "iat": int(time.time()),
        "exp": int(time.time()) + exp_delta,
    }
    return jwt.encode(payload, secret, algorithm=_ALG)


# ─────────────────────────────────────────────────────────────────────────────
# Public / Internal path helpers
# ─────────────────────────────────────────────────────────────────────────────

def test_login_is_public():
    assert is_public("/api/auth/login")

def test_register_is_public():
    assert is_public("/api/auth/register")

def test_refresh_is_public():
    assert is_public("/api/auth/refresh")

def test_profile_is_not_public():
    assert not is_public("/api/profile/me")

def test_internal_path_detected():
    assert is_internal("/api/auth/internal/users")

def test_non_internal_path():
    assert not is_internal("/api/auth/login")


# ─────────────────────────────────────────────────────────────────────────────
# decode_token
# ─────────────────────────────────────────────────────────────────────────────

def test_valid_token_returns_claims(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    token = _make_token()
    claims = decode_token(f"Bearer {token}")
    assert isinstance(claims, TokenClaims)
    assert claims.user_id == "user-123"
    assert "ROLE_MENTEE" in claims.roles


def test_no_authorization_returns_none():
    assert decode_token(None) is None


def test_missing_bearer_prefix_raises(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    token = _make_token()
    with pytest.raises(AuthError, match="không hợp lệ"):
        decode_token(token)   # thiếu "Bearer "


def test_expired_token_raises(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    token = _make_token(exp_delta=-1)   # đã hết hạn
    with pytest.raises(AuthError, match="hết hạn"):
        decode_token(f"Bearer {token}")


def test_wrong_secret_raises(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    token = _make_token(secret="wrong-secret-xxxxxxxxxxxxxxxxxx")
    with pytest.raises(AuthError, match="không hợp lệ"):
        decode_token(f"Bearer {token}")


def test_malformed_token_raises(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    with pytest.raises(AuthError):
        decode_token("Bearer notavalidjwt")


def test_roles_as_string_converted_to_list(monkeypatch):
    """Nếu payload roles là string đơn, phải wrap thành list."""
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    payload = {
        "sub": "u1",
        "roles": "ROLE_MENTOR",   # string, không phải list
        "exp": int(time.time()) + 3600,
    }
    token = jwt.encode(payload, _SECRET, algorithm=_ALG)
    claims = decode_token(f"Bearer {token}")
    assert isinstance(claims.roles, list)
    assert "ROLE_MENTOR" in claims.roles
