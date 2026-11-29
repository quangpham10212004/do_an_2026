package com.mmp.profile.controller;

import com.mmp.profile.exception.ApiException;
import com.mmp.profile.security.AuthUser;
import com.mmp.profile.security.CurrentUser;
import com.mmp.profile.service.ProfileDeletionService;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

/** Xoá hồ sơ theo yêu cầu của chính người dùng (hoặc ADMIN). Xem {@link ProfileDeletionService}. */
@RestController
@RequestMapping("/api/profile")
public class ProfileDeletionController {

    private final ProfileDeletionService deletion;

    public ProfileDeletionController(ProfileDeletionService deletion) {
        this.deletion = deletion;
    }

    /** 204; 409 MENTOR_HAS_ACTIVE_MENTEES / MENTOR_HAS_UPCOMING_SESSIONS; 503 MENTORING_UNAVAILABLE. */
    @DeleteMapping("/mentor/{userId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void deleteMentor(@PathVariable UUID userId) {
        AuthUser user = requireOwnerWithRole(userId, "MENTOR");
        deletion.deleteMentor(userId, user.userId(), user.role());
    }

    /** 204 — xoá mục tiêu, kỹ năng, liên kết, CV (tham chiếu), lưu ý tìm mentor và lĩnh vực phụ; giữ tài khoản và hồ sơ gốc. */
    @DeleteMapping("/mentee/{userId}/data")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void deleteMenteeData(@PathVariable UUID userId) {
        AuthUser user = requireOwnerWithRole(userId, "MENTEE");
        deletion.deleteMenteeData(userId, user.userId(), user.role());
    }

    private static AuthUser requireOwnerWithRole(UUID ownerId, String role) {
        AuthUser user = CurrentUser.requireAccess(ownerId);
        if (user.isInternal() || (!user.isAdmin() && !role.equals(user.role()))) {
            throw ApiException.forbidden("Chức năng này chỉ dành cho " + role.toLowerCase());
        }
        return user;
    }
}
