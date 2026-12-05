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


def _make_token(sub="user-123", role="MENTEE", exp_delta=3600, secret=_SECRET, typ="access") -> str:
    """Giống access token auth-service phát (TokenService): claim `role` đơn và `typ=access`."""
    payload = {
        "sub": sub,
        "role": role,
        "typ": typ,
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

def test_media_loaded_by_browser_tags_is_public():
    assert is_public("/api/profile/avatars/b052e84a-a848-474e-a74d-6fbb1819dfe7")
    assert is_public("/api/learning/blog/covers/abc.jpg")
    assert is_public("/api/ai/verification/videos/123/stream")
    assert is_public("/api/ai/verification/answer-videos/123/stream")
    assert is_public("/api/profile/mentor/123/domains/public")

def test_neighbours_of_public_media_stay_protected():
    assert not is_public("/api/profile/123/avatar")
    assert not is_public("/api/ai/verification/videos/123/play-token")
    assert not is_public("/api/ai/verification/videos/123/stream/extra")
    assert not is_public("/api/profile/mentor/123/domains")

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
    assert claims.roles == ["MENTEE"]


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


def test_legacy_roles_list_still_accepted(monkeypatch):
    """Token mang `roles` dạng list (định dạng cũ) vẫn đọc được."""
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    payload = {"sub": "u1", "typ": "access", "roles": ["MENTOR", "ADMIN"], "exp": int(time.time()) + 3600}
    claims = decode_token(f"Bearer {jwt.encode(payload, _SECRET, algorithm=_ALG)}")
    assert claims.roles == ["MENTOR", "ADMIN"]


@pytest.mark.parametrize("typ", ["live-answer-video", "refresh", None])
def test_non_access_token_rejected(monkeypatch, typ):
    """Token khác ký cùng JWT_SECRET (vd. token xem video) không được dùng làm Bearer."""
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    with pytest.raises(AuthError, match="access token"):
        decode_token(f"Bearer {_make_token(typ=typ)}")


def test_token_without_exp_rejected(monkeypatch):
    monkeypatch.setattr(security.settings, "jwt_secret", _SECRET)
    token = jwt.encode({"sub": "u1", "typ": "access", "role": "MENTEE"}, _SECRET, algorithm=_ALG)
    with pytest.raises(AuthError, match="không hợp lệ"):
        decode_token(f"Bearer {token}")
