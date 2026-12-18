import asyncio
import json

from build_cases import HERE
import shadow_replay as shadow
from app import engines
from app.interview import engine


MODEL = "gpt-5.4-mini"


def interview():
    topics = [
        {"id": "first", "topic": "Cache", "question": "Khi nào bạn dùng cache?", "concepts": ["TTL"]},
        {"id": "second", "topic": "Cache", "question": "Dữ liệu cũ được xử lý thế nào?", "concepts": ["TTL"],
         "parentQuestionId": "first"},
    ]
    grade = {
        "engine": "OPENAI", "model": MODEL, "promptVersion": shadow.BASELINE, "fallbackUsed": False,
        "flags": [], "score": 9, "rubric": {key: 9 for key in ("technical", "depth", "communication", "mentoring")},
    }
    rows = [
        {"position": 0, "topic": "Cache", "transcript": "Đọc nhiều hơn ghi.", "evaluation": json.dumps(grade)},
        {"position": 1, "topic": "Cache", "transcript": "Xóa key sau khi ghi DB.", "evaluation": json.dumps(grade)},
    ]
    return {"domain": "backend", "skills": [], "years": 0, "index": 2, "plan": topics}, rows


def test_v7_replay_keeps_v3_and_combines_follow_up(monkeypatch):
    details, rows = interview()
    original = [row["evaluation"] for row in rows]
    requests = []

    class Client:
        model = MODEL

        def json(self, prompt, payload, schema, _example):
            requests.append((prompt, json.loads(payload.split("\n\n", 1)[1])["current_turn"]["answer"]))
            return schema(rubric={name: 5 for name in ("technical", "depth", "communication", "mentoring")},
                          feedback="Nêu cách xử lý dữ liệu cũ.")

    async def snapshot(days, limit):
        assert (days, limit) == (30, 10)
        return [(details, rows)]

    monkeypatch.setattr(shadow, "snapshot", snapshot)
    monkeypatch.setattr(shadow.config, "OPENAI_API_KEY", "test")
    monkeypatch.setattr(shadow.config, "OPENAI_TEXT_MODEL", MODEL)
    monkeypatch.setattr(engines, "select", lambda _preferred: "OPENAI")
    monkeypatch.setattr(engine, "get_client", lambda _task: Client())
    candidate = (HERE / "rubric-v7.txt").read_text().rstrip()

    result = asyncio.run(shadow.run(candidate, 30, 10))

    assert result["outcomes"] == [{"v3": "PASSED", "v7": "UNCLEAR", "count": 1}]
    assert result["mean_absolute_score_delta_out_of_5"] == 2
    assert len(requests) == 2 and all(prompt == candidate for prompt, _ in requests)
    assert "Đọc nhiều hơn ghi." in requests[1][1] and "Xóa key sau khi ghi DB." in requests[1][1]
    assert [row["evaluation"] for row in rows] == original
    assert shadow.digest(shadow.openai_engine.SYSTEM_PROMPT) == shadow.BASELINE_HASH


def test_previously_flagged_interview_does_not_make_model_calls(monkeypatch):
    details, rows = interview()
    grade = json.loads(rows[0]["evaluation"])
    grade["flags"] = ["PROMPT_INJECTION"]
    rows[0]["evaluation"] = json.dumps(grade)

    async def unexpected_call(*args, **kwargs):
        raise AssertionError("flagged answers must not be sent to OpenAI")

    monkeypatch.setattr(shadow.live_service, "_evaluate", unexpected_call)
    assert asyncio.run(shadow.replay(details, rows, MODEL)) == (None, "ineligible")
