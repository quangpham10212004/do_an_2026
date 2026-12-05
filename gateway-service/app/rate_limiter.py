"""
Rate limiter dùng thuật toán Sliding Window Counter trên Redis.

Thuật toán:
  - Chia thời gian thành các bucket kích thước 1 giây: gateway:rl:<key>:<giây>.
  - Đếm tổng các bucket trong cửa sổ [now - window + 1, now].
  - Tổng đã chạm giới hạn → từ chối, KHÔNG ghi nhận request bị từ chối (client thử lại
    liên tục không tự kéo dài thời gian bị khoá).
  - Còn chỗ → INCR bucket hiện tại; bucket tự hết hạn sau window + 1 giây.
  - reset_after = số giây đến khi đủ bucket cũ rời cửa sổ để có chỗ cho 1 request.

Ưu điểm so với Fixed Window (cách auth-service dùng):
  - Không có "burst tại ranh giới window": kẻ tấn công không thể gửi 2× request
    bằng cách gửi đúng cuối window cũ + đầu window mới.
  - Vẫn O(window) key nhưng mỗi key rất nhẹ (1 counter int).

Bước đọc (MGET) và ghi (INCR) không nguyên tử: nhiều request đồng thời có thể vượt
giới hạn vài đơn vị. Chấp nhận được cho rate limit chống lạm dụng.

Fallback: Redis không khả dụng → dùng bộ đếm in-memory thread-safe cùng thuật toán.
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
    reset_after: int   # giây: bị chặn → đến khi được gửi lại; được phép → đến khi request cũ nhất rời cửa sổ


def _decide(buckets: dict[int, int], now: int, limit: int, window: int) -> RateLimitResult:
    """Quyết định từ các bucket còn trong cửa sổ (chưa tính request hiện tại)."""
    total = sum(buckets.values())
    if total >= limit:
        # Cần bớt (total - limit + 1) request cũ nhất để có chỗ; bucket giây ts rời cửa sổ ở giây ts + window.
        excess = total - limit + 1
        reset_after = window
        for ts in sorted(buckets):
            excess -= buckets[ts]
            if excess <= 0:
                reset_after = ts + window - now
                break
        return RateLimitResult(False, limit, 0, max(reset_after, 1))
    oldest = min(buckets) if buckets else now
    return RateLimitResult(True, limit, limit - total - 1, max(oldest + window - now, 1))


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
            for ts in [t for t in buckets if t < oldest]:
                del buckets[ts]
            result = _decide(buckets, now, limit, window)
            if result.allowed:
                buckets[now] = buckets.get(now, 0) + 1
            return result


_fallback = InMemoryWindow()


async def check_rate_limit(
    redis_client: aioredis.Redis | None,
    key: str,
    limit: int,
    window: int,
) -> RateLimitResult:
    """
    Kiểm tra và (nếu được phép) ghi nhận 1 request. Trả RateLimitResult.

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
    seconds = range(now - window + 1, now + 1)
    values = await r.mget(*[f"gateway:rl:{key}:{ts}" for ts in seconds])
    buckets = {ts: int(v) for ts, v in zip(seconds, values) if v is not None and int(v) > 0}

    result = _decide(buckets, now, limit, window)
    if result.allowed:
        bucket_key = f"gateway:rl:{key}:{now}"
        pipe = r.pipeline()
        pipe.incr(bucket_key)
        pipe.expire(bucket_key, window + 1)
        await pipe.execute()
    return result
