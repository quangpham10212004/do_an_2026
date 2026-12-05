"""
Test tích hợp cho router proxy: request đi qua toàn bộ pipeline của gateway
(chặn /internal, rate limit, JWT, circuit breaker, forward) tới upstream giả lập
bằng httpx.MockTransport — không cần Redis hay service thật.
"""
import time

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app import rate_limiter
from app.circuit_breaker import CircuitBreakerRegistry
from app.config import UPSTREAM, settings
from app.main import app
from app.state import app_state

_SECRET = "test-secret-0123456789-abcdefghijklmnopqrstuvwxyz-0123456789"


def token(sub="user-1", role="MENTEE", typ="access", exp_delta=3600) -> str:
    payload = {"sub": sub, "role": role, "typ": typ, "email": "a@b.c", "exp": int(time.time()) + exp_delta}
    return jwt.encode(payload, _SECRET, algorithm="HS256")


def bearer(**kw) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(**kw)}"}


class Upstream:
    """Upstream giả: ghi lại request nhận được, trả response do test quy định."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.respond = lambda req: httpx.Response(200, json={"ok": True})

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        return self.respond(req)


@pytest.fixture()
def upstream(monkeypatch) -> Upstream:
    up = Upstream()
    monkeypatch.setattr(app_state, "http_client", httpx.AsyncClient(transport=httpx.MockTransport(up)))
    monkeypatch.setattr(app_state, "redis", None)  # rate limiter dùng in-memory
    monkeypatch.setattr(app_state, "circuit_breaker", CircuitBreakerRegistry(failure_threshold=3, recovery_seconds=30))
    monkeypatch.setattr(rate_limiter, "_fallback", rate_limiter.InMemoryWindow())
    monkeypatch.setattr(settings, "jwt_secret", _SECRET)
    monkeypatch.setattr(settings, "rate_limit_ip_rps", 1000)
    monkeypatch.setattr(settings, "rate_limit_user_rps", 1000)
    return up


@pytest.fixture()
def client() -> TestClient:
    # Không dùng `with`: bỏ qua lifespan (không kết nối Redis/upstream thật)
    return TestClient(app)


# ─────────────────────────────────────────────────────────────────────────────
# Định tuyến
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("service,path", [
    ("auth", "/api/auth/me"),
    ("profile", "/api/profile/me"),
    ("mentoring", "/api/mentoring/sessions"),
    ("mentoring", "/api/notifications/preferences"),   # mentoring-service sở hữu thông báo
    ("payment", "/api/payment/wallet"),
    ("learning", "/api/learning/blog/posts"),
    ("matching", "/api/matching/mentors"),
    ("ai", "/api/ai/cv/mine"),
])
def test_routes_every_public_prefix_to_its_service(upstream, client, service, path):
    upstream_name = "mentoring" if path.startswith("/api/notifications") else service
    res = client.get(path, headers=bearer())
    assert res.status_code == 200
    sent = upstream.requests[-1]
    assert str(sent.url).startswith(UPSTREAM[upstream_name] + path)


def test_unknown_service_is_404_and_not_forwarded(upstream, client):
    res = client.get("/api/unknown/x", headers=bearer())
    assert res.status_code == 404
    assert upstream.requests == []


def test_internal_paths_are_never_forwarded(upstream, client):
    res = client.get("/api/profile/internal/mentor/1/verification", headers=bearer(role="ADMIN"))
    assert res.status_code == 403
    assert upstream.requests == []


def test_query_string_and_encoded_path_are_preserved(upstream, client):
    client.get("/api/profile/mentors/a%2Fb?q=Nguy%E1%BB%85n&page=2", headers=bearer())
    sent = upstream.requests[-1]
    assert sent.url.raw_path == b"/api/profile/mentors/a%2Fb?q=Nguy%E1%BB%85n&page=2"


def test_method_body_and_allowed_headers_are_forwarded(upstream, client):
    res = client.post("/api/payment/charge", content=b'{"amount":1}', headers={
        **bearer(sub="u-42", role="MENTEE"), "Content-Type": "application/json",
        "Idempotency-Key": "k-1", "X-Not-Allowed": "x",
    })
    assert res.status_code == 200
    sent = upstream.requests[-1]
    assert sent.method == "POST"
    assert sent.content == b'{"amount":1}'
    assert sent.headers["content-type"] == "application/json"
    assert sent.headers["idempotency-key"] == "k-1"
    assert "x-not-allowed" not in sent.headers
    assert sent.headers["x-gateway-user-id"] == "u-42"
    assert sent.headers["x-gateway-roles"] == "MENTEE"
    assert sent.headers["x-request-id"] == res.headers["x-request-id"]


# ─────────────────────────────────────────────────────────────────────────────
# JWT
# ─────────────────────────────────────────────────────────────────────────────

def test_protected_path_without_token_is_401(upstream, client):
    res = client.get("/api/profile/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"
    assert upstream.requests == []


@pytest.mark.parametrize("headers", [
    {"Authorization": "Bearer not-a-jwt"},
    {"Authorization": "Basic abc"},
    {"Authorization": f"Bearer {token(exp_delta=-5)}"},
    {"Authorization": f"Bearer {token(typ='live-answer-video')}"},   # token xem video, cùng secret
])
def test_bad_tokens_are_401(upstream, client, headers):
    assert client.get("/api/profile/me", headers=headers).status_code == 401
    assert upstream.requests == []


@pytest.mark.parametrize("path", [
    "/api/auth/login",
    "/api/profile/avatars/5f0c0c9e-0000-0000-0000-000000000001",
    "/api/learning/blog/covers/abc.jpg",
    "/api/payment/referrals/codes/ABC123",
    "/api/profile/mentor/5f0c/domains/public",
    "/api/ai/verification/answer-videos/5f0c/stream?token=signed",
])
def test_public_paths_need_no_token(upstream, client, path):
    """Thẻ <img>/<video>, link giới thiệu, trang đăng nhập không gửi Authorization."""
    assert client.get(path).status_code == 200
    assert "x-gateway-user-id" not in upstream.requests[-1].headers


# ─────────────────────────────────────────────────────────────────────────────
# Rate limit
# ─────────────────────────────────────────────────────────────────────────────

def test_ip_limit_applies_before_jwt(upstream, client, monkeypatch):
    """Request mang token rác vẫn bị đếm: không spam 401 vô hạn được."""
    monkeypatch.setattr(settings, "rate_limit_ip_rps", 3)
    for _ in range(3):
        assert client.get("/api/profile/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    res = client.get("/api/profile/me", headers={"Authorization": "Bearer junk"})
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) > 1
    assert f"sau {res.headers['Retry-After']} giây" in res.json()["error"]["message"]


def test_ip_limit_uses_forwarded_client_ip(upstream, client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_ip_rps", 1)
    assert client.get("/api/auth/login", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert client.get("/api/auth/login", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429
    assert client.get("/api/auth/login", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200


def test_user_limit(upstream, client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_user_rps", 2)
    for _ in range(2):
        assert client.get("/api/profile/me", headers=bearer(sub="heavy")).status_code == 200
    res = client.get("/api/profile/me", headers=bearer(sub="heavy"))
    assert res.status_code == 429
    assert "tài khoản" in res.json()["error"]["message"]
    assert client.get("/api/profile/me", headers=bearer(sub="other")).status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# Circuit breaker + timeout
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status", [502, 503, 504])
def test_upstream_unavailable_statuses_open_the_circuit(upstream, client, status):
    upstream.respond = lambda req: httpx.Response(status, json={"error": {"code": "X", "message": "x"}})
    for _ in range(3):
        assert client.get("/api/mentoring/sessions", headers=bearer()).status_code == status
    res = client.get("/api/mentoring/sessions", headers=bearer())
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert len(upstream.requests) == 3   # request thứ 4 không tới upstream
    # Service khác không bị ảnh hưởng
    upstream.respond = lambda req: httpx.Response(200, json={})
    assert client.get("/api/payment/wallet", headers=bearer()).status_code == 200


def test_application_500_does_not_open_the_circuit(upstream, client):
    """Một endpoint lỗi 500 không được kéo sập cả service."""
    upstream.respond = lambda req: httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "x"}})
    for _ in range(5):
        assert client.get("/api/mentoring/broken", headers=bearer()).status_code == 500
    upstream.respond = lambda req: httpx.Response(200, json={})
    assert client.get("/api/mentoring/sessions", headers=bearer()).status_code == 200


def test_connection_error_is_503_and_counts_as_failure(upstream, client):
    def refuse(req):
        raise httpx.ConnectError("refused", request=req)
    upstream.respond = refuse
    for _ in range(3):
        assert client.get("/api/learning/blog/posts", headers=bearer()).status_code == 503
    assert app_state.circuit_breaker.status()["learning"] == "OPEN"


def test_timeout_is_504(upstream, client):
    def slow(req):
        raise httpx.ReadTimeout("slow", request=req)
    upstream.respond = slow
    res = client.get("/api/matching/mentors", headers=bearer())
    assert res.status_code == 504
    assert res.json()["error"]["code"] == "GATEWAY_TIMEOUT"


def test_ai_service_gets_longer_timeout(upstream, client, monkeypatch):
    """DeepSeek (60 giây) và chép lời (90 giây) chạy trong request của ai-service."""
    monkeypatch.setattr(settings, "proxy_timeout", 30.0)
    monkeypatch.setattr(settings, "ai_proxy_timeout", 120.0)
    client.post("/api/ai/cv/parse", headers=bearer(), content=b"x")
    client.get("/api/profile/me", headers=bearer())
    ai_req, profile_req = upstream.requests[-2:]
    assert ai_req.extensions["timeout"]["read"] == 120.0
    assert profile_req.extensions["timeout"]["read"] == 30.0


# ─────────────────────────────────────────────────────────────────────────────
# Response + video
# ─────────────────────────────────────────────────────────────────────────────

def test_response_headers_are_filtered(upstream, client):
    upstream.respond = lambda req: httpx.Response(
        200, content=b"%PDF", headers={"Content-Type": "application/pdf",
                                       "Content-Disposition": 'attachment; filename="cv.pdf"',
                                       "X-Powered-By": "secret"})
    res = client.get("/api/ai/cv/1/file", headers=bearer())
    assert res.content == b"%PDF"
    assert res.headers["content-disposition"] == 'attachment; filename="cv.pdf"'
    assert "x-powered-by" not in res.headers
    assert "x-ratelimit-remaining" in res.headers


def test_error_body_and_status_pass_through(upstream, client):
    upstream.respond = lambda req: httpx.Response(409, json={"error": {"code": "SLOT_TAKEN", "message": "Đã có người đặt"}})
    res = client.post("/api/mentoring/sessions", headers=bearer(), json={})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "SLOT_TAKEN"


def test_no_content_response(upstream, client):
    upstream.respond = lambda req: httpx.Response(204)
    res = client.delete("/api/learning/blog/posts/1", headers=bearer())
    assert res.status_code == 204
    assert res.content == b""


@pytest.mark.parametrize("path", [
    "/api/ai/verification/videos/abc/stream?token=t",
    "/api/ai/verification/answer-videos/abc/stream?token=t",
])
def test_video_range_request_is_streamed(upstream, client, path):
    video = bytes(range(256)) * 40
    def ranged(req):
        assert req.headers["range"] == "bytes=100-199"
        return httpx.Response(206, content=video[100:200], headers={
            "Content-Type": "video/webm", "Accept-Ranges": "bytes",
            "Content-Range": f"bytes 100-199/{len(video)}", "Content-Length": "100"})
    upstream.respond = ranged
    res = client.get(path, headers={"Range": "bytes=100-199"})
    assert res.status_code == 206
    assert res.content == video[100:200]
    assert res.headers["content-range"] == f"bytes 100-199/{len(video)}"
    assert res.headers["accept-ranges"] == "bytes"
