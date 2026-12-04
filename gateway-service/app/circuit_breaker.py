"""
Circuit Breaker đơn giản theo pattern 3 trạng thái: CLOSED → OPEN → HALF_OPEN.

CLOSED  : request chạy bình thường; đếm lỗi liên tiếp.
OPEN    : chặn mọi request, trả 503 ngay; sau `recovery_seconds` chuyển HALF_OPEN.
HALF_OPEN: cho 1 request thử qua; thành công → CLOSED, thất bại → OPEN lại.

Lưu trạng thái in-memory (đủ cho 1 instance gateway dev). Production thật cần
đồng bộ trạng thái qua Redis — ghi chú trong ADR.
"""
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock

log = logging.getLogger(__name__)


class State(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


@dataclass
class _Breaker:
    failures: int = 0
    state: State = State.CLOSED
    opened_at: float = 0.0
    lock: Lock = field(default_factory=Lock, compare=False, repr=False)


class CircuitBreakerRegistry:
    """Registry quản lý một Circuit Breaker per upstream service."""

    def __init__(self, failure_threshold: int, recovery_seconds: float) -> None:
        self._threshold = failure_threshold
        self._recovery = recovery_seconds
        self._breakers: dict[str, _Breaker] = {}
        self._lock = Lock()

    def _get(self, service: str) -> _Breaker:
        with self._lock:
            if service not in self._breakers:
                self._breakers[service] = _Breaker()
            return self._breakers[service]

    def is_open(self, service: str) -> bool:
        """True nếu circuit đang OPEN (chặn request)."""
        cb = self._get(service)
        with cb.lock:
            if cb.state == State.OPEN:
                if time.monotonic() - cb.opened_at >= self._recovery:
                    cb.state = State.HALF_OPEN
                    log.info("Circuit breaker [%s]: OPEN → HALF_OPEN", service)
                    return False  # cho 1 request thử
                return True
            return False

    def record_success(self, service: str) -> None:
        cb = self._get(service)
        with cb.lock:
            if cb.state in (State.HALF_OPEN, State.CLOSED):
                cb.failures = 0
                cb.state = State.CLOSED

    def record_failure(self, service: str) -> None:
        cb = self._get(service)
        with cb.lock:
            cb.failures += 1
            if cb.state == State.HALF_OPEN or cb.failures >= self._threshold:
                cb.state = State.OPEN
                cb.opened_at = time.monotonic()
                log.warning(
                    "Circuit breaker [%s]: → OPEN (failures=%d)", service, cb.failures
                )

    def status(self) -> dict[str, str]:
        """Dùng cho health endpoint."""
        with self._lock:
            return {svc: cb.state.value for svc, cb in self._breakers.items()}
