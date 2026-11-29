package com.mmp.mentoring.controller;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

/**
 * Số liệu cho trang cá nhân do profile-service ghép với dữ liệu hồ sơ (GET /api/profile/mentee/{id}/extras,
 * /api/profile/mentors/{id}/classmates). Chỉ trả id và số liệu; tên hiển thị do profile-service tra.
 */
@RestController
@RequestMapping("/internal")
public class InternalProfileStatsController {

    private final JdbcTemplate jdbc;

    public InternalProfileStatsController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record MentorLink(UUID mentorId, long sessions) {}

    public record FeedbackRow(UUID id, UUID mentorId, double rating, OffsetDateTime createdAt, String sessionType, String comment) {}

    public record MenteeSummary(long sessionsCompleted, Integer onTimeRate, List<MentorLink> mentors, List<FeedbackRow> feedbacks) {}

    public record Classmates(List<UUID> menteeIds, long total) {}

    /** Một lĩnh vực: số phiên đã hoàn thành và đánh giá trung bình của mentee cho các phiên đó (null khi chưa có đánh giá). */
    public record DomainStat(String domain, long sessions, Double rating, long ratingCount) {}

    /** domain = null ở các dòng phiên cũ chưa gắn lĩnh vực: profile-service tính vào lĩnh vực chính của mentor. */
    public record DomainStats(List<DomainStat> domains) {}

    @GetMapping("/mentees/{menteeId}/summary")
    public MenteeSummary mentee(@PathVariable UUID menteeId) {
        // Admin kết luận tranh chấp với "ghi nhận vào độ tin cậy" của mentee (disputes.reliability_party = MENTEE): phiên đó tính là
        // không đúng giờ dù trạng thái phiên là COMPLETED — và không đếm hai lần.
        String flagged = "EXISTS (SELECT 1 FROM disputes d WHERE d.session_id = s.id AND d.reliability_party = 'MENTEE')";
        long completed = count("SELECT count(*) FROM sessions s WHERE s.mentee_id = ? AND s.status = 'COMPLETED' AND NOT " + flagged, menteeId);
        long noShows = count("SELECT count(*) FROM sessions s WHERE s.mentee_id = ? AND (s.status = 'NO_SHOW_MENTEE' OR " + flagged + ")", menteeId);
        // Đúng giờ = tỉ lệ phiên có mặt trên tổng phiên đã kết luận; cần ≥ 3 phiên mới đủ dữ liệu.
        Integer onTime = completed + noShows >= 3 ? (int) Math.round(100.0 * completed / (completed + noShows)) : null;
        List<MentorLink> mentors = jdbc.query("""
                SELECT mentor_id, count(*) AS n FROM sessions WHERE mentee_id = ? AND status = 'COMPLETED'
                GROUP BY mentor_id ORDER BY n DESC, max(scheduled_at) DESC LIMIT 10
                """, (rs, i) -> new MentorLink(rs.getObject("mentor_id", UUID.class), rs.getLong("n")), menteeId);
        List<FeedbackRow> feedbacks = jdbc.query("""
                SELECT f.session_id, f.mentor_id, (f.preparation + f.engagement) / 2.0 AS rating, f.created_at,
                       s.session_type, f.comment
                FROM mentee_feedback f JOIN sessions s ON s.id = f.session_id
                WHERE f.mentee_id = ? ORDER BY f.created_at DESC LIMIT 20
                """, (rs, i) -> new FeedbackRow(rs.getObject("session_id", UUID.class), rs.getObject("mentor_id", UUID.class),
                rs.getDouble("rating"), rs.getObject("created_at", OffsetDateTime.class), rs.getString("session_type"),
                rs.getString("comment")), menteeId);
        return new MenteeSummary(completed, onTime, mentors, feedbacks);
    }

    /** Số phiên đã dạy và đánh giá theo từng lĩnh vực của mentor (profile-service ghép vào trang Lĩnh vực chuyên môn). */
    @GetMapping("/mentors/{mentorId}/domain-stats")
    public DomainStats domainStats(@PathVariable UUID mentorId) {
        return new DomainStats(jdbc.query("""
                SELECT s.domain, count(*) AS sessions, avg(r.rating) AS rating, count(r.id) AS rating_count
                FROM sessions s LEFT JOIN reviews r ON r.session_id = s.id
                WHERE s.mentor_id = ? AND s.status = 'COMPLETED'
                GROUP BY s.domain
                """, (rs, i) -> {
            double avg = rs.getDouble("rating");
            long ratings = rs.getLong("rating_count");
            return new DomainStat(rs.getString("domain"), rs.getLong("sessions"), ratings > 0 && !rs.wasNull() ? avg : null, ratings);
        }, mentorId));
    }

    @GetMapping("/mentors/{mentorId}/classmates")
    public Classmates classmates(@PathVariable UUID mentorId) {
        long total = count("SELECT count(DISTINCT mentee_id) FROM sessions WHERE mentor_id = ? AND status = 'COMPLETED'", mentorId);
        List<UUID> ids = jdbc.query("""
                SELECT mentee_id FROM sessions WHERE mentor_id = ? AND status = 'COMPLETED'
                GROUP BY mentee_id ORDER BY max(scheduled_at) DESC LIMIT 3
                """, (rs, i) -> rs.getObject("mentee_id", UUID.class), mentorId);
        return new Classmates(ids, total);
    }

    private long count(String sql, UUID id) {
        Long n = jdbc.queryForObject(sql, Long.class, id);
        return n == null ? 0 : n;
    }
}
