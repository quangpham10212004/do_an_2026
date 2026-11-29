package com.mmp.mentoring.dto;

import com.mmp.mentoring.entity.MessageReport;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

/** US-33 (PRD-MSG-1..4) — DTO nhắn tin và hồ sơ kiểm duyệt tin nhắn. */
public final class MessagingDtos {

    private MessagingDtos() {
    }

    /** body đã che SĐT/email nếu cặp chưa có phiên trả phí đã xác nhận (người kiểm duyệt luôn thấy nguyên văn). */
    public record MessageView(UUID id, UUID senderId, String senderRole, String body, boolean mine, OffsetDateTime createdAt) {
    }

    /** Một dòng trong hộp thư: id = id yêu cầu mentoring. */
    public record ConversationSummary(UUID id, UUID counterpartId, String counterpartName, String counterpartRole,
                                      String requestStatus, String lastMessage, OffsetDateTime lastMessageAt,
                                      boolean lastFromMe, long unread, boolean writable) {
    }

    /**
     * Luồng tin nhắn (cũ → mới). contactsMasked = SĐT/email đang bị che; remainingBeforeAccept = số tin mentee còn gửi
     * được trước khi được chấp nhận (null khi không giới hạn); readOnlyAt = lúc cuộc trò chuyện chuyển chỉ đọc (null khi
     * yêu cầu còn mở).
     */
    public record ConversationView(ConversationSummary conversation, List<MessageView> messages, boolean contactsMasked,
                                   Integer remainingBeforeAccept, OffsetDateTime readOnlyAt, int pollIntervalSeconds) {
    }

    public record SendMessageInput(@NotNull @Size(max = 4000) String body) {
    }

    public record UnreadCount(long unread) {
    }

    public record ReportMessageInput(@NotNull MessageReport.Reason reason, @Size(max = 1000) String note) {
    }

    /** sanction chỉ đi kèm outcome WARNED (400 INVALID_SANCTION nếu gửi với DISMISSED). */
    public record ResolveReportInput(@NotNull MessageReport.Outcome outcome, @Size(max = 1000) String note,
                                     MessageReport.Sanction sanction) {

        public ResolveReportInput(MessageReport.Outcome outcome, String note) {
            this(outcome, note, null);
        }
    }

    /**
     * Hồ sơ kiểm duyệt. reportedMessage luôn có (nguyên văn); thread = toàn bộ cuộc trò chuyện, CHỈ trả khi hồ sơ còn OPEN
     * (PRD-MSG-4) — hồ sơ đã đóng trả null.
     */
    public record MessageReportView(UUID id, UUID conversationId, UUID reporterId, String reporterName, String reason,
                                    String note, String status, String outcome, String resolutionNote,
                                    OffsetDateTime createdAt, OffsetDateTime resolvedAt, MessageView reportedMessage,
                                    String senderName, List<MessageView> thread,
                                    /** MENTEE | MENTOR — vai trò của người báo cáo trong cuộc trò chuyện. */
                                    String reporterRole,
                                    /** Số báo cáo trước đó (tạo sớm hơn) nhắm vào cùng người gửi tin bị báo. */
                                    int priorReports,
                                    /** Chế tài đã áp kèm kết luận WARNED; null = không có. */
                                    String sanction) {
    }

    /**
     * Bản chốt v2.0 §12 — tổng hợp tin nhắn bị che thông tin liên hệ theo người gửi trong {@code days} ngày gần nhất.
     * {@code kinds}: PHONE / EMAIL / LINK / SOCIAL; {@code flagged}: đã đạt ngưỡng 3 lần / 30 ngày và đã báo admin.
     */
    public record ContactViolationSummary(UUID userId, String userName, int count, List<String> kinds,
                                          OffsetDateTime lastAt, boolean flagged,
                                          /** MENTEE | MENTOR — vai trò trong cuộc trò chuyện xảy ra vi phạm; null khi không xác định. */
                                          String role,
                                          /** Đoạn tin nhắn đã che thông tin liên hệ của lượt gần nhất; null với lượt cũ chưa lưu. */
                                          String detected) {
    }
}
