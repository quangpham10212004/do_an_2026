import json

import httpx
import pytest
from pydantic import BaseModel

from app.cv import openai_parser
from app.cv.models import ParsedCv
from app.enrichment import openai_engine as enrichment
from app.enrichment.models import Exchange, MenteeContext
from app.interview import openai_engine, rule_based
from app.interview.models import InterviewContext, TurnRecord
from app.llm.openai import OpenAIClient


class Answer(BaseModel):
    topic: str
    score: float


class FakeOpenAI:
    """Giả lập API OpenAI: xếp hàng các phản hồi (status, content, finish_reason) và ghi lại request."""

    def __init__(self):
        self.replies = []
        self.requests = []

    def reply(self, content="", status=200, finish_reason="stop"):
        self.replies.append((status, content, finish_reason))

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status, content, finish = self.replies.pop(0) if self.replies else (200, "", "stop")
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "boom"}})
        return httpx.Response(200, json={"choices": [{"finish_reason": finish,
                                                      "message": {"role": "assistant", "content": content}}]})

    def client(self) -> OpenAIClient:
        return OpenAIClient("sk-test", "https://api.openai.test/v1", "gpt-5.4-mini", 1000, 5,
                              transport=httpx.MockTransport(self.handler))


CTX = InterviewContext(domain="backend", skills=["Java"], years_experience=3, max_turns=5)


def test_disabled_without_api_key():
    client = OpenAIClient("", "https://unused", "gpt-5.4-mini")
    assert not client.enabled
    assert client.json("s", "u", Answer, "{}") is None


def test_sends_openai_structured_output_request():
    fake = FakeOpenAI()
    fake.reply('{"topic": "Caching", "score": 8.5, "extra": true}')
    assert fake.client().json("Bạn là người phỏng vấn.", "Câu trả lời", Answer, '{"topic":"x","score":1}') == Answer(topic="Caching", score=8.5)

    req = fake.requests[0]
    body = json.loads(req.content)
    assert req.url.path == "/v1/chat/completions"
    assert req.headers["Authorization"] == "Bearer sk-test"
    assert body["model"] == "gpt-5.4-mini"
    response_format = body["response_format"]
    assert response_format["type"] == "json_schema" and response_format["json_schema"]["strict"]
    schema = response_format["json_schema"]["schema"]
    assert schema["required"] == ["topic", "score"] and schema["additionalProperties"] is False
    assert body["max_completion_tokens"] == 1000
    assert body["reasoning_effort"] == "none" and body["verbosity"] == "low"
    assert body["messages"][0]["role"] == "system"
    assert '{"topic":"x","score":1}' in body["messages"][0]["content"]
    assert body["messages"][1] == {"role": "user", "content": "Câu trả lời"}


def test_retries_once_on_empty_content():
    fake = FakeOpenAI()
    fake.reply("")
    fake.reply('{"topic": "Retry", "score": 5}')
    assert fake.client().json("s", "u", Answer, "{}") == Answer(topic="Retry", score=5)
    assert len(fake.requests) == 2


def test_retries_server_errors_but_not_client_errors():
    fake = FakeOpenAI()
    fake.reply(status=503)
    fake.reply('{"topic": "Ok", "score": 1}')
    assert fake.client().json("s", "u", Answer, "{}") is not None

    fake = FakeOpenAI()
    fake.reply(status=401)
    assert fake.client().json("s", "u", Answer, "{}") is None
    assert len(fake.requests) == 1


def test_invalid_truncated_or_fenced_json():
    fake = FakeOpenAI()
    fake.reply("đây không phải json")
    fake.reply('{"topic": "cut', finish_reason="length")
    fake.reply('```json\n{"topic": "Fence", "score": 2}\n```')
    client = fake.client()
    assert client.json("s", "u", Answer, "{}") is None
    assert client.json("s", "u", Answer, "{}") is None
    assert client.json("s", "u", Answer, "{}") is None


def test_interview_engine_uses_model_rubric_and_shared_formula():
    fake = FakeOpenAI()
    fake.reply('{"rubric": {"technical": 8, "depth": 6, "communication": 7, "mentoring": 5}, "score": 42, '
               '"feedback": "Tốt", "next": {"topic": "Bảo mật", "strategy": "pivot", "question": "JWT là gì?"}}')
    current = TurnRecord(turn_no=1, topic="API", strategy="OPENING", question="q", answer="a")
    ev, fallback = openai_engine.evaluate(fake.client(), CTX, [], current, False)
    assert not fallback
    assert ev.rubric.technical == 8 and ev.rubric.mentoring == 5
    assert ev.score == 6.8  # 0.4*8 + 0.3*6 + 0.15*7 + 0.15*5 — "score" của model bị bỏ qua
    assert ev.next.strategy == "PIVOT" and ev.next.question == "JWT là gì?"


@pytest.mark.parametrize("rubric_json", [
    '{"technical": 12, "depth": 6, "communication": 7, "mentoring": 5}',   # ngoài miền 0-10
    '{"technical": -1, "depth": 6, "communication": 7, "mentoring": 5}',
    '{"technical": 8, "depth": 6, "communication": 7}',                    # thiếu tiêu chí
    '"tốt"',                                                               # sai kiểu
])
def test_invalid_rubric_falls_back_to_rule_based_for_that_turn(rubric_json):
    fake = FakeOpenAI()
    fake.reply('{"rubric": ' + rubric_json + ', "feedback": "x", "next": {"topic": "A", "strategy": "PIVOT", "question": "Q?"}}')
    current = TurnRecord(turn_no=1, topic="Caching & hiệu năng", strategy="OPENING", question="q", answer="Không biết")
    ev, fallback = openai_engine.evaluate(fake.client(), CTX, [], current, False)
    assert fallback
    assert ev == rule_based.evaluate(CTX, [], current, False)


def test_summary_uses_formula_not_model_score():
    fake = FakeOpenAI()
    fake.reply('{"overall_score": 99, "recommendation": "APPROVE", "summary": "Ổn", "strengths": [], "weaknesses": []}')
    turns = [TurnRecord(turn_no=i, topic="A", strategy="PIVOT", question="q", answer="a", score=4.0,
                        feedback="Thiếu lập luận.") for i in (1, 2)]
    final, fallback = openai_engine.summarize(fake.client(), CTX, turns)
    assert not fallback
    assert final.overall_score == 40.0 and final.recommendation == "REJECT" and final.summary == "Ổn"
    evidence = json.loads(json.loads(fake.requests[0].content)["messages"][1]["content"])["observations"]
    assert evidence == [{"topic": "A", "observation": "Thiếu lập luận."}] * 2


def test_interview_engine_falls_back_when_next_question_missing():
    fake = FakeOpenAI()
    fake.reply('{"score": 3, "feedback": "Thiếu", "next": null}')
    current = TurnRecord(turn_no=1, topic="Caching & hiệu năng", strategy="OPENING", question="q", answer="Không biết")
    ev, fallback = openai_engine.evaluate(fake.client(), CTX, [], current, False)
    assert fallback
    assert ev == rule_based.evaluate(CTX, [], current, False)


def test_grade_only_requires_null_next_and_excludes_turn_history():
    fake = FakeOpenAI()
    fake.reply('{"rubric":{"technical":8,"depth":6,"communication":7,"mentoring":5},'
               '"feedback":"Ứng viên nêu rõ khi nào cần cache.","next":null}')
    history = [TurnRecord(turn_no=1, topic="A", strategy="OPENING", question="Câu trước", answer="Nội dung trước")]
    current = TurnRecord(turn_no=2, topic="Cache", strategy="PIVOT", question="Dùng cache khi nào?", answer="Đọc nhiều.")
    result, fallback = openai_engine.evaluate(fake.client(), CTX, history, current, True)
    assert not fallback and result.next is None
    request = json.loads(fake.requests[0].content)
    assert request["response_format"]["json_schema"]["schema"]["properties"]["next"]["type"] == "null"
    assert "Nội dung trước" not in request["messages"][1]["content"]


@pytest.mark.parametrize("proposal", [
    None,
    {"question": "Bạn cập nhật bản sao như thế nào?", "excerpt": "bản sao đọc"},
    {"question": "Bạn dùng cache? Bạn bao lâu xóa?", "excerpt": "dùng Redis"},
])
def test_adaptive_grade_preserves_score_without_an_acceptable_probe(proposal):
    fake = FakeOpenAI()
    fake.reply(json.dumps({"rubric": dict(technical=8, depth=8, communication=8, mentoring=8),
                           "feedback": "Ứng viên dùng Redis.", "next": proposal}))
    current = TurnRecord(turn_no=1, topic="Cache", strategy="OPENING", question="Dùng cache khi nào?",
                         answer="Mình dùng Redis khi có nhiều lượt đọc.")
    result, fallback = openai_engine.evaluate(fake.client(), CTX, [], current, True, allow_follow_up=True)
    assert not fallback and result.next is None and result.score == 8.0


def test_enrichment_falls_back_if_model_repeats_a_slot():
    fake = FakeOpenAI()
    fake.reply('{"slot":"TARGET_ROLE","question":"Bạn muốn làm nghề gì?"}')
    context = MenteeContext(domain="backend", cv=ParsedCv(skills=["Java"]))
    history = [Exchange(turn_no=1, slot="TARGET_ROLE", question="Bạn muốn ứng tuyển vị trí nào?",
                        answer="Backend developer")]
    question, fallback = enrichment.next_question(fake.client(), context, history)
    assert fallback and question.slot != "TARGET_ROLE"


def test_cv_parser_sanitizes_model_output():
    fake = FakeOpenAI()
    fake.reply('{"current_role": "Dev", "skills": ["Java", "Java", " "], "years_experience": 60, '
               '"projects": [{"name": "A"}, {"name": null}], "education": [], "summary": "x"}')
    cv, fallback = openai_parser.parse(fake.client(), "cv text")
    assert not fallback
    assert cv.skills == ["Java"] and cv.years_experience == 45 and [p.name for p in cv.projects] == ["A"]


def test_cv_parser_sends_canonical_skill_names_in_system_prompt():
    fake = FakeOpenAI()
    fake.reply('{"skills": ["Spark", "Kafka", "Airflow", "dbt"]}')
    text = "Built data pipelines using Apache Spark, Apache Kafka, Apache Airflow and dbt."
    cv, fallback = openai_parser.parse(fake.client(), text)

    assert not fallback
    assert cv.skills == ["Spark", "Kafka", "Airflow", "dbt"]
    system, user = json.loads(fake.requests[0].content)["messages"]
    names = system["content"].split("Tên kỹ năng chuẩn: ", 1)[1].split(".\n\n", 1)[0].split(", ")
    assert {"Spark", "Kafka", "Airflow"} <= set(names)
    assert text not in system["content"]
    assert json.loads(user["content"])["cv"] == text
