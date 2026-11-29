package com.mmp.payment.dto;

import com.mmp.payment.entity.Referral;
import com.mmp.payment.entity.Refund;
import com.mmp.payment.entity.RewardEntry;
import com.mmp.payment.entity.Transaction;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public final class PaymentDtos {

    private PaymentDtos() {
    }

    public record CardInput(
            @NotBlank @Size(max = 23) String cardNumber,
            @Size(max = 100) String cardHolder,
            @NotBlank @Size(max = 5) String expiry,
            @NotBlank @Size(max = 4) String cvv) {
    }

    /**
     * Số tiền KHÔNG lấy từ client mà lấy từ mentoring-service (giá của phiên) để
     * tránh client sửa số tiền. Trường amount chỉ dùng để đối chiếu nếu client gửi.
     */
    public record ChargeRequest(@NotNull UUID sessionId, BigDecimal amount, @NotNull @Valid CardInput card) {
    }

    /** US-56 — bắt đầu thanh toán qua cổng chuyển hướng đang bật (MoMo / VNPay); trả link để trình duyệt chuyển sang. */
    public record CheckoutRequest(@NotNull UUID sessionId, BigDecimal amount) {
    }

    public record CheckoutResponse(UUID transactionId, String provider, String paymentUrl) {
    }

    /** US-56 — redirect = cổng chuyển hướng đang bật ("MOMO" / "VNPAY") hoặc null → frontend hiện form thẻ sandbox. */
    public record PaymentMethods(String redirect, boolean sandboxCard) {
    }

    /**
     * US-13 — fee / mentorEarning / feeRate chốt lúc charge; refundedAmount = tổng các lần hoàn; refunds = chi tiết
     * (bảng refunds, không ghi đè giao dịch).
     */
    public record TransactionResponse(
            UUID id, UUID sessionId, UUID payerId, UUID mentorId, BigDecimal amount, BigDecimal fee, BigDecimal mentorEarning,
            BigDecimal feeRate, BigDecimal refundedAmount, String currency,
            String status, String provider, String providerReference, String failureReason, String holdReason,
            /** Bản chốt v2.0 — SESSION | TOPUP; phần học phí lấy từ khuyến mãi / tiền nạp (provider = WALLET). */
            String kind, BigDecimal paidPromo, BigDecimal paidCash,
            List<RefundView> refunds, OffsetDateTime createdAt, OffsetDateTime updatedAt) {

        public static TransactionResponse from(Transaction t, List<Refund> refunds) {
            BigDecimal refunded = refunds.stream().map(Refund::getAmount).reduce(BigDecimal.ZERO, BigDecimal::add);
            return new TransactionResponse(t.getId(), t.getSessionId(), t.getPayerId(), t.getMentorId(), t.getAmount(),
                    t.getFee(), t.getMentorEarning(), t.getFeeRate(), refunded,
                    t.getCurrency(), t.getStatus().name(), t.getProvider(), t.getProviderReference(),
                    t.getFailureReason(), t.getHoldReason(), t.getKind(), t.getPaidPromo(), t.getPaidCash(),
                    refunds.stream().map(RefundView::from).toList(),
                    t.getCreatedAt(), t.getUpdatedAt());
        }
    }

    public record RefundView(UUID id, BigDecimal amount, String reason, UUID actorId, OffsetDateTime createdAt) {

        public static RefundView from(Refund r) {
            return new RefundView(r.getId(), r.getAmount(), r.getReason(), r.getActorId(), r.getCreatedAt());
        }
    }

    /**
     * US-13 — hoàn tiền nội bộ: {@code amount} (VND) HOẶC {@code percent} (% giá gốc, mặc định 100 khi cả hai trống).
     * Tổng các lần hoàn ≤ giá gốc. actorId = người thực hiện (admin), null = hệ thống.
     */
    public record RefundRequest(@NotNull UUID sessionId, @Size(max = 300) String reason,
                                @jakarta.validation.constraints.Min(1) @jakarta.validation.constraints.Max(100) Integer percent,
                                @jakarta.validation.constraints.Positive BigDecimal amount,
                                UUID actorId,
                                @Size(max = 100) String idempotencyKey) {
    }

    /** US-12 — tạm giữ / giải phóng giao dịch của phiên đang tranh chấp. */
    public record HoldRequest(@NotNull UUID sessionId, @Size(max = 300) String reason) {
    }

    /** US-01 — mentoring-service cộng điểm thưởng (idempotent theo userId + reason + sessionId). */
    public record GrantRewardRequest(@NotNull UUID userId, @NotNull @jakarta.validation.constraints.Min(1)
                                     @jakarta.validation.constraints.Max(10000) Integer points,
                                     @NotBlank @Size(max = 100) String reason, @NotNull UUID sessionId) {
    }

    public record RegisterReferralRequest(@NotBlank String code, @NotNull UUID refereeId) {
    }

    public record ReferralResponse(UUID id, UUID referrerId, UUID refereeId, String code, String status,
                                   String rejectReason, OffsetDateTime createdAt, OffsetDateTime qualifiedAt) {

        public static ReferralResponse from(Referral r) {
            return new ReferralResponse(r.getId(), r.getReferrerId(), r.getRefereeId(), r.getCode(), r.getStatus().name(),
                    r.getRejectReason(), r.getCreatedAt(), r.getQualifiedAt());
        }
    }

    public record RewardResponse(UUID id, int points, String reason, OffsetDateTime createdAt) {

        public static RewardResponse from(RewardEntry e) {
            return new RewardResponse(e.getId(), e.getPoints(), e.getReason(), e.getCreatedAt());
        }
    }

    public record MyReferralOverview(
            String code, String shareUrl, long totalReferrals, long qualifiedReferrals, long pointsBalance,
            int rewardPointsPerReferral, BigDecimal minQualifyingAmount,
            List<ReferralResponse> referrals, List<RewardResponse> rewards) {
    }

    // ---------- Bản chốt v2.0 §11: giới thiệu theo mentor ----------

    /**
     * headline / rating: thông tin hiển thị của mentor (rating chỉ khi mentor có đủ đánh giá, null nếu chưa đủ hoặc không hỏi được
     * profile-service); sessionsLearned: số buổi thường đã trả tiền và hoàn thành của người giới thiệu với mentor.
     */
    public record MentorReferralCodeView(UUID mentorId, String mentorName, String code, String shareUrl,
                                         String headline, Double rating, int sessionsLearned) {
    }

    /** Mentor đã có buổi thường đã trả tiền nhưng buổi chưa hoàn thành nên chưa có mã giới thiệu (mở khoá khi hoàn thành). */
    public record LockedMentorView(UUID mentorId, String mentorName) {
    }

    /** status: REGISTERED | UNDER_REVIEW | QUALIFIED | REJECTED | CAPPED. */
    public record MentorReferralView(UUID id, UUID ownerId, UUID mentorId, UUID refereeId, UUID sessionId, String status,
                                     String rejectReason, BigDecimal rewardAmount, OffsetDateTime createdAt, OffsetDateTime decidedAt,
                                     /** Số ngày còn phải chờ để nhận thưởng (REGISTERED, buổi đã kết thúc); null khi chưa tính được. */
                                     Integer daysLeft) {
    }

    public record MyMentorReferrals(BigDecimal reward, int pendingDays, int monthlyCap, int qualifiedThisMonth, BigDecimal earned,
                                    List<MentorReferralCodeView> codes, List<MentorReferralView> referrals,
                                    List<LockedMentorView> locked) {
    }

    public record ReferralCodeRequest(@NotNull UUID mentorId) {
    }

    public record ReferralApplyRequest(@NotBlank String code, @NotNull UUID refereeId, @NotNull UUID mentorId, UUID sessionId) {
    }

    public record ReferralDecision(@NotBlank @jakarta.validation.constraints.Pattern(regexp = "APPROVE|REJECT") String decision,
                                   @NotBlank @Size(max = 1000) String reason) {
    }

    // ---------- Bản chốt v2.0 §8: ví ----------

    /** cash = tiền nạp khả dụng; promo = khuyến mãi còn hạn; held = học phí đang tạm giữ (chưa có trạng thái cuối). */
    public record WalletView(String status, BigDecimal cash, BigDecimal promo, BigDecimal held, OffsetDateTime nextPromoExpiry,
                             BigDecimal topupMin, BigDecimal topupMax, BigDecimal cashCap, RefundEligibility refund) {
    }

    public record RefundEligibility(boolean windowOpen, OffsetDateTime windowEndsAt, BigDecimal maxAmount, int remainingRequests) {
    }

    /** provider trống / "SANDBOX" → cần card; "MOMO" / "VNPAY" → trả link chuyển hướng. */
    public record TopupRequest(@NotNull @jakarta.validation.constraints.Positive BigDecimal amount, @Size(max = 20) String provider,
                               @Valid CardInput card) {
    }

    public record PayFromWalletRequest(@NotNull UUID sessionId, BigDecimal amount, UUID voucherId) {
    }

    public record TopupRefundBody(@NotNull @jakarta.validation.constraints.Positive BigDecimal amount,
                                  @Size(max = 1000) String exceptionReason) {
    }

    public record TopupRefundView(UUID id, UUID userId, BigDecimal amount, String status, String kind, String userReason,
                                  String adminReason, OffsetDateTime createdAt, OffsetDateTime decidedAt) {
    }

    public record TopupRefundDecision(@NotBlank @jakarta.validation.constraints.Pattern(regexp = "APPROVE|REJECT") String decision,
                                      @NotBlank @Size(max = 1000) String reason) {
    }

    public record PromoGrantRequest(@NotNull @jakarta.validation.constraints.Positive BigDecimal amount,
                                    @NotBlank @Size(max = 200) String reason) {
    }

    public record WalletPayInternalRequest(@NotNull UUID userId, @NotNull UUID sessionId) {
    }

    public record FreezeRequest(@NotNull UUID userId, boolean frozen) {
    }

    public record PageResponse<T>(List<T> items, int page, int size, long totalItems, int totalPages) {
    }

    /** totalPlatformFee = tổng phí của giao dịch SUCCESS / PARTIALLY_REFUNDED (US-13). */
    public record PaymentStats(long successCount, long failedCount, long refundedCount, BigDecimal totalRevenue,
                               long partiallyRefundedCount, long onHoldCount, BigDecimal totalPlatformFee) {
    }

    // ---------- US-25: thu nhập mentor ----------

    /**
     * mentoring-service báo trạng thái cuối của phiên. releaseNow = true khi tranh chấp được giải quyết (giải phóng phần
     * còn lại ngay, không chờ 72 giờ).
     */
    public record FinalStateRequest(@NotBlank @Size(max = 40) String state, @NotNull OffsetDateTime endedAt, Boolean releaseNow) {
    }

    public record FinalStateResponse(UUID sessionId, UUID transactionId, String finalState, OffsetDateTime endedAt,
                                     OffsetDateTime releaseAt, OffsetDateTime settledAt, BigDecimal pending, BigDecimal available) {
    }

    /** GET /api/payment/earnings/summary — tổng của mentor đang đăng nhập (VND). */
    public record EarningSummary(BigDecimal pending, BigDecimal available, BigDecimal paidOut, BigDecimal reversed,
                                 BigDecimal earned, String currency, long releaseDelayHours) {
    }

    public record LedgerEntryView(UUID id, String type, BigDecimal amount, UUID refundId, OffsetDateTime createdAt) {
    }

    /** GET /api/payment/earnings — 1 dòng / phiên có phí (giao dịch đã thu tiền). */
    public record EarningRow(UUID sessionId, UUID transactionId, BigDecimal amount, BigDecimal mentorEarning,
                             String transactionStatus, BigDecimal pending, BigDecimal available, BigDecimal paidOut,
                             BigDecimal reversed, String finalState, OffsetDateTime endedAt, OffsetDateTime releaseAt,
                             OffsetDateTime releasedAt, OffsetDateTime createdAt, List<LedgerEntryView> entries) {
    }
}
