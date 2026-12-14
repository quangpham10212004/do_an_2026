from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Serialize JSON theo camelCase (CONVENTIONS.md mục 3)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ReindexRequest(CamelModel):
    """profile-service chỉ gửi ĐỊNH DANH hồ sơ — text nguồn do matching-service tự
    đọc từ profile_db, nên format text chuẩn hoá là chuyện riêng của matching."""

    user_id: str
    role: Literal["MENTOR", "MENTEE"] | None = None
    force: bool = False


class IndexStatusResponse(CamelModel):
    user_id: str
    role: str | None
    status: Literal["UPDATED", "UNCHANGED", "PENDING"]
    indexed_at: datetime | None = None


class RebuildResponse(CamelModel):
    mentors: int
    mentees: int
    pending: int


class RankedMentor(CamelModel):
    mentor_id: str
    display_name: str
    domain: str
    skills: list[str]
    similarity_score: float
    final_score: float
    rating: float
    rating_count: int
    years_experience: int
    hourly_rate: float
    matched_skills: list[str]
    reasons: list[str]
    # US-35 — tín hiệu xếp hạng mới + phần đóng góp từng tín hiệu (cộng lại = finalScore)
    schedule_fit: float = 0.0
    # Hybrid re-ranking — độ khớp kỹ năng dạng từ khoá (0–1), bổ sung cho similarity_score (semantic).
    skill_match: float = 0.0
    responsiveness: float = 0.5
    median_response_hours: float | None = None
    new_mentor: bool = False
    rating_used: float = 0.0
    score_parts: dict[str, float] = {}
    headline: str | None = None
    # Giá vượt ngân sách (maxRate) của mentee: vẫn được gợi ý nhưng đứng cuối danh sách. over_budget_by = số đồng vượt / giờ.
    over_budget: bool = False
    over_budget_by: float | None = None
    # Chuyển ngách: lĩnh vực mentor từng làm; transition_fit = mentor từng chuyển đúng từ lĩnh vực hiện tại của mentee.
    previous_domains: list[str] = []
    transition_fit: bool = False


class NearestMentor(CamelModel):
    display_name: str
    similarity: float


class TopScored(CamelModel):
    display_name: str
    final_score: float
    score_parts: dict[str, float] = {}


class FilterStage(CamelModel):
    ms: float = 0.0
    considered: int = 0
    excluded: dict[str, int] = {}
    eligible: int = 0


class RetrieveStage(CamelModel):
    ms: float = 0.0
    model: str
    dim: int
    k: int
    retrieved: int
    # Văn bản đã đưa vào embedding làm truy vấn (chỉ chế độ chuyển ngách; hồ sơ mentee dùng vector có sẵn thì None).
    query_text: str | None = None
    nearest: list[NearestMentor] = []


class RerankStage(CamelModel):
    ms: float = 0.0
    weights: dict[str, float]
    top: list[TopScored] = []


class ExplainStage(CamelModel):
    ms: float = 0.0
    reasons: int = 0


class PipelineStages(CamelModel):
    """Số liệu thật từng bước của lượt tìm — giao diện dùng để trình bày pipeline AI Matching."""

    filter: FilterStage
    retrieve: RetrieveStage
    rerank: RerankStage
    explain: ExplainStage


class PipelineStats(CamelModel):
    considered: int = 0
    excluded: dict[str, int]
    hidden: int = 0
    eligible: int = 0
    over_budget: int = 0
    k: int
    retrieved: int
    returned: int
    weights: dict[str, float]
    # M4 (NFR-1) — thời gian xử lý pipeline (hard filter, top-K, re-rank, giải thích, ghi impression)
    # tính trên server, phục vụ đo độ trễ (docs/design-ai-matching-spec.md §8) mà không cần dựng
    # histogram riêng; không tính overhead xác thực/rate-limit phía router.
    took_ms: float = 0.0
    stages: PipelineStages | None = None


class EffectiveFilters(CamelModel):
    """US-17 — bộ lọc thực sự được áp dụng cho lượt tìm (request + mặc định từ hồ sơ)."""

    max_rate: float | None = None
    days: list[int] = []
    time_of_day: Literal["MORNING", "AFTERNOON", "EVENING"] | None = None
    language: list[str] = []
    session_type: str | None = None
    min_rating: float | None = None
    from_profile_defaults: list[str] = []


class MatchIntentEcho(CamelModel):
    """Mục đích lượt tìm đã áp dụng: CURRENT (lĩnh vực hồ sơ) hoặc SWITCH (học thứ mới / chuyển ngách)."""

    mode: Literal["CURRENT", "SWITCH"] = "CURRENT"
    target_domain: str | None = None
    goal_text: str | None = None


class MatchingResponse(CamelModel):
    mentee_id: str
    mentors: list[RankedMentor]
    pipeline: PipelineStats
    filters: EffectiveFilters = EffectiveFilters()
    intent: MatchIntentEcho = MatchIntentEcho()
    excluded_by: dict[str, int] = {}
    # US-36 — id của danh sách vừa hiển thị (gửi kèm phản hồi "Không phù hợp"); None khi rỗng / ghi nhật ký lỗi.
    impression_id: str | None = None


class FeedbackRequest(CamelModel):
    """US-36 — "Không phù hợp": ẩn mentor 30 ngày khỏi gợi ý của mentee."""

    mentee_id: str
    mentor_id: str
    reason: Literal["WRONG_DOMAIN", "TOO_EXPENSIVE", "SCHEDULE", "OTHER"]
    note: str | None = None
    impression_id: str | None = None


class FeedbackItem(CamelModel):
    id: str
    mentor_id: str
    reason: str
    note: str | None = None
    rank: int | None = None
    created_at: datetime
    hidden_until: datetime


class RankStat(CamelModel):
    rank: int
    impressions: int
    not_relevant: int
    not_relevant_rate: float
    # D11 — dưới ENOUGH_DATA_THRESHOLD lượt hiển thị thì notRelevantRate quá nhiễu để đọc ngưỡng
    # (≤10% hạng 1-3, ≤15% hạng 4-5, docs/design-ai-matching-spec.md §8); False = "chưa đủ dữ liệu".
    enough_data: bool = False


class EvaluationStats(CamelModel):
    days: int
    result_lists: int
    by_rank: list[RankStat]
    # G6 — tách byRank theo nhóm ngân sách (C11): hạng của nhóm vượt ngân sách là hạng trong danh
    # sách đã nối (matching_pipeline._run), nên trộn vào byRank chung có thể lệch tỉ lệ thật của
    # từng nhóm. by_rank giữ nguyên (tương thích ngược) — hai trường dưới là bổ sung.
    by_rank_in_budget: list[RankStat]
    by_rank_over_budget: list[RankStat]
    reasons: dict[str, int]


class SimilarMentor(CamelModel):
    mentor_id: str
    full_name: str
    score: float


class SimilarMentorsResponse(CamelModel):
    mentors: list[SimilarMentor]
