"""
Unit test cho rate_limiter.py — bao gồm:
  - Sliding window với fakeredis (hành vi Redis thật)
  - Fallback in-memory khi Redis lỗi
  - Nhiều key độc lập
  - Window reset đúng lúc
"""
import asyncio
import time

import fakeredis.aioredis
import pytest

from app.rate_limiter import InMemoryWindow, RateLimitResult, check_rate_limit


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def fake_redis():
    """fakeredis giả lập Redis thật, không cần server Redis chạy."""
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


# ─────────────────────────────────────────────────────────────────────────────
# Test: Sliding window với fakeredis
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_allows_requests_within_limit(fake_redis):
    """5 request với limit=5 → tất cả được phép."""
    for i in range(5):
        result = await check_rate_limit(fake_redis, "ip:1.2.3.4", limit=5, window=60)
        assert result.allowed, f"request {i+1} bị chặn, không nên"
    assert result.remaining == 0


@pytest.mark.asyncio
async def test_blocks_request_over_limit(fake_redis):
    """Request thứ 6 với limit=5 phải bị chặn."""
    for _ in range(5):
        await check_rate_limit(fake_redis, "ip:1.2.3.5", limit=5, window=60)
    result = await check_rate_limit(fake_redis, "ip:1.2.3.5", limit=5, window=60)
    assert not result.allowed
    assert result.remaining == 0
    assert result.reset_after >= 1


@pytest.mark.asyncio
async def test_different_keys_are_independent(fake_redis):
    """Hai key khác nhau có counter độc lập."""
    for _ in range(5):
        await check_rate_limit(fake_redis, "ip:10.0.0.1", limit=5, window=60)
    # Key kia vẫn còn quota
    result = await check_rate_limit(fake_redis, "ip:10.0.0.2", limit=5, window=60)
    assert result.allowed


@pytest.mark.asyncio
async def test_rate_limit_result_fields(fake_redis):
    """RateLimitResult có đủ các field cần thiết."""
    result = await check_rate_limit(fake_redis, "ip:9.9.9.9", limit=10, window=60)
    assert isinstance(result, RateLimitResult)
    assert result.limit == 10
    assert result.remaining == 9
    assert result.reset_after >= 1


# ─────────────────────────────────────────────────────────────────────────────
# Test: Fallback in-memory (Redis = None)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_fallback_allows_within_limit():
    """Fallback in-memory: 3 request trong limit=3 → được phép."""
    for i in range(3):
        result = await check_rate_limit(None, "ip:fallback-1", limit=3, window=60)
        assert result.allowed, f"request {i+1} bị chặn"


@pytest.mark.asyncio
async def test_fallback_blocks_over_limit():
    """Fallback in-memory: request thứ 4 với limit=3 phải bị chặn."""
    for _ in range(3):
        await check_rate_limit(None, "ip:fallback-2", limit=3, window=60)
    result = await check_rate_limit(None, "ip:fallback-2", limit=3, window=60)
    assert not result.allowed


@pytest.mark.asyncio
async def test_fallback_independent_keys():
    """Fallback: hai key khác nhau không ảnh hưởng nhau."""
    for _ in range(3):
        await check_rate_limit(None, "ip:fallback-a", limit=3, window=60)
    result = await check_rate_limit(None, "ip:fallback-b", limit=3, window=60)
    assert result.allowed


# ─────────────────────────────────────────────────────────────────────────────
# Test: InMemoryWindow — window reset
# ─────────────────────────────────────────────────────────────────────────────

def test_inmemory_window_resets_after_window():
    """
    Counter in-memory phải reset sau khi window hết hạn.
    Dùng window=1 giây và sleep để kiểm tra.
    """
    w = InMemoryWindow()
    for _ in range(3):
        w.check_and_increment("reset-test", limit=3, window=1)
    # Thứ 4 bị chặn
    blocked = w.check_and_increment("reset-test", limit=3, window=1)
    assert not blocked.allowed

    time.sleep(1.1)  # chờ window hết hạn
    after_reset = w.check_and_increment("reset-test", limit=3, window=1)
    assert after_reset.allowed


def test_inmemory_remaining_decreases():
    """remaining phải giảm đúng mỗi lần gọi."""
    w = InMemoryWindow()
    r1 = w.check_and_increment("remaining-test", limit=5, window=60)
    r2 = w.check_and_increment("remaining-test", limit=5, window=60)
    assert r1.remaining > r2.remaining


# ─────────────────────────────────────────────────────────────────────────────
# Test: Redis lỗi → fallback tự động
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_redis_error_falls_back_to_inmemory():
    """Nếu Redis raise exception → check_rate_limit vẫn hoạt động qua fallback."""
    class _FakePipeline:
        async def execute(self): raise ConnectionError("Redis down")
        def incr(self, *a): return self
        def expire(self, *a): return self

    class BrokenRedis:
        def pipeline(self): return _FakePipeline()
        async def mget(self, *args): raise ConnectionError("Redis down")

    result = await check_rate_limit(BrokenRedis(), "ip:broken", limit=10, window=60)
    # Phải trả kết quả hợp lệ, không raise exception
    assert isinstance(result, RateLimitResult)
    assert result.allowed


# ─────────────────────────────────────────────────────────────────────────────
# Test: request bị từ chối không bị đếm, reset_after đúng thời gian thật
# ─────────────────────────────────────────────────────────────────────────────

async def _bucket_total(r, key):
    keys = [k async for k in r.scan_iter(f"gateway:rl:{key}:*")]
    return sum(int(v) for v in await r.mget(*keys)) if keys else 0


@pytest.mark.asyncio
async def test_rejected_requests_are_not_counted(fake_redis):
    """Client thử lại khi bị chặn không tự kéo dài thời gian bị khoá."""
    for _ in range(5):
        await check_rate_limit(fake_redis, "ip:retry", limit=5, window=60)
    for _ in range(10):
        assert not (await check_rate_limit(fake_redis, "ip:retry", limit=5, window=60)).allowed
    assert await _bucket_total(fake_redis, "ip:retry") == 5


@pytest.mark.asyncio
async def test_reset_after_reports_real_wait(fake_redis):
    """Bị chặn ngay sau khi dùng hết quota → phải chờ gần hết cửa sổ, không phải 1 giây."""
    for _ in range(5):
        await check_rate_limit(fake_redis, "ip:wait", limit=5, window=60)
    blocked = await check_rate_limit(fake_redis, "ip:wait", limit=5, window=60)
    assert 59 <= blocked.reset_after <= 60


def test_inmemory_rejected_not_counted_and_reset_after():
    w = InMemoryWindow()
    for _ in range(3):
        w.check_and_increment("mem-wait", limit=3, window=30)
    for _ in range(5):
        blocked = w.check_and_increment("mem-wait", limit=3, window=30)
    assert not blocked.allowed
    assert 29 <= blocked.reset_after <= 30
    assert sum(w._buckets["mem-wait"].values()) == 3


def test_decide_frees_only_as_many_old_buckets_as_needed():
    """Cửa sổ 10s, giới hạn 3: 2 request ở giây 100, 1 ở giây 105, bây giờ là giây 106.
    Cần bớt 1 request → bucket giây 100 rời cửa sổ ở giây 110 → chờ 4 giây."""
    from app.rate_limiter import _decide
    result = _decide({100: 2, 105: 1}, now=106, limit=3, window=10)
    assert not result.allowed
    assert result.reset_after == 4
