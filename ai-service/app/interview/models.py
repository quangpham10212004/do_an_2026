from typing import Literal

from app.interview.rubric import RubricScores
from app.schemas import CamelModel

Strategy = Literal["OPENING", "DEEPEN", "PIVOT"]
Recommendation = Literal["APPROVE", "REJECT", "NEEDS_REVIEW"]


class InterviewContext(CamelModel):
    """Thông tin mentor dùng để cá nhân hoá câu hỏi."""
    domain: str
    skills: list[str] = []
    years_experience: int = 0
    bio: str | None = None
    max_turns: int = 5
    # v2.1 — buổi giọng nói theo kế hoạch AI soạn: tên chủ đề → khái niệm kỳ vọng (rule-based chấm câu không có trong ngân hàng)
    planned_concepts: dict[str, list[str]] = {}
    assessment_criteria: str | None = None


class TurnRecord(CamelModel):
    """1 lượt hỏi-đáp (đưa vào engine làm lịch sử hội thoại)."""
    turn_no: int
    topic: str
    strategy: Strategy
    question: str
    answer: str | None = None
    score: float | None = None
    feedback: str | None = None
    flags: list[str] = []


class QuestionPlan(CamelModel):
    topic: str
    strategy: Strategy
    question: str


class TurnEvaluation(CamelModel):
    """
    Chấm 1 câu trả lời: điểm 4 tiêu chí rubric, điểm câu (0-10, = rubric.turn_score), nhận xét, cờ
    (PROMPT_INJECTION / COPIED_ANSWER) và câu hỏi tiếp theo nếu còn lượt.
    """
    rubric: RubricScores
    score: float
    feedback: str
    flags: list[str] = []
    next: QuestionPlan | None = None


class FinalAssessment(CamelModel):
    """Đánh giá tổng hợp sau lượt cuối (FR-7.4). overall_score thang 0-100."""
    overall_score: float
    summary: str
    strengths: list[str] = []
    weaknesses: list[str] = []
    recommendation: Recommendation
