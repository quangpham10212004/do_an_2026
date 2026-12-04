"""
Shared application state: Redis client, HTTP client, Circuit Breaker registry.
Khởi tạo lúc startup, dọn dẹp lúc shutdown (lifespan FastAPI).
"""
from dataclasses import dataclass, field

import httpx
import redis.asyncio as aioredis

from app.circuit_breaker import CircuitBreakerRegistry


@dataclass
class AppState:
    redis: aioredis.Redis | None = None
    http_client: httpx.AsyncClient = field(default_factory=lambda: httpx.AsyncClient())
    circuit_breaker: CircuitBreakerRegistry = field(
        default_factory=lambda: CircuitBreakerRegistry(failure_threshold=5, recovery_seconds=30)
    )


# Singleton — được gán trong lifespan của main.py
app_state = AppState()
