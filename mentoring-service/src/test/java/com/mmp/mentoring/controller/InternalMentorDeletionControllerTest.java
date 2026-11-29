package com.mmp.mentoring.controller;

import com.mmp.mentoring.dto.MentoringDtos.MentorDeletionCheck;
import com.mmp.mentoring.entity.MentoringSession;
import com.mmp.mentoring.repository.MentoringRequestRepository;
import com.mmp.mentoring.repository.SessionRepository;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class InternalMentorDeletionControllerTest {

    private final MentoringRequestRepository requests = mock(MentoringRequestRepository.class);
    private final SessionRepository sessions = mock(SessionRepository.class);
    private final InternalMentorDeletionController controller = new InternalMentorDeletionController(requests, sessions);
    private final UUID mentorId = UUID.randomUUID();

    @Test
    void mentorWithNothingActiveCanBeDeleted() {
        when(requests.countActiveMentees(mentorId)).thenReturn(0L);
        when(sessions.findUpcomingHoldingByMentor(eq(mentorId), any())).thenReturn(List.of());

        MentorDeletionCheck check = controller.deletionCheck(mentorId);

        assertThat(check.activeMentees()).isZero();
        assertThat(check.upcomingSessions()).isZero();
        assertThat(check.canDelete()).isTrue();
    }

    @Test
    void activeMenteesBlockDeletion() {
        when(requests.countActiveMentees(mentorId)).thenReturn(2L);
        when(sessions.findUpcomingHoldingByMentor(eq(mentorId), any())).thenReturn(List.of());

        MentorDeletionCheck check = controller.deletionCheck(mentorId);

        assertThat(check.activeMentees()).isEqualTo(2);
        assertThat(check.canDelete()).isFalse();
    }

    @Test
    void upcomingSessionsBlockDeletionEvenWithoutActiveMentees() {
        when(requests.countActiveMentees(mentorId)).thenReturn(0L);
        when(sessions.findUpcomingHoldingByMentor(eq(mentorId), any())).thenReturn(List.of(mock(MentoringSession.class)));

        MentorDeletionCheck check = controller.deletionCheck(mentorId);

        assertThat(check.upcomingSessions()).isEqualTo(1);
        assertThat(check.canDelete()).isFalse();
    }
}
