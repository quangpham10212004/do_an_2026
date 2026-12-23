from uuid import uuid4

import pytest

from app.verification import live


def answer(level: float, *, flags=None, transcript="có nội dung", topic="API"):
    return dict(topic=topic, transcript=transcript, flags=flags or [], score=level,
                rubric=dict(technical=level, depth=level, communication=level, mentoring=level))


def test_inserting_a_linked_follow_up_preserves_topic_progress():
    plan = live.plan("backend", ["redis"], uuid4)
    assert len(plan) == live.TOPIC_COUNT
    assert len({item["id"] for item in plan}) == len(plan)
    assert all(item["question"] and item["topic"] for item in plan)
    topics = live.topic_names("backend", ["redis"])
    assert live.plan_progress(plan, 0) == (topics, 0)
    assert live.plan_progress(plan, 1) == (topics, 1)
    opening = plan[0]
    plan.insert(1, dict(opening, id=str(uuid4()), parentQuestionId=opening["id"]))
    assert live.plan_progress(plan, 1) == (topics, 0)
    assert live.plan_progress(plan, 2) == (topics, 1)
    assert live.plan_progress(plan, len(plan)) == (topics, len(topics))


@pytest.mark.parametrize("transcript", ["Mình chưa biết câu này.", "Dạ em không biết trả lời câu này ạ.",
                                         "I don’t know.", "Xin bỏ qua câu hỏi này."])
def test_cannot_answer_accepts_standalone_statements(transcript):
    assert live.cannot_answer(transcript)


def test_cannot_answer_preserves_partial_answers():
    assert not live.cannot_answer("Mình chưa biết chi tiết, nhưng mình sẽ thử đo lưu lượng trước.")
    assert not live.cannot_answer("")


def test_strong_answers_pass_automatically():
    grading = live.grade([answer(8.0) for _ in range(5)], 5)
    assert grading["outcome"] == "PASSED"
    assert grading["total"] == 4.0
    assert grading["recommendation"] == "APPROVE"
    assert grading["improvements"] == []
    assert {c["key"] for c in grading["criteria"]} == {"knowledge", "depth", "communication", "mentoring"}


def test_weak_answers_fail_with_improvements():
    grading = live.grade([answer(3.0) for _ in range(5)], 5)
    assert grading["outcome"] == "FAILED"
    assert grading["total"] < live.REJECT_SCORE
    assert 1 <= len(grading["improvements"]) <= 3


def test_borderline_goes_to_admin():
    grading = live.grade([answer(6.6) for _ in range(5)], 5)
    assert grading["outcome"] == "UNCLEAR"
    assert grading["recommendation"] == "REVIEW"
    assert grading["confidence"] == "LOW"


def test_flag_forces_review_even_with_high_score():
    answers = [answer(9.0) for _ in range(4)] + [answer(9.0, flags=["PROMPT_INJECTION"])]
    grading = live.grade(answers, 5)
    assert grading["outcome"] == "UNCLEAR"
    assert "PROMPT_INJECTION" in grading["flags"]


def test_unanswered_topics_count_as_zero():
    grading = live.grade([answer(10.0), answer(10.0)], 5)
    assert grading["total"] == 2.0
    assert grading["outcome"] == "FAILED"


def test_pass_score_matches_rubric_approve_threshold():
    assert live.PASS_SCORE == 3.5
    assert live.REJECT_SCORE == 2.5


def test_interview_view_hides_nothing_secret_and_reports_last_question():
    plan = live.plan("frontend", [], uuid4)
    plan.insert(1, dict(plan[0], id=str(uuid4()), parentQuestionId=plan[0]["id"]))
    details = dict(domain="frontend", plan=plan, index=len(plan) - 1, remaining=1234.4, turns=[])
    from datetime import UTC, datetime
    row = dict(id=uuid4(), track_id=uuid4(), status="IN_PROGRESS", started_at=datetime.now(UTC),
               resume_deadline=datetime.now(UTC))
    view = live.interview_view(row, details)
    assert view["question"]["isLast"] is True
    assert set(view["question"]) == {"id", "topic", "text", "isLast", "suggestedSeconds", "parentQuestionId"}
    details["index"] = 1
    view = live.interview_view(row, details)
    assert view["question"]["parentQuestionId"] == plan[0]["id"]
    assert view["topicIndex"] == 0
    assert view["remainingSeconds"] == 1234
    details["index"] = len(plan)
    assert live.interview_view(row, details)["question"] is None
