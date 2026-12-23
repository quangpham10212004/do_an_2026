import asyncio
import json
from uuid import uuid4

import asyncpg
import httpx
import pytest

from app import config
from app.clients import profile
from app.llm import openai
from app.verification import live_voice
from tests.conftest import auth
from tests.test_openai import FakeOpenAI

ADMIN_ID = uuid4()
ADMIN = auth(ADMIN_ID, "ADMIN")
STRONG = ("Mình thiết kế REST API với resource là danh từ số nhiều, dùng status code 201 và 404 đúng nghĩa, có phân trang "
          "và version trong đường dẫn. Ví dụ trong dự án thực tế của công ty, đầu tiên mình định nghĩa idempotent key, "
          "sau đó đo benchmark giảm 40% thời gian phản hồi. Mình hướng dẫn junior bằng bài tập và code review.")
FOLLOW_UP = {"question": "Bạn chuyển các ứng dụng khách sang phiên bản API mới như thế nào?",
             "excerpt": "version trong đường dẫn"}


class FakeDomains:
    def __init__(self, mentor_id):
        self.mentor_id = mentor_id
        self.state = "PENDING"
        self.enrollment = str(uuid4())
        self.calls: list[dict] = []

    async def mentor_domains(self, mentor_id):
        return {"max": 3, "domains": [{"domain": "backend", "state": self.state}],
                "records": [{"domain": "backend", "id": self.enrollment}]}

    async def update_domain_verification(self, mentor_id, domain, body):
        self.calls.append(body)
        if body.get("state") == "VERIFIED":
            self.state = "VERIFIED"


@pytest.fixture
def live(db, fake_profile, fake_mentoring, monkeypatch):
    async def wipe():
        conn = await asyncpg.connect(config.AI_DB_URL)
        try:
            await conn.execute("TRUNCATE mentor_live_results, mentor_live_answers, mentor_live_interviews, "
                               "mentor_assessment_tracks RESTART IDENTITY CASCADE")
        finally:
            await conn.close()
    asyncio.run(wipe())
    mentor_id = uuid4()
    domains = FakeDomains(mentor_id)
    monkeypatch.setattr(profile, "mentor_domains", domains.mentor_domains)
    monkeypatch.setattr(profile, "update_domain_verification", domains.update_domain_verification)
    return mentor_id, domains


def headers(mentor_id):
    return auth(mentor_id, "MENTOR")


def begin(client, mentor_id):
    status = client.get("/api/ai/verification/status", headers=headers(mentor_id))
    assert status.status_code == 200, status.text
    body = status.json()
    track = body["tracks"][0]
    started = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                          json={"trackId": track["id"], "consent": True})
    assert started.status_code == 200, started.text
    return body, track, started.json()


def answer_all(client, mentor_id, interview, transcript, media=b"fake-webm-bytes"):
    current = interview
    while current["question"]:
        files = {"media": ("answer.webm", media, "video/webm")} if media else None
        res = client.post(f"/api/ai/verification/interviews/{current['id']}/answers", headers=headers(mentor_id),
                          data={"questionId": current["question"]["id"], "transcript": transcript,
                                "durationSeconds": "42"}, files=files)
        assert res.status_code == 200, res.text
        current = res.json()
    return current


def test_status_lists_the_domain_with_rules_and_ready_stage(client, live):
    mentor_id, _ = live
    body = client.get("/api/ai/verification/status", headers=headers(mentor_id)).json()
    assert [t["stage"] for t in body["tracks"]] == ["READY"]
    assert body["maxDomains"] == 3 and "mobile" in body["availableDomains"] and "backend" not in body["availableDomains"]
    assert body["rules"]["passScore"] == 3.5 and len(body["rules"]["topics"]) == 5


def test_start_requires_consent_and_resumes_the_open_interview(client, live):
    mentor_id, _ = live
    track = client.get("/api/ai/verification/status", headers=headers(mentor_id)).json()["tracks"][0]
    refused = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                          json={"trackId": track["id"], "consent": False})
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "VIDEO_CONSENT_REQUIRED"
    first = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                        json={"trackId": track["id"], "consent": True}).json()
    again = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                        json={"trackId": track["id"], "consent": True}).json()
    assert again["id"] == first["id"] and first["status"] == "IN_PROGRESS"
    assert first["question"]["topic"] == first["topics"][0] and first["turns"][0]["role"] == "ai"
    stage = client.get("/api/ai/verification/status", headers=headers(mentor_id)).json()["tracks"][0]
    assert stage["stage"] == "IN_PROGRESS" and stage["interviewId"] == first["id"] and stage["progressLabel"] == "Chủ đề 1/5"


def test_other_mentors_cannot_read_or_answer(client, live):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    stranger = headers(uuid4())
    assert client.get(f"/api/ai/verification/interviews/{interview['id']}", headers=stranger).status_code == 404
    wrong = client.post(f"/api/ai/verification/interviews/{interview['id']}/answers", headers=headers(mentor_id),
                        data={"questionId": str(uuid4()), "transcript": "x", "durationSeconds": "5"})
    assert wrong.status_code == 409 and wrong.json()["error"]["code"] == "QUESTION_MISMATCH"


def test_gpt_live_uses_the_owned_current_question_and_server_key(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    requests = []
    offer = "v=0\r\no=browser\r\n"
    answer = "v=0\r\no=openai\r\n"

    def upstream(request):
        requests.append(request)
        return httpx.Response(201, json={"session": {"id": "live_123"}, "transport": {"type": "webrtc", "sdp": answer}})

    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(live_voice, "TRANSPORT", httpx.MockTransport(upstream))
    grader = FakeOpenAI()
    grader.reply(json.dumps({"rubric": dict(technical=8, depth=7, communication=7, mentoring=5),
                             "feedback": "Ứng viên mô tả rõ ý nghĩa của HTTP 201.", "next": FOLLOW_UP}))
    grader.reply(json.dumps({"rubric": dict(technical=9, depth=9, communication=8, mentoring=7),
                             "feedback": "Ứng viên trình bày cách triển khai song song hai phiên bản API."}))
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())
    base = f"/api/ai/verification/interviews/{interview['id']}"
    voice_url = f"{base}/voice-session"
    body = {"questionId": interview["question"]["id"], "sdp": offer, "consentExternalAi": True}
    assert client.post(voice_url, headers=headers(uuid4()), json=body).status_code == 404
    assert client.post(voice_url, headers=headers(mentor_id), json=dict(body, consentExternalAi=False)).status_code == 400
    assert client.post(voice_url, headers=headers(mentor_id), json=dict(body, sdp="bad")).status_code == 400
    assert not requests

    response = client.post(voice_url, headers=headers(mentor_id), json=body)
    assert response.status_code == 200 and response.json() == {"answerSdp": answer}
    request, = requests
    assert request.url.path == "/v1/live/sessions"
    assert request.headers["Authorization"] == "Bearer sk-test"
    payload = json.loads(request.content)
    assert payload["transport"] == {"type": "webrtc", "sdp": offer}
    session = payload["session"]
    assert session["model"] == config.OPENAI_LIVE_MODEL
    assert session["audio"] == {"output": {"voice": config.OPENAI_LIVE_VOICE}}
    assert session["delegation"]["type"] == "client"
    assert interview["question"]["text"] in session["input"][0]["content"][0]["text"]
    assert "Không tự đặt câu hỏi đào sâu" in session["instructions"]
    assert "Khoảng im lặng không phải tín hiệu đã xong" in session["instructions"]
    assert "Cho em qua câu này" in session["instructions"]

    next_interview = client.post(f"{base}/answers", headers=headers(mentor_id),
                                 data={"questionId": body["questionId"], "transcript": STRONG}).json()
    grading_request, = grader.requests
    messages = json.loads(grading_request.content)["messages"]
    grading_context = json.loads(messages[1]["content"].split("\n\n", 1)[1])
    assert grading_context["current_turn"]["question"] == interview["question"]["text"]
    assert grading_context["current_turn"]["answer"] == STRONG
    assert grading_context["expected_concepts"]
    assert next_interview["turns"][-1]["text"].endswith(next_interview["question"]["text"])
    assert "HTTP 201" not in next_interview["turns"][-1]["text"]
    assert next_interview["question"]["parentQuestionId"] == body["questionId"]
    assert next_interview["question"]["text"] == FOLLOW_UP["question"]
    assert next_interview["topicIndex"] == 0
    assert client.get(base, headers=headers(mentor_id)).json()["question"] == next_interview["question"]
    assert client.post(f"{base}/answers", headers=headers(mentor_id),
                       data={"questionId": body["questionId"], "transcript": STRONG}).status_code == 409
    assert client.post(voice_url, headers=headers(mentor_id), json=body).status_code == 409
    assert len(requests) == 1
    resumed = client.post(voice_url, headers=headers(mentor_id), json=dict(body, questionId=next_interview["question"]["id"]))
    assert resumed.status_code == 200
    opening = json.loads(requests[-1].content)["session"]["input"][0]["content"][0]["text"]
    assert next_interview["question"]["text"] in opening and interview["question"]["text"] not in opening

    follow_up = "Triển khai song song hai phiên bản API và kiểm tra lưu lượng phiên bản cũ trước khi tắt."
    response = client.post(f"{base}/answers", headers=headers(mentor_id),
                           data={"questionId": next_interview["question"]["id"], "transcript": follow_up})
    assert response.status_code == 200 and response.json()["topicIndex"] == 1
    messages = json.loads(grader.requests[-1].content)["messages"]
    pair = json.loads(messages[-1]["content"].split("\n\n", 1)[1])["current_turn"]
    assert interview["question"]["text"] in pair["question"] and next_interview["question"]["text"] in pair["question"]
    assert STRONG in pair["answer"] and follow_up in pair["answer"]
    result = client.post(f"{base}/submit", headers=headers(mentor_id)).json()
    assert result["totalScore"] == 0.9  # Điểm của một chủ đề, gồm cả câu chính và câu đào sâu.


def test_openai_grading_failure_requires_review(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    grader = FakeOpenAI()
    grader.reply(status=503)
    grader.reply(status=503)
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())
    base = f"/api/ai/verification/interviews/{interview['id']}"
    res = client.post(f"{base}/answers", headers=headers(mentor_id),
                      data={"questionId": interview["question"]["id"], "transcript": STRONG})
    assert res.status_code == 200
    assert res.json()["topicIndex"] == 1 and res.json()["question"]["parentQuestionId"] is None
    result = client.post(f"{base}/submit", headers=headers(mentor_id)).json()
    assert result["outcome"] == "UNCLEAR" and result["decidedBy"] is None


def test_skips_move_topics_and_follow_ups_stay_within_budget(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    grader = FakeOpenAI()
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())
    base = f"/api/ai/verification/interviews/{interview['id']}"
    current = interview

    def respond(**fields):
        nonlocal current
        response = client.post(f"{base}/answers", headers=headers(mentor_id),
                               data={"questionId": current["question"]["id"], **fields})
        assert response.status_code == 200, response.text
        current = response.json()
        return current["question"]

    def grading_reply(next_question=None):
        grader.reply(json.dumps({"rubric": dict(technical=8, depth=8, communication=8, mentoring=8),
                                 "feedback": "Có ví dụ cụ thể.", "next": next_question}))

    assert respond(skipped="true")["topic"] == interview["topics"][1]
    assert respond(transcript="Mình chưa biết câu này.")["topic"] == interview["topics"][2]
    assert not grader.requests

    first_opening = current["question"]
    grading_reply(FOLLOW_UP)
    assert respond(transcript=STRONG)["parentQuestionId"] == first_opening["id"]
    assert respond(skipped="true")["topic"] == interview["topics"][3]
    assert len(grader.requests) == 1

    main = current["question"]
    second_follow_up = {"question": "Bạn đã đo thời gian phản hồi trong điều kiện nào?", "excerpt": "đo benchmark"}
    grading_reply(second_follow_up)
    assert respond(transcript=STRONG)["parentQuestionId"] == main["id"]
    second_adaptive_request = json.loads(grader.requests[-1].content)
    context = json.loads(second_adaptive_request["messages"][1]["content"].split("\n\n", 1)[1])
    assert context["covered_turns"] == [{"topic": first_opening["topic"], "question": first_opening["text"],
                                         "answer": STRONG}]
    grading_reply()
    last = respond(transcript="Mình chạy benchmark với dữ liệu giống môi trường thật.")
    assert last["topic"] == interview["topics"][4] and last["isLast"]
    grading_reply()
    assert respond(transcript=STRONG) is None
    schemas = [json.loads(r.content)["response_format"]["json_schema"]["name"] for r in grader.requests]
    assert schemas == ["AdaptiveGrade", "AdaptiveGrade", "Grade", "Grade"]
    result = client.post(f"{base}/submit", headers=headers(mentor_id)).json()
    assert result["totalScore"] == 2.4 and result["outcome"] == "FAILED"


def test_last_topic_can_get_a_follow_up_but_the_clock_takes_priority(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    grader = FakeOpenAI()
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())
    base = f"/api/ai/verification/interviews/{interview['id']}"
    owner = headers(mentor_id)
    current = interview
    for _ in interview["topics"][:-1]:
        current = client.post(f"{base}/answers", headers=owner,
                              data={"questionId": current["question"]["id"], "skipped": "true"}).json()
    last = current["question"]
    assert not last["isLast"]
    grader.reply(json.dumps({"rubric": dict(technical=8, depth=8, communication=8, mentoring=8),
                             "feedback": "Có ví dụ cụ thể.", "next": FOLLOW_UP}))
    current = client.post(f"{base}/answers", headers=owner,
                          data={"questionId": last["id"], "transcript": STRONG, "remainingSeconds": 61}).json()
    assert current["question"]["parentQuestionId"] == last["id"] and current["question"]["isLast"]
    assert current["remainingSeconds"] == 61
    assert client.post(f"{base}/heartbeat", headers=owner, json={"remainingSeconds": 0}).status_code == 204
    assert client.get(base, headers=owner).json()["question"] is None
    result = client.post(f"{base}/submit", headers=owner).json()
    assert result["totalScore"] == 0.8 and result["outcome"] == "FAILED"


def test_heartbeat_only_lowers_the_clock(client, live):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    url = f"/api/ai/verification/interviews/{interview['id']}"
    assert client.post(url + "/heartbeat", headers=headers(mentor_id), json={"remainingSeconds": 900}).status_code == 204
    assert client.get(url, headers=headers(mentor_id)).json()["remainingSeconds"] == 900
    client.post(url + "/heartbeat", headers=headers(mentor_id), json={"remainingSeconds": 5000})
    assert client.get(url, headers=headers(mentor_id)).json()["remainingSeconds"] == 900


def test_tab_away_events_are_admin_only_and_do_not_change_grading(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    owner = headers(mentor_id)
    base = f"/api/ai/verification/interviews/{interview['id']}"
    question = interview["question"]
    event = {"id": str(uuid4()), "questionId": question["id"], "answerOffsetMs": 2500}
    assert client.post(base + "/tab-away", headers=headers(uuid4()), json=event).status_code == 404
    assert client.post(base + "/tab-away", headers=owner, json=dict(event, questionId=str(uuid4()))).status_code == 409

    assert client.post(base + "/tab-away", headers=owner, json=event).status_code == 204
    # The request from returning to the tab can arrive before the request from hiding it.
    second = dict(event, id=str(uuid4()), answerOffsetMs=6000)
    assert client.post(base + "/tab-away", headers=owner, json=dict(second, durationMs=1750)).status_code == 204
    assert client.post(base + "/tab-away", headers=owner, json=second).status_code == 204
    assert "tabAwayEvents" not in client.get(base, headers=owner).json()

    grader = FakeOpenAI()
    for _ in interview["topics"]:
        grader.reply(json.dumps({"rubric": dict(technical=8, depth=8, communication=8, mentoring=8),
                                 "feedback": "Có ví dụ cụ thể.", "next": None}))
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())
    answer_all(client, mentor_id, interview, STRONG, media=None)
    result = client.post(base + "/submit", headers=owner).json()
    assert (result["outcome"], result["totalScore"]) == ("PASSED", 4.0)
    assert "tabAwayEvents" not in result
    context_url = f"/api/ai/verification/results/{result['id']}/context"
    assert client.put(context_url, headers=owner, json={"text": "Giải thích"}).status_code == 409

    # A return can finish an existing event even if the final answer was submitted meanwhile.
    assert client.post(base + "/tab-away", headers=owner, json=dict(event, durationMs=3200)).status_code == 204
    detail_url = f"/api/ai/admin/verification/{result['id']}"
    assert client.get(detail_url, headers=owner).status_code == 403
    detail = client.get(detail_url, headers=ADMIN).json()
    assert detail["answers"][0]["questionId"] == question["id"]
    events = {item["id"]: item for item in detail["tabAwayEvents"]}
    assert len(events) == 2
    assert events[event["id"]]["durationMs"] == 3200 and events[second["id"]]["durationMs"] == 1750
    assert events[event["id"]]["questionId"] == question["id"]


def test_long_response_pauses_are_admin_only_and_do_not_change_grading(client, live, monkeypatch):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    owner = headers(mentor_id)
    base = f"/api/ai/verification/interviews/{interview['id']}"
    pauses = [{"durationMs": 35_000, "question": "Riêng thông tin tham khảo dành cho quản trị viên?"}]
    grader = FakeOpenAI()
    question_count = len(interview["topics"])
    for _ in range(question_count):
        grader.reply(json.dumps({"rubric": dict(technical=8, depth=8, communication=8, mentoring=8),
                                 "feedback": "Có ví dụ cụ thể.", "next": None}))
    monkeypatch.setattr(openai, "_client_for", lambda *args: grader.client())

    for telemetry in (json.dumps(pauses), "[invalid", json.dumps([dict(pauses[0], durationMs=29_999)])):
        response = client.post(base + "/answers", headers=owner, data={
            "questionId": interview["question"]["id"], "transcript": STRONG, "responsePauses": telemetry,
        }, files={"media": ("answer.webm", b"fake", "video/webm")})
        assert response.status_code == 200, response.text
        assert "responsePauses" not in response.text
        interview = response.json()

    answer_all(client, mentor_id, interview, STRONG, media=None)
    assert len(grader.requests) == question_count
    assert all("responsePauses" not in req.content.decode() and "35000" not in req.content.decode()
               for req in grader.requests)
    result = client.post(base + "/submit", headers=owner).json()
    assert (result["outcome"], result["totalScore"]) == ("PASSED", 4.0)
    assert "responsePauses" not in result
    detail_url = f"/api/ai/admin/verification/{result['id']}"
    assert client.get(detail_url, headers=owner).status_code == 403
    detail = client.get(detail_url, headers=ADMIN).json()
    assert [answer["responsePauses"] for answer in detail["answers"]] == [pauses] + [[]] * (question_count - 1)


def test_unreadable_answers_go_to_admin_who_approves(client, live):
    mentor_id, domains = live
    _, track, interview = begin(client, mentor_id)
    finished = answer_all(client, mentor_id, interview, "")
    assert finished["question"] is None and finished["turns"][-1]["role"] == "ai"
    result = client.post(f"/api/ai/verification/interviews/{interview['id']}/submit", headers=headers(mentor_id))
    assert result.status_code == 200, result.text
    result = result.json()
    assert result["outcome"] == "UNCLEAR" and result["decidedBy"] is None and result["totalScore"] == 0
    assert client.post(f"/api/ai/verification/interviews/{interview['id']}/submit",
                       headers=headers(mentor_id)).json()["id"] == result["id"]  # nộp lại không tạo kết quả mới
    assert domains.calls[-1] == {"state": "PENDING", "stage": "ADMIN", "testScore": 0.0, **{
        k: v for k, v in domains.calls[-1].items() if k == "profileDomainId"}}
    blocked = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                          json={"trackId": track["id"], "consent": True})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "INTERVIEW_PENDING_REVIEW"

    queue = client.get("/api/ai/admin/verification/queue?filter=UNCLEAR", headers=ADMIN).json()
    assert queue["stats"]["unclear"] == 1 and queue["counts"] == {"UNCLEAR": 1, "DECIDED": 0}
    item = queue["items"][0]
    assert item["id"] == result["id"] and item["status"] == "UNCLEAR" and item["recommendation"] == "REVIEW"

    detail = client.get(f"/api/ai/admin/verification/{item['id']}", headers=ADMIN).json()
    assert len(detail["answers"]) == len(interview["topics"])
    assert all(answer["parentQuestionId"] is None for answer in detail["answers"])
    assert detail["attempt"] == "Lần 1" and detail["decision"] is None
    video = detail["answers"][0]["videoUrl"]
    assert video and "token=" in video
    streamed = client.get(video, headers={"Range": "bytes=0-3"})
    assert streamed.status_code == 206 and streamed.content == b"fake"
    assert client.get(video.split("?")[0] + "?token=bad").status_code == 401

    no_video = client.post(f"/api/ai/admin/verification/{item['id']}/decision", headers=ADMIN,
                           json={"decision": "APPROVE", "note": "", "reviewedVideo": False})
    assert no_video.status_code == 422
    short = client.post(f"/api/ai/admin/verification/{item['id']}/decision", headers=ADMIN,
                        json={"decision": "REJECT", "note": "ngắn", "reviewedVideo": True})
    assert short.status_code == 422
    approved = client.post(f"/api/ai/admin/verification/{item['id']}/decision", headers=ADMIN,
                           json={"decision": "APPROVE", "note": "Đã nghe video, đạt.", "reviewedVideo": True})
    assert approved.status_code == 204
    assert client.post(f"/api/ai/admin/verification/{item['id']}/decision", headers=ADMIN,
                       json={"decision": "APPROVE", "note": "", "reviewedVideo": True}).status_code == 204
    assert client.post(f"/api/ai/admin/verification/{item['id']}/decision", headers=ADMIN,
                       json={"decision": "REJECT", "note": "Đổi ý sau khi quyết định", "reviewedVideo": True}
                       ).status_code == 409

    assert domains.calls[-1]["state"] == "VERIFIED"
    final = client.get(f"/api/ai/verification/results/{result['id']}", headers=headers(mentor_id)).json()
    assert final["outcome"] == "PASSED" and final["decidedBy"] == "ADMIN" and final["adminNote"] == "Đã nghe video, đạt."
    status = client.get("/api/ai/verification/status", headers=headers(mentor_id)).json()["tracks"][0]
    assert status["stage"] == "PASSED" and status["resultId"] == result["id"]
    history = client.get("/api/ai/verification/history", headers=headers(mentor_id)).json()
    assert [(h["outcome"], h["domain"]) for h in history] == [("PASSED", "backend")]
    decided = client.get("/api/ai/admin/verification/queue?filter=DECIDED", headers=ADMIN).json()
    assert decided["stats"]["approvedThisMonth"] == 1 and decided["items"][0]["status"] == "APPROVED"


def test_mentor_context_updates_the_pending_case_and_must_be_seen_before_decision(client, live):
    mentor_id, _ = live
    _, _, interview = begin(client, mentor_id)
    base = f"/api/ai/verification/interviews/{interview['id']}"
    owner = headers(mentor_id)
    answer = client.post(f"{base}/answers", headers=owner,
                         data={"questionId": interview["question"]["id"]})
    assert answer.status_code == 200
    result = client.post(f"{base}/submit", headers=owner).json()
    assert result["outcome"] == "UNCLEAR"  # Bản chép lời bị thiếu nên cần xem xét.
    result_url = f"/api/ai/verification/results/{result['id']}"
    context_url = f"{result_url}/context"
    admin_url = f"/api/ai/admin/verification/{result['id']}"
    context = {"text": "  Tôi bị gián đoạn khi mạng mất kết nối.\nSau đó tôi vào lại phòng.  "}

    assert client.put(context_url, headers=headers(uuid4()), json=context).status_code == 404
    assert client.put(context_url, headers=ADMIN, json=context).status_code == 403
    for invalid in ("   ", "x" * 2001, "\x00"):
        response = client.put(context_url, headers=owner, json={"text": invalid})
        assert response.status_code == 400 and response.json()["error"]["code"] == "VALIDATION_ERROR"

    saved = client.put(context_url, headers=owner, json=context)
    assert saved.status_code == 200
    first = saved.json()
    assert first["text"] == context["text"].strip()
    assert client.put(context_url, headers=owner, json=context).json() == first
    assert client.get(result_url, headers=owner).json()["mentorContext"] == first
    assert client.get(admin_url, headers=ADMIN).json()["mentorContext"] == first

    revised = client.put(context_url, headers=owner, json={"text": "Kết nối lại sau khoảng 20 giây."}).json()
    assert revised["updatedAt"] != first["updatedAt"]
    same_result = client.get(result_url, headers=owner).json()
    assert same_result == dict(result, mentorContext=revised)
    queue = client.get("/api/ai/admin/verification/queue?filter=UNCLEAR", headers=ADMIN).json()
    assert [item["id"] for item in queue["items"]] == [result["id"]]

    decision = {"decision": "APPROVE", "mentorContextUpdatedAt": first["updatedAt"]}
    outdated = client.post(f"{admin_url}/decision", headers=ADMIN, json=decision)
    assert outdated.status_code == 409 and outdated.json()["error"]["code"] == "MENTOR_CONTEXT_UPDATED"
    detail = client.get(admin_url, headers=ADMIN).json()
    assert detail["mentorContext"] == revised
    decision["mentorContextUpdatedAt"] = detail["mentorContext"]["updatedAt"]
    assert client.post(f"{admin_url}/decision", headers=ADMIN, json=decision).status_code == 204
    final = client.get(result_url, headers=owner).json()
    assert final["outcome"] == "PASSED" and final["mentorContext"] == revised
    closed = client.put(context_url, headers=owner, json=context)
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "RESULT_NOT_PENDING_REVIEW"


def test_admin_rejection_sets_retry_date_and_blocks_restart(client, live):
    mentor_id, domains = live
    _, track, interview = begin(client, mentor_id)
    answer_all(client, mentor_id, interview, "", media=None)
    result = client.post(f"/api/ai/verification/interviews/{interview['id']}/submit", headers=headers(mentor_id)).json()
    detail = client.get(f"/api/ai/admin/verification/{result['id']}", headers=ADMIN).json()
    assert all(a["videoUrl"] is None for a in detail["answers"])
    rejected = client.post(f"/api/ai/admin/verification/{result['id']}/decision", headers=ADMIN,
                           json={"decision": "REJECT", "note": "Thiếu ví dụ thực tế ở mọi chủ đề.", "reviewedVideo": False})
    assert rejected.status_code == 204
    final = client.get(f"/api/ai/verification/results/{result['id']}", headers=headers(mentor_id)).json()
    assert final["outcome"] == "FAILED" and final["retryAt"] and final["improvements"]
    assert domains.calls[-1]["state"] == "REJECTED"
    again = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                        json={"trackId": track["id"], "consent": True})
    assert again.status_code == 409 and again.json()["error"]["code"] == "INTERVIEW_COOLDOWN"
    assert again.json()["error"]["retryAt"] == final["retryAt"]


def test_a_good_spoken_interview_can_pass_without_an_admin(client, live):
    mentor_id, domains = live
    _, _, interview = begin(client, mentor_id)
    answer_all(client, mentor_id, interview, STRONG, media=None)
    result = client.post(f"/api/ai/verification/interviews/{interview['id']}/submit", headers=headers(mentor_id)).json()
    assert result["outcome"] in {"PASSED", "UNCLEAR"} and result["totalScore"] > 2.5
    if result["outcome"] == "PASSED":
        assert result["decidedBy"] == "AI" and domains.calls[-1]["state"] == "VERIFIED"
    assert {c["key"] for c in result["criteria"]} == {"knowledge", "depth", "communication", "mentoring"}


def test_expired_interview_is_closed_and_listed_as_incomplete(client, live):
    mentor_id, _ = live
    _, track, interview = begin(client, mentor_id)

    async def age():
        conn = await asyncpg.connect(config.AI_DB_URL)
        try:
            await conn.execute("UPDATE mentor_live_interviews SET resume_deadline=now()-interval '1 minute'")
        finally:
            await conn.close()
    asyncio.run(age())
    expired = client.get(f"/api/ai/verification/interviews/{interview['id']}", headers=headers(mentor_id)).json()
    assert expired["status"] == "EXPIRED" and expired["question"] is None
    stage = client.get("/api/ai/verification/status", headers=headers(mentor_id)).json()["tracks"][0]
    assert stage["stage"] == "EXPIRED"
    history = client.get("/api/ai/verification/history", headers=headers(mentor_id)).json()
    assert [h["outcome"] for h in history] == ["INCOMPLETE"] and history[0]["totalScore"] is None
    restart = client.post("/api/ai/verification/interviews", headers=headers(mentor_id),
                          json={"trackId": track["id"], "consent": True})
    assert restart.status_code == 200 and restart.json()["id"] != interview["id"]


def test_mentors_and_admins_are_separated(client, live):
    mentor_id, _ = live
    assert client.get("/api/ai/admin/verification/queue", headers=headers(mentor_id)).status_code == 403
    assert client.get("/api/ai/verification/status", headers=ADMIN).status_code == 403
