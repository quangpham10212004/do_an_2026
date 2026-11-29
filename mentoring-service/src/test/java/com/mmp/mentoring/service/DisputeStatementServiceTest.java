package com.mmp.mentoring.service;

import com.mmp.mentoring.dto.MentoringDtos.DisputeStatementInput;
import com.mmp.mentoring.entity.Dispute;
import com.mmp.mentoring.entity.MentoringSession;
import com.mmp.mentoring.exception.ApiException;
import com.mmp.mentoring.repository.DisputeRepository;
import com.mmp.mentoring.repository.SessionRepository;
import com.mmp.mentoring.security.AuthUser;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/** Lời kể / bằng chứng bổ sung của một bên khi tranh chấp đang xử lý. */
class DisputeStatementServiceTest {

    private final DisputeRepository disputeRepo = mock(DisputeRepository.class);
    private final SessionRepository sessionRepo = mock(SessionRepository.class);
    private final JdbcTemplate jdbc = mock(JdbcTemplate.class);
    private final NotificationService notifications = mock(NotificationService.class);
    private final DisputeStatementService service = new DisputeStatementService(disputeRepo, sessionRepo, jdbc, notifications);

    private final UUID menteeId = UUID.randomUUID();
    private final UUID mentorId = UUID.randomUUID();
    private final UUID sessionId = UUID.randomUUID();
    private final UUID disputeId = UUID.randomUUID();
    private final AuthUser mentee = new AuthUser(menteeId, "m@test", "MENTEE");
    private final AuthUser mentor = new AuthUser(mentorId, "t@test", "MENTOR");
    private final DisputeStatementInput input = new DisputeStatementInput(
            "Em vao phong dung gio nhung mentor khong xuat hien.", List.of(" https://drive.google.com/a ", "  "));
    private final Dispute dispute;

    DisputeStatementServiceTest() {
        MentoringSession session = new MentoringSession();
        session.setMenteeId(menteeId);
        session.setMentorId(mentorId);
        session.setScheduledAt(OffsetDateTime.now().minusDays(1));
        dispute = new Dispute(sessionId, menteeId, Dispute.OpenedByRole.MENTEE, Dispute.Type.NO_SHOW, "Mentor khong vao phong hoc.", List.of());
        ReflectionTestUtils.setField(dispute, "id", disputeId);
        when(disputeRepo.findById(disputeId)).thenAnswer(inv -> Optional.of(dispute));
        when(sessionRepo.findById(sessionId)).thenReturn(Optional.of(session));
    }

    private String code(Runnable r) {
        try {
            r.run();
        } catch (ApiException e) {
            return e.getCode();
        }
        return "OK";
    }

    @Test
    void theOtherPartyCanSubmitAStatementWhichIsTrimmedAndUpserted() {
        service.submit(mentor, disputeId, input);

        verify(jdbc).update(contains("ON CONFLICT (dispute_id, party) DO UPDATE"), eq(disputeId), eq("MENTOR"),
                eq("Em vao phong dung gio nhung mentor khong xuat hien."), eq(new String[]{"https://drive.google.com/a"}));
        verify(notifications).notifyRole(eq("ADMIN"), eq("DISPUTE_STATEMENT_ADDED"), anyString(), anyString(), anyString());
    }

    @Test
    void theOpenerMayAddSupplementaryEvidenceToo() {
        service.submit(mentee, disputeId, input);

        verify(jdbc).update(anyString(), eq(disputeId), eq("MENTEE"), anyString(), any(String[].class));
    }

    @Test
    void strangersAndAdminsCannotSubmit() {
        assertThat(code(() -> service.submit(new AuthUser(UUID.randomUUID(), "x@test", "MENTOR"), disputeId, input))).isEqualTo("FORBIDDEN");
        assertThat(code(() -> service.submit(new AuthUser(UUID.randomUUID(), "a@test", "ADMIN"), disputeId, input))).isEqualTo("FORBIDDEN");
        verifyNoInteractions(jdbc);
    }

    @Test
    void aResolvedDisputeNoLongerAcceptsStatements() {
        dispute.resolve(Dispute.Outcome.NO_REFUND, 0, "Xong", UUID.randomUUID(), OffsetDateTime.now());

        assertThat(code(() -> service.submit(mentor, disputeId, input))).isEqualTo("DISPUTE_ALREADY_RESOLVED");
        verifyNoInteractions(jdbc);
    }

    @Test
    void invalidTextOrLinksAreRejectedBeforeAnythingIsLoaded() {
        assertThat(code(() -> service.submit(mentor, disputeId, new DisputeStatementInput("ngan", List.of())))).isEqualTo("INVALID_DESCRIPTION");
        assertThat(code(() -> service.submit(mentor, disputeId, new DisputeStatementInput(
                "Noi dung du dai de hop le roi nhe.", List.of("http://khong-https.example"))))).isEqualTo("INVALID_EVIDENCE_LINK");
        verifyNoInteractions(jdbc);
    }

    @Test
    void unknownDisputeIsNotFound() {
        assertThatThrownBy(() -> service.submit(mentor, UUID.randomUUID(), input))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.getCode()).isEqualTo("DISPUTE_NOT_FOUND"));
    }
}
