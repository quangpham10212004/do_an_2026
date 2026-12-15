"""
Xác thực JWT tại gateway — verify chữ ký + expiry, trả user_id và roles.
Không gọi auth-service (stateless): gateway chỉ cần JWT_SECRET giống auth-service.

Public paths (không cần JWT): đăng nhập/đăng ký và các đường dẫn mà chính service đích cũng cho ẩn danh
(app.security.public-paths của từng service, hoặc service tự kiểm chữ ký / token trên query).
Internal paths (/internal/**): được chặn hoàn toàn, không bao giờ forward.
"""
import logging
import re
from dataclasses import dataclass

import jwt

from app.config import settings

log = logging.getLogger(__name__)

_ALGORITHM = "HS256"

# Các prefix path được forward mà không cần Authorization header.
PUBLIC_PREFIXES: tuple[str, ...] = (
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/refresh",
    "/api/auth/logout",
    "/api/auth/verify-email",
    "/api/auth/verify-token",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
    "/health",
)

# Công khai theo đúng (method, đường dẫn): phải khớp với app.security.public-paths của service đích.
_READ = ("GET", "HEAD")
_SEG = r"[^/]+"
PUBLIC_ROUTES: tuple[tuple[tuple[str, ...], re.Pattern[str]], ...] = tuple(
    (methods, re.compile(pattern)) for methods, pattern in (
        (_READ, rf"/api/profile/avatars/{_SEG}"),                          # thẻ <img> không gửi token
        (_READ, rf"/api/profile/mentor/{_SEG}/domains/public"),
        (_READ, rf"/api/learning/blog/covers/{_SEG}"),
        (_READ, rf"/api/payment/referrals/codes/{_SEG}"),                  # kiểm tra mã trước khi đăng ký
        (("POST",), r"/api/payment/momo/ipn"),                             # cổng thanh toán, service kiểm chữ ký
        (_READ + ("POST",), r"/api/payment/vnpay/ipn"),
        # Khách xem mentor và blog (service đích tự ẩn phần riêng tư)
        (_READ, r"/api/profile/mentors"),
        (_READ, r"/api/profile/mentors/extras"),
        (_READ, r"/api/mentoring/mentors/completed-counts"),
        (_READ, rf"/api/profile/mentor/{_SEG}"),
        (_READ, r"/api/learning/blog/posts"),
        (_READ, rf"/api/learning/blog/posts/{_SEG}"),
        (_READ, rf"/api/learning/blog/posts/{_SEG}/comments"),
        (_READ, r"/api/learning/blog/tags"),
        (_READ, rf"/api/learning/blog/authors/{_SEG}"),
        (_READ, rf"/api/ai/verification/videos/{_SEG}/stream"),            # thẻ <video>: ai-service kiểm ?token=
        (_READ, rf"/api/ai/verification/answer-videos/{_SEG}/stream"),
    )
)


@dataclass
class TokenClaims:
    user_id: str
    roles: list[str]
    email: str = ""


class AuthError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def is_public(path: str, method: str = "GET") -> bool:
    if any(path.startswith(p) for p in PUBLIC_PREFIXES):
        return True
    return any(method.upper() in methods and pattern.fullmatch(path) for methods, pattern in PUBLIC_ROUTES)


def has_dot_segment(path: str) -> bool:
    """`.` / `..` sẽ bị httpx chuẩn hoá khi forward, tức đường dẫn được kiểm khác đường dẫn được gọi."""
    return any(part in (".", "..") for part in path.split("/"))


def is_internal(path: str) -> bool:
    """Path /internal/** không bao giờ được expose ra ngoài."""
    return "/internal/" in path


def decode_token(authorization: str | None) -> TokenClaims | None:
    """
    Decode JWT từ header Authorization: Bearer <token>.
    Trả None nếu không có token (dùng cho public paths).
    Raise AuthError nếu token có nhưng không hợp lệ.
    """
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthError("Header Authorization không hợp lệ")
    token = parts[1]
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[_ALGORITHM],
        )
        roles = payload.get("roles", [])
        if isinstance(roles, str):
            roles = [roles]
        return TokenClaims(
            user_id=str(payload.get("sub", "")),
            roles=roles,
            email=payload.get("email", ""),
        )
    except jwt.ExpiredSignatureError:
        raise AuthError("Token đã hết hạn")
    except jwt.InvalidTokenError as e:
        raise AuthError(f"Token không hợp lệ: {e}")
