"""
Test router proxy: đường dẫn công khai theo (method, path) và việc chỉ tin X-Forwarded-For từ frontend BFF.
"""
import pytest
from fastapi import Request

from app import security
from app.config import UPSTREAM, settings
from app.routers import proxy


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/profile/avatars/7b1c"),
    ("GET", "/api/profile/mentor/7b1c/domains/public"),
    ("GET", "/api/learning/blog/covers/abc"),
    ("GET", "/api/payment/referrals/codes/ABC123"),
    ("POST", "/api/payment/momo/ipn"),
    ("GET", "/api/payment/vnpay/ipn"),
    ("GET", "/api/ai/verification/videos/7b1c/stream"),
    ("GET", "/api/ai/verification/answer-videos/7b1c/stream"),
    ("GET", "/api/profile/mentors"),
    ("GET", "/api/profile/mentor/7b1c"),
    ("GET", "/api/learning/blog/posts/bai-viet"),
])
def test_public_routes(method, path):
    assert security.is_public(path, method)


@pytest.mark.parametrize("method,path", [
    ("DELETE", "/api/profile/avatars/7b1c"),
    ("GET", "/api/profile/avatars/7b1c/extra"),
    ("GET", "/api/profile/mentor/7b1c/domains"),
    ("PUT", "/api/profile/mentor/7b1c"),
    ("GET", "/api/profile/mentee/7b1c"),
    ("POST", "/api/learning/blog/posts"),
    ("GET", "/api/learning/blog/posts/7b1c/edit"),
    ("GET", "/api/learning/blog/me/posts"),
    ("POST", "/api/payment/referrals/codes/ABC123"),
    ("GET", "/api/payment/referrals/me"),
    ("POST", "/api/ai/verification/videos/7b1c/finish"),
    ("POST", "/api/ai/verification/videos/7b1c/play-token"),
])
def test_other_routes_need_login(method, path):
    assert not security.is_public(path, method)


def test_dot_segments_are_detected():
    assert security.has_dot_segment("/api/profile/avatars/..")
    assert security.has_dot_segment("/api/auth/login/../../profile/me")
    assert not security.has_dot_segment("/api/learning/blog/covers/a.png")


def test_notifications_route_goes_to_mentoring():
    assert UPSTREAM["notifications"] == UPSTREAM["mentoring"]


def _request(headers: dict[str, str]) -> Request:
    return Request({
        "type": "http",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
        "client": ("10.0.0.9", 1234),
    })


def test_forwarded_for_ignored_without_proxy_secret():
    assert proxy._client_ip(_request({"x-forwarded-for": "1.2.3.4"})) == "10.0.0.9"
    assert proxy._client_ip(_request({"x-forwarded-for": "1.2.3.4", "x-proxy-secret": "sai"})) == "10.0.0.9"


def test_forwarded_for_trusted_from_frontend():
    headers = {"x-forwarded-for": "1.2.3.4", "x-proxy-secret": settings.gateway_proxy_secret}
    assert proxy._client_ip(_request(headers)) == "1.2.3.4"
