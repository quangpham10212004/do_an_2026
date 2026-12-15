"""
Router proxy chính: nhận mọi request /api/<service>/**, áp dụng:
  1. Chặn /internal/** (không bao giờ expose)
  2. JWT validation (bỏ qua với public paths)
  3. Rate limit theo IP (mọi request) + theo user_id (nếu authenticated)
  4. Circuit breaker kiểm tra upstream service
  5. Forward request tới upstream, trả response về client

Header được thêm vào upstream:
  X-Request-Id  — trace ID xuyên suốt
  X-Forwarded-For — IP gốc từ client
  X-Gateway-User-Id — user_id từ JWT (downstream service dùng thay vì decode lại)
  X-Gateway-Roles   — roles cách nhau dấu phẩy
"""
import hmac
import logging
import uuid

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse

from app import circuit_breaker as cb_module
from app import rate_limiter as rl_module
from app import security
from app.config import UPSTREAM, settings
from app.state import app_state

log = logging.getLogger(__name__)
router = APIRouter()

# Headers truyền từ client xuống upstream
_FORWARD_REQ_HEADERS = {
    "authorization", "content-type", "accept",
    "idempotency-key", "range", "x-request-id",
}
# Headers truyền từ upstream lên client
_FORWARD_RES_HEADERS = {
    "content-type", "content-disposition", "cache-control",
    "retry-after", "x-request-id",
    "accept-ranges", "content-range", "content-length",  # streaming video
}


def _client_ip(request: Request) -> str:
    """
    X-Forwarded-For chỉ được tin khi request đến từ frontend BFF (mang đúng X-Proxy-Secret); ai gọi thẳng
    gateway mà tự đặt header này vẫn bị tính theo địa chỉ kết nối, nên không né được rate limit.
    """
    forwarded = request.headers.get("x-forwarded-for")
    secret = request.headers.get("x-proxy-secret", "")
    if forwarded and hmac.compare_digest(secret.encode(), settings.gateway_proxy_secret.encode()):
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _error(status: int, code: str, message: str) -> Response:
    import json
    return Response(
        content=json.dumps({"error": {"code": code, "message": message}}, ensure_ascii=False),
        status_code=status,
        media_type="application/json",
    )


@router.api_route("/api/{service}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
async def proxy(service: str, path: str, request: Request) -> Response:
    full_path = f"/api/{service}/{path}"

    # ── 1. Chặn /internal/ ──────────────────────────────────────────────────
    if security.is_internal(full_path) or security.has_dot_segment(full_path):
        return _error(403, "FORBIDDEN", "Đường dẫn /internal không được phép truy cập từ bên ngoài")

    # ── 2. Kiểm tra service có tồn tại không ───────────────────────────────
    if service not in UPSTREAM:
        return _error(404, "NOT_FOUND", f"Service '{service}' không tồn tại")

    # ── 3. JWT validation ───────────────────────────────────────────────────
    # Đường dẫn công khai vẫn kiểm token nếu client gửi kèm: token hết hạn phải trả 401 để frontend làm mới,
    # không được lặng lẽ hạ người đã đăng nhập xuống thành khách.
    public = security.is_public(full_path, request.method)
    authorization = request.headers.get("authorization")
    claims: security.TokenClaims | None = None
    if not public or (authorization and not full_path.startswith("/api/auth/")):
        try:
            claims = security.decode_token(authorization)
            if claims is None:
                return _error(401, "UNAUTHORIZED", "Bạn cần đăng nhập")
        except security.AuthError as e:
            return _error(401, "UNAUTHORIZED", e.message)

    # ── 4. Rate limit ────────────────────────────────────────────────────────
    ip = _client_ip(request)

    # 4a. Giới hạn theo IP (tất cả request)
    ip_result = await rl_module.check_rate_limit(
        app_state.redis,
        f"ip:{ip}",
        settings.rate_limit_ip_rps,
        settings.rate_limit_ip_window,
    )
    if not ip_result.allowed:
        return Response(
            content=f'{{"error":{{"code":"RATE_LIMITED","message":"Quá nhiều request từ IP này. Vui lòng thử lại sau {ip_result.reset_after} giây."}}}}',
            status_code=429,
            media_type="application/json",
            headers={
                "X-RateLimit-Limit": str(ip_result.limit),
                "X-RateLimit-Remaining": "0",
                "Retry-After": str(ip_result.reset_after),
            },
        )

    # 4b. Giới hạn theo user_id (request đã xác thực)
    if claims and claims.user_id:
        user_result = await rl_module.check_rate_limit(
            app_state.redis,
            f"user:{claims.user_id}",
            settings.rate_limit_user_rps,
            settings.rate_limit_user_window,
        )
        if not user_result.allowed:
            return Response(
                content=f'{{"error":{{"code":"RATE_LIMITED","message":"Quá nhiều request từ tài khoản này. Vui lòng thử lại sau {user_result.reset_after} giây."}}}}',
                status_code=429,
                media_type="application/json",
                headers={
                    "X-RateLimit-Limit": str(user_result.limit),
                    "X-RateLimit-Remaining": "0",
                    "Retry-After": str(user_result.reset_after),
                },
            )

    # ── 5. Circuit breaker ──────────────────────────────────────────────────
    registry: cb_module.CircuitBreakerRegistry = app_state.circuit_breaker
    if registry.is_open(service):
        return _error(503, "SERVICE_UNAVAILABLE", f"Dịch vụ {service} tạm thời ngừng hoạt động. Vui lòng thử lại sau.")

    # ── 6. Build + forward request ──────────────────────────────────────────
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    upstream_url = f"{UPSTREAM[service]}/{full_path.lstrip('/')}{('?' + str(request.url.query)) if request.url.query else ''}"

    headers = {}
    for name, value in request.headers.items():
        if name.lower() in _FORWARD_REQ_HEADERS:
            headers[name] = value
    headers["x-request-id"] = request_id
    headers["x-forwarded-for"] = ip   # ghi đè bằng IP đã xác định, không chuyển tiếp giá trị client tự đặt
    # Truyền danh tính đã xác thực xuống downstream (không cần service tự verify lại JWT)
    if claims:
        headers["x-gateway-user-id"] = claims.user_id
        headers["x-gateway-roles"] = ",".join(claims.roles)

    has_body = request.method.upper() not in ("GET", "HEAD")
    body = await request.body() if has_body else None

    try:
        upstream_resp = await app_state.http_client.request(
            method=request.method,
            url=upstream_url,
            headers=headers,
            content=body,
            timeout=settings.proxy_timeout,
            follow_redirects=False,
        )
        registry.record_success(service)
    except httpx.TimeoutException:
        registry.record_failure(service)
        return _error(504, "GATEWAY_TIMEOUT", f"Dịch vụ {service} không phản hồi đúng hạn")
    except Exception as exc:
        registry.record_failure(service)
        log.error("Upstream error [%s]: %s", service, exc)
        return _error(503, "SERVICE_UNAVAILABLE", f"Dịch vụ {service} tạm thời không khả dụng")

    # ── 7. Build response ───────────────────────────────────────────────────
    res_headers = {}
    for name, value in upstream_resp.headers.items():
        if name.lower() in _FORWARD_RES_HEADERS:
            res_headers[name] = value
    res_headers["x-request-id"] = request_id
    # Thêm rate-limit headers để client biết còn bao nhiêu quota
    res_headers["X-RateLimit-Limit"] = str(settings.rate_limit_ip_rps)
    res_headers["X-RateLimit-Remaining"] = str(ip_result.remaining)

    # Streaming (video verification)
    is_stream = (
        service == "ai"
        and path.startswith(("verification/videos/", "verification/answer-videos/"))
        and path.endswith("/stream")
    )
    if is_stream:
        return StreamingResponse(
            upstream_resp.aiter_bytes(),
            status_code=upstream_resp.status_code,
            headers=res_headers,
        )

    return Response(
        content=await upstream_resp.aread(),
        status_code=upstream_resp.status_code,
        headers=res_headers,
    )
