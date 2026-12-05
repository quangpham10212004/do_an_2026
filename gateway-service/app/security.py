"""
Xác thực JWT tại gateway — verify chữ ký + expiry, trả user_id và roles.
Không gọi auth-service (stateless): gateway chỉ cần JWT_SECRET giống auth-service.

Public paths (không cần JWT): /api/auth/login, /api/auth/register, ...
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
    # Khớp app.security.public-paths của từng service: thẻ <img>, link giới thiệu
    # và callback cổng thanh toán không gửi Authorization header.
    "/api/profile/avatars/",
    "/api/learning/blog/covers/",
    "/api/payment/referrals/codes/",
    "/api/payment/momo/ipn",
    "/api/payment/vnpay/ipn",
)

# Path có tham số ở giữa. Video stream được ai-service bảo vệ bằng token ký trong
# query (?token=), vì thẻ <video> không gửi Authorization header.
PUBLIC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/profile/mentor/[^/]+/domains/public$"),
    re.compile(r"^/api/ai/verification/videos/[^/]+/stream$"),
    re.compile(r"^/api/ai/verification/answer-videos/[^/]+/stream$"),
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


def is_public(path: str) -> bool:
    return any(path.startswith(p) for p in PUBLIC_PREFIXES) or any(p.match(path) for p in PUBLIC_PATTERNS)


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
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthError("Token đã hết hạn")
    except jwt.InvalidTokenError as e:
        raise AuthError(f"Token không hợp lệ: {e}")
    # Cùng JWT_SECRET còn ký token khác (vd. token xem video `live-answer-video`);
    # chỉ access token của auth-service mới được dùng làm Bearer.
    if payload.get("typ") != "access":
        raise AuthError("Token không phải access token")
    # auth-service ghi một vai trò ở claim `role`; vẫn nhận `roles` (list) cho tương thích.
    roles = payload.get("role") or payload.get("roles") or []
    if isinstance(roles, str):
        roles = [roles]
    return TokenClaims(
        user_id=str(payload["sub"]),
        roles=list(roles),
        email=payload.get("email", ""),
    )
