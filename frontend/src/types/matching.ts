import type { IsoDateTime, Uuid } from "./common";
import type { LanguageCode, SessionType, TimeOfDay } from "./profile";

// contracts/matching-service.yaml
export interface RankedMentor {
  mentorId: Uuid;
  displayName: string;
  domain: string;
  skills: string[];
  similarityScore: number;
  finalScore: number;
  rating: number;
  ratingCount: number;
  yearsExperience: number;
  hourlyRate: number;
  matchedSkills: string[];
  reasons: string[];
  /** US-35 — tỉ lệ khung giờ mong muốn của mentee (14 ngày tới) trùng lịch rảnh mentor, 0–1. */
  scheduleFit: number;
  /** Hybrid re-ranking — độ khớp kỹ năng mentor với kỹ năng bạn muốn học / nêu trong mục tiêu, 0–1. */
  skillMatch: number;
  /** 1 = phản hồi ≤ 24 giờ, 0.5 = ≤ 72 giờ hoặc chưa có dữ liệu, 0 = chậm hơn. */
  responsiveness: number;
  medianResponseHours: number | null;
  /** < 3 đánh giá — xếp hạng bằng trung vị rating nền tảng. */
  newMentor: boolean;
  ratingUsed: number;
  /** Phần đóng góp từng tín hiệu vào finalScore (cộng lại = finalScore). */
  scoreParts: Partial<Record<keyof PipelineWeights, number>>;
  headline: string | null;
  /** Giá vượt ngân sách (maxRate): vẫn được gợi ý nhưng đứng cuối danh sách. */
  overBudget: boolean;
  /** Số đồng vượt ngân sách mỗi giờ; null khi trong ngân sách. */
  overBudgetBy: number | null;
  /** Lĩnh vực mentor từng làm trước lĩnh vực hiện tại. */
  previousDomains: string[];
  /** Chuyển ngách: mentor từng chuyển đúng từ lĩnh vực hiện tại của bạn. */
  transitionFit: boolean;
}

export type ExclusionReason = "notVerified" | "unavailable" | "noSchedule" | "fullCapacity" | "domainMismatch";

export interface PipelineWeights {
  similarity: number;
  /** Hybrid re-ranking: khớp kỹ năng dạng từ khoá. */
  skillMatch: number;
  rating: number;
  experience: number;
  /** US-35 */
  scheduleFit: number;
  responsiveness: number;
  /** Chỉ có ở chế độ chuyển ngách. */
  transition?: number;
}

/** Số liệu thật từng bước của lượt tìm — dùng để trình bày pipeline AI Matching (PipelineRun). */
export interface PipelineStages {
  filter: { ms: number; considered: number; excluded: Partial<Record<ExclusionReason, number>>; eligible: number };
  retrieve: {
    ms: number;
    model: string;
    dim: number;
    k: number;
    retrieved: number;
    /** Văn bản đã mã hoá làm truy vấn (chỉ chế độ chuyển ngách). */
    queryText?: string | null;
    nearest: { displayName: string; similarity: number }[];
  };
  rerank: {
    ms: number;
    weights: PipelineWeights;
    top: { displayName: string; finalScore: number; scoreParts: Partial<Record<keyof PipelineWeights, number>> }[];
  };
  explain: { ms: number; reasons: number };
}

export interface PipelineStats {
  /** Số hồ sơ mentor được xét. */
  considered: number;
  /** Bị ràng buộc hệ thống loại (đếm trên toàn bộ mentor). */
  excluded: Partial<Record<ExclusionReason, number>>;
  /** US-36 — số mentor bạn đang ẩn ("Không phù hợp"). */
  hidden: number;
  /** Qua mọi ràng buộc hệ thống và mọi bộ lọc người dùng. */
  eligible: number;
  /** Số mentor qua mọi bộ lọc nhưng vượt ngân sách (được xếp cuối danh sách). */
  overBudget: number;
  k: number;
  retrieved: number;
  returned: number;
  weights: PipelineWeights;
  /** M4 (NFR-1) — thời gian xử lý pipeline tính trên server (ms); không tính overhead router. */
  tookMs: number;
  /** Số liệu từng bước; thiếu ở phiên bản matching-service cũ. */
  stages?: PipelineStages | null;
}

/** US-17 — tên bộ lọc = tên query param của GET /api/matching/mentors. */
export type MatchFilterName = "maxRate" | "days" | "timeOfDay" | "language" | "sessionType" | "minRating";

/** Bộ lọc người dùng; null / [] / false = không bật. */
export interface MatchFilterValues {
  maxRate: number | null;
  days: number[];
  timeOfDay: TimeOfDay | null;
  language: LanguageCode[];
  sessionType: SessionType | null;
  minRating: number | null;
}

/** Bộ lọc hiệu lực server trả lại, kèm những bộ lọc lấy từ sở thích hồ sơ. */
export interface EffectiveFilters extends MatchFilterValues {
  fromProfileDefaults: MatchFilterName[];
}

/** Lượt tìm: CURRENT = lĩnh vực chính của hồ sơ; SWITCH = một lĩnh vực phụ mentee đã chọn trong hồ sơ. */
export interface MatchIntentValue {
  mode: "CURRENT" | "SWITCH";
  targetDomain?: string;
  goalText?: string;
}

export interface MatchQuery {
  limit?: number;
  intent?: MatchIntentValue;
  /** Bỏ trống = dùng sở thích hồ sơ cho các bộ lọc không truyền. */
  filters?: MatchFilterValues;
  useProfileDefaults?: boolean;
}

export interface MatchResult {
  menteeId: Uuid;
  mentors: RankedMentor[];
  pipeline: PipelineStats;
  filters: EffectiveFilters;
  /** Mục đích server đã áp dụng. */
  intent: MatchIntentValue;
  /** US-18 — số mentor mỗi bộ lọc đang bật loại riêng (sẽ có thêm nếu chỉ bỏ bộ lọc đó). */
  excludedBy: Partial<Record<MatchFilterName, number>>;
  /** US-36 — id danh sách vừa hiển thị, gửi kèm phản hồi "Không phù hợp". */
  impressionId: Uuid | null;
}

/** US-36 (PRD-MATCH-6) */
export type NotRelevantReason = "WRONG_DOMAIN" | "TOO_EXPENSIVE" | "SCHEDULE" | "OTHER";

export interface MatchFeedback {
  id: Uuid;
  mentorId: Uuid;
  reason: NotRelevantReason;
  note: string | null;
  rank: number | null;
  createdAt: IsoDateTime;
  hiddenUntil: IsoDateTime;
}

export type IndexState = "UPDATED" | "UNCHANGED" | "PENDING";

export interface IndexStatus {
  userId: Uuid;
  role: "MENTOR" | "MENTEE" | null;
  status: IndexState;
  indexedAt: IsoDateTime | null;
}

export interface RebuildResult {
  mentors: number;
  mentees: number;
  pending: number;
}

/** GET /api/matching/admin/evaluation — chỉ ADMIN. */
export interface RankStat {
  rank: number;
  impressions: number;
  notRelevant: number;
  notRelevantRate: number;
  /** D11 — false khi impressions < 100: notRelevantRate còn quá nhiễu để đọc ngưỡng. */
  enoughData: boolean;
}

export interface EvaluationStats {
  days: number;
  resultLists: number;
  /** Gộp cả hai nhóm ngân sách — hạng của nhóm vượt ngân sách là hạng trong danh sách đã nối. */
  byRank: RankStat[];
  /** G6 — chỉ mentor trong ngân sách (C11), cùng cấu trúc byRank. */
  byRankInBudget: RankStat[];
  /** G6 — chỉ mentor vượt ngân sách (C11), cùng cấu trúc byRank. */
  byRankOverBudget: RankStat[];
  reasons: Partial<Record<NotRelevantReason | "OTHER", number>>;
}
