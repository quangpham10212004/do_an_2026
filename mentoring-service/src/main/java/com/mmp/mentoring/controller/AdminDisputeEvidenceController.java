package com.mmp.mentoring.controller;

import com.mmp.mentoring.exception.ApiException;
import com.mmp.mentoring.security.CurrentUser;
import com.mmp.mentoring.service.DisputeRules;
import com.mmp.mentoring.service.NotificationService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Admin yêu cầu thêm bằng chứng từ một hoặc hai bên của tranh chấp; tranh chấp giữ nguyên trạng thái. */
@RestController
@RequestMapping("/api/mentoring/admin/disputes/{id}")
@PreAuthorize("hasRole('ADMIN')")
public class AdminDisputeEvidenceController {

    public record EvidenceInput(@NotBlank @Pattern(regexp = "MENTEE|MENTOR|BOTH") String from,
                                @Size(max = 1000) String message) {}

    private static final String LINK = "/mentoring/sessions";

    private final JdbcTemplate jdbc;
    private final NotificationService notifications;

    public AdminDisputeEvidenceController(JdbcTemplate jdbc, NotificationService notifications) {
        this.jdbc = jdbc;
        this.notifications = notifications;
    }

    /**
     * Ngữ cảnh để admin quyết định ngoài dữ liệu của chính tranh chấp:
     * <ul>
     *   <li>{@code evidenceRequestedFrom}: các bên đã bị yêu cầu thêm bằng chứng;</li>
     *   <li>{@code statements}: lời kể / bằng chứng bổ sung từng bên đã gửi (POST /api/mentoring/disputes/{id}/statement);</li>
     *   <li>{@code menteeJoinedAt} / {@code mentorJoinedAt}: nhật ký vào phòng học (null = không vào);</li>
     *   <li>{@code roomMessages}: tin nhắn trong phòng học (bên gửi + giờ, tối đa 20 tin đầu — không lộ nội dung);</li>
     *   <li>{@code timelineNote}: nhận định tự động từ nhật ký vào phòng.</li>
     * </ul>
     */
    @GetMapping("/context")
    public Map<String, Object> context(@PathVariable UUID id) {
        UUID sessionId = requireDispute(id);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("evidenceRequestedFrom",
                jdbc.queryForList("SELECT party FROM dispute_evidence_requests WHERE dispute_id = ? ORDER BY requested_at", String.class, id));
        out.put("statements", jdbc.query("""
                SELECT party, description, evidence_links, updated_at FROM dispute_statements WHERE dispute_id = ? ORDER BY updated_at
                """, (rs, i) -> {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("party", rs.getString("party"));
            row.put("description", rs.getString("description"));
            row.put("evidenceLinks", List.of((String[]) rs.getArray("evidence_links").getArray()));
            row.put("at", rs.getObject("updated_at", OffsetDateTime.class));
            return row;
        }, id));
        Map<String, Object> s = jdbc.queryForMap("""
                SELECT scheduled_at, duration_minutes, mentee_id, mentor_id, mentee_joined_at, mentor_joined_at FROM sessions WHERE id = ?
                """, sessionId);
        OffsetDateTime start = toOffset(s.get("scheduled_at"));
        OffsetDateTime end = start.plusMinutes(((Number) s.get("duration_minutes")).longValue());
        OffsetDateTime menteeJoined = toOffset(s.get("mentee_joined_at"));
        OffsetDateTime mentorJoined = toOffset(s.get("mentor_joined_at"));
        out.put("menteeJoinedAt", menteeJoined);
        out.put("mentorJoinedAt", mentorJoined);
        out.put("roomMessages", jdbc.query("""
                SELECT sender_id, sent_at FROM room_chat_messages WHERE session_id = ? ORDER BY sent_at LIMIT 20
                """, (rs, i) -> Map.of("party", rs.getObject("sender_id", UUID.class).equals(s.get("mentee_id")) ? "MENTEE" : "MENTOR",
                "at", rs.getObject("sent_at", OffsetDateTime.class)), sessionId));
        out.put("timelineNote", DisputeRules.timelineNote(start, end, menteeJoined, mentorJoined));
        return out;
    }

    private static OffsetDateTime toOffset(Object value) {
        if (value == null) return null;
        if (value instanceof OffsetDateTime o) return o;
        return ((java.sql.Timestamp) value).toInstant().atOffset(java.time.ZoneOffset.UTC);
    }

    @PostMapping("/request-evidence")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    public void requestEvidence(@PathVariable UUID id, @Valid @RequestBody EvidenceInput in) {
        UUID sessionId = requireDispute(id);
        Map<String, Object> s = jdbc.queryForMap("SELECT mentee_id, mentor_id FROM sessions WHERE id = ?", sessionId);
        List<String> parties = "BOTH".equals(in.from()) ? List.of("MENTEE", "MENTOR") : List.of(in.from());
        String text = in.message() == null || in.message().isBlank()
                ? "Quản trị viên cần thêm bằng chứng cho báo cáo sự cố của phiên học này."
                : "Quản trị viên cần thêm bằng chứng: " + in.message().trim();
        UUID admin = CurrentUser.get().userId();
        List<UUID> recipients = new ArrayList<>();
        for (String party : parties) {
            jdbc.update("""
                    INSERT INTO dispute_evidence_requests (dispute_id, party, message, requested_by) VALUES (?, ?, ?, ?)
                    ON CONFLICT (dispute_id, party) DO UPDATE SET message = EXCLUDED.message, requested_by = EXCLUDED.requested_by,
                        requested_at = now()
                    """, id, party, in.message(), admin);
            recipients.add((UUID) s.get("MENTEE".equals(party) ? "mentee_id" : "mentor_id"));
        }
        recipients.forEach(user -> notifications.notifyUser(user, "DISPUTE_EVIDENCE_REQUESTED", "Cần bổ sung bằng chứng", text, LINK + "/" + sessionId));
    }

    private UUID requireDispute(UUID id) {
        List<UUID> rows = jdbc.query("SELECT session_id FROM disputes WHERE id = ?", (rs, i) -> rs.getObject(1, UUID.class), id);
        if (rows.isEmpty()) throw ApiException.notFound("DISPUTE_NOT_FOUND", "Không tìm thấy tranh chấp");
        return rows.get(0);
    }
}
