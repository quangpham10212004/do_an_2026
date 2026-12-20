import os

# Giá trị dev mặc định — chỉ để chạy local/test; dev_secret_warnings() cảnh báo khi còn dùng.
_DEV_JWT_SECRET = "dev-only-secret-change-me-0123456789-abcdefghijklmnopqrstuvwxyz"
_DEV_INTERNAL_API_KEY = "dev-internal-key"

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", _DEV_INTERNAL_API_KEY)
JWT_SECRET = os.getenv("JWT_SECRET", _DEV_JWT_SECRET)

# CSDL riêng của ai-service (CONVENTIONS.md mục 7 — 1 database cho mỗi service).
AI_DB_URL = os.getenv("AI_DB_URL", "postgresql://postgres:postgres@localhost:5438/ai_db")

# Service khác mà ai-service gọi tới (header X-Internal-Token).
PROFILE_SERVICE_URL = os.getenv("PROFILE_SERVICE_URL", "http://localhost:8082")
MENTORING_SERVICE_URL = os.getenv("MENTORING_SERVICE_URL", "http://localhost:8083")
# US-46 (NFR-10): số CV tải lên (upload + parse) tối đa mỗi giờ cho một người dùng
# 0 (mặc định) = không giới hạn số CV tải lên; đặt > 0 để bật giới hạn mỗi giờ cho mỗi người dùng (NFR-10).
CV_UPLOADS_PER_HOUR = int(os.getenv("CV_UPLOAD_RATE_LIMIT_PER_HOUR", "0"))
# auth-service giữ nhật ký kiểm toán (US-30): POST /internal/audit, gọi kiểu bắn-rồi-quên.
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8081")
AUDIT_TIMEOUT_SECONDS = float(os.getenv("AUDIT_TIMEOUT_SECONDS", "3"))
SERVICE_TIMEOUT_SECONDS = float(os.getenv("SERVICE_TIMEOUT_SECONDS", "20"))
# Kiểm tra quyền mentor tải CV (gọi mentoring-service) nằm trên đường request => timeout ngắn.
RELATIONSHIP_CHECK_TIMEOUT_SECONDS = float(os.getenv("RELATIONSHIP_CHECK_TIMEOUT_SECONDS", "3"))

# OpenAI: xử lý văn bản, phỏng vấn giọng nói và chép lời.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-5.4-mini")
OPENAI_FAST_TEXT_MODEL = os.getenv("OPENAI_FAST_TEXT_MODEL", "gpt-6-luna")
OPENAI_TEXT_REASONING_EFFORT = os.getenv("OPENAI_TEXT_REASONING_EFFORT", "none")
OPENAI_FAST_TEXT_REASONING_EFFORT = os.getenv("OPENAI_FAST_TEXT_REASONING_EFFORT", "none")
OPENAI_TEXT_MAX_TOKENS = int(os.getenv("OPENAI_TEXT_MAX_TOKENS", "4000"))
OPENAI_TEXT_TIMEOUT_SECONDS = float(os.getenv("OPENAI_TEXT_TIMEOUT_SECONDS", "30"))
# Phòng xác thực mentor dùng GPT-Live qua WebRTC.
OPENAI_LIVE_MODEL = os.getenv("OPENAI_LIVE_MODEL", "gpt-live-1.2")
OPENAI_LIVE_VOICE = os.getenv("OPENAI_LIVE_VOICE", "marin")
# API phỏng vấn cũ dùng Realtime. Khi thiếu key, dev/test có thể dùng bản ghi giả lập.
OPENAI_REALTIME_MODEL = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime-2.1-mini")
OPENAI_REALTIME_VOICE = os.getenv("OPENAI_REALTIME_VOICE", "marin")
OPENAI_REALTIME_VAD = os.getenv("OPENAI_REALTIME_VAD", "server_vad")
OPENAI_TRANSCRIBE_MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-transcribe")
OPENAI_LIVE_TRANSCRIBE_MODEL = os.getenv("OPENAI_LIVE_TRANSCRIBE_MODEL", "gpt-live-transcribe")
VOICE_INTERVIEW_TOPICS = int(os.getenv("VOICE_INTERVIEW_TOPICS", "4"))
# Buổi giọng nói là một lần ngồi: IN_PROGRESS quá VOICE_SESSION_MINUTES phút mà chưa có bản ghi => ABANDONED.
VOICE_SESSION_MINUTES = float(os.getenv("VOICE_SESSION_MINUTES", "30"))
# FR-10.x — số buổi luyện phỏng vấn với AI miễn phí của mỗi mentee (trọn đời).

# FR-7.3 / FR-8.4 — số lượt hỏi-đáp cố định của mỗi tính năng.
ENRICHMENT_MAX_TURNS = int(os.getenv("ENRICHMENT_MAX_TURNS", "4"))

# Xác thực mentor 2 vòng (docs/design-mentor-verification.md §4, §11): số lần làm vòng 1 (chỉ lần không hoàn thành hợp lệ
# tính), thời gian chờ sau khi bị đóng đợt hoặc từ chối, số lần admin được yêu cầu làm lại vòng 1 (không tính vào số lần làm).
VERIFICATION_MAX_ATTEMPTS_PER_ROUND = int(os.getenv("VERIFICATION_MAX_ATTEMPTS_PER_ROUND", "2"))
VERIFICATION_RETRY_DAYS = float(os.getenv("VERIFICATION_RETRY_DAYS", "15"))
VERIFICATION_ROUND1_MAX_RETAKE = int(os.getenv("VERIFICATION_ROUND1_MAX_RETAKE", "2"))
# Vòng 2 — admin phỏng vấn qua Jitsi (docs/design-mentor-verification.md §6, D8, D9): số khung giờ đề xuất, hạn mentor chọn,
# số lần đổi giờ và báo trước, trần kỹ thuật của token phòng (KHÔNG phải thời lượng buổi), thời gian chờ mentor vào phòng.
VERIFICATION_ROUND2_SLOT_COUNT = int(os.getenv("VERIFICATION_ROUND2_SLOT_COUNT", "3"))
VERIFICATION_ROUND2_MAX_RESCHEDULE = int(os.getenv("VERIFICATION_ROUND2_MAX_RESCHEDULE", "2"))
VERIFICATION_ROUND2_RESCHEDULE_NOTICE_HOURS = float(os.getenv("VERIFICATION_ROUND2_RESCHEDULE_NOTICE_HOURS", "24"))
VERIFICATION_SLOT_CHOICE_DAYS = float(os.getenv("VERIFICATION_SLOT_CHOICE_DAYS", "3"))
VERIFICATION_SLOT_MIN_LEAD_MINUTES = float(os.getenv("VERIFICATION_SLOT_MIN_LEAD_MINUTES", "60"))
VERIFICATION_ROOM_MAX_HOURS = float(os.getenv("VERIFICATION_ROOM_MAX_HOURS", "4"))
VERIFICATION_ROOM_OPENS_BEFORE_MINUTES = float(os.getenv("VERIFICATION_ROOM_OPENS_BEFORE_MINUTES", "10"))
VERIFICATION_ROOM_GRACE_MINUTES = float(os.getenv("VERIFICATION_ROOM_GRACE_MINUTES", "10"))

# Vòng 1 có camera (docs/design-mentor-verification.md §5): video + âm thanh quay theo đoạn. Lưu ở object storage khi có S3_*, ngược lại trên đĩa (docker volume).
# Thư mục (khi lưu trên đĩa) đọc lúc gọi (test đổi được), không cố định lúc import.
VERIFICATION_STORAGE_DIR = os.getenv("VERIFICATION_STORAGE_DIR", "./data/verification")
VIDEO_RETENTION_DAYS = float(os.getenv("VIDEO_RETENTION_DAYS", "60"))
# Camera/micro ngắt: khoảng trống giữa hai đoạn > VIDEO_MAX_GAP_SECONDS bật cờ CAMERA_OFF; tổng thời gian mất >
# VIDEO_RECONNECT_SECONDS thì lần làm bị vô hiệu (INVALIDATED, tính vào số lần).
VIDEO_MAX_GAP_SECONDS = float(os.getenv("VIDEO_MAX_GAP_SECONDS", "10"))
VIDEO_RECONNECT_SECONDS = float(os.getenv("VIDEO_RECONNECT_SECONDS", "60"))
# Phỏng vấn trực tiếp: kích thước tối đa video của MỘT câu trả lời (multipart `media`).
LIVE_ANSWER_MAX_BYTES = int(os.getenv("LIVE_ANSWER_MAX_BYTES", str(60 * 1024 * 1024)))
VIDEO_MAX_CHUNK_BYTES = int(os.getenv("VIDEO_MAX_CHUNK_BYTES", str(8 * 1024 * 1024)))
VIDEO_PLAY_TOKEN_SECONDS = int(os.getenv("VIDEO_PLAY_TOKEN_SECONDS", "600"))
# Mentor đã nộp bản chép lời mà không gọi finish (đóng tab): sau chừng này phút job nền tự chốt video.
VIDEO_FINISH_GRACE_MINUTES = float(os.getenv("VIDEO_FINISH_GRACE_MINUTES", "10"))
# Chép lời lại phía server từ âm thanh đã tải (D12): tỉ lệ khác biệt theo từ vượt ngưỡng => cờ TRANSCRIPT_MISMATCH.
TRANSCRIPT_MISMATCH_THRESHOLD = float(os.getenv("TRANSCRIPT_MISMATCH_THRESHOLD", "0.30"))
TRANSCRIBE_TIMEOUT_SECONDS = float(os.getenv("TRANSCRIBE_TIMEOUT_SECONDS", "90"))
TRANSCRIBE_MAX_BYTES = 24 * 1024 * 1024  # API chép lời nhận tối đa 25 MB
MAX_ANSWER_LENGTH = 5000

# Lưu file CV: object storage khi có S3_* (xem app/blobstore.py), ngược lại thư mục này (docker volume).
CV_STORAGE_DIR = os.getenv("CV_STORAGE_DIR", "./data/cv")
MAX_CV_BYTES = 5 * 1024 * 1024

# Job thử lại đồng bộ goal sang profile-service khi profile-service tạm thời lỗi.
PROFILE_SYNC_RETRY_SECONDS = float(os.getenv("PROFILE_SYNC_RETRY_SECONDS", "120"))


def is_prod() -> bool:
    """APP_ENV=prod (tương đương Spring profile prod ở các service Java)."""
    return os.getenv("APP_ENV", "dev").strip().lower() == "prod"


def enforce_prod_secrets() -> None:
    """NFR-9 — APP_ENV=prod mà JWT_SECRET / INTERNAL_API_KEY còn giá trị dev mặc định => không khởi động."""
    names = [n for n, v, dev in (("JWT_SECRET", JWT_SECRET, _DEV_JWT_SECRET),
                                 ("INTERNAL_API_KEY", INTERNAL_API_KEY, _DEV_INTERNAL_API_KEY)) if v == dev]
    if is_prod() and names:
        raise RuntimeError(f"APP_ENV=prod: {', '.join(names)} đang dùng giá trị DEV mặc định — "
                           "đặt biến môi trường thật trước khi khởi động")


def dev_secret_warnings() -> list[str]:
    """
    Cảnh báo (log lúc khởi động) khi JWT_SECRET / INTERNAL_API_KEY đang dùng giá trị dev
    mặc định. Không chặn khởi động để local dev và test vẫn chạy được, nhưng khi triển
    khai thật bắt buộc phải đặt hai biến này (xem .env.example).
    """
    warnings = []
    if JWT_SECRET == _DEV_JWT_SECRET:
        warnings.append("!!! JWT_SECRET chưa được đặt — đang dùng khoá DEV mặc định, ai cũng có thể "
                        "giả mạo token. KHÔNG dùng cấu hình này khi triển khai thật !!!")
    if INTERNAL_API_KEY == _DEV_INTERNAL_API_KEY:
        warnings.append("!!! INTERNAL_API_KEY chưa được đặt — đang dùng khoá DEV mặc định cho /internal/**. "
                        "KHÔNG dùng cấu hình này khi triển khai thật !!!")
    return warnings
