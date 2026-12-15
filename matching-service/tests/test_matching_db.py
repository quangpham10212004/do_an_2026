"""
US-17 / US-18 — pipeline AI Matching có bộ lọc, chạy trên PostgreSQL THẬT (schema dựng từ chính các
migration của repo, giống test_index_db.py): SQL hard filter trên profile_db qua role matching_reader,
xếp hạng pgvector trong matching_db.

Cần MATCHING_DB_URL, PROFILE_DB_URL (role matching_reader), PROFILE_DB_ADMIN_URL trỏ tới DB DÙNG MỘT
LẦN. Thiếu biến => skip khi local, FAIL trên CI.
"""
import os
import uuid

import asyncpg
import pytest

from app import db
from app.services import index_service, matching_pipeline
from app.services.embedding_service import EMBEDDING_DIM
from tests.schema import migrate_matching_db, reset_profile_db

_REQUIRED = ("MATCHING_DB_URL", "PROFILE_DB_URL", "PROFILE_DB_ADMIN_URL")
_MISSING = [name for name in _REQUIRED if not os.getenv(name)]
if _MISSING:
    if os.getenv("CI"):
        raise RuntimeError(f"CI phải cấp CSDL cho test matching, thiếu: {', '.join(_MISSING)}")
    pytest.skip(f"cần CSDL thật, thiếu biến: {', '.join(_MISSING)}", allow_module_level=True)

pytestmark = pytest.mark.anyio


def _axis(i: int) -> list[float]:
    v = [0.0] * EMBEDDING_DIM
    v[i] = 1.0
    return v


def _embed(text: str) -> list[float]:
    """Vector giả điều khiển được: hồ sơ nhắc tới Kafka nằm sát mentee (mục tiêu Kafka), còn lại vuông góc."""
    return _axis(0) if "Kafka" in text else _axis(1)


@pytest.fixture
async def conn(monkeypatch):
    monkeypatch.setattr(index_service, "embed_text", _embed)
    admin = await asyncpg.connect(os.environ["PROFILE_DB_ADMIN_URL"])
    matching = await asyncpg.connect(os.environ["MATCHING_DB_URL"])
    await reset_profile_db(admin)
    await migrate_matching_db(matching)
    await matching.execute("TRUNCATE mentor_embeddings, mentee_embeddings, match_feedback, match_impressions")
    try:
        yield admin
    finally:
        await admin.close()
        await matching.close()
        await db.close_pools()


async def add_mentor(conn, *, rate=0, slots=((1, "19:00", "21:00"),), bio="Kỹ sư Docker", domain="backend",
                     languages=("vi",), session_types=None, rating=0.0, rating_count=0, verification="APPROVED",
                     status="ACCEPTING", capacity=3, active=0, years=5) -> str:
    user_id = str(uuid.uuid4())
    await conn.execute(
        "INSERT INTO mentor_profiles (user_id, display_name, skills, domain, bio, years_experience, hourly_rate, "
        "capacity, active_mentee_count, rating, rating_count, verification_status, status, languages) "
        "VALUES ($1::uuid, $2, '{Java}', $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)",
        user_id, f"Mentor {user_id[:4]}", domain, bio, years, rate, capacity, active, rating, rating_count,
        verification, status, list(languages),
    )
    if session_types is not None:
        await conn.execute("UPDATE mentor_profiles SET session_types = $2 WHERE user_id = $1::uuid",
                           user_id, list(session_types))
    for day, start, end in slots:
        await conn.execute(
            "INSERT INTO mentor_availability (mentor_id, day_of_week, start_time, end_time) "
            "VALUES ($1::uuid, $2, $3::time, $4::time)",
            user_id, day, _t(start), _t(end))
    return user_id


def _t(value: str):
    from datetime import time
    h, m = value.split(":")
    return time(int(h), int(m))


async def add_mentee(conn, **prefs) -> str:
    user_id = str(uuid.uuid4())
    await conn.execute(
        "INSERT INTO mentee_profiles (user_id, display_name, domain, skills, goal) "
        "VALUES ($1::uuid, 'Mentee', 'backend', '{Java}', 'Muốn học Kafka')", user_id)
    if prefs:
        await conn.execute(
            "UPDATE mentee_profiles SET preferred_days = $2, preferred_time_of_day = $3, "
            "budget_max_per_hour = $4, languages = $5 WHERE user_id = $1::uuid",
            user_id, prefs.get("days", []), prefs.get("time_of_day"), prefs.get("budget"), prefs.get("languages", []))
    return user_id


async def add_extra_domain(conn, mentee_id: str, domain: str, skills: list[str], goal: str | None = None) -> None:
    await conn.execute(
        "INSERT INTO mentee_domains (mentee_id, domain, skills, goal) VALUES ($1::uuid, $2, $3, $4)",
        mentee_id, domain, skills, goal)


async def match(mentee_id, limit=10, use_profile_defaults=True, include_over_budget=False, **requested):
    """Mặc định lọc cứng theo giá (US-17); include_over_budget=True kiểm chế độ ưu tiên mềm."""
    await index_service.reconcile(batch=500)
    return await matching_pipeline.match_mentors_for_mentee(
        mentee_id, limit=limit, requested=requested, use_profile_defaults=use_profile_defaults,
        include_over_budget=include_over_budget)


def ids(result) -> set[str]:
    return {str(m["mentor_id"]) for m in result["mentors"]}


async def test_filters_apply_before_vector_ranking(conn):
    """
    AC US-17: maxRate=150000 => không kết quả nào có hourlyRate > 150.000; 30 mentor hợp lệ, limit=10 =>
    đúng 10 kết quả. 60 mentor đắt nằm SÁT mentee hơn trong không gian vector: nếu lọc sau top-K (K=50)
    như trước thì sẽ hụt sạch kết quả.
    """
    expensive = [await add_mentor(conn, rate=500000, bio="Chuyên gia Kafka") for _ in range(60)]
    cheap = [await add_mentor(conn, rate=100000 if i % 2 else 150000) for i in range(30)]
    mentee = await add_mentee(conn)

    unfiltered = await match(mentee)
    assert ids(unfiltered) <= set(expensive) and len(unfiltered["mentors"]) == 10

    result = await match(mentee, maxRate=150000)
    assert len(result["mentors"]) == 10
    assert all(float(m["hourly_rate"]) <= 150000 for m in result["mentors"])
    assert ids(result) <= set(cheap)
    assert result["excluded_by"] == {"maxRate": 60}
    assert result["stats"]["eligible"] == 30 and result["stats"]["considered"] == 90
    assert result["stats"]["retrieved"] == 30 and result["stats"]["returned"] == 10



async def test_system_constraints_are_counted_over_all_mentors(conn):
    """C01 (notVerified), C02 (unavailable), C03 (noSchedule), C04 (fullCapacity), C05 (domainMismatch)."""
    ok = await add_mentor(conn)
    await add_mentor(conn, verification="PENDING_REVIEW")
    await add_mentor(conn, verification="REJECTED")
    await add_mentor(conn, status="PAUSED")
    await add_mentor(conn, slots=())
    await add_mentor(conn, capacity=2, active=2)
    await add_mentor(conn, domain="Frontend")
    await add_mentor(conn, domain=" BACKEND ")  # so lĩnh vực không phân biệt hoa thường/khoảng trắng
    mentee = await add_mentee(conn)

    result = await match(mentee)
    assert ok in ids(result) and len(result["mentors"]) == 2
    assert result["stats"]["excluded"] == {"notVerified": 2, "unavailable": 1, "noSchedule": 1,
                                           "fullCapacity": 1, "domainMismatch": 1}
    assert result["excluded_by"] == {}


async def test_verified_secondary_domain_controls_matching_and_rate(conn):
    mentor_id = await add_mentor(conn, domain="data", rate=500000)
    pending_id = await add_mentor(conn, domain="data", rate=100000)
    await conn.execute(
        """INSERT INTO mentor_domains (mentor_id, domain, state, added_at, verified_at, hourly_rate)
           VALUES ($1::uuid, 'backend', 'VERIFIED', now(), now(), 100000),
                  ($2::uuid, 'backend', 'PENDING', now(), NULL, 100000)""",
        mentor_id, pending_id,
    )
    mentee = await add_mentee(conn)
    result = await match(mentee, maxRate=150000)
    assert ids(result) == {mentor_id}
    assert result["mentors"][0]["domain"] == "backend"
    assert float(result["mentors"][0]["hourly_rate"]) == 100000

    await conn.execute("UPDATE mentor_domains SET accepting = false WHERE mentor_id = $1::uuid", mentor_id)
    result = await match(mentee)
    assert not result["mentors"]
    assert result["stats"]["excluded"] == {"unavailable": 1, "domainMismatch": 1}


async def test_days_and_time_of_day_windows(conn):
    """C06 — ngày và buổi trong ngày."""
    monday_evening = await add_mentor(conn, slots=((1, "19:00", "21:00"),))
    saturday_morning = await add_mentor(conn, slots=((6, "08:00", "10:00"),))
    split = await add_mentor(conn, slots=((1, "08:00", "10:00"), (6, "19:00", "21:00")))
    ends_at_six = await add_mentor(conn, slots=((1, "16:00", "18:00"),))      # chạm 18:00, không giao buổi tối
    late = await add_mentor(conn, slots=((3, "22:30", "23:30"),))             # giao buổi tối 22:30–23:00
    mentee = await add_mentee(conn)

    result = await match(mentee, timeOfDay="EVENING")
    assert ids(result) == {monday_evening, split, late}

    result = await match(mentee, days=[1])
    assert ids(result) == {monday_evening, split, ends_at_six}

    result = await match(mentee, days=[1], timeOfDay="EVENING")
    assert ids(result) == {monday_evening}
    # split: bỏ ngày thì khớp (tối T7), bỏ buổi cũng khớp (sáng T2); late chỉ khớp khi bỏ ngày;
    # ends_at_six chỉ khớp khi bỏ buổi.
    assert result["excluded_by"] == {"days": 2, "timeOfDay": 2}

    result = await match(mentee, days=[6, 7], timeOfDay="MORNING")
    assert ids(result) == {saturday_morning}


async def test_language_session_type_and_rating(conn):
    """C07 (ngôn ngữ), C08 (sessionType), C09 (minRating)."""
    en = await add_mentor(conn, languages=("vi", "en"), rating=4.5, rating_count=10)
    vi = await add_mentor(conn, languages=("vi",), session_types=("CODE_REVIEW",), rating=3.9, rating_count=3)
    new = await add_mentor(conn, languages=("en",), session_types=("MOCK_INTERVIEW",))
    mentee = await add_mentee(conn)

    assert ids(await match(mentee, language=["en"])) == {en, new}
    assert ids(await match(mentee, sessionType="CODE_REVIEW")) == {en, vi}
    # G1/D9: minRating so với rating HIỆU LỰC — trung vị nền tảng của en (4.5) và vi (3.9, đã ≥ 3 đánh
    # giá nên tính thật) là 4.2, nên `new` (chưa đủ 3 đánh giá) qua được minRating=4 nhờ trung vị, dù
    # rating thô của nó là 0. `vi` vẫn bị loại vì rating THẬT của nó (3.9) dưới 4.
    result = await match(mentee, minRating=4)
    assert ids(result) == {en, new}
    assert result["excluded_by"] == {"minRating": 1}
    result = await match(mentee, language=["en"], sessionType="CODE_REVIEW")
    assert ids(result) == {en}
    assert result["excluded_by"] == {"language": 1, "sessionType": 1}


async def test_min_rating_uses_effective_rating_for_new_mentors(conn):
    """C09, G1/D9 — mentor mới (dưới 3 đánh giá) so minRating bằng trung vị nền tảng, không bằng rating thô (0)."""
    # Không mentor nào đủ 3 đánh giá => platform_median_rating() trả None => fallback 3.5 (FALLBACK_MEDIAN_RATING).
    new_only = await add_mentor(conn, rating=0.0, rating_count=0)
    mentee = await add_mentee(conn)
    result = await match(mentee, minRating=3.0)
    assert ids(result) == {new_only}  # 3.5 (fallback) >= 3.0
    result = await match(mentee, minRating=4.0)
    assert ids(result) == set()  # 3.5 (fallback) < 4.0
    assert result["excluded_by"] == {"minRating": 1}


async def test_profile_preferences_are_defaults_and_can_be_overridden(conn):
    cheap_en = await add_mentor(conn, rate=100000, languages=("en",))
    cheap_vi = await add_mentor(conn, rate=100000)
    pricey_en = await add_mentor(conn, rate=300000, languages=("en",))
    mentee = await add_mentee(conn, budget=150000, languages=["en"])

    result = await match(mentee)  # đọc cột sở thích bằng role matching_reader
    assert ids(result) == {cheap_en}
    assert set(result["filters"].from_profile_defaults) == {"maxRate", "language"}
    assert result["excluded_by"] == {"maxRate": 1, "language": 1}

    result = await match(mentee, maxRate=500000)  # ghi đè cho lượt này, không lưu
    assert ids(result) == {cheap_en, pricey_en}
    assert result["filters"].from_profile_defaults == ("language",)

    result = await match(mentee, use_profile_defaults=False)
    assert ids(result) == {cheap_en, cheap_vi, pricey_en}
    assert result["filters"].active() == set()
    assert await conn.fetchval("SELECT budget_max_per_hour FROM mentee_profiles WHERE user_id = $1::uuid",
                               mentee) == 150000


async def test_similar_mentors_applies_preferences_then_relaxes(conn):
    """Interface US-15 (mentoring-service): loại mentor đã cho, áp sở thích, nới nếu chưa đủ limit."""
    best = await add_mentor(conn, rate=100000, bio="Chuyên gia Kafka", years=9)
    cheap = await add_mentor(conn, rate=100000)
    declined = await add_mentor(conn, rate=100000, bio="Chuyên gia Kafka")
    pricey = await add_mentor(conn, rate=300000)
    await add_mentor(conn, rate=100000, domain="frontend")          # ràng buộc hệ thống: không bao giờ
    await add_mentor(conn, rate=100000, verification="PENDING_REVIEW")
    mentee = await add_mentee(conn, budget=150000)
    await index_service.reconcile(batch=500)

    result = await matching_pipeline.similar_mentors(mentee, declined, limit=3)
    assert [str(m["mentor_id"]) for m in result] == [best, cheap, pricey]  # vòng sở thích trước, phần nới sau
    assert all(m["final_score"] > 0 for m in result)

    result = await matching_pipeline.similar_mentors(mentee, declined, limit=1)
    assert [str(m["mentor_id"]) for m in result] == [best]

    result = await matching_pipeline.similar_mentors(mentee, best, limit=10)
    assert {str(m["mentor_id"]) for m in result} == {cheap, declined, pricey}

    assert await matching_pipeline.similar_mentors(str(uuid.uuid4()), best, limit=3) == []


async def test_suspended_mentor_is_never_suggested_nor_similar(conn):
    """US-27: mentor bị admin đình chỉ (SUSPENDED + cột suspended_* của V6) không xuất hiện ở gợi ý lẫn similar-mentors."""
    kept = await add_mentor(conn, bio="Chuyên gia Kafka")
    suspended = await add_mentor(conn, bio="Chuyên gia Kafka", years=12)
    other = await add_mentor(conn)
    await conn.execute(
        "UPDATE mentor_profiles SET status = 'SUSPENDED', suspended_reason = 'Vi phạm quy tắc ứng xử', "
        "suspended_at = now(), suspended_by = gen_random_uuid() WHERE user_id = $1::uuid", suspended)
    mentee = await add_mentee(conn)

    result = await match(mentee)
    assert ids(result) == {kept, other}
    assert result["stats"]["excluded"] == {"unavailable": 1}

    similar = await matching_pipeline.similar_mentors(mentee, other, limit=5)
    assert [str(m["mentor_id"]) for m in similar] == [kept]

    # Gỡ đình chỉ => xuất hiện lại ngay (matching đọc trạng thái trực tiếp từ profile_db, không cần reindex).
    await conn.execute(
        "UPDATE mentor_profiles SET status = 'ACCEPTING', suspended_reason = NULL, suspended_at = NULL, "
        "suspended_by = NULL WHERE user_id = $1::uuid", suspended)
    assert suspended in ids(await match(mentee))


# ---------------------------------------------------------------- US-35 / US-36


async def test_hidden_mentor_is_excluded_for_30_days_and_list_still_full(conn):
    """C10, AC US-36: mentor bị "Không phù hợp" không xuất hiện với mentee đó trong 30 ngày; vẫn trả đủ limit."""
    from datetime import datetime, timedelta, timezone

    from app.services import feedback_service

    mentors = [await add_mentor(conn) for _ in range(4)]
    mentee = await add_mentee(conn)
    other = await add_mentee(conn)
    first = await match(mentee, limit=3)
    assert len(first["mentors"]) == 3
    hidden = str(first["mentors"][0]["mentor_id"])

    impression = await feedback_service.log_impressions(mentee, first["mentors"], {}, matching_pipeline.WEIGHTS)
    row = await feedback_service.hide(mentee, hidden, "SCHEDULE", None, impression)
    assert row["rank"] == 1

    again = await match(mentee, limit=3)
    assert hidden not in ids(again) and len(again["mentors"]) == 3
    assert again["stats"]["hidden"] == 1
    assert hidden in ids(await match(other, limit=4))  # chỉ ẩn với đúng mentee đã bấm

    later = datetime.now(timezone.utc) + timedelta(days=31)
    assert await feedback_service.hidden_mentor_ids(mentee, now=later) == []
    assert await feedback_service.unhide(mentee, hidden) == 1
    assert hidden in ids(await match(mentee, limit=4))

    stats = await feedback_service.evaluation_stats(days=1)
    assert stats["byRank"][0] == {"rank": 1, "impressions": 1, "notRelevant": 1, "notRelevantRate": 1.0,
                                  "enoughData": False}  # D11 — 1 lượt << ngưỡng 100
    assert stats["reasons"] == {"SCHEDULE": 1}
    assert set(mentors) >= ids(first)
    # G6 — không dùng maxRate ở test này nên không mentor nào vượt ngân sách: byRankInBudget phải
    # khớp byRank chung, byRankOverBudget rỗng ở mọi hạng.
    assert stats["byRankInBudget"][0] == stats["byRank"][0]
    assert all(r["impressions"] == 0 for r in stats["byRankOverBudget"])


async def test_schedule_fit_uses_exceptions_and_ranks_matching_mentor_first(conn):
    """US-35: hai mentor như nhau về nội dung; mentor có lịch tối thứ Hai/Tư (khớp mentee) đứng trên mentor chỉ rảnh sáng."""
    from datetime import date, timedelta

    evening = await add_mentor(conn, slots=((1, "18:00", "22:00"), (3, "18:00", "22:00")))
    morning = await add_mentor(conn, slots=((1, "07:00", "09:00"), (3, "07:00", "09:00")))
    mentee = await add_mentee(conn, days=[1, 3], time_of_day="EVENING")
    result = await match(mentee, limit=2, use_profile_defaults=False)
    by_id = {str(m["mentor_id"]): m for m in result["mentors"]}
    assert [str(m["mentor_id"]) for m in result["mentors"]] == [evening, morning]
    assert by_id[evening]["schedule_fit"] == 1.0 and by_id[morning]["schedule_fit"] == 0.0

    # Nghỉ cả 14 ngày tới → mentor buổi tối không còn khớp khung nào.
    today = date.today()
    for i in range(-1, 16):
        await conn.execute(
            "INSERT INTO mentor_availability_exceptions (mentor_id, date, reason) VALUES ($1::uuid, $2, 'Nghỉ')",
            evening, today + timedelta(days=i))
    result = await match(mentee, limit=2, use_profile_defaults=False)
    assert {str(m["mentor_id"]): m["schedule_fit"] for m in result["mentors"]}[evening] == 0.0


async def test_platform_median_rating_for_cold_start(conn):
    for r in (3.0, 4.0, 5.0):
        await add_mentor(conn, rating=r, rating_count=10)
    await add_mentor(conn, rating=5.0, rating_count=1)
    assert await matching_pipeline.platform_median_rating() == 4.0


async def test_pipeline_reports_real_stage_numbers(conn):
    """Giao diện trình bày pipeline bằng số liệu thật: stages khớp considered/eligible/retrieved của cùng lượt tìm."""
    for _ in range(4):
        await add_mentor(conn)
    mentee = await add_mentee(conn)

    stats = (await match(mentee, limit=3))["stats"]
    stages = stats["stages"]
    assert set(stages) == {"filter", "retrieve", "rerank", "explain"}
    assert all(stages[name]["ms"] >= 0 for name in stages)
    assert stages["filter"]["considered"] == stats["considered"] and stages["filter"]["eligible"] == stats["eligible"]
    assert stages["retrieve"]["retrieved"] == stats["retrieved"] and stages["retrieve"]["dim"] == 384
    assert 1 <= len(stages["retrieve"]["nearest"]) <= 3 and len(stages["rerank"]["top"]) <= 3
    assert stages["explain"]["reasons"] > 0


async def test_switch_intent_targets_new_domain_and_rewards_past_switchers(conn):
    """
    Chuyển ngách backend → data: mentor backend KHÔNG còn là ứng viên, mentor data mới là ứng viên; mentor data từng
    làm backend đứng trước mentor data thuần (cùng độ tương đồng) và có transition trong score_parts + lý do.
    """
    backend = await add_mentor(conn, domain="backend")
    pure = await add_mentor(conn, domain="data", bio="Chuyên gia dữ liệu")
    switcher = await add_mentor(conn, domain="data", bio="Chuyên gia dữ liệu")
    await conn.execute("UPDATE mentor_profiles SET previous_domains = '{backend}' WHERE user_id = $1::uuid", switcher)
    mentee = await add_mentee(conn)
    await add_extra_domain(conn, mentee, "data", ["Python", "Pandas"], "Muốn học machine learning")
    await index_service.reconcile(batch=500)

    intent = matching_pipeline.MatchIntent(mode="SWITCH", target_domain="data", goal_text="Muốn học machine learning")
    result = await matching_pipeline.match_mentors_for_mentee(mentee, limit=5, intent=intent)

    assert ids(result) == {pure, switcher} and backend not in ids(result)
    first = result["mentors"][0]
    assert str(first["mentor_id"]) == switcher and first["transition_fit"] == 1.0
    assert first["score_parts"]["transition"] > 0 and abs(sum(first["score_parts"].values()) - first["final_score"]) < 1e-3
    assert any("Từng chuyển từ backend sang data" in r for r in first["reasons"])
    assert result["mentors"][1]["transition_fit"] == 0.0
    stages = result["stats"]["stages"]
    assert "Domain: data" in stages["retrieve"]["query_text"] and "Muốn học machine learning" in stages["retrieve"]["query_text"]
    assert stages["rerank"]["weights"]["transition"] > 0
    assert abs(sum(stages["rerank"]["weights"].values()) - 1.0) < 1e-9


async def test_current_intent_has_no_transition_signal(conn):
    await add_mentor(conn, domain="backend")
    mentee = await add_mentee(conn)
    result = await match(mentee)
    assert "transition" not in result["mentors"][0]["score_parts"]
    assert result["stats"]["stages"]["retrieve"]["query_text"] is None


async def test_goal_text_steers_ranking_in_primary_domain(conn):
    """
    Lĩnh vực chính + câu mentee vừa gõ: vector truy vấn dựng từ hồ sơ với mục tiêu là câu nhập (không dùng vector hồ sơ
    đã lập chỉ mục), nên đổi câu nhập làm đổi thứ hạng; không có tín hiệu transition vì không chuyển ngách.
    """
    kafka = await add_mentor(conn, bio="Chuyên gia Kafka, xử lý luồng sự kiện và hệ thống phân tán")
    react = await add_mentor(conn, bio="Chuyên gia giao diện React, Next.js và CSS cho frontend")
    mentee = await add_mentee(conn)
    await index_service.reconcile(batch=500)

    intent = matching_pipeline.MatchIntent(goal_text="Muốn làm giao diện web bằng React và Next.js")
    result = await matching_pipeline.match_mentors_for_mentee(mentee, limit=5, intent=intent)

    assert ids(result) == {kafka, react}
    assert str(result["mentors"][0]["mentor_id"]) == react
    assert "transition" not in result["mentors"][0]["score_parts"]
    query = result["stats"]["stages"]["retrieve"]["query_text"]
    assert "Domain: backend" in query and "Muốn làm giao diện web bằng React" in query
    assert not result["intent"].is_switch and result["intent"].goal_text


async def test_over_budget_mentors_come_last_not_dropped(conn):
    """
    C11 — vượt ngân sách không còn là lý do loại: mentor trong ngân sách đứng đầu (dù sát mentee kém hơn), mentor vượt
    ngân sách xếp SAU, kèm over_budget / over_budget_by và không có maxRate trong excludedBy.
    """
    cheap = [await add_mentor(conn, rate=100000) for _ in range(5)]                       # vuông góc mentee
    pricey = [await add_mentor(conn, rate=2000000, bio="Chuyên gia Kafka") for _ in range(3)]  # sát mentee nhất
    mentee = await add_mentee(conn)

    result = await match(mentee, limit=5, include_over_budget=True, maxRate=150000)
    mentors = result["mentors"]
    assert [str(m["mentor_id"]) for m in mentors[:5]] and set(ids(result)) == set(cheap) | set(pricey)
    assert all(not m.get("over_budget") for m in mentors[:5])
    assert {str(m["mentor_id"]) for m in mentors[:5]} == set(cheap)
    tail = mentors[5:]
    assert {str(m["mentor_id"]) for m in tail} == set(pricey)
    assert all(m["over_budget"] and m["over_budget_by"] == 1850000 for m in tail)
    assert result["excluded_by"] == {}
    assert result["stats"]["over_budget"] == 3 and result["stats"]["returned"] == 8


async def test_evaluation_stats_enough_data_flag(conn):
    """D11 — hạng đủ 100 lượt hiển thị (enoughData=True) mới đáng đọc notRelevantRate; dưới ngưỡng
    thì đánh dấu False để không đọc nhầm một tỉ lệ còn nhiễu. Input đúng ví dụ ở spec §11.1: hạng 1
    có 150 lượt, hạng 2 có 30 lượt."""
    import uuid as uuid_mod

    from app import db
    from app.services import feedback_service

    mentee_id = str(uuid_mod.uuid4())
    pool = await db.get_matching_pool()
    rows = [
        (str(uuid_mod.uuid4()), mentee_id, str(uuid_mod.uuid4()), rank, 0.5, "{}", "{}", "{}", "model", False)
        for rank, count in ((1, 150), (2, 30)) for _ in range(count)
    ]
    await pool.executemany(
        """
        INSERT INTO match_impressions (impression_id, mentee_id, mentor_id, rank, final_score, score_parts, filters,
                                       weights, model, over_budget)
        VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5, $6::jsonb, $7::jsonb, $8::jsonb, $9, $10)
        """,
        rows,
    )
    stats = await feedback_service.evaluation_stats(days=1)
    assert stats["byRank"][0]["impressions"] == 150 and stats["byRank"][0]["enoughData"] is True
    assert stats["byRank"][1]["impressions"] == 30 and stats["byRank"][1]["enoughData"] is False


async def test_evaluation_stats_split_by_budget_group(conn):
    """G6 — match_impressions.over_budget đúng theo nhóm; admin/evaluation tách byRank theo nhóm,
    không trộn hạng của nhóm vượt ngân sách (hạng trong danh sách đã NỐI) vào byRankInBudget."""
    from app.services import feedback_service

    cheap = [await add_mentor(conn, rate=100000) for _ in range(2)]
    pricey = await add_mentor(conn, rate=2000000)
    mentee = await add_mentee(conn)

    result = await match(mentee, limit=5, include_over_budget=True, maxRate=150000)
    mentors = result["mentors"]
    assert len(mentors) == 3  # 2 trong ngân sách + 1 vượt ngân sách (OVER_BUDGET_SHOWN mặc định 3, chỉ có 1)
    pricey_rank = next(i for i, m in enumerate(mentors, start=1) if str(m["mentor_id"]) == pricey)
    assert pricey_rank == 3  # hạng trong danh sách đã nối — đứng sau 2 mentor trong ngân sách

    impression = await feedback_service.log_impressions(mentee, mentors, {}, matching_pipeline.WEIGHTS)
    await feedback_service.hide(mentee, pricey, "TOO_EXPENSIVE", None, impression)

    stats = await feedback_service.evaluation_stats(days=1)
    # Hạng 3 trong byRank CHUNG trộn lẫn: đúng là mentor vượt ngân sách bị "Không phù hợp" ở hạng 3.
    assert stats["byRank"][2] == {"rank": 3, "impressions": 1, "notRelevant": 1, "notRelevantRate": 1.0,
                                  "enoughData": False}
    # Tách theo nhóm: hạng 3 của nhóm TRONG ngân sách không có lượt hiển thị nào (0 mentor trong ngân
    # sách đứng hạng 3) — không bị tính nhầm là "100% không phù hợp ở hạng 3 của nhóm trong ngân sách".
    assert stats["byRankInBudget"][2] == {"rank": 3, "impressions": 0, "notRelevant": 0, "notRelevantRate": 0.0,
                                          "enoughData": False}
    # Nhóm VƯỢT ngân sách: đúng 1 lượt hiển thị ở hạng 3, bị "Không phù hợp".
    assert stats["byRankOverBudget"][2] == {"rank": 3, "impressions": 1, "notRelevant": 1, "notRelevantRate": 1.0,
                                            "enoughData": False}
    assert set(cheap) <= {str(m["mentor_id"]) for m in mentors}


async def test_over_budget_fills_list_up_to_limit_when_few_in_budget(conn):
    for _ in range(2):
        await add_mentor(conn, rate=100000)
    for _ in range(10):
        await add_mentor(conn, rate=900000, bio="Chuyên gia Kafka")
    mentee = await add_mentee(conn)

    result = await match(mentee, limit=6, include_over_budget=True, maxRate=150000)
    flags = [bool(m.get("over_budget")) for m in result["mentors"]]
    assert flags == [False, False, True, True, True, True]  # 2 trong ngân sách + bù đủ limit = 6
    assert result["stats"]["over_budget"] == 10


async def test_over_budget_group_does_not_steal_in_budget_slots(conn):
    """60 mentor đắt gần mentee hơn 30 mentor rẻ: top-K riêng từng nhóm nên 10 chỗ đầu vẫn là mentor trong ngân sách."""
    for _ in range(60):
        await add_mentor(conn, rate=500000, bio="Chuyên gia Kafka")
    cheap = {await add_mentor(conn, rate=100000) for _ in range(30)}
    mentee = await add_mentee(conn)

    result = await match(mentee, limit=10, include_over_budget=True, maxRate=150000)
    assert len(result["mentors"]) == 13  # 10 trong ngân sách + OVER_BUDGET_SHOWN (3) vượt ngân sách
    assert {str(m["mentor_id"]) for m in result["mentors"][:10]} <= cheap
    assert all(m["over_budget"] for m in result["mentors"][10:])


async def test_budget_from_profile_is_soft_too(conn):
    cheap = await add_mentor(conn, rate=100000)
    pricey = await add_mentor(conn, rate=800000, bio="Chuyên gia Kafka")
    mentee = await add_mentee(conn, budget=150000)

    soft = await match(mentee, include_over_budget=True)
    assert [str(m["mentor_id"]) for m in soft["mentors"]] == [cheap, pricey]
    assert soft["filters"].from_profile_defaults == ("maxRate",)

    strict = await match(mentee)
    assert [str(m["mentor_id"]) for m in strict["mentors"]] == [cheap]


async def test_search_uses_chosen_extra_domain_with_its_own_skills_and_goal(conn):
    """Mentee backend + phụ devops: chọn devops => chỉ mentor devops, vector dựng từ kỹ năng/mục tiêu của devops."""
    backend = await add_mentor(conn, domain="backend", bio="Chuyên gia backend")
    devops = await add_mentor(conn, domain="devops", bio="Chuyên gia triển khai")
    mentee = await add_mentee(conn)
    await add_extra_domain(conn, mentee, "devops", ["Docker", "Kubernetes"], "Triển khai CI/CD")
    await index_service.reconcile(batch=500)

    primary = await matching_pipeline.match_mentors_for_mentee(mentee, limit=5)
    assert ids(primary) == {backend}
    assert primary["intent"].mode == "CURRENT"

    chosen = await matching_pipeline.match_mentors_for_mentee(mentee, limit=5, domain="DevOps")
    assert ids(chosen) == {devops}
    assert chosen["intent"].is_switch and chosen["intent"].target_domain == "devops"
    query = chosen["stats"]["stages"]["retrieve"]["query_text"]
    assert "Domain: devops" in query and "Docker, Kubernetes" in query and "Triển khai CI/CD" in query
    assert "Java" not in query   # kỹ năng của lĩnh vực chính không lẫn vào truy vấn lĩnh vực phụ


async def test_choosing_the_primary_domain_explicitly_is_the_same_as_default(conn):
    backend = await add_mentor(conn, domain="backend", bio="Chuyên gia backend")
    mentee = await add_mentee(conn)
    await index_service.reconcile(batch=500)
    result = await matching_pipeline.match_mentors_for_mentee(mentee, limit=5, domain="backend")
    assert ids(result) == {backend} and result["intent"].mode == "CURRENT"


async def test_domain_outside_the_profile_is_rejected(conn):
    mentee = await add_mentee(conn)
    await add_extra_domain(conn, mentee, "devops", [], None)
    await index_service.reconcile(batch=500)
    with pytest.raises(matching_pipeline.DomainNotInProfileError) as e:
        await matching_pipeline.match_mentors_for_mentee(mentee, limit=5, domain="mobile")
    assert e.value.available == ["backend", "devops"]


async def test_mentor_without_vector_is_indexed_inline_and_appears(conn):
    """Mentor vừa được duyệt (IndexSyncJob chưa quét) vẫn xuất hiện ngay trong lượt tìm đầu tiên — lập chỉ mục tức thì."""
    mentee = await add_mentee(conn)
    await index_service.reindex(mentee, role=index_service.MENTEE)
    fresh = await add_mentor(conn, bio="Kafka streaming")          # chưa reconcile → chưa có vector
    assert not await index_service.has_embedding(index_service.MENTOR, fresh)
    result = await matching_pipeline.match_mentors_for_mentee(mentee, limit=10, use_profile_defaults=False)
    assert [str(m["mentor_id"]) for m in result["mentors"]] == [fresh]
    assert await index_service.has_embedding(index_service.MENTOR, fresh)
