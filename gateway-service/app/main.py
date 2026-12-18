"""
gateway-service — API Gateway cho MentorHub (cổng 8080).

Luồng request:
  browser → frontend (Next.js :3000)
           → gateway-service (:8080)   ← đây
               ├─ /internal/**          → 403 (không bao giờ forward)
               ├─ JWT validation        → 401 nếu thiếu/hỏng token
               ├─ Rate limit IP         → 429 nếu vượt ngưỡng
               ├─ Rate limit user       → 429 nếu vượt ngưỡng
               ├─ Circuit breaker       → 503 nếu upstream đang OPEN
               └─ proxy forward         → upstream service
"""
import logging
import logging.config
from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.circuit_breaker import CircuitBreakerRegistry
from app.config import settings
from app.routers import proxy
from app.state import app_state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---
    try:
        app_state.redis = aioredis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            decode_responses=True,
            ssl=settings.redis_tls,
            ssl_check_hostname=True,
        )
        await app_state.redis.ping()
        log.info("Redis kết nối thành công tại %s:%d", settings.redis_host, settings.redis_port)
    except Exception as exc:
        log.warning("Redis không khả dụng (%s) — rate limiter dùng in-memory fallback", exc)
        app_state.redis = None

    app_state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.proxy_timeout),
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
    )
    app_state.circuit_breaker = CircuitBreakerRegistry(
        failure_threshold=settings.cb_failure_threshold,
        recovery_seconds=settings.cb_recovery_seconds,
    )
    log.info("gateway-service khởi động (env=%s)", settings.app_env)
    yield

    # --- shutdown ---
    await app_state.http_client.aclose()
    if app_state.redis:
        await app_state.redis.aclose()
    log.info("gateway-service đã dừng")


app = FastAPI(
    title="MentorHub API Gateway",
    version="1.0.0",
    docs_url=None,   # không expose Swagger ra ngoài trong production
    redoc_url=None,
    lifespan=lifespan,
)

app.include_router(proxy.router)


@app.get("/health")
async def health():
    """Health check — dùng cho docker-compose depends_on."""
    redis_ok = False
    if app_state.redis:
        try:
            await app_state.redis.ping()
            redis_ok = True
        except Exception:
            pass
    return JSONResponse({
        "status": "ok",
        "redis": "connected" if redis_ok else "fallback",
        "circuit_breakers": app_state.circuit_breaker.status(),
    })
