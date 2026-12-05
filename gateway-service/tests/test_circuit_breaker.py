"""
Unit test cho circuit_breaker.py
"""
import time

import pytest

from app.circuit_breaker import CircuitBreakerRegistry, State


@pytest.fixture()
def registry():
    return CircuitBreakerRegistry(failure_threshold=3, recovery_seconds=0.1)


def test_initial_state_is_closed(registry):
    """Mặc định circuit đang CLOSED, không chặn request."""
    assert not registry.is_open("auth")


def test_opens_after_threshold_failures(registry):
    """Sau đúng failure_threshold lần lỗi → circuit mở."""
    for _ in range(3):
        registry.record_failure("auth")
    assert registry.is_open("auth")


def test_less_than_threshold_stays_closed(registry):
    """Ít hơn threshold → vẫn CLOSED."""
    for _ in range(2):
        registry.record_failure("auth")
    assert not registry.is_open("auth")


def test_success_resets_failure_count(registry):
    """Thành công xen kẽ reset bộ đếm → không mở circuit."""
    registry.record_failure("auth")
    registry.record_failure("auth")
    registry.record_success("auth")
    registry.record_failure("auth")
    registry.record_failure("auth")
    # Chỉ 2 lần lỗi liên tiếp sau success → chưa mở
    assert not registry.is_open("auth")


def test_transitions_to_half_open_after_recovery(registry):
    """Sau recovery_seconds, circuit OPEN chuyển HALF_OPEN (is_open trả False)."""
    for _ in range(3):
        registry.record_failure("auth")
    assert registry.is_open("auth")  # OPEN

    time.sleep(0.15)  # chờ recovery 0.1s
    # is_open trả False khi HALF_OPEN (cho phép 1 request thử)
    assert not registry.is_open("auth")


def test_half_open_success_closes_circuit(registry):
    """HALF_OPEN + thành công → trở về CLOSED."""
    for _ in range(3):
        registry.record_failure("auth")
    time.sleep(0.15)
    registry.is_open("auth")  # trigger HALF_OPEN
    registry.record_success("auth")
    assert not registry.is_open("auth")
    assert registry.status()["auth"] == State.CLOSED.value


def test_half_open_failure_reopens_circuit(registry):
    """HALF_OPEN + thất bại → quay lại OPEN."""
    for _ in range(3):
        registry.record_failure("auth")
    time.sleep(0.15)
    registry.is_open("auth")  # trigger HALF_OPEN
    registry.record_failure("auth")
    assert registry.is_open("auth")


def test_different_services_independent(registry):
    """Circuit breaker của từng service độc lập."""
    for _ in range(3):
        registry.record_failure("auth")
    # service 'ai' vẫn CLOSED
    assert not registry.is_open("ai")


def test_status_returns_all_services(registry):
    """status() trả đúng trạng thái cho mọi service đã biết."""
    registry.record_failure("matching")
    registry.record_failure("matching")
    s = registry.status()
    assert "matching" in s
    assert s["matching"] == State.CLOSED.value  # chưa đủ 3 lỗi


def test_half_open_lets_only_one_probe_through(registry):
    """HALF_OPEN chỉ cho 1 request thử; các request khác vẫn bị chặn tới khi có kết quả."""
    for _ in range(3):
        registry.record_failure("ai")
    time.sleep(0.15)
    assert not registry.is_open("ai")   # request thử
    assert registry.is_open("ai")       # request thứ hai bị chặn
    assert registry.is_open("ai")
    registry.record_success("ai")
    assert not registry.is_open("ai")
    assert not registry.is_open("ai")   # CLOSED: cho qua bình thường


def test_stuck_probe_allows_another_after_recovery(registry):
    """Request thử không bao giờ ghi nhận kết quả (vd. client ngắt) thì không khoá service mãi."""
    for _ in range(3):
        registry.record_failure("ai")
    time.sleep(0.15)
    assert not registry.is_open("ai")   # request thử bị treo
    assert registry.is_open("ai")
    time.sleep(0.15)
    assert not registry.is_open("ai")   # quá recovery → cho request thử khác
