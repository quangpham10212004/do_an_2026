"""
Rate limiter dùng thuật toán Sliding Window Counter trên Redis.

Thuật toán:
  - Chia thời gian thành các bucket kích thước 1 giây.
  - Mỗi request ghi vào bucket hiện tại: INCR gateway:rl:<key>:<bucket>
  - Đếm tổng các bucket trong cửa sổ [now - window, now].
  - So sánh tổng với giới hạn; nếu vượt → trả RateLimitExceeded.
  - Bucket hết hạn tự động sau window + 1 giây (không để lại rác Redis).

Ưu điểm so với Fixed Window (cách auth-service dùng):
  - Không có "burst tại ranh giới window": kẻ tấn công không thể gửi 2× request
    bằng cách gửi đúng cuối window cũ + đầu window mới.
  - Vẫn O(window) key nhưng mỗi key rất nhẹ (1 counter int).

Fallback: Redis không khả dụng → dùng bộ đếm in-memory thread-safe
(giống RateLimiter.java của auth-service).
"""
import logging
import time
from collections import defaultdict
from threading import Lock
from typing import NamedTuple

import redis.asyncio as aioredis

log = logging.getLogger(__name__)


class RateLimitResult(NamedTuple):
    allowed: bool
    limit: int
    remaining: int
    reset_after: int   # giây đến khi window hiện tại hết


class InMemoryWindow:
    """Fallback in-memory khi Redis không khả dụng."""

    def __init__(self) -> None:
        self._buckets: dict[str, dict[int, int]] = defaultdict(dict)
        self._lock = Lock()

    def check_and_increment(self, key: str, limit: int, window: int) -> RateLimitResult:
        now = int(time.time())
        oldest = now - window + 1
        with self._lock:
            buckets = self._buckets[key]
            # Dọn bucket cũ
            for ts in [t for t in buckets if t < oldest]:
                del buckets[ts]
            total = sum(buckets.values())
            if total >= limit:
                reset_after = window - (now - min(buckets.keys())) if buckets else window
                return RateLimitResult(False, limit, 0, max(reset_after, 1))
            buckets[now] = buckets.get(now, 0) + 1
            return RateLimitResult(True, limit, limit - total - 1, 1)


_fallback = InMemoryWindow()


async def check_rate_limit(
    redis_client: aioredis.Redis | None,
    key: str,
    limit: int,
    window: int,
) -> RateLimitResult:
    """
    Kiểm tra và ghi nhận 1 request. Trả RateLimitResult.

    key    — ví dụ "ip:192.168.1.1" hoặc "user:uuid-…"
    limit  — số request tối đa trong window giây
    window — kích thước cửa sổ tính bằng giây
    """
    if redis_client is None:
        return _fallback.check_and_increment(key, limit, window)

    try:
        return await _redis_sliding_window(redis_client, key, limit, window)
    except Exception as exc:
        log.warning("Redis rate-limit error (%s), falling back to in-memory", exc)
        return _fallback.check_and_increment(key, limit, window)


async def _redis_sliding_window(
    r: aioredis.Redis,
    key: str,
    limit: int,
    window: int,
) -> RateLimitResult:
    now = int(time.time())
    oldest = now - window + 1
    bucket_key = f"gateway:rl:{key}:{now}"

    pipe = r.pipeline()
    # Tăng bucket hiện tại
    pipe.incr(bucket_key)
    pipe.expire(bucket_key, window + 1)
    await pipe.execute()

    # Đếm tổng tất cả bucket trong cửa sổ
    bucket_keys = [f"gateway:rl:{key}:{ts}" for ts in range(oldest, now + 1)]
    values = await r.mget(*bucket_keys)
    total = sum(int(v) for v in values if v is not None)

    remaining = max(limit - total, 0)
    # reset_after = số giây đến khi bucket cũ nhất (oldest) hết hạn
    reset_after = 1  # tối thiểu 1 giây
    allowed = total <= limit
    return RateLimitResult(allowed, limit, remaining, reset_after)
