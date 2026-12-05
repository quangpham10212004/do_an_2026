"""
Cấu hình gateway-service — đọc từ biến môi trường.
Các biến bắt buộc được đặt default dev (service log WARNING nếu dùng giá trị dev trong prod).
"""
import logging
import os

from pydantic_settings import BaseSettings

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    # --- Routing ---
    auth_service_url: str = "http://auth-service:8081"
    profile_service_url: str = "http://profile-service:8082"
    mentoring_service_url: str = "http://mentoring-service:8083"
    payment_service_url: str = "http://payment-service:8084"
    learning_service_url: str = "http://learning-service:8085"
    matching_service_url: str = "http://matching-service:8090"
    ai_service_url: str = "http://ai-service:8091"

    # --- Bảo mật ---
    jwt_secret: str = "dev-only-secret-change-me-0123456789-abcdefghijklmnopqrstuvwxyz"
    internal_api_key: str = "dev-internal-key"
    app_env: str = "dev"  # dev | prod

    # --- Redis ---
    redis_host: str = "redis"
    redis_port: int = 6379

    # --- Rate limit ---
    # Giới hạn tổng quát: mọi IP — sliding window
    rate_limit_ip_rps: int = 60          # request/phút mỗi IP (toàn bộ endpoint)
    rate_limit_ip_window: int = 60       # giây
    # Giới hạn theo user_id (authenticated) — ngăn scraping theo tài khoản
    rate_limit_user_rps: int = 120       # request/phút mỗi user
    rate_limit_user_window: int = 60

    # --- Circuit breaker ---
    cb_failure_threshold: int = 5        # số lỗi liên tiếp trước khi mở circuit
    cb_recovery_seconds: int = 30        # giây chờ trước khi thử lại (half-open)

    # --- Proxy ---
    proxy_timeout: float = 30.0          # giây timeout gọi upstream
    # ai-service gọi DeepSeek (tối đa 60 giây) và chép lời (tối đa 90 giây) ngay trong request,
    # nên cần lâu hơn mặc định; cắt sớm thì client nhận 504 dù ai-service vẫn đang xử lý.
    ai_proxy_timeout: float = 120.0

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()

# Mapping service-name → upstream URL (dùng trong router)
UPSTREAM: dict[str, str] = {
    "auth":      settings.auth_service_url,
    "profile":   settings.profile_service_url,
    "mentoring": settings.mentoring_service_url,
    # /api/notifications/** do mentoring-service phục vụ (sở hữu thông báo)
    "notifications": settings.mentoring_service_url,
    "payment":   settings.payment_service_url,
    "learning":  settings.learning_service_url,
    "matching":  settings.matching_service_url,
    "ai":        settings.ai_service_url,
}


def timeout_for(service: str) -> float:
    """Timeout gọi upstream theo service."""
    return settings.ai_proxy_timeout if service == "ai" else settings.proxy_timeout

# Cảnh báo khi dùng bí mật dev trong production
if settings.app_env == "prod":
    if settings.jwt_secret == "dev-only-secret-change-me-0123456789-abcdefghijklmnopqrstuvwxyz":
        log.warning("SECURITY: JWT_SECRET đang dùng giá trị dev mặc định — BẮT BUỘC đổi trước khi triển khai!")
    if settings.internal_api_key == "dev-internal-key":
        log.warning("SECURITY: INTERNAL_API_KEY đang dùng giá trị dev mặc định — BẮT BUỘC đổi trước khi triển khai!")
