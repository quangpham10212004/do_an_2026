package com.mmp.profile.service;

import com.mmp.profile.client.AuditClient;
import com.mmp.profile.client.MatchingIndexClient;
import com.mmp.profile.client.MentoringClient;
import com.mmp.profile.client.MentoringClient.DeletionCheck;
import com.mmp.profile.entity.MenteeProfile;
import com.mmp.profile.exception.ApiException;
import com.mmp.profile.repository.MenteeDomainRepository;
import com.mmp.profile.repository.MenteeProfileRepository;
import com.mmp.profile.repository.MentorProfileRepository;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionTemplate;

import java.math.BigDecimal;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

class ProfileDeletionServiceTest {

    private final MentorProfileRepository mentorRepo = mock(MentorProfileRepository.class);
    private final MenteeProfileRepository menteeRepo = mock(MenteeProfileRepository.class);
    private final MenteeDomainRepository menteeDomainRepo = mock(MenteeDomainRepository.class);
    private final ProfileService profileService = mock(ProfileService.class);
    private final MentoringClient mentoring = mock(MentoringClient.class);
    private final MatchingIndexClient matching = mock(MatchingIndexClient.class);
    private final AuditClient audit = mock(AuditClient.class);
    private final TransactionTemplate tx = mock(TransactionTemplate.class);
    private final ProfileDeletionService service = new ProfileDeletionService(mentorRepo, menteeRepo, menteeDomainRepo,
            profileService, mentoring, matching, audit, tx);
    private final UUID id = UUID.randomUUID();

    ProfileDeletionServiceTest() {
        doAnswer(inv -> {
            ((java.util.function.Consumer<Object>) inv.getArgument(0)).accept(null);
            return null;
        }).when(tx).executeWithoutResult(any());
    }

    private ApiException failure(Runnable r) {
        return org.junit.jupiter.api.Assertions.assertThrows(ApiException.class, r::run);
    }

    // ---------------- mentor ----------------

    @Test
    void mentorWithoutProfileIsNotFound() {
        when(mentorRepo.existsById(id)).thenReturn(false);

        assertThat(failure(() -> service.deleteMentor(id, id, "MENTOR")).getCode()).isEqualTo("PROFILE_NOT_FOUND");
        verify(mentorRepo, never()).deleteById(any());
    }

    @Test
    void activeMenteesBlockDeletionWith409() {
        when(mentorRepo.existsById(id)).thenReturn(true);
        when(mentoring.deletionCheck(id)).thenReturn(new DeletionCheck(2, 0));

        ApiException e = failure(() -> service.deleteMentor(id, id, "MENTOR"));

        assertThat(e.getStatus().value()).isEqualTo(409);
        assertThat(e.getCode()).isEqualTo("MENTOR_HAS_ACTIVE_MENTEES");
        assertThat(e.getMessage()).contains("2 mentee");
        verify(mentorRepo, never()).deleteById(any());
        verify(profileService, never()).deleteAvatar(any());
    }

    @Test
    void upcomingSessionsBlockDeletionWith409() {
        when(mentorRepo.existsById(id)).thenReturn(true);
        when(mentoring.deletionCheck(id)).thenReturn(new DeletionCheck(0, 3));

        ApiException e = failure(() -> service.deleteMentor(id, id, "MENTOR"));

        assertThat(e.getStatus().value()).isEqualTo(409);
        assertThat(e.getCode()).isEqualTo("MENTOR_HAS_UPCOMING_SESSIONS");
        verify(mentorRepo, never()).deleteById(any());
    }

    @Test
    void failsClosedWhenMentoringServiceDoesNotAnswer() {
        when(mentorRepo.existsById(id)).thenReturn(true);
        when(mentoring.deletionCheck(id)).thenReturn(null);

        ApiException e = failure(() -> service.deleteMentor(id, id, "MENTOR"));

        assertThat(e.getStatus().value()).isEqualTo(503);
        assertThat(e.getCode()).isEqualTo("MENTORING_UNAVAILABLE");
        verify(mentorRepo, never()).deleteById(any());
    }

    @Test
    void deletesProfileAndAvatarAndAuditsWhenNothingIsActive() {
        when(mentorRepo.existsById(id)).thenReturn(true);
        when(mentoring.deletionCheck(id)).thenReturn(new DeletionCheck(0, 0));

        service.deleteMentor(id, id, "MENTOR");

        verify(mentorRepo).deleteById(id);
        verify(profileService).deleteAvatar(id);
        verify(audit).recordAsync(eq(id), eq("MENTOR"), eq(ProfileDeletionService.ACTION_MENTOR_PROFILE_DELETED),
                eq("MENTOR"), eq(id.toString()), any(), any());
    }

    // ---------------- mentee ----------------

    @Test
    void menteeDataDeletionClearsPersonalDataButKeepsAccountFields() {
        MenteeProfile p = new MenteeProfile();
        p.setUserId(id);
        p.setDisplayName("Hoàng Nam");
        p.setDomain("backend");
        p.setCurrentLevel(MenteeProfile.Level.INTERMEDIATE);
        p.setGoal("Nhận offer Junior");
        p.setSkills(new String[]{"React"});
        p.setLearningSkills(new String[]{"Java"});
        p.setPortfolioLinks(new String[]{"github.com/x"});
        p.setCvFileUrl("/api/ai/cv/1/file");
        p.updatePreferences(new Integer[]{2, 3}, MenteeProfile.TimeOfDay.EVENING, new BigDecimal("400000"), new String[]{"vi"});
        when(menteeRepo.findById(id)).thenReturn(Optional.of(p));

        service.deleteMenteeData(id, id, "MENTEE");

        assertThat(p.getGoal()).isNull();
        assertThat(p.getSkills()).isEmpty();
        assertThat(p.getLearningSkills()).isEmpty();
        assertThat(p.getPortfolioLinks()).isEmpty();
        assertThat(p.getCvFileUrl()).isNull();
        assertThat(p.getPreferredDays()).isEmpty();
        assertThat(p.getPreferredTimeOfDay()).isNull();
        assertThat(p.getBudgetMaxPerHour()).isNull();
        assertThat(p.getLanguages()).isEmpty();
        assertThat(p.getDisplayName()).isEqualTo("Hoàng Nam");
        assertThat(p.getDomain()).isEqualTo("backend");
        verify(menteeRepo).save(p);
        verify(menteeDomainRepo).deleteByMenteeId(id);
        verify(matching).reindexAsync("MENTEE", id);
    }

    @Test
    void menteeWithoutProfileIsNotFound() {
        when(menteeRepo.findById(id)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.deleteMenteeData(id, id, "MENTEE"))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.getCode()).isEqualTo("PROFILE_NOT_FOUND"));
        verify(matching, never()).reindexAsync(any(), any());
    }
}
