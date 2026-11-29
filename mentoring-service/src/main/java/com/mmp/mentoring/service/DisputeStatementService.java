package com.mmp.mentoring.service;

import com.mmp.mentoring.dto.MentoringDtos.DisputeStatementInput;
import com.mmp.mentoring.entity.Dispute;
import com.mmp.mentoring.entity.MentoringSession;
import com.mmp.mentoring.exception.ApiException;
import com.mmp.mentoring.repository.DisputeRepository;
import com.mmp.mentoring.repository.SessionRepository;
import com.mmp.mentoring.security.AuthUser;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Objects;
import java.util.UUID;

/**
 * Lời kể / bằng chứng bổ sung của một bên trong tranh chấp đang xử lý (admin yêu cầu thêm bằng chứng, hoặc bên còn lại muốn
 * trình bày). Mỗi bên một dòng, gửi lại thì ghi đè; admin đọc ở GET /api/mentoring/admin/disputes/{id}/context.
 * Dùng chung luật mô tả / link https với lúc mở tranh chấp ({@link DisputeRules#validateInput}).
 */
@Service
public class DisputeStatementService {

    private final DisputeRepository disputeRepo;
    private final SessionRepository sessionRepo;
    private final JdbcTemplate jdbc;
    private final NotificationService notifications;

    public DisputeStatementService(DisputeRepository disputeRepo, SessionRepository sessionRepo, JdbcTemplate jdbc,
                                   NotificationService notifications) {
        this.disputeRepo = disputeRepo;
        this.sessionRepo = sessionRepo;
        this.jdbc = jdbc;
        this.notifications = notifications;
    }

    public void submit(AuthUser user, UUID disputeId, DisputeStatementInput in) {
        String description = MentoringRequestService.trimToNull(in.description());
        List<String> links = in.evidenceLinks() == null ? List.of()
                : in.evidenceLinks().stream().map(MentoringRequestService::trimToNull).filter(Objects::nonNull).toList();
        DisputeRules.validateInput(description, links).ifPresent(code -> {
            throw ApiException.badRequest(code, switch (code) {
                case "INVALID_DESCRIPTION" -> "Lời kể phải dài từ " + DisputeRules.DESCRIPTION_MIN + " đến "
                        + DisputeRules.DESCRIPTION_MAX + " ký tự";
                case "TOO_MANY_EVIDENCE_LINKS" -> "Tối đa " + DisputeRules.MAX_EVIDENCE_LINKS + " link bằng chứng";
                default -> "Link bằng chứng phải là URL https hợp lệ";
            });
        });
        Dispute dispute = disputeRepo.findById(disputeId)
                .orElseThrow(() -> ApiException.notFound("DISPUTE_NOT_FOUND", "Không tìm thấy tranh chấp"));
        MentoringSession session = sessionRepo.findById(dispute.getSessionId())
                .orElseThrow(() -> ApiException.notFound("SESSION_NOT_FOUND", "Không tìm thấy phiên mentoring"));
        String party = partyOf(user, session);
        if (!dispute.isOpen()) {
            throw ApiException.conflict("DISPUTE_ALREADY_RESOLVED", "Tranh chấp đã được kết luận, không thể bổ sung nữa");
        }
        jdbc.update("""
                INSERT INTO dispute_statements (dispute_id, party, description, evidence_links) VALUES (?, ?, ?, ?)
                ON CONFLICT (dispute_id, party) DO UPDATE SET description = EXCLUDED.description,
                    evidence_links = EXCLUDED.evidence_links, updated_at = now()
                """, disputeId, party, description, links.toArray(String[]::new));
        notifications.notifyRole("ADMIN", "DISPUTE_STATEMENT_ADDED", "Có lời kể mới trong tranh chấp",
                ("MENTEE".equals(party) ? "Mentee" : "Mentor") + " vừa gửi lời kể / bằng chứng cho một tranh chấp đang xử lý.",
                "/admin/disputes");
    }

    static String partyOf(AuthUser user, MentoringSession s) {
        if (user.userId() != null && user.userId().equals(s.getMenteeId())) return "MENTEE";
        if (user.userId() != null && user.userId().equals(s.getMentorId())) return "MENTOR";
        throw ApiException.forbidden("Chỉ mentee hoặc mentor của phiên mới được gửi lời kể");
    }
}
