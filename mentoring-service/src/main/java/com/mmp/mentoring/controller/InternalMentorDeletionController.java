package com.mmp.mentoring.controller;

import com.mmp.mentoring.dto.MentoringDtos.MentorDeletionCheck;
import com.mmp.mentoring.repository.MentoringRequestRepository;
import com.mmp.mentoring.repository.SessionRepository;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.OffsetDateTime;
import java.util.UUID;

/**
 * Nội bộ (profile-service) — mentor có được xoá hồ sơ không. Chỉ đọc, không đổi gì: profile-service quyết định
 * chặn (409) khi còn mentee đang học hoặc phiên sắp diễn ra. Phiên đã kết thúc/huỷ không chặn.
 */
@RestController
@RequestMapping("/internal/mentors")
public class InternalMentorDeletionController {

    private final MentoringRequestRepository requestRepo;
    private final SessionRepository sessionRepo;

    public InternalMentorDeletionController(MentoringRequestRepository requestRepo, SessionRepository sessionRepo) {
        this.requestRepo = requestRepo;
        this.sessionRepo = sessionRepo;
    }

    @GetMapping("/{mentorId}/deletion-check")
    public MentorDeletionCheck deletionCheck(@PathVariable UUID mentorId) {
        return new MentorDeletionCheck(mentorId, requestRepo.countActiveMentees(mentorId),
                sessionRepo.findUpcomingHoldingByMentor(mentorId, OffsetDateTime.now()).size());
    }
}
