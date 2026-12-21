package com.mmp.profile.service;

import com.mmp.profile.client.MatchingIndexClient;
import com.mmp.profile.dto.ProfileDtos.InitialMenteeProfileInput;
import com.mmp.profile.dto.ProfileDtos.MenteeProfileResponse;
import com.mmp.profile.entity.MenteeProfile;
import com.mmp.profile.repository.MenteeProfileRepository;
import com.mmp.profile.repository.MentorAvailabilityExceptionRepository;
import com.mmp.profile.repository.MentorAvailabilityRepository;
import com.mmp.profile.repository.MentorProfileRepository;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionCallback;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Clock;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class MenteeInitializationTest {
    private final UUID id = UUID.randomUUID();
    private final MenteeProfileRepository menteeRepo = mock(MenteeProfileRepository.class);
    private final MatchingIndexClient matching = mock(MatchingIndexClient.class);
    private final TransactionTemplate tx = mock(TransactionTemplate.class);
    private final ProfileService service = new ProfileService(mock(MentorProfileRepository.class), menteeRepo,
            mock(MentorAvailabilityRepository.class), mock(MentorAvailabilityExceptionRepository.class),
            matching, tx, Clock.systemUTC());

    @SuppressWarnings("unchecked")
    MenteeInitializationTest() {
        when(tx.execute(any())).thenAnswer(inv -> ((TransactionCallback<Object>) inv.getArgument(0)).doInTransaction(null));
    }

    @Test
    void initializesProfileWithNormalizedFieldsAndNoGoal() {
        MenteeProfile profile = storedProfile("New Mentee", "backend");
        when(menteeRepo.insertIfAbsent(id, "New Mentee", "backend")).thenReturn(1);
        when(menteeRepo.findById(id)).thenReturn(Optional.of(profile));

        MenteeProfileResponse result = service.initializeMentee(id, new InitialMenteeProfileInput(" New Mentee ", " BACKEND "));

        assertThat(result.displayName()).isEqualTo("New Mentee");
        assertThat(result.domain()).isEqualTo("backend");
        assertThat(result.goal()).isNull();
        assertThat(result.skills()).isEmpty();
        verify(menteeRepo).insertIfAbsent(id, "New Mentee", "backend");
        verify(matching).reindexAsync("MENTEE", id);
    }

    @Test
    void returnsExistingProfileWhenTheInsertConflicts() {
        MenteeProfile existing = storedProfile("Existing Mentee", "data");
        existing.setGoal("Learn data engineering");
        existing.setSkills(new String[]{"SQL"});
        when(menteeRepo.insertIfAbsent(id, "New Mentee", "backend")).thenReturn(0);
        when(menteeRepo.findById(id)).thenReturn(Optional.of(existing));

        MenteeProfileResponse result = service.initializeMentee(id, new InitialMenteeProfileInput("New Mentee", "backend"));

        assertThat(result.displayName()).isEqualTo("Existing Mentee");
        assertThat(result.domain()).isEqualTo("data");
        assertThat(result.goal()).isEqualTo("Learn data engineering");
        assertThat(result.skills()).containsExactly("SQL");
        verify(menteeRepo).insertIfAbsent(id, "New Mentee", "backend");
        verify(menteeRepo, never()).save(any());
        verifyNoInteractions(matching);
    }

    private MenteeProfile storedProfile(String displayName, String domain) {
        MenteeProfile profile = new MenteeProfile();
        profile.setUserId(id);
        profile.setDisplayName(displayName);
        profile.setDomain(domain);
        return profile;
    }
}
