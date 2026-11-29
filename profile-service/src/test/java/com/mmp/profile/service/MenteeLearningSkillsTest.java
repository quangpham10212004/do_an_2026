package com.mmp.profile.service;

import com.mmp.profile.client.MatchingIndexClient;
import com.mmp.profile.dto.ProfileDtos.MenteeProfileInput;
import com.mmp.profile.dto.ProfileDtos.MenteeProfileResponse;
import com.mmp.profile.entity.MenteeProfile;
import com.mmp.profile.repository.*;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionCallback;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Clock;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/** Kỹ năng "muốn học" của mentee: lưu riêng với kỹ năng đã có, null = giữ nguyên, rỗng = xoá, và báo matching lập lại chỉ mục. */
class MenteeLearningSkillsTest {

    private final MenteeProfileRepository menteeRepo = mock(MenteeProfileRepository.class);
    private final ProfileAvatarRepository avatarRepo = mock(ProfileAvatarRepository.class);
    private final TransactionTemplate tx = mock(TransactionTemplate.class);
    private final MatchingIndexClient matching = mock(MatchingIndexClient.class);
    private final ProfileService service = new ProfileService(mock(MentorProfileRepository.class), menteeRepo,
            mock(MentorAvailabilityRepository.class), mock(MentorAvailabilityExceptionRepository.class),
            matching, tx, Clock.systemUTC(), avatarRepo);
    private final UUID id = UUID.randomUUID();
    private final MenteeProfile stored = new MenteeProfile();

    @SuppressWarnings("unchecked")
    MenteeLearningSkillsTest() {
        stored.setUserId(id);
        stored.setDisplayName("Mentee");
        stored.setDomain("backend");
        stored.setGoal("Học backend Java");
        when(tx.execute(any())).thenAnswer(inv -> ((TransactionCallback<Object>) inv.getArgument(0)).doInTransaction(null));
        when(menteeRepo.save(any())).thenAnswer(inv -> inv.getArgument(0));
        when(menteeRepo.findById(id)).thenAnswer(inv -> Optional.of(stored));
        when(avatarRepo.findUpdatedAt(any())).thenReturn(Optional.empty());
    }

    private MenteeProfileInput input(List<String> learning) {
        return new MenteeProfileInput("Mentee", "Học backend Java", "backend", "BEGINNER", List.of("React"), List.of(), null, null, learning);
    }

    @Test
    void savesNormalizedLearningSkillsSeparatelyFromSkills() {
        MenteeProfileResponse r = service.upsertMentee(id, input(List.of("Spring Boot", " spring boot ", "PostgreSQL")));

        assertThat(r.skills()).containsExactly("React");
        assertThat(r.learningSkills()).containsExactly("Spring Boot", "PostgreSQL");
        verify(matching).reindexAsync("MENTEE", id);
    }

    @Test
    void nullKeepsExistingAndEmptyClears() {
        service.upsertMentee(id, input(List.of("Kafka")));

        assertThat(service.upsertMentee(id, input(null)).learningSkills()).containsExactly("Kafka");
        assertThat(service.upsertMentee(id, input(List.of())).learningSkills()).isEmpty();
    }

    @Test
    void legacyConstructorDoesNotTouchLearningSkills() {
        service.upsertMentee(id, input(List.of("Docker")));

        MenteeProfileResponse r = service.upsertMentee(id,
                new MenteeProfileInput("Mentee", "Học backend Java", "backend", "BEGINNER", List.of("React"), List.of(), null));

        assertThat(r.learningSkills()).containsExactly("Docker");
    }
}
