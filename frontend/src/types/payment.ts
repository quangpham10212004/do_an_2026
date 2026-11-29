import type { IsoDateTime, Uuid } from "./common";

// contracts/payment-service.yaml
export type TransactionStatus = "PENDING" | "SUCCESS" | "FAILED" | "REFUNDED" | "PARTIALLY_REFUNDED" | "ON_HOLD";

/** US-13 — một lần hoàn tiền (bảng refunds). */
export interface RefundEntry {
  id: Uuid;
  amount: number;
  reason: string | null;
  actorId: Uuid | null;
  createdAt: IsoDateTime;
}
export type ReferralStatus = "REGISTERED" | "UNDER_REVIEW" | "QUALIFIED" | "REJECTED" | "CAPPED";
export type ReferralRejectReason = "REFERRER_IS_SESSION_MENTOR" | "DAILY_LIMIT_EXCEEDED";

export interface Transaction {
  id: Uuid;
  sessionId: Uuid;
  payerId: Uuid;
  mentorId: Uuid;
  amount: number;
  /** US-13 — phí nền tảng chốt lúc charge. */
  fee: number;
  /** US-13 — mentor nhận = amount − fee. */
  mentorEarning: number;
  feeRate: number;
  refundedAmount: number;
  currency: string;
  status: TransactionStatus;
  provider: string;
  providerReference: string | null;
  failureReason: string | null;
  holdReason: string | null;
  /** Bản chốt v2.0 — SESSION = trả học phí; TOPUP = nạp ví. */
  kind: "SESSION" | "TOPUP";
  /** Phần học phí lấy từ tiền khuyến mãi / tiền nạp (provider = WALLET). */
  paidPromo: number;
  paidCash: number;
  refunds: RefundEntry[];
  createdAt: IsoDateTime;
  updatedAt: IsoDateTime;
}

/** US-25 — kiểu dòng sổ thu nhập mentor (append-only). */
export type LedgerEntryType = "EARNING_PENDING" | "EARNING_AVAILABLE" | "REVERSAL" | "PAYOUT";

/** US-25 — GET /api/payment/earnings/summary */
export interface EarningSummary {
  pending: number;
  available: number;
  paidOut: number;
  reversed: number;
  earned: number;
  currency: string;
  releaseDelayHours: number;
}

export interface LedgerEntry {
  id: Uuid;
  type: LedgerEntryType;
  amount: number;
  refundId: Uuid | null;
  createdAt: IsoDateTime;
}

/** US-25 — GET /api/payment/earnings (1 dòng / phiên có phí). */
export interface EarningRow {
  sessionId: Uuid;
  transactionId: Uuid;
  amount: number;
  mentorEarning: number;
  transactionStatus: TransactionStatus;
  pending: number;
  available: number;
  paidOut: number;
  reversed: number;
  finalState: string | null;
  endedAt: IsoDateTime | null;
  releaseAt: IsoDateTime | null;
  releasedAt: IsoDateTime | null;
  createdAt: IsoDateTime;
  entries: LedgerEntry[];
}

export interface CardInput {
  cardNumber: string;
  cardHolder?: string;
  expiry: string;
  cvv: string;
}

export interface Referral {
  id: Uuid;
  referrerId: Uuid;
  refereeId: Uuid;
  code: string;
  status: ReferralStatus;
  rejectReason: ReferralRejectReason | null;
  createdAt: IsoDateTime;
  qualifiedAt: IsoDateTime | null;
}

export interface RewardEntry {
  id: Uuid;
  points: number;
  reason: string;
  createdAt: IsoDateTime;
}

export interface MyReferral {
  code: string;
  shareUrl: string;
  totalReferrals: number;
  qualifiedReferrals: number;
  pointsBalance: number;
  rewardPointsPerReferral: number;
  minQualifyingAmount: number;
  referrals: Referral[];
  rewards: RewardEntry[];
}

export interface PaymentStats {
  successCount: number;
  failedCount: number;
  refundedCount: number;
  totalRevenue: number;
  partiallyRefundedCount: number;
  onHoldCount: number;
  totalPlatformFee: number;
}

// US-42 (PRD-PAY-4..6) — rút tiền, biên lai
export type PayoutStatus = "REQUESTED" | "PAID" | "REJECTED";

export interface BankAccount {
  bankName: string;
  /** "••••1234" */
  accountNumberMasked: string;
  holderName: string;
  updatedAt: string;
}

export interface Payout {
  id: string;
  mentorId: string;
  mentorName: string | null;
  amount: number;
  status: PayoutStatus;
  bankName: string;
  accountNumberMasked: string;
  /** Chỉ admin nhận (để chuyển khoản). */
  accountNumber: string | null;
  holderName: string;
  reference: string | null;
  note: string | null;
  requestedAt: string;
  decidedAt: string | null;
}

export interface PayoutOverview {
  available: number;
  requested: number;
  minimum: number;
  canRequest: boolean;
  bankAccount: BankAccount | null;
  openPayout: Payout | null;
  history: Payout[];
}

export interface Receipt {
  receiptNumber: string;
  transactionId: string;
  status: string;
  paidAt: string;
  sessionId: string;
  sessionStart: string | null;
  durationMinutes: number | null;
  payerId: string;
  payerName: string;
  mentorId: string;
  mentorName: string;
  amount: number;
  fee: number;
  mentorEarning: number;
  currency: string;
  provider: string;
  providerReference: string | null;
  refunded: number;
  netPaid: number;
  refunds: { receiptNumber: string; refundId: string; amount: number; reason: string | null; createdAt: string }[];
}

// ---------- Bản chốt v2.0 §8: ví VND ----------

export type WalletStatus = "ACTIVE" | "DORMANT" | "FROZEN";

export interface WalletRefundEligibility {
  windowOpen: boolean;
  windowEndsAt: IsoDateTime | null;
  /** min(tiền nạp khả dụng, tiền nạp còn hoàn được trong 7 ngày) */
  maxAmount: number;
  remainingRequests: number;
}

/** cash = tiền nạp khả dụng; promo = khuyến mãi còn hạn; held = học phí đang tạm giữ chờ buổi học kết thúc. */
export interface Wallet {
  status: WalletStatus;
  cash: number;
  promo: number;
  held: number;
  nextPromoExpiry: IsoDateTime | null;
  topupMin: number;
  topupMax: number;
  cashCap: number;
  refund: WalletRefundEligibility;
}

export type WalletEntryKind = "TOPUP" | "HOLD" | "REFUND_TO_WALLET" | "TOPUP_REFUND" | "PROMO_GRANT" | "PROMO_EXPIRE" | "ADJUST";

export interface WalletEntry {
  id: Uuid;
  kind: WalletEntryKind;
  bucket: "CASH" | "PROMO";
  amount: number;
  sessionId: Uuid | null;
  transactionId: Uuid | null;
  note: string | null;
  createdAt: IsoDateTime;
}

export interface TopupRefundRequest {
  id: Uuid;
  userId: Uuid;
  amount: number;
  status: "PENDING" | "DONE" | "REJECTED";
  kind: "AUTO" | "EXCEPTION";
  userReason: string | null;
  adminReason: string | null;
  createdAt: IsoDateTime;
  decidedAt: IsoDateTime | null;
}

// ---------- Bản chốt v2.0 §11: giới thiệu theo mentor ----------

export interface MentorReferralCode {
  mentorId: Uuid;
  mentorName: string;
  code: string;
  shareUrl: string;
  /** Tiêu đề hồ sơ mentor; null khi chưa lấy được. */
  headline: string | null;
  /** Điểm trung bình, chỉ khi mentor có đủ đánh giá. */
  rating: number | null;
  /** Số buổi thường đã trả tiền và hoàn thành với mentor này. */
  sessionsLearned: number;
}

/** Mentor đã có buổi trả tiền nhưng buổi chưa hoàn thành: mã mở khoá khi buổi hoàn thành. */
export interface LockedMentorCode {
  mentorId: Uuid;
  mentorName: string;
}

export interface MentorReferral {
  id: Uuid;
  ownerId: Uuid;
  mentorId: Uuid;
  refereeId: Uuid;
  sessionId: Uuid;
  status: ReferralStatus;
  rejectReason: string | null;
  rewardAmount: number | null;
  createdAt: IsoDateTime;
  decidedAt: IsoDateTime | null;
  /** Số ngày còn phải chờ để nhận thưởng (REGISTERED, buổi đã kết thúc); null khi chưa tính được. */
  daysLeft: number | null;
}

/** GET /api/payment/referrals/me — mã theo mentor, lượt giới thiệu, tiền thưởng (khuyến mãi). */
export interface MyMentorReferrals {
  reward: number;
  pendingDays: number;
  monthlyCap: number;
  qualifiedThisMonth: number;
  earned: number;
  codes: MentorReferralCode[];
  referrals: MentorReferral[];
  locked: LockedMentorCode[];
}
