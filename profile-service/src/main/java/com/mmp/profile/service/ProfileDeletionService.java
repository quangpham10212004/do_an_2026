package com.mmp.profile.service;

import com.mmp.profile.client.AuditClient;
import com.mmp.profile.client.MatchingIndexClient;
import com.mmp.profile.client.MentoringClient;
import com.mmp.profile.entity.MenteeProfile;
import com.mmp.profile.exception.ApiException;
import com.mmp.profile.repository.MenteeDomainRepository;
import com.mmp.profile.repository.MenteeProfileRepository;
import com.mmp.profile.repository.MentorProfileRepository;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.Map;
import java.util.UUID;

/**
 * Xoá hồ sơ theo yêu cầu của chính người dùng.
 *
 * <ul>
 *   <li><b>Mentor</b> — xoá hẳn hồ sơ (lịch rảnh, ngày nghỉ, lĩnh vực xoá theo khoá ngoại ON DELETE CASCADE, ảnh đại diện xoá
 *   riêng). Bị chặn 409 khi còn mentee đang học hoặc phiên sắp diễn ra; không hỏi được mentoring-service thì cũng chặn (503).
 *   Số dư ví ở payment-service không bị đụng. Hồ sơ mất khỏi profile_db nên matching loại mentor ngay (hard filter đọc
 *   profile_db) và IndexSyncJob dọn vector ở vòng quét kế tiếp.</li>
 *   <li><b>Mentee</b> — chỉ xoá <i>dữ liệu</i> hồ sơ (mục tiêu, kỹ năng, liên kết, CV, lưu ý tìm mentor, lĩnh vực phụ); giữ dòng
 *   hồ sơ, tên, ảnh đại diện, lĩnh vực chính để tài khoản và lịch sử phiên học vẫn dùng được.</li>
 * </ul>
 */
@Service
public class ProfileDeletionService {

    public static final String ACTION_MENTOR_PROFILE_DELETED = "MENTOR_PROFILE_DELETED";
    public static final String ACTION_MENTEE_DATA_DELETED = "MENTEE_PROFILE_DATA_DELETED";

    private final MentorProfileRepository mentorRepo;
    private final MenteeProfileRepository menteeRepo;
    private final MenteeDomainRepository menteeDomainRepo;
    private final ProfileService profileService;
    private final MentoringClient mentoringClient;
    private final MatchingIndexClient matchingIndexClient;
    private final AuditClient auditClient;
    private final TransactionTemplate tx;

    public ProfileDeletionService(MentorProfileRepository mentorRepo, MenteeProfileRepository menteeRepo,
                                  MenteeDomainRepository menteeDomainRepo, ProfileService profileService,
                                  MentoringClient mentoringClient, MatchingIndexClient matchingIndexClient,
                                  AuditClient auditClient, TransactionTemplate tx) {
        this.mentorRepo = mentorRepo;
        this.menteeRepo = menteeRepo;
        this.menteeDomainRepo = menteeDomainRepo;
        this.profileService = profileService;
        this.mentoringClient = mentoringClient;
        this.matchingIndexClient = matchingIndexClient;
        this.auditClient = auditClient;
        this.tx = tx;
    }

    public void deleteMentor(UUID mentorId, UUID actorId, String actorRole) {
        if (!mentorRepo.existsById(mentorId)) {
            throw ApiException.notFound("PROFILE_NOT_FOUND", "Mentor chưa tạo hồ sơ");
        }
        MentoringClient.DeletionCheck check = mentoringClient.deletionCheck(mentorId);
        if (check == null) {
            throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "MENTORING_UNAVAILABLE",
                    "Chưa kiểm tra được các phiên và mentee của bạn, vui lòng thử lại sau ít phút");
        }
        if (check.activeMentees() > 0) {
            throw ApiException.conflict("MENTOR_HAS_ACTIVE_MENTEES", "Bạn còn " + check.activeMentees()
                    + " mentee đang học. Hãy kết thúc các mối quan hệ này trước khi xoá hồ sơ");
        }
        if (check.upcomingSessions() > 0) {
            throw ApiException.conflict("MENTOR_HAS_UPCOMING_SESSIONS", "Bạn còn " + check.upcomingSessions()
                    + " phiên sắp diễn ra. Hãy hoàn tất hoặc huỷ các phiên này trước khi xoá hồ sơ");
        }
        tx.executeWithoutResult(s -> mentorRepo.deleteById(mentorId));
        profileService.deleteAvatar(mentorId);
        auditClient.recordAsync(actorId, actorRole, ACTION_MENTOR_PROFILE_DELETED, "MENTOR", mentorId.toString(),
                null, Map.of("deleted", true));
    }

    public void deleteMenteeData(UUID menteeId, UUID actorId, String actorRole) {
        tx.executeWithoutResult(s -> {
            MenteeProfile p = menteeRepo.findById(menteeId)
                    .orElseThrow(() -> ApiException.notFound("PROFILE_NOT_FOUND", "Mentee chưa tạo hồ sơ"));
            p.setGoal(null);
            p.setSkills(new String[0]);
            p.setLearningSkills(new String[0]);
            p.setPortfolioLinks(new String[0]);
            p.setCvFileUrl(null);
            p.updatePreferences(new Integer[0], null, null, new String[0]);
            menteeRepo.save(p);
            menteeDomainRepo.deleteByMenteeId(menteeId);
        });
        matchingIndexClient.reindexAsync("MENTEE", menteeId);
        auditClient.recordAsync(actorId, actorRole, ACTION_MENTEE_DATA_DELETED, "MENTEE", menteeId.toString(),
                null, Map.of("deleted", true));
    }
}
