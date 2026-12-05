"""
Router proxy chính: nhận mọi request /api/<service>/**, áp dụng:
  1. Chặn /internal/** (không bao giờ expose)
  2. Rate limit theo IP (mọi request, kể cả request mang token sai)
  3. JWT validation (bỏ qua với public paths)
  4. Rate limit theo user_id (request đã xác thực)
  5. Circuit breaker kiểm tra upstream service
  6. Forward request tới upstream, trả response về client

Header được thêm vào upstream:
  X-Request-Id  — trace ID xuyên suốt
  X-Forwarded-For — IP gốc từ client
  X-Gateway-User-Id — user_id từ JWT (downstream service dùng thay vì decode lại)
  X-Gateway-Roles   — roles cách nhau dấu phẩy
"""
import json
import logging
import re
import uuid

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask

from app import circuit_breaker as cb_module
from app import rate_limiter as rl_module
from app import security
from app.config import UPSTREAM, settings, timeout_for
from app.state import app_state

log = logging.getLogger(__name__)
router = APIRouter()

# Headers truyền từ client xuống upstream
_FORWARD_REQ_HEADERS = {
    "authorization", "content-type", "accept",
    "idempotency-key", "range", "x-request-id", "x-forwarded-for",
}
# Headers truyền từ upstream lên client
_FORWARD_RES_HEADERS = {
    "content-type", "content-disposition", "cache-control",
    "retry-after", "x-request-id",
    "accept-ranges", "content-range", "content-length",  # streaming video
}
# Upstream trả các mã này nghĩa là chính service đó (hoặc phụ thuộc của nó) đang không phục vụ được
# → tính là lỗi cho circuit breaker. 500 là lỗi của riêng một request/endpoint, không mở circuit
# để một endpoint hỏng không kéo sập cả service.
_UPSTREAM_DOWN_STATUSES = {502, 503, 504}
# Video xác thực mentor: chuyển tiếp từng phần, không đệm cả file vào bộ nhớ.
_VIDEO_STREAM = re.compile(r"^/api/ai/verification/(?:answer-)?videos/[^/]+/stream$")


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> Response:
    return Response(
        content=json.dumps({"error": {"code": code, "message": message}}, ensure_ascii=False),
        status_code=status,
        media_type="application/json",
        headers=headers,
    )


def _rate_limited(result: rl_module.RateLimitResult, scope: str) -> Response:
    return _error(
        429, "RATE_LIMITED",
        f"Quá nhiều request từ {scope}. Vui lòng thử lại sau {result.reset_after} giây.",
        headers={
            "X-RateLimit-Limit": str(result.limit),
            "X-RateLimit-Remaining": "0",
            "Retry-After": str(result.reset_after),
        },
    )


@router.api_route("/api/{service}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
async def proxy(service: str, path: str, request: Request) -> Response:
    full_path = f"/api/{service}/{path}"

    # ── 1. Chặn /internal/ ──────────────────────────────────────────────────
    if security.is_internal(full_path):
        return _error(403, "FORBIDDEN", "Đường dẫn /internal không được phép truy cập từ bên ngoài")

    if service not in UPSTREAM:
        return _error(404, "NOT_FOUND", f"Service '{service}' không tồn tại")

    # ── 2. Rate limit theo IP — trước JWT để request mang token rác cũng bị đếm ──
    ip_result = await rl_module.check_rate_limit(
        app_state.redis, f"ip:{_client_ip(request)}",
        settings.rate_limit_ip_rps, settings.rate_limit_ip_window,
    )
    if not ip_result.allowed:
        return _rate_limited(ip_result, "IP này")

    # ── 3. JWT validation ───────────────────────────────────────────────────
    claims: security.TokenClaims | None = None
    if not security.is_public(full_path):
        try:
            claims = security.decode_token(request.headers.get("authorization"))
            if claims is None:
                return _error(401, "UNAUTHORIZED", "Bạn cần đăng nhập")
        except security.AuthError as e:
            return _error(401, "UNAUTHORIZED", e.message)

    # ── 4. Rate limit theo user_id ──────────────────────────────────────────
    if claims and claims.user_id:
        user_result = await rl_module.check_rate_limit(
            app_state.redis, f"user:{claims.user_id}",
            settings.rate_limit_user_rps, settings.rate_limit_user_window,
        )
        if not user_result.allowed:
            return _rate_limited(user_result, "tài khoản này")

    # ── 5. Circuit breaker ──────────────────────────────────────────────────
    registry: cb_module.CircuitBreakerRegistry = app_state.circuit_breaker
    if registry.is_open(service):
        return _error(503, "SERVICE_UNAVAILABLE", f"Dịch vụ {service} tạm thời ngừng hoạt động. Vui lòng thử lại sau.")

    # ── 6. Build + forward request ──────────────────────────────────────────
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    query = request.url.query
    # Chuyển tiếp path gốc (chưa giải mã): "%2F" hay "%3F" trong một đoạn path giữ nguyên nghĩa,
    # không bị biến thành "/" hay "?" ở upstream. Các kiểm tra phía trên dùng path đã giải mã.
    raw_path = request.scope.get("raw_path")
    # Theo ASGI, raw_path không gồm query; một số server/test client vẫn kèm, nên cắt ở "?".
    forward_path = raw_path.decode("latin-1").split("?", 1)[0] if raw_path else full_path
    upstream_url = f"{UPSTREAM[service]}{forward_path}{'?' + query if query else ''}"

    headers = {name: value for name, value in request.headers.items() if name.lower() in _FORWARD_REQ_HEADERS}
    headers["x-request-id"] = request_id
    # Truyền danh tính đã xác thực xuống downstream (không cần service tự verify lại JWT)
    if claims:
        headers["x-gateway-user-id"] = claims.user_id
        headers["x-gateway-roles"] = ",".join(claims.roles)

    body = await request.body() if request.method.upper() not in ("GET", "HEAD") else None
    client = app_state.http_client
    upstream_req = client.build_request(
        request.method, upstream_url, headers=headers, content=body, timeout=timeout_for(service),
    )
    streaming = bool(_VIDEO_STREAM.match(full_path))

    try:
        upstream_resp = await client.send(upstream_req, stream=True, follow_redirects=False)
    except httpx.TimeoutException:
        registry.record_failure(service)
        return _error(504, "GATEWAY_TIMEOUT", f"Dịch vụ {service} không phản hồi đúng hạn")
    except Exception as exc:  # noqa: BLE001 — mọi lỗi kết nối đều là upstream không khả dụng
        registry.record_failure(service)
        log.error("Upstream error [%s]: %s", service, exc)
        return _error(503, "SERVICE_UNAVAILABLE", f"Dịch vụ {service} tạm thời không khả dụng")

    if not streaming:
        try:
            content = await upstream_resp.aread()
        except httpx.TimeoutException:
            registry.record_failure(service)
            return _error(504, "GATEWAY_TIMEOUT", f"Dịch vụ {service} không phản hồi đúng hạn")
        except httpx.HTTPError as exc:
            registry.record_failure(service)
            log.error("Upstream error [%s] khi đọc body: %s", service, exc)
            return _error(503, "SERVICE_UNAVAILABLE", f"Dịch vụ {service} tạm thời không khả dụng")
        finally:
            await upstream_resp.aclose()

    if upstream_resp.status_code in _UPSTREAM_DOWN_STATUSES:
        registry.record_failure(service)
    else:
        registry.record_success(service)

    # ── 7. Build response ───────────────────────────────────────────────────
    res_headers = {name: value for name, value in upstream_resp.headers.items()
                   if name.lower() in _FORWARD_RES_HEADERS}
    res_headers["x-request-id"] = request_id
    res_headers["X-RateLimit-Limit"] = str(ip_result.limit)
    res_headers["X-RateLimit-Remaining"] = str(ip_result.remaining)

    if streaming:
        return StreamingResponse(
            upstream_resp.aiter_bytes(),
            status_code=upstream_resp.status_code,
            headers=res_headers,
            background=BackgroundTask(upstream_resp.aclose),
        )
    return Response(content=content, status_code=upstream_resp.status_code, headers=res_headers)
