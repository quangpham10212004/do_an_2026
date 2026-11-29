package com.mmp.mentoring.service;

import com.mmp.mentoring.client.AuditClient;
import com.mmp.mentoring.client.ProfileClient;
import com.mmp.mentoring.dto.MessagingDtos.*;
import com.mmp.mentoring.entity.MentoringRequest;
import com.mmp.mentoring.entity.Message;
import com.mmp.mentoring.entity.MessageReport;
import com.mmp.mentoring.exception.ApiException;
import com.mmp.mentoring.repository.MentoringRequestRepository;
import com.mmp.mentoring.repository.MessageReportRepository;
import com.mmp.mentoring.repository.MessageRepository;
import com.mmp.mentoring.repository.SessionRepository;
import com.mmp.mentoring.security.AuthUser;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;
import java.util.*;
import java.util.stream.Stream;

/**
 * US-33 (PRD-MSG-1..4) — nhắn tin trong yêu cầu / quan hệ mentoring.
 *
 * - Cuộc trò chuyện = yêu cầu mentoring (id giống nhau), chỉ hai bên tham gia đọc/gửi; ADMIN chỉ xem qua hồ sơ kiểm duyệt.
 * - Gửi được khi yêu cầu PENDING / ACCEPTED và 30 ngày sau ENDED / REJECTED / EXPIRED (MessageRules.isWritable).
 * - Trước khi được chấp nhận, mentee gửi tối đa 3 tin (kiểm tra dưới khoá advisory theo cuộc trò chuyện).
 * - SĐT/email lưu nguyên văn, che khi trả về cho tới khi cặp có phiên trả phí đã xác nhận.
 * - Cập nhật theo polling 10 giây (không WebSocket); mở luồng = đánh dấu đã đọc.
 * - Tên hiển thị lấy từ profile-service NGOÀI transaction.
 */
@Service
public class MessagingService {

    public static final int POLL_SECONDS = 10;
    static final int PAGE = 200;
    private static final String ROLE_MENTEE = "MENTEE";
    private static final String ROLE_MENTOR = "MENTOR";

    private final MentoringRequestRepository requestRepo;
    private final MessageRepository messageRepo;
    private final MessageReportRepository reportRepo;
    private final SessionRepository sessionRepo;
    private final ProfileClient profileClient;
    private final NotificationService notifications;
    private final AuditClient audit;
    private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(MessagingService.class);
    private final TransactionTemplate tx;
    private final org.springframework.jdbc.core.JdbcTemplate jdbc;
    static final int CONTACT_VIOLATION_THRESHOLD = 3;

    public MessagingService(MentoringRequestRepository requestRepo, MessageRepository messageRepo,
                            MessageReportRepository reportRepo, SessionRepository sessionRepo, ProfileClient profileClient,
                            NotificationService notifications, AuditClient audit, TransactionTemplate tx,
                            org.springframework.jdbc.core.JdbcTemplate jdbc) {
        this.jdbc = jdbc;
        this.requestRepo = requestRepo;
        this.messageRepo = messageRepo;
        this.reportRepo = reportRepo;
        this.sessionRepo = sessionRepo;
        this.profileClient = profileClient;
        this.notifications = notifications;
        this.audit = audit;
        this.tx = tx;
    }

    // ------------------------------------------------------------------ hộp thư

    public List<ConversationSummary> list(AuthUser user) {
        List<MentoringRequest> requests = Stream.concat(
                        requestRepo.findByMenteeIdOrderByCreatedAtDesc(user.userId()).stream(),
                        requestRepo.findByMentorIdOrderByCreatedAtDesc(user.userId()).stream())
                .toList();
        if (requests.isEmpty()) return List.of();
        Map<UUID, Object[]> stats = new HashMap<>();
        for (Object[] row : messageRepo.conversationStats(user.userId(), requests.stream().map(MentoringRequest::getId).toList())) {
            stats.put(UUID.fromString((String) row[0]), row);
        }
        Map<UUID, String> names = profileClient.displayNames(requests.stream().map(r -> counterpart(r, user)).toList());
        OffsetDateTime now = OffsetDateTime.now();
        List<ConversationSummary> out = new ArrayList<>();
        for (MentoringRequest r : requests) {
            Object[] row = stats.get(r.getId());
            // Yêu cầu đã đóng và không có tin nào thì không hiện trong hộp thư.
            if (row == null && !MessageRules.isWritable(status(r), closedAt(r), now)) continue;
            boolean masked = row != null && !contactsVisible(r);
            out.add(summary(r, user, names, row, masked, now));
        }
        out.sort(Comparator.comparing((ConversationSummary c) -> c.lastMessageAt() == null ? OffsetDateTime.MIN : c.lastMessageAt())
                .reversed());
        return out;
    }

    public UnreadCount unread(AuthUser user) {
        return new UnreadCount(user.userId() == null ? 0 : messageRepo.countUnread(user.userId()));
    }

    // ------------------------------------------------------------------ luồng tin nhắn

    /** Toàn bộ luồng (tối đa 200 tin mới nhất) hoặc chỉ tin sau {@code after} khi polling; luôn đánh dấu đã đọc. */
    public ConversationView get(AuthUser user, UUID conversationId, OffsetDateTime after) {
        MentoringRequest r = findConversation(conversationId);
        requireParticipant(user, r);
        OffsetDateTime now = OffsetDateTime.now();
        List<Message> messages = tx.execute(s -> {
            List<Message> page;
            if (after != null) {
                page = messageRepo.findByConversationIdAndCreatedAtAfterOrderByCreatedAtAsc(conversationId, after);
            } else {
                page = new ArrayList<>(messageRepo.findByConversationIdOrderByCreatedAtDesc(conversationId, PageRequest.of(0, PAGE)));
                Collections.reverse(page);
            }
            messageRepo.markRead(conversationId, user.userId(), now);
            return page;
        });
        boolean visible = contactsVisible(r);
        Map<UUID, String> names = profileClient.displayNames(List.of(counterpart(r, user)));
        boolean isMentee = user.userId().equals(r.getMenteeId());
        long menteeSent = isMentee && !GoalRules.isRelationship(status(r))
                ? messageRepo.countByConversationIdAndSenderId(conversationId, r.getMenteeId()) : 0;
        Message last = messages.isEmpty() ? null : messages.get(messages.size() - 1);
        Object[] lastRow = last == null ? null
                : new Object[]{conversationId.toString(), last.getCreatedAt(), last.getBody(), last.getSenderId().toString(), 0L};
        OffsetDateTime closed = closedAt(r);
        OffsetDateTime readOnlyAt = "CANCELLED".equals(status(r)) ? r.getRespondedAt()
                : closed == null ? null : closed.plus(MessageRules.CLOSE_GRACE);
        return new ConversationView(summary(r, user, names, lastRow, !visible, now),
                messages.stream().map(m -> view(m, user, !visible)).toList(), !visible,
                MessageRules.remainingPreAccept(isMentee, status(r), menteeSent), readOnlyAt, POLL_SECONDS);
    }

    public MessageView send(AuthUser user, UUID conversationId, SendMessageInput in) {
        String body = MessageRules.validateBody(in.body());
        MentoringRequest r = findConversation(conversationId);
        requireParticipant(user, r);
        boolean isMentee = user.userId().equals(r.getMenteeId());
        record Sent(Message message, boolean firstUnread) {
        }
        Sent sent = tx.execute(s -> {
            messageRepo.lockConversation(conversationId);
            MentoringRequest fresh = findConversation(conversationId);
            // Postgres lưu tới micro giây — cắt trước để createdAt trả về khớp mốc `after` khi polling.
            OffsetDateTime now = OffsetDateTime.now().truncatedTo(ChronoUnit.MICROS);
            MessageRules.requireWritable(status(fresh), closedAt(fresh), now);
            if (isMentee) {
                MessageRules.requirePreAcceptQuota(true, status(fresh),
                        messageRepo.countByConversationIdAndSenderId(conversationId, user.userId()));
            }
            UUID recipient = counterpart(fresh, user);
            boolean firstUnread = messageRepo.countUnreadIn(conversationId, recipient) == 0;
            Message m = messageRepo.save(new Message(conversationId, user.userId(),
                    isMentee ? Message.SenderRole.MENTEE : Message.SenderRole.MENTOR, body, now));
            recordContactViolation(user.userId(), conversationId, body);
            // Người gửi đã đọc hết luồng tới tin của chính mình.
            messageRepo.markRead(conversationId, user.userId(), now);
            return new Sent(m, firstUnread);
        });
        if (sent.firstUnread() && !isMuted(conversationId, counterpart(r, user))) {
            // Chỉ báo 1 lần cho mỗi đợt tin chưa đọc để không spam trung tâm thông báo.
            String from = profileClient.displayNames(List.of(user.userId())).getOrDefault(user.userId(), "Người dùng");
            notifications.notifyUser(counterpart(r, user), "MESSAGE_RECEIVED", "Tin nhắn mới",
                    from + " vừa gửi tin nhắn cho bạn.", "/messages/" + conversationId);
        }
        return view(sent.message(), user, !contactsVisible(r));
    }

    // ------------------------------------------------------------------ kiểm duyệt (PRD-MSG-4)

    public MessageReportView report(AuthUser user, UUID messageId, ReportMessageInput in) {
        Message m = messageRepo.findById(messageId)
                .orElseThrow(() -> ApiException.notFound("MESSAGE_NOT_FOUND", "Không tìm thấy tin nhắn"));
        MentoringRequest r = findConversation(m.getConversationId());
        requireParticipant(user, r);
        if (m.getSenderId().equals(user.userId())) {
            throw ApiException.badRequest("CANNOT_REPORT_OWN_MESSAGE", "Không thể báo cáo tin nhắn của chính bạn");
        }
        String note = in.note() == null || in.note().isBlank() ? null : in.note().strip();
        MessageReport saved = tx.execute(s -> {
            messageRepo.lockConversation(m.getConversationId());
            if (reportRepo.existsByMessageIdAndReporterIdAndStatus(messageId, user.userId(), MessageReport.Status.OPEN)) {
                throw ApiException.conflict("ALREADY_REPORTED", "Bạn đã báo cáo tin nhắn này, quản trị viên đang xem xét");
            }
            return reportRepo.save(new MessageReport(messageId, m.getConversationId(), user.userId(), in.reason(), note,
                    OffsetDateTime.now()));
        });
        notifications.notifyRole("ADMIN", "MESSAGE_REPORTED", "Có tin nhắn bị báo cáo",
                "Lý do: " + in.reason() + ". Cần xem xét trong hàng đợi kiểm duyệt.", "/admin/message-reports/" + saved.getId());
        audit.record(user.userId(), user.role(), "MESSAGE_REPORTED", "MESSAGE_REPORT", saved.getId().toString(), null,
                AuditClient.fields("messageId", messageId, "conversationId", m.getConversationId(), "reason", in.reason()));
        return reportView(saved, m, false, Map.of(), null, 0);
    }

    public List<MessageReportView> adminList(String status) {
        List<MessageReport> reports;
        if (status == null || status.isBlank()) {
            reports = reportRepo.findAllByOrderByCreatedAtDesc();
        } else {
            MessageReport.Status st;
            try {
                st = MessageReport.Status.valueOf(status);
            } catch (IllegalArgumentException e) {
                throw ApiException.badRequest("INVALID_STATUS", "Trạng thái không hợp lệ: " + status);
            }
            reports = reportRepo.findByStatusOrderByCreatedAtAsc(st);
        }
        Map<UUID, Message> messages = new HashMap<>();
        messageRepo.findAllById(reports.stream().map(MessageReport::getMessageId).distinct().toList())
                .forEach(m -> messages.put(m.getId(), m));
        Map<UUID, String> names = profileClient.displayNames(Stream.concat(reports.stream().map(MessageReport::getReporterId),
                messages.values().stream().map(Message::getSenderId)).toList());
        Map<UUID, MentoringRequest> conversations = new HashMap<>();
        requestRepo.findAllById(reports.stream().map(MessageReport::getConversationId).distinct().toList())
                .forEach(c -> conversations.put(c.getId(), c));
        Map<UUID, List<OffsetDateTime>> reportTimes = reportTimesBySender(
                messages.values().stream().map(Message::getSenderId).distinct().toList());
        return reports.stream().map(rep -> {
            Message m = messages.get(rep.getMessageId());
            int prior = m == null ? 0 : (int) reportTimes.getOrDefault(m.getSenderId(), List.of()).stream()
                    .filter(at -> at.isBefore(rep.getCreatedAt())).count();
            return reportView(rep, m, false, names, reporterRole(rep, conversations.get(rep.getConversationId())), prior);
        }).toList();
    }

    /** Thời điểm mọi báo cáo nhắm vào từng người gửi (một truy vấn cho cả danh sách). */
    private Map<UUID, List<OffsetDateTime>> reportTimesBySender(List<UUID> senderIds) {
        Map<UUID, List<OffsetDateTime>> out = new HashMap<>();
        if (senderIds.isEmpty()) return out;
        jdbc.query("SELECT x.sender_id, r.created_at FROM message_reports r JOIN messages x ON x.id = r.message_id WHERE x.sender_id IN ("
                        + String.join(",", Collections.nCopies(senderIds.size(), "?")) + ")",
                rs -> {
                    out.computeIfAbsent(rs.getObject("sender_id", UUID.class), k -> new ArrayList<>())
                            .add(rs.getObject("created_at", OffsetDateTime.class));
                }, senderIds.toArray());
        return out;
    }

    private static String reporterRole(MessageReport rep, MentoringRequest conversation) {
        if (conversation == null) return null;
        return rep.getReporterId().equals(conversation.getMenteeId()) ? "MENTEE" : "MENTOR";
    }

    /** Vai trò người báo + số báo cáo trước đó cho MỘT hồ sơ (đường chi tiết / xử lý, không cần gộp truy vấn). */
    private MessageReportView singleReportView(MessageReport rep, Message m, boolean withThread, Map<UUID, String> names) {
        MentoringRequest conversation = requestRepo.findById(rep.getConversationId()).orElse(null);
        int prior = m == null ? 0 : reportTimesBySender(List.of(m.getSenderId())).getOrDefault(m.getSenderId(), List.of()).stream()
                .filter(at -> at.isBefore(rep.getCreatedAt())).toList().size();
        return reportView(rep, m, withThread, names, reporterRole(rep, conversation), prior);
    }

    /** Chi tiết hồ sơ: kèm toàn bộ cuộc trò chuyện (nguyên văn) chỉ khi hồ sơ còn OPEN. */
    public MessageReportView adminGet(AuthUser admin, UUID reportId) {
        MessageReport rep = findReport(reportId);
        Message m = messageRepo.findById(rep.getMessageId()).orElse(null);
        Map<UUID, String> names = profileClient.displayNames(m == null ? List.of(rep.getReporterId())
                : List.of(rep.getReporterId(), m.getSenderId()));
        boolean open = rep.getStatus() == MessageReport.Status.OPEN;
        if (open) {
            audit.record(admin.userId(), admin.role(), "MESSAGE_THREAD_VIEWED", "MESSAGE_REPORT", reportId.toString(), null,
                    AuditClient.fields("conversationId", rep.getConversationId()));
        }
        return singleReportView(rep, m, open, names);
    }

    public MessageReportView resolve(AuthUser admin, UUID reportId, ResolveReportInput in) {
        String note = in.note() == null || in.note().isBlank() ? null : in.note().strip();
        if (in.sanction() != null && in.outcome() != MessageReport.Outcome.WARNED) {
            throw ApiException.badRequest("INVALID_SANCTION", "Chỉ áp chế tài kèm kết luận cảnh cáo");
        }
        MessageReport rep = tx.execute(s -> {
            MessageReport r = findReport(reportId);
            if (r.getStatus() != MessageReport.Status.OPEN) {
                throw ApiException.conflict("REPORT_ALREADY_RESOLVED", "Hồ sơ kiểm duyệt đã được xử lý");
            }
            r.resolve(in.outcome(), note, admin.userId(), OffsetDateTime.now());
            r.setSanction(in.sanction());
            return reportRepo.save(r);
        });
        Message m = messageRepo.findById(rep.getMessageId()).orElse(null);
        notifications.notifyUser(rep.getReporterId(), "MESSAGE_REPORT_RESOLVED", "Báo cáo tin nhắn đã được xử lý",
                in.outcome() == MessageReport.Outcome.WARNED
                        ? "Quản trị viên đã cảnh cáo người gửi. Cảm ơn bạn đã báo cáo."
                        : "Quản trị viên đã xem xét và không thấy vi phạm.", "/messages/" + rep.getConversationId());
        if (in.outcome() == MessageReport.Outcome.WARNED && m != null) {
            notifications.notifyUser(m.getSenderId(), "MESSAGE_WARNING", "Cảnh cáo về tin nhắn",
                    "Một tin nhắn của bạn vi phạm quy định cộng đồng" + (note == null ? "." : ": " + note),
                    "/messages/" + rep.getConversationId());
        }
        audit.record(admin.userId(), admin.role(), "MESSAGE_REPORT_RESOLVED", "MESSAGE_REPORT", reportId.toString(),
                AuditClient.fields("status", "OPEN"),
                AuditClient.fields("status", "RESOLVED", "outcome", in.outcome(), "sanction", in.sanction(), "note", note));
        Map<UUID, String> names = profileClient.displayNames(m == null ? List.of(rep.getReporterId())
                : List.of(rep.getReporterId(), m.getSenderId()));
        return singleReportView(rep, m, false, names);
    }

    // ------------------------------------------------------------------

    private MentoringRequest findConversation(UUID id) {
        return requestRepo.findById(id)
                .orElseThrow(() -> ApiException.notFound("CONVERSATION_NOT_FOUND", "Không tìm thấy cuộc trò chuyện"));
    }

    public boolean muted(AuthUser user, UUID conversationId) {
        requireParticipant(user, findConversation(conversationId));
        return isMuted(conversationId, user.userId());
    }

    public void mute(AuthUser user, UUID conversationId, boolean muted) {
        requireParticipant(user, findConversation(conversationId));
        if (muted) {
            jdbc.update("INSERT INTO conversation_mutes (conversation_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    conversationId, user.userId());
        } else {
            jdbc.update("DELETE FROM conversation_mutes WHERE conversation_id = ? AND user_id = ?",
                    conversationId, user.userId());
        }
    }

    private boolean isMuted(UUID conversationId, UUID userId) {
        return Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM conversation_mutes WHERE conversation_id = ? AND user_id = ?)
                """, Boolean.class, conversationId, userId));
    }

    public record Presence(boolean online, OffsetDateTime lastSeenAt) {}

    public Presence presence(AuthUser user, UUID conversationId, UUID target) {
        MentoringRequest request = findConversation(conversationId);
        requireParticipant(user, request);
        if (!target.equals(counterpart(request, user))) {
            throw ApiException.forbidden("Chỉ xem được trạng thái của người trong cuộc trò chuyện");
        }
        jdbc.update("""
                INSERT INTO message_presence (user_id, last_seen_at) VALUES (?, now())
                ON CONFLICT (user_id) DO UPDATE SET last_seen_at = EXCLUDED.last_seen_at
                WHERE message_presence.last_seen_at < now() - interval '20 seconds'
                """, user.userId());
        OffsetDateTime seen = jdbc.query("SELECT last_seen_at FROM message_presence WHERE user_id = ?",
                (row, i) -> row.getObject(1, OffsetDateTime.class), target).stream().findFirst().orElse(null);
        return new Presence(seen != null && seen.isAfter(OffsetDateTime.now().minusMinutes(2)), seen);
    }

    private MessageReport findReport(UUID id) {
        return reportRepo.findById(id)
                .orElseThrow(() -> ApiException.notFound("REPORT_NOT_FOUND", "Không tìm thấy hồ sơ kiểm duyệt"));
    }

    /** Chỉ hai bên tham gia — kể cả ADMIN cũng không đọc tin nhắn ngoài hồ sơ kiểm duyệt đang mở. */
    static void requireParticipant(AuthUser user, MentoringRequest r) {
        if (!GoalRules.isParticipant(user, r.getMentorId(), r.getMenteeId())) {
            throw ApiException.forbidden(user.isAdmin()
                    ? "Quản trị viên chỉ xem tin nhắn trong hồ sơ kiểm duyệt đang mở"
                    : "Bạn không thuộc cuộc trò chuyện này");
        }
    }

    /**
     * Bản chốt v2.0 §12: thông tin liên hệ (SĐT, email, đường dẫn ngoài, tài khoản mạng xã hội) LUÔN bị che — mọi tư vấn và học trực tuyến
     * diễn ra trong hệ thống (phòng học, chat), không còn mở khoá sau buổi trả tiền đầu tiên.
     */
    /**
     * Bản chốt v2.0 §12 — mỗi tin nhắn chứa thông tin liên hệ ghi 1 lượt vi phạm; đủ 3 lượt trong 30 ngày thì báo admin (một lần mỗi đợt).
     * Ghi lỗi không làm hỏng việc gửi tin.
     */
    private void recordContactViolation(UUID userId, UUID conversationId, String body) {
        java.util.Set<String> kinds = MessageRules.contactKinds(body);
        if (kinds.isEmpty()) return;
        try {
            jdbc.update("INSERT INTO contact_violations (user_id, request_id, kinds, masked_excerpt) VALUES (?, ?, ?, ?)",
                    userId, conversationId, String.join(",", kinds), MessageRules.maskedExcerpt(body, kinds, 200));
            Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM contact_violations WHERE user_id = ? AND created_at > now() - interval '30 days' AND flagged_at IS NULL",
                    Integer.class, userId);
            if (n != null && n >= CONTACT_VIOLATION_THRESHOLD) {
                jdbc.update("UPDATE contact_violations SET flagged_at = now() WHERE user_id = ? AND created_at > now() - interval '30 days' AND flagged_at IS NULL", userId);
                notifications.notifyRole("ADMIN", "CONTACT_VIOLATIONS", "Chia sẻ thông tin liên hệ ngoài nền tảng",
                        "Người dùng " + userId + " đã có " + n + " tin nhắn chứa thông tin liên hệ trong 30 ngày.", "/admin/contact-violations");
                audit.record(null, "SYSTEM", "CONTACT_VIOLATIONS_FLAGGED", "USER", userId.toString(), null, AuditClient.fields("count", n));
            }
        } catch (RuntimeException e) {
            log.warn("Could not record contact violation of {}: {}", userId, e.getMessage());
        }
    }

    /** GET /admin/contact-violations — người gửi có tin nhắn bị che liên hệ trong {@code days} ngày, nhiều lần nhất trước. */
    public List<ContactViolationSummary> adminContactViolations(int days) {
        if (days < 1 || days > 365) throw ApiException.badRequest("INVALID_DAYS", "days phải từ 1 đến 365");
        // role: vai trò của người dùng trong cuộc trò chuyện xảy ra vi phạm; detected: đoạn tin đã che của lượt gần nhất (nếu lưu được).
        List<Map<String, Object>> rows = jdbc.queryForList("SELECT v.user_id, COUNT(*) AS n, string_agg(v.kinds, ',') AS kinds, "
                + "MAX(v.created_at) AS last_at, bool_or(v.flagged_at IS NOT NULL) AS flagged, "
                + "MAX(CASE WHEN v.user_id = r.mentee_id THEN 'MENTEE' WHEN v.user_id = r.mentor_id THEN 'MENTOR' END) AS role, "
                + "(array_agg(v.masked_excerpt ORDER BY v.created_at DESC) FILTER (WHERE v.masked_excerpt IS NOT NULL))[1] AS detected "
                + "FROM contact_violations v LEFT JOIN mentoring_requests r ON r.id = v.request_id "
                + "WHERE v.created_at > now() - make_interval(days => ?) GROUP BY v.user_id ORDER BY n DESC, last_at DESC LIMIT 200", days);
        Map<UUID, String> names = profileClient.displayNames(rows.stream().map(r -> (UUID) r.get("user_id")).toList());
        return rows.stream().map(r -> {
            UUID userId = (UUID) r.get("user_id");
            List<String> kinds = java.util.Arrays.stream(((String) r.get("kinds")).split(","))
                    .map(String::trim).filter(k -> !k.isEmpty()).distinct().sorted().toList();
            OffsetDateTime lastAt = ((java.sql.Timestamp) r.get("last_at")).toInstant().atOffset(java.time.ZoneOffset.UTC);
            return new ContactViolationSummary(userId, names.get(userId), ((Number) r.get("n")).intValue(), kinds,
                    lastAt, Boolean.TRUE.equals(r.get("flagged")), (String) r.get("role"), (String) r.get("detected"));
        }).toList();
    }

    private boolean contactsVisible(MentoringRequest r) {
        return false;
    }

    static String status(MentoringRequest r) {
        return r.getStatus().name();
    }

    /** Mốc yêu cầu đóng lại (bắt đầu tính 30 ngày còn nhắn được); null khi yêu cầu còn mở hoặc đã huỷ. */
    static OffsetDateTime closedAt(MentoringRequest r) {
        return switch (r.getStatus()) {
            case ENDED -> r.getEndedAt() != null ? r.getEndedAt() : r.getRespondedAt();
            case REJECTED -> r.getRespondedAt();
            case EXPIRED -> r.getExpiredAt() != null ? r.getExpiredAt() : r.getCreatedAt();
            default -> null;
        };
    }

    private static UUID counterpart(MentoringRequest r, AuthUser user) {
        return user.userId().equals(r.getMenteeId()) ? r.getMentorId() : r.getMenteeId();
    }

    private ConversationSummary summary(MentoringRequest r, AuthUser user, Map<UUID, String> names, Object[] row,
                                        boolean masked, OffsetDateTime now) {
        UUID other = counterpart(r, user);
        String lastBody = row == null ? null : (String) row[2];
        OffsetDateTime lastAt = row == null ? null : toOffset(row[1]);
        boolean lastFromMe = row != null && user.userId().toString().equals(row[3]);
        long unread = row == null ? 0 : ((Number) row[4]).longValue();
        return new ConversationSummary(r.getId(), other, names.get(other),
                other.equals(r.getMentorId()) ? ROLE_MENTOR : ROLE_MENTEE, status(r),
                masked ? MessageRules.mask(lastBody) : lastBody, lastAt, lastFromMe, unread,
                MessageRules.isWritable(status(r), closedAt(r), now));
    }

    private static MessageView view(Message m, AuthUser viewer, boolean masked) {
        return new MessageView(m.getId(), m.getSenderId(), m.getSenderRole().name(),
                masked ? MessageRules.mask(m.getBody()) : m.getBody(),
                viewer != null && m.getSenderId().equals(viewer.userId()), m.getCreatedAt());
    }

    private MessageReportView reportView(MessageReport rep, Message m, boolean withThread, Map<UUID, String> names,
                                         String reporterRole, int priorReports) {
        List<MessageView> thread = null;
        if (withThread) {
            List<Message> all = new ArrayList<>(messageRepo.findByConversationIdOrderByCreatedAtDesc(rep.getConversationId(),
                    PageRequest.of(0, PAGE)));
            Collections.reverse(all);
            thread = all.stream().map(x -> view(x, null, false)).toList();
        }
        return new MessageReportView(rep.getId(), rep.getConversationId(), rep.getReporterId(), names.get(rep.getReporterId()),
                rep.getReason().name(), rep.getNote(), rep.getStatus().name(),
                rep.getOutcome() == null ? null : rep.getOutcome().name(), rep.getResolutionNote(), rep.getCreatedAt(),
                rep.getResolvedAt(), m == null ? null : view(m, null, false), m == null ? null : names.get(m.getSenderId()),
                thread, reporterRole, priorReports, rep.getSanction() == null ? null : rep.getSanction().name());
    }

    private static OffsetDateTime toOffset(Object v) {
        if (v == null) return null;
        if (v instanceof OffsetDateTime o) return o;
        if (v instanceof java.time.Instant i) return i.atOffset(java.time.ZoneOffset.UTC);
        if (v instanceof java.sql.Timestamp t) return t.toInstant().atOffset(java.time.ZoneOffset.UTC);
        throw new IllegalStateException("Unexpected timestamp type " + v.getClass());
    }
}
