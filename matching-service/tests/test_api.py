import time
from datetime import datetime, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import feedback_service, index_service, match_filters, matching_pipeline

MENTEE_ID = "7d4f5a3e-8a8f-4a57-9a0e-2a1d9d1f0c11"
OTHER_ID = "1b2c3d4e-0000-4000-8000-000000000001"
INDEXED_AT = datetime(2026, 9, 21, 10, 0, tzinfo=timezone.utc)


def token(sub: str, role: str, typ: str = "access") -> str:
    payload = {"sub": sub, "role": role, "typ": typ, "exp": int(time.time()) + 600}
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_pipeline(monkeypatch):
    calls = []

    async def fake_match(mentee_id: str, limit: int = 10, requested=None, use_profile_defaults=True, exclude_ids=None,
                         include_over_budget=True, intent=None, domain=None):
        calls.append({"limit": limit, "requested": requested, "use_profile_defaults": use_profile_defaults,
                      "include_over_budget": include_over_budget, "intent": intent, "domain": domain})
        if domain == "mobile":
            raise matching_pipeline.DomainNotInProfileError("mobile", ["backend", "devops"])
        if mentee_id == OTHER_ID:
            return None
        filters = match_filters.resolve(requested or {}, {"budget_max_per_hour": 150000}, use_profile_defaults)
        return {
            "mentors": [{
                "mentor_id": "mentor-1", "display_name": "Anh Mentor", "domain": "backend",
                "skills": ["Java"], "similarity_score": 0.8, "final_score": 0.82, "rating": 4.0,
                "rating_count": 2, "years_experience": 6, "hourly_rate": 200000,
                "matched_skills": ["Java"], "reasons": ["Trùng kỹ năng: Java"],
                "over_budget": True, "over_budget_by": 50000.0,
            }],
            "filters": filters,
            "excluded_by": {name: 12 for name in sorted(filters.active())},
            "stats": {"considered": 20, "excluded": {"notVerified": 4}, "eligible": 3, "over_budget": 1, "k": 50,
                      "retrieved": 3, "returned": 1,
                      "stages": {
                          "filter": {"ms": 1.5, "considered": 20, "excluded": {"notVerified": 4}, "eligible": 3},
                          "retrieve": {"ms": 2.0, "model": "m", "dim": 384, "k": 50, "retrieved": 3,
                                       "nearest": [{"display_name": "Anh Mentor", "similarity": 0.8}]},
                          "rerank": {"ms": 3.0, "weights": {"similarity": 0.6},
                                     "top": [{"display_name": "Anh Mentor", "final_score": 0.82,
                                              "score_parts": {"similarity": 0.48}}]},
                          "explain": {"ms": 0.2, "reasons": 1},
                      }},
        }

    monkeypatch.setattr(matching_pipeline, "match_mentors_for_mentee", fake_match)

    async def fake_log(mentee_id, mentors, filters, weights):
        return "0f0f0f0f-0000-4000-8000-000000000abc"

    monkeypatch.setattr(feedback_service, "log_impressions", fake_log)
    return calls


def test_health(client):
    assert client.get("/health").json()["status"] == "UP"


def test_matching_requires_authentication(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_matching_rejects_refresh_or_forged_tokens(client, fake_pipeline):
    forged = jwt.encode({"sub": MENTEE_ID, "role": "MENTEE", "typ": "access"}, "wrong-secret-wrong-secret-wrong-secret", algorithm="HS256")
    for t in (forged, token(MENTEE_ID, "MENTEE", typ="refresh")):
        res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}", headers={"Authorization": f"Bearer {t}"})
        assert res.status_code == 401


def test_mentee_cannot_query_other_mentee(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={OTHER_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 403


def test_matching_returns_camel_case_contract(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&limit=5",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 200
    body = res.json()
    assert body["menteeId"] == MENTEE_ID
    m = body["mentors"][0]
    assert {"mentorId", "displayName", "similarityScore", "finalScore", "yearsExperience", "reasons", "matchedSkills"} <= m.keys()
    assert body["pipeline"]["excluded"] == {"notVerified": 4}
    # US-35 — trọng số hybrid re-rank chọn bằng scripts/eval/matching/optimize.py
    assert body["pipeline"]["weights"] == {"similarity": 0.6, "skillMatch": 0.225, "rating": 0.075, "experience": 0.025,
                                           "scheduleFit": 0.025, "responsiveness": 0.05}
    # US-36 — danh sách được ghi nhật ký, impressionId trả về cho phản hồi "Không phù hợp"
    assert body["impressionId"] == "0f0f0f0f-0000-4000-8000-000000000abc"
    assert {"scheduleFit", "skillMatch", "responsiveness", "newMentor", "scoreParts"} <= m.keys()


def test_matching_echoes_effective_filters_and_excluded_by(client, fake_pipeline):
    """US-17/18 — thiếu param thì lấy sở thích hồ sơ; response trả lại bộ lọc hiệu lực + excludedBy."""
    headers = {"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"}
    body = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}", headers=headers).json()
    assert body["filters"]["maxRate"] == 150000
    assert body["filters"]["fromProfileDefaults"] == ["maxRate"]
    assert body["excludedBy"] == {"maxRate": 12}
    assert body["pipeline"]["eligible"] == 3 and body["pipeline"]["considered"] == 20

    url = (f"/api/matching/mentors?menteeId={MENTEE_ID}&maxRate=500000&days=1,3&days=5&timeOfDay=EVENING"
           f"&language=en&sessionType=CODE_REVIEW&minRating=4&useProfileDefaults=false&limit=5")
    body = client.get(url, headers=headers).json()
    assert {k: v for k, v in fake_pipeline[-1].items() if k not in ("intent", "domain")} == {
        "limit": 5,
        "use_profile_defaults": False,
        "include_over_budget": True,
        "requested": {"maxRate": 500000, "days": [1, 3, 5], "timeOfDay": "EVENING", "language": ["en"],
                      "sessionType": "CODE_REVIEW", "minRating": 4},
    }
    assert body["filters"] == {"maxRate": 500000, "days": [1, 3, 5], "timeOfDay": "EVENING", "language": ["en"],
                               "sessionType": "CODE_REVIEW", "minRating": 4,
                               "fromProfileDefaults": []}


def test_matching_without_filter_params_passes_none(client, fake_pipeline):
    client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
               headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert fake_pipeline[-1]["use_profile_defaults"] is True
    assert set(fake_pipeline[-1]["requested"].values()) == {None}


def test_matching_exposes_pipeline_stages_in_camel_case(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    stages = res.json()["pipeline"]["stages"]
    assert stages["retrieve"]["dim"] == 384 and stages["retrieve"]["nearest"][0]["displayName"] == "Anh Mentor"
    assert stages["rerank"]["top"][0]["scoreParts"] == {"similarity": 0.48}
    assert stages["filter"]["eligible"] == 3 and stages["explain"]["reasons"] == 1


def test_switch_intent_requires_target_domain(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&intent=SWITCH",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 400


def test_switch_intent_reaches_pipeline_and_is_echoed(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&intent=SWITCH&targetDomain=Data&goalText=học ML",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 200
    sent = fake_pipeline[-1]["intent"]
    assert sent.is_switch and sent.target_domain == "data" and sent.goal_text == "học ML"
    body = res.json()
    assert body["intent"] == {"mode": "SWITCH", "targetDomain": "data", "goalText": "học ML"}
    assert body["pipeline"]["weights"]["transition"] > 0


def test_goal_text_reaches_pipeline_for_primary_domain(client, fake_pipeline):
    """Ô "Bạn muốn học gì lúc này?" không chọn lĩnh vực phụ: câu nhập vẫn tới pipeline (trước đây bị bỏ)."""
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&goalText=luyện phỏng vấn Java",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 200
    sent = fake_pipeline[-1]["intent"]
    assert not sent.is_switch and sent.goal_text == "luyện phỏng vấn Java" and sent.custom_query
    assert fake_pipeline[-1]["domain"] is None


def test_domain_param_is_passed_to_pipeline(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&domain=DevOps",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 200
    assert fake_pipeline[-1]["domain"] == "devops"
    assert fake_pipeline[-1]["intent"].target_domain == "devops"


def test_domain_outside_profile_is_rejected_with_available_domains(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&domain=mobile",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 400
    body = res.json()["error"]
    assert body["code"] == "DOMAIN_NOT_IN_PROFILE" and body["availableDomains"] == ["backend", "devops"]


def test_no_domain_means_primary_domain(client, fake_pipeline):
    client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
               headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert fake_pipeline[-1]["domain"] is None and not fake_pipeline[-1]["intent"].is_switch


def test_default_intent_is_current(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert not fake_pipeline[-1]["intent"].is_switch
    assert res.json()["intent"]["mode"] == "CURRENT" and "transition" not in res.json()["pipeline"]["weights"]


def test_matching_reports_took_ms(client, fake_pipeline):
    """M4 (NFR-1) — pipeline.tookMs là số không âm, đo đúng phần việc của pipeline + ghi impression."""
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    took_ms = res.json()["pipeline"]["tookMs"]
    assert isinstance(took_ms, (int, float)) and took_ms >= 0.0


def test_matching_rejects_invalid_filter_values(client, fake_pipeline):
    headers = {"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"}
    for query in ("days=0", "days=8", "days=abc", "timeOfDay=NIGHT", "language=fr", "sessionType=PAIRING",
                  "minRating=6", "maxRate=-1"):
        res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&{query}", headers=headers)
        assert res.status_code == 400, query
        assert res.json()["error"]["code"] in ("BAD_REQUEST", "VALIDATION_ERROR"), query


def test_matching_404_when_profile_incomplete(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={OTHER_ID}",
                     headers={"Authorization": f"Bearer {token(OTHER_ID, 'MENTEE')}"})
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "MENTEE_PROFILE_INCOMPLETE"


def test_admin_can_query_any_mentee(client, fake_pipeline):
    res = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(OTHER_ID, 'ADMIN')}"})
    assert res.status_code == 200


@pytest.fixture
def fake_index(monkeypatch):
    """Thay các hàm chạm DB của index_service — router test không cần database thật."""
    calls = []

    async def fake_reindex(user_id, role=None, force=False):
        calls.append((user_id, role, force))
        if user_id == OTHER_ID:
            return index_service.IndexResult(user_id, None, index_service.NOT_FOUND)
        return index_service.IndexResult(user_id, role or "MENTEE", index_service.UPDATED, INDEXED_AT)

    async def fake_status(user_id, role=None):
        return index_service.IndexResult(user_id, "MENTEE", index_service.UPDATED, INDEXED_AT)

    async def fake_rebuild(force):
        return {"mentors": 3, "mentees": 2, "pending": 0}

    monkeypatch.setattr(index_service, "reindex", fake_reindex)
    monkeypatch.setattr(index_service, "status", fake_status)
    monkeypatch.setattr(index_service, "rebuild_all", fake_rebuild)
    return calls


def test_reindex_requires_internal_token(client, fake_index):
    assert client.post("/internal/embeddings/reindex", json={"userId": MENTEE_ID}).status_code == 403
    res = client.post("/internal/embeddings/reindex", json={"userId": MENTEE_ID, "role": "MENTEE"},
                      headers={"X-Internal-Token": config.INTERNAL_API_KEY})
    assert res.status_code == 200
    assert res.json()["status"] == "UPDATED"
    assert res.json()["userId"] == MENTEE_ID
    assert fake_index == [(MENTEE_ID, "MENTEE", False)]


def test_reindex_rejects_malformed_user_id(client, fake_index):
    res = client.post("/internal/embeddings/reindex", json={"userId": "not-a-uuid"},
                      headers={"X-Internal-Token": config.INTERNAL_API_KEY})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "BAD_REQUEST"


def test_reindex_404_when_profile_missing(client, fake_index):
    res = client.post("/internal/embeddings/reindex", json={"userId": OTHER_ID},
                      headers={"X-Internal-Token": config.INTERNAL_API_KEY})
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "PROFILE_NOT_FOUND"


def test_index_status_is_restricted_to_owner_or_admin(client, fake_index):
    assert client.get(f"/api/matching/index-status?userId={MENTEE_ID}").status_code == 401
    res = client.get(f"/api/matching/index-status?userId={OTHER_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 403
    res = client.get(f"/api/matching/index-status?userId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 200
    assert res.json()["status"] == "UPDATED"
    assert res.json()["indexedAt"].startswith("2026-09-21")
    res = client.get(f"/api/matching/index-status?userId={MENTEE_ID}",
                     headers={"Authorization": f"Bearer {token(OTHER_ID, 'ADMIN')}"})
    assert res.status_code == 200


def test_rebuild_is_admin_only(client, fake_index):
    url = "/api/matching/admin/embeddings/rebuild?force=true"
    assert client.post(url, headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"}).status_code == 403
    res = client.post(url, headers={"Authorization": f"Bearer {token(OTHER_ID, 'ADMIN')}"})
    assert res.status_code == 200
    assert res.json() == {"mentors": 3, "mentees": 2, "pending": 0}


def test_dev_secret_fallbacks_are_flagged(monkeypatch):
    """B.11 — khởi động với khoá dev mặc định phải log WARNING; đặt khoá thật thì im lặng."""
    monkeypatch.setattr(config, "JWT_SECRET", config._DEV_JWT_SECRET)
    monkeypatch.setattr(config, "INTERNAL_API_KEY", config._DEV_INTERNAL_API_KEY)
    assert len(config.dev_secret_warnings()) == 2
    monkeypatch.setattr(config, "JWT_SECRET", "x" * 64)
    monkeypatch.setattr(config, "INTERNAL_API_KEY", "khoa-noi-bo-that")
    assert config.dev_secret_warnings() == []


def test_prod_mode_rejects_dev_secrets(monkeypatch):
    """NFR-9 — APP_ENV=prod: khởi động thất bại nếu còn khoá dev mặc định."""
    monkeypatch.setattr(config, "APP_ENV", "prod")
    monkeypatch.setattr(config, "JWT_SECRET", config._DEV_JWT_SECRET)
    monkeypatch.setattr(config, "INTERNAL_API_KEY", "khoa-noi-bo-that")
    assert config.prod_secret_errors() == ["JWT_SECRET"]
    with pytest.raises(RuntimeError, match="NFR-9"):
        with TestClient(app):
            pass
    monkeypatch.setattr(config, "JWT_SECRET", "x" * 64)
    monkeypatch.setattr(config, "INTERNAL_API_KEY", config._DEV_INTERNAL_API_KEY)
    assert config.prod_secret_errors() == ["INTERNAL_API_KEY"]
    monkeypatch.setattr(config, "INTERNAL_API_KEY", "khoa-noi-bo-that")
    assert config.prod_secret_errors() == []
    # Ngoài prod chỉ cảnh báo, không chặn.
    monkeypatch.setattr(config, "APP_ENV", "dev")
    monkeypatch.setattr(config, "JWT_SECRET", config._DEV_JWT_SECRET)
    assert config.prod_secret_errors() == []


def test_weight_errors_default_sums_to_one():
    """G2 — trọng số mặc định (0.6/0.15/0.1/0.1/0.05) phải cộng đúng 1,00."""
    assert config.weight_errors() == []


def test_weight_errors_rejects_wrong_total(monkeypatch):
    """G2 — tổng MATCH_WEIGHT_* lệch 1,00 thì bị báo lỗi, dù không ở prod."""
    monkeypatch.setattr(config, "MATCH_WEIGHT_SIMILARITY", 0.7)  # 0.6 → 0.7: tổng thành 1.1
    problems = config.weight_errors()
    assert any("MATCH_WEIGHT_SIMILARITY=0.7" in p for p in problems)
    assert any("MATCH_WEIGHT_SKILL=0.225" in p for p in problems)
    totals = [float(p.split("=", 1)[1]) for p in problems if p.startswith("tổng=")]
    assert totals == [pytest.approx(1.1)]


def test_weight_errors_blocks_startup(monkeypatch):
    """G2 — khởi động (lifespan) thất bại khi tổng trọng số sai, trước cả khi kiểm tra khoá dev."""
    monkeypatch.setattr(config, "MATCH_WEIGHT_SIMILARITY", 0.7)
    with pytest.raises(RuntimeError, match="G2"):
        with TestClient(app):
            pass


@pytest.fixture
def fake_similar(monkeypatch):
    calls = []

    async def fake(mentee_id, exclude_mentor_id, limit=3):
        calls.append((mentee_id, exclude_mentor_id, limit))
        return [{"mentor_id": "11111111-1111-4111-8111-111111111111", "display_name": "Chị Mentor", "final_score": 0.81}]

    monkeypatch.setattr(matching_pipeline, "similar_mentors", fake)
    return calls


def test_similar_mentors_is_internal_only(client, fake_similar):
    url = f"/internal/matching/similar-mentors?menteeId={MENTEE_ID}&excludeMentorId={OTHER_ID}"
    assert client.get(url).status_code == 403
    res = client.get(url, headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 403  # JWT của người dùng không thay được X-Internal-Token
    res = client.get(url, headers={"X-Internal-Token": config.INTERNAL_API_KEY})
    assert res.status_code == 200
    assert res.json() == {"mentors": [{"mentorId": "11111111-1111-4111-8111-111111111111",
                                       "fullName": "Chị Mentor", "score": 0.81}]}
    assert fake_similar == [(MENTEE_ID, OTHER_ID, 3)]


def test_similar_mentors_validates_params(client, fake_similar):
    headers = {"X-Internal-Token": config.INTERNAL_API_KEY}
    base = "/internal/matching/similar-mentors"
    res = client.get(f"{base}?menteeId=x&excludeMentorId={OTHER_ID}", headers=headers)
    assert res.status_code == 400 and res.json()["error"]["code"] == "BAD_REQUEST"
    assert client.get(f"{base}?menteeId={MENTEE_ID}&excludeMentorId=x", headers=headers).status_code == 400
    assert client.get(f"{base}?menteeId={MENTEE_ID}", headers=headers).status_code == 400
    for limit in (0, 11):
        assert client.get(f"{base}?menteeId={MENTEE_ID}&excludeMentorId={OTHER_ID}&limit={limit}",
                          headers=headers).status_code == 400
    client.get(f"{base}?menteeId={MENTEE_ID}&excludeMentorId={OTHER_ID}&limit=5", headers=headers)
    assert fake_similar[-1] == (MENTEE_ID, OTHER_ID, 5)


# ---------------------------------------------------------------- US-36 — "Không phù hợp"

MENTOR_ID = "5e6f7a8b-0000-4000-8000-000000000009"


@pytest.fixture
def fake_feedback(monkeypatch):
    calls = []

    async def fake_hide(mentee_id, mentor_id, reason, note, impression_id, now=None):
        calls.append((mentee_id, mentor_id, reason, note, impression_id))
        return {"id": "11111111-0000-4000-8000-000000000001", "mentor_id": mentor_id, "reason": reason, "note": note,
                "rank": 2, "created_at": INDEXED_AT, "hidden_until": INDEXED_AT}

    async def fake_unhide(mentee_id, mentor_id, now=None):
        return 1 if mentor_id == MENTOR_ID else 0

    monkeypatch.setattr(feedback_service, "hide", fake_hide)
    monkeypatch.setattr(feedback_service, "unhide", fake_unhide)
    return calls


def test_not_relevant_hides_mentor_for_own_mentee_only(client, fake_feedback):
    body = {"menteeId": MENTEE_ID, "mentorId": MENTOR_ID, "reason": "TOO_EXPENSIVE", "note": "  Ngoài ngân sách  "}
    res = client.post("/api/matching/feedback", json=body, headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 201
    assert res.json()["reason"] == "TOO_EXPENSIVE" and res.json()["rank"] == 2
    assert fake_feedback == [(MENTEE_ID, MENTOR_ID, "TOO_EXPENSIVE", "Ngoài ngân sách", None)]
    other = client.post("/api/matching/feedback", json={**body, "menteeId": OTHER_ID},
                        headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert other.status_code == 403


def test_not_relevant_validates_reason(client, fake_feedback):
    res = client.post("/api/matching/feedback", json={"menteeId": MENTEE_ID, "mentorId": MENTOR_ID, "reason": "BORING"},
                      headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code in (400, 422)


def test_unhide_404_when_not_hidden(client, fake_feedback):
    h = {"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"}
    assert client.delete(f"/api/matching/feedback/{MENTOR_ID}?menteeId={MENTEE_ID}", headers=h).status_code == 204
    assert client.delete(f"/api/matching/feedback/{OTHER_ID}?menteeId={MENTEE_ID}", headers=h).status_code == 404


def test_evaluation_stats_admin_only(client, monkeypatch):
    async def fake_stats(days, max_rank=10):
        return {"days": days, "resultLists": 3, "byRank": [{"rank": 1, "impressions": 3, "notRelevant": 1,
                                                            "notRelevantRate": 0.3333}],
                "byRankInBudget": [], "byRankOverBudget": [], "reasons": {"SCHEDULE": 1}}
    monkeypatch.setattr(feedback_service, "evaluation_stats", fake_stats)
    res = client.get("/api/matching/admin/evaluation?days=7", headers={"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"})
    assert res.status_code == 403
    res = client.get("/api/matching/admin/evaluation?days=7", headers={"Authorization": f"Bearer {token(OTHER_ID, 'ADMIN')}"})
    assert res.status_code == 200
    assert res.json()["byRank"][0]["notRelevantRate"] == 0.3333


def test_over_budget_is_exposed_and_toggle_reaches_pipeline(client, fake_pipeline):
    """Mentor vượt ngân sách đứng cuối vẫn được trả về, kèm cờ + số tiền vượt; includeOverBudget=false tắt chế độ này."""
    headers = {"Authorization": f"Bearer {token(MENTEE_ID, 'MENTEE')}"}
    body = client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}", headers=headers).json()
    assert body["mentors"][0]["overBudget"] is True and body["mentors"][0]["overBudgetBy"] == 50000.0
    assert body["pipeline"]["overBudget"] == 1
    assert fake_pipeline[-1]["include_over_budget"] is True  # mặc định bật

    client.get(f"/api/matching/mentors?menteeId={MENTEE_ID}&includeOverBudget=false", headers=headers)
    assert fake_pipeline[-1]["include_over_budget"] is False
