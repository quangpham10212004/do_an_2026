import type { IsoDateTime, Uuid } from "./common";

// US-33 (PRD-MSG-1..4) — nhắn tin trong yêu cầu / quan hệ mentoring (mentoring-service).

export type MessageSenderRole = "MENTEE" | "MENTOR";
export type MessageReportReason = "SPAM" | "HARASSMENT" | "OFF_PLATFORM_PAYMENT" | "OTHER";
export type MessageReportStatus = "OPEN" | "RESOLVED";
export type MessageReportOutcome = "DISMISSED" | "WARNED";

export interface ChatMessage {
  id: Uuid;
  senderId: Uuid;
  senderRole: MessageSenderRole;
  /** Đã che SĐT/email khi cặp chưa có phiên trả phí được xác nhận. */
  body: string;
  mine: boolean;
  createdAt: string;
}

/** id = id yêu cầu mentoring. */
export interface ConversationSummary {
  id: Uuid;
  counterpartId: Uuid;
  counterpartName: string | null;
  counterpartRole: MessageSenderRole;
  requestStatus: string;
  lastMessage: string | null;
  lastMessageAt: string | null;
  lastFromMe: boolean;
  unread: number;
  writable: boolean;
}

export interface ConversationView {
  conversation: ConversationSummary;
  messages: ChatMessage[];
  contactsMasked: boolean;
  /** null = không giới hạn. */
  remainingBeforeAccept: number | null;
  readOnlyAt: string | null;
  pollIntervalSeconds: number;
}

export interface MessageReport {
  id: Uuid;
  conversationId: Uuid;
  reporterId: Uuid;
  reporterName: string | null;
  reason: MessageReportReason;
  note: string | null;
  status: MessageReportStatus;
  outcome: MessageReportOutcome | null;
  resolutionNote: string | null;
  createdAt: string;
  resolvedAt: string | null;
  reportedMessage: ChatMessage | null;
  senderName: string | null;
  /** Chỉ có ở chi tiết khi hồ sơ còn OPEN. */
  thread: ChatMessage[] | null;
  /** Vai trò của người báo cáo trong cuộc trò chuyện. */
  reporterRole: "MENTEE" | "MENTOR" | null;
  /** Số báo cáo trước đó nhắm vào cùng người gửi tin bị báo (do backend đếm). */
  priorReports: number;
  /** Chế tài đã áp kèm kết luận WARNED; null = không có. */
  sanction: "RESTRICTED_7D" | "SUSPENDED" | null;
}

export type ContactKind = "PHONE" | "EMAIL" | "LINK" | "SOCIAL";

/** Bản chốt v2.0 §12 — tin nhắn bị che liên hệ, gộp theo người gửi. */
export interface ContactViolationSummary {
  userId: Uuid;
  userName: string | null;
  count: number;
  kinds: ContactKind[];
  lastAt: IsoDateTime;
  /** Đã đạt 3 lần / 30 ngày và đã báo admin. */
  flagged: boolean;
  /** Vai trò trong cuộc trò chuyện xảy ra vi phạm; null khi không xác định. */
  role: "MENTEE" | "MENTOR" | null;
  /** Đoạn tin nhắn đã che thông tin liên hệ của lượt gần nhất; null với lượt cũ chưa lưu. */
  detected: string | null;
}
