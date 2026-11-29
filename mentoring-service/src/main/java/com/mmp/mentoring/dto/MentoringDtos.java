package com.mmp.mentoring.dto;

import com.mmp.mentoring.entity.SessionType;
import jakarta.validation.constraints.*;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public final class MentoringDtos {

    private MentoringDtos() {
    }

    // ---------- Mentoring requests ----------

    /**
     * US-14 (PRD-REQ-1) — form yêu cầu: goal bắt buộc 50–1000 ký tự (sau trim), sessionType, frequency,
     * expectedDurationMonths ∈ {1, 3, 6}, message tuỳ chọn.
     */
    public record CreateRequestInput(@NotNull UUID mentorId,
                                     @NotBlank @Size(max = 2000) String goal,
                                     @NotNull SessionType sessionType,
                                     @NotNull com.mmp.mentoring.entity.MentoringRequest.Frequency frequency,
                                     @NotNull Integer expectedDurationMonths,
                                     @Size(max = 1000) String message) {
    }

    /** US-14 (PRD-REQ-2) — REJECT bắt buộc rejectReason; note tuỳ chọn (≤ 500). */
    public record RespondRequestInput(@NotNull @Pattern(regexp = "ACCEPT|REJECT") String decision,
                                      com.mmp.mentoring.entity.MentoringRequest.RejectReason rejectReason,
                                      @Size(max = 500) String note) {
    }

    /** US-14 — tóm tắt hồ sơ mentee cho mentor xét yêu cầu (lấy từ profile-service, best-effort). */
    public record MenteeSummary(String displayName, String domain, String currentLevel, String goal, List<String> skills) {
    }

    public record RequestView(UUID id, UUID menteeId, String menteeName, UUID mentorId, String mentorName, String message,
                              String goal, String sessionType, String frequency, int expectedDurationMonths,
                              String status, String rejectReason, String responseNote, OffsetDateTime createdAt,
                              OffsetDateTime respondedAt, OffsetDateTime expiredAt, MenteeSummary menteeProfile,
                              String endedBy, String endReason, String endNote, OffsetDateTime endedAt,
                              OffsetDateTime inactivityWarnedAt) {
    }

    /** US-31 — kết thúc mentoring: reason bắt buộc (INACTIVE chỉ hệ thống dùng), note ≤ 500. */
    public record EndRequestInput(@NotNull com.mmp.mentoring.entity.MentoringRequest.EndReason reason, @Size(max = 500) String note) {
    }

    // ---------- Sessions ----------

    /**
     * US-03 (PRD-SES-2) — form đặt lịch. durationMinutes = 60 (buổi thường) hoặc 15 (buổi trải nghiệm, kind = TRIAL), mặc định theo loại buổi;
     * agenda bắt buộc 20–500 ký tự (sau khi trim); preReadLink tuỳ chọn (http/https).
     * topic giữ lại để tương thích client cũ (hiển thị như tiêu đề ngắn).
     */
    /** Kiểm tra mã giới thiệu trước khi đặt lịch (bước "Áp dụng" ở trang đặt lịch). */
    public record ReferralCheckInput(
            @NotNull UUID mentorId,
            @NotBlank @Size(max = 20) String code,
            /** true khi đang đặt buổi trải nghiệm — mã không dùng được ở buổi trải nghiệm. */
            Boolean trial) {
    }

    /** valid = false kèm errorCode/message (mã không dùng được) — không phải lỗi HTTP để giao diện hiện ngay dưới ô nhập mã. */
    public record ReferralCheckResult(boolean valid, String errorCode, String message) {
        public static ReferralCheckResult ok() {
            return new ReferralCheckResult(true, null, null);
        }

        public static ReferralCheckResult invalid(String errorCode, String message) {
            return new ReferralCheckResult(false, errorCode, message);
        }
    }

    public record BookSessionInput(
            @NotNull UUID menteeId,
            @NotNull UUID mentorId,
            @NotNull @Future OffsetDateTime scheduledAt,
            Integer durationMinutes,
            @NotNull SessionType sessionType,
            @NotBlank @Size(max = 500) String agenda,
            @Size(max = 500) String preReadLink,
            @Size(max = 300) String topic,
            /** Bản chốt v2.0 §10 — REGULAR (mặc định) | TRIAL (buổi trải nghiệm 15 phút, phí cố định). */
            @jakarta.validation.constraints.Pattern(regexp = "REGULAR|TRIAL") String kind,
            /** Bản chốt v2.0 §11 — mã giới thiệu của mentor này, chỉ ở yêu cầu đặt buổi thường đầu tiên (không giảm giá). */
            @Size(max = 20) String referralCode,
            /** US-58 — bắt buộc khi sessionType = MOCK_INTERVIEW, bỏ qua với loại khác. */
            @jakarta.validation.Valid MockInterviewDtos.MockIntakeInput mockIntake) {

        /** Tương thích lời gọi cũ (buổi thường). */
        public BookSessionInput(UUID menteeId, UUID mentorId, OffsetDateTime scheduledAt, Integer durationMinutes,
                                SessionType sessionType, String agenda, String preReadLink, String topic) {
            this(menteeId, mentorId, scheduledAt, durationMinutes, sessionType, agenda, preReadLink, topic, null, null, null);
        }

        /** Buổi thường kèm intake phỏng vấn thử (US-58). */
        public BookSessionInput(UUID menteeId, UUID mentorId, OffsetDateTime scheduledAt, Integer durationMinutes,
                                SessionType sessionType, String agenda, String preReadLink, String topic,
                                MockInterviewDtos.MockIntakeInput mockIntake) {
            this(menteeId, mentorId, scheduledAt, durationMinutes, sessionType, agenda, preReadLink, topic, null, null, mockIntake);
        }

        /** Buổi trải nghiệm / mã giới thiệu (v2.0), không có intake. */
        public BookSessionInput(UUID menteeId, UUID mentorId, OffsetDateTime scheduledAt, Integer durationMinutes,
                                SessionType sessionType, String agenda, String preReadLink, String topic,
                                String kind, String referralCode) {
            this(menteeId, mentorId, scheduledAt, durationMinutes, sessionType, agenda, preReadLink, topic, kind, referralCode, null);
        }

        public boolean trial() {
            return "TRIAL".equalsIgnoreCase(kind);
        }
    }

    public record SlotView(OffsetDateTime startAt, OffsetDateTime endAt) {
    }

    public record AvailableSlotsView(String timezone, int durationMinutes, BigDecimal price, List<SlotView> slots) {
    }

    public record CancelSessionInput(@Size(max = 300) String reason) {
    }

    /** Bản chốt v2.0 §6 — phòng học Jitsi: domain + tên phòng + JWT (chỉ người tham gia, trong khung giờ phòng mở). */
    public record RoomView(String provider, String domain, String roomName, String jwt, OffsetDateTime opensAt,
                           OffsetDateTime closesAt, int graceMinutes, boolean moderator) {
    }

    /**
     * Xác thực mentor vòng 2 (docs/design-mentor-verification.md §6.2) — ai-service xin token vào phòng Jitsi cho admin / mentor.
     * Phòng và khung giờ do ai-service quyết định (nó giữ lịch phỏng vấn); mentoring-service chỉ ký.
     */
    public record RoomTokenInput(@NotBlank @Pattern(regexp = "^mentorhub-verify-[0-9a-f]{32}$") String room,
                                 @NotNull UUID userId, @NotBlank @Size(max = 120) String name, boolean moderator,
                                 @NotNull OffsetDateTime notBefore, @NotNull OffsetDateTime expiresAt) {
    }

    public record RoomTokenView(String provider, String domain, String roomName, String jwt) {
    }

    /** Bản chốt v2.0 §5 — mentor từ chối buổi đang chờ xác nhận (hoàn 100% cho mentee). */
    public record DeclineSessionInput(@Size(max = 300) String reason) {
    }

    /** US-04 — mentor đổi link phòng họp riêng cho 1 phiên (https Google Meet / Zoom / Teams). */
    public record MeetingLinkInput(@NotBlank @Size(max = 500) String meetingLink) {
    }

    public record SessionView(UUID id, UUID requestId, UUID menteeId, String menteeName, UUID mentorId, String mentorName,
                              OffsetDateTime scheduledAt, OffsetDateTime endsAt, int durationMinutes, BigDecimal price,
                              String topic, String sessionType, String agenda, String preReadLink,
                              String meetingLink, String status, String cancelledBy, String cancelReason, Integer refundPercent,
                              int rescheduleCount, RescheduleView pendingReschedule,
                              String menteeAttendance, String mentorAttendance, OffsetDateTime attendanceDeadline,
                              String attendanceResolution,
                              boolean reviewed, Integer reviewRating, OffsetDateTime createdAt,
                              DisputeBrief dispute,
                              /* US-37 (PRD-PROF-6) — múi giờ hai bên, frontend hiện giờ địa phương của bên kia khi rê chuột. */
                              String mentorTimezone, String menteeTimezone,
                              /* Bản chốt v2.0 — REGULAR | TRIAL; hạn mentor xác nhận (chỉ AWAITING_MENTOR). */
                              String kind, OffsetDateTime confirmDeadline) {
    }

    /** US-32 — tranh chấp gần nhất của phiên (null nếu chưa có). */
    public record DisputeBrief(UUID id, String status, String outcome, Integer refundPercent) {
    }

    /** US-12 — câu trả lời xác nhận tham dự. */
    public record AttendanceInput(@NotNull com.mmp.mentoring.entity.MentoringSession.Attendance answer) {
    }

    /** US-06 — đề xuất dời lịch. */
    public record RescheduleInput(@NotNull @Future OffsetDateTime newStart) {
    }

    public record RescheduleView(UUID id, UUID sessionId, UUID proposedBy, OffsetDateTime newStart, OffsetDateTime expiresAt,
                                 String status, OffsetDateTime createdAt) {
    }

    /** US-01 — xem trước khi huỷ: % và số tiền được hoàn, nội dung chính sách áp dụng. */
    public record CancelPreviewView(String cancelledBy, int refundPercent, BigDecimal refundAmount, String policyText,
                                    int rewardPoints, boolean lateFreeCancel) {
    }

    /** Dạng rút gọn cho payment-service gọi nội bộ. */
    public record SessionInternalView(UUID id, UUID menteeId, UUID mentorId, OffsetDateTime scheduledAt,
                                      int durationMinutes, BigDecimal price, String status, String kind) {
    }

    public record PaymentSucceededInput(@NotNull UUID transactionId) {
    }

    public record ReviewInput(@NotNull @Min(1) @Max(5) Integer rating, @Size(max = 2000) String comment) {
    }

    public record ReviewView(UUID id, UUID sessionId, UUID menteeId, String menteeName, UUID mentorId, int rating,
                             String comment, OffsetDateTime createdAt) {
    }

    // ---------- US-32: tranh chấp ----------

    /** "Báo cáo sự cố": mô tả 20–2000 ký tự; tối đa 5 link bằng chứng https. */
    public record OpenDisputeInput(@NotNull com.mmp.mentoring.entity.Dispute.Type type,
                                   @NotBlank @Size(max = 4000) String description,
                                   @Size(max = 20) List<@Size(max = 2000) String> evidenceLinks) {
    }

    /** refundPercent chỉ dùng (và bắt buộc 1–99) với PARTIAL_REFUND; note bắt buộc. */
    public record ResolveDisputeInput(@NotNull com.mmp.mentoring.entity.Dispute.Outcome outcome, Integer refundPercent,
                                      @NotBlank @Size(max = 2000) String note,
                                      /** true = ghi nhận lỗi vào độ tin cậy của bên có lỗi (mentor: strike; mentee: tính là không đúng giờ). */
                                      Boolean recordReliability) {

        public ResolveDisputeInput(com.mmp.mentoring.entity.Dispute.Outcome outcome, Integer refundPercent, String note) {
            this(outcome, refundPercent, note, null);
        }

        public boolean reliability() {
            return Boolean.TRUE.equals(recordReliability);
        }
    }

    /** Lời kể / bằng chứng bổ sung của một bên trong tranh chấp đang xử lý. */
    public record DisputeStatementInput(@NotBlank @Size(max = 2000) String description,
                                        @Size(max = 5) java.util.List<@Size(max = 500) String> evidenceLinks) {
    }

    public record DisputeSessionSummary(UUID id, UUID menteeId, String menteeName, UUID mentorId, String mentorName,
                                        OffsetDateTime scheduledAt, OffsetDateTime endsAt, BigDecimal price, String status,
                                        String menteeAttendance, String mentorAttendance, Integer refundPercent) {
    }

    /** firstResponseDueAt = createdAt + 48h; overdue = chưa phản hồi mà quá hạn (hoặc phản hồi trễ). */
    public record DisputeView(UUID id, UUID sessionId, UUID openedBy, String openedByRole, String openedByName, String type,
                              String description, List<String> evidenceLinks, String status, String outcome,
                              Integer refundPercent, String resolutionNote, UUID resolvedBy, OffsetDateTime createdAt,
                              OffsetDateTime firstResponseAt, OffsetDateTime firstResponseDueAt, boolean overdue,
                              OffsetDateTime resolvedAt, DisputeSessionSummary session) {
    }

    // ---------- US-27: khoá mentor ----------

    public record SuspendMentorInput(@Size(max = 500) String reason, UUID actorId) {
    }

    public record SuspendMentorResult(UUID mentorId, int cancelledSessions) {
    }

    /** Điều kiện chặn xoá hồ sơ mentor: còn mentee đang học (yêu cầu ACCEPTED) hoặc phiên sắp diễn ra đang giữ lịch. */
    public record MentorDeletionCheck(UUID mentorId, long activeMentees, long upcomingSessions) {
        public boolean canDelete() {
            return activeMentees == 0 && upcomingSessions == 0;
        }
    }

    // ---------- Notifications ----------

    public record NotificationView(UUID id, String type, String title, String message, String link, boolean read,
                                   OffsetDateTime createdAt) {
    }

    public record NotificationList(long unreadCount, List<NotificationView> items) {
    }

    public record AdminStats(long pendingSessions, long confirmedSessions, long completedSessions,
                             long cancelledSessions, long awaitingAttendanceSessions, long expiredSessions,
                             long noShowMenteeSessions, long noShowMentorSessions, long disputedSessions) {
    }

    // ---------- Internal ----------

    /** Thông báo do service khác (ai-service) tạo qua /internal/notifications. */
    public record NotificationInput(UUID recipientId, String recipientRole, @NotBlank String type,
                                    @NotBlank @Size(max = 200) String title, @NotBlank @Size(max = 2000) String message,
                                    @Size(max = 500) String link) {
    }

    /** Kết quả /internal/relationships — related = có yêu cầu PENDING hoặc ACCEPTED. */
    public record RelationshipView(UUID mentorId, UUID menteeId, boolean related) {
    }
}
