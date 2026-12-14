"""Tín hiệu từ khoá kỹ năng cho xếp hạng lai (skill_match.py) — hàm thuần."""
from app.services import skill_match as sm


def test_canonical_maps_aliases_across_spelling_and_language():
    assert sm.canonical("ReactJS") == sm.canonical("react.js") == "react"
    assert sm.canonical("k8s") == "kubernetes"
    assert sm.canonical("Học máy") == "machine learning"
    assert sm.canonical("Laravel") == "laravel"  # ngoài bảng: giữ nguyên dạng chữ thường


def test_terms_in_text_finds_whole_phrases_longest_first():
    found = sm.terms_in_text("Học React Native, k8s và xử lý ngôn ngữ tự nhiên")
    assert found == {"react native", "kubernetes", "nlp"}  # "react" không bị đếm thêm


def test_terms_in_text_requires_word_boundaries_and_skips_ambiguous_aliases():
    assert sm.terms_in_text("I love javascript") == {"javascript"}  # không lẫn thành "java"
    assert sm.terms_in_text("Tôi muốn học Google Cloud") == {"gcp"}  # "go" không khớp trong "google"
    assert sm.terms_in_text("Next step: rest and compose music") == set()  # alias đa nghĩa không dò trong văn bản


def test_wanted_skills_uses_learning_skills_and_goal_not_current_skills():
    mentee = {"skills": ["Java"], "learning_skills": ["Docker"], "goal": "Muốn học golang"}
    assert sm.wanted_skills(mentee) == {"docker", "go"}
    assert sm.wanted_skills({"skills": ["Java"], "goal": "Muốn tìm mentor giỏi"}) == set()


def test_skill_match_score_has_diminishing_returns():
    assert [sm.score(n) for n in range(4)] == [0.0, 0.5, 0.75, 0.875]
    score, matched = sm.skill_match({"goal": "học ReactJS và k8s"}, ["React", "Kubernetes", "Docker"])
    assert (score, matched) == (0.75, ["React", "Kubernetes"])


def test_skill_match_counts_each_canonical_skill_once_and_literal_goal_mentions():
    score, matched = sm.skill_match({"goal": "Học Laravel"}, ["Laravel", "laravel", "PHP"])
    assert (score, matched) == (0.5, ["Laravel"])


def test_keyword_decoys_do_not_match():
    """Mồi từ khoá của bộ đánh giá: "Swift Payments" (thanh toán ngân hàng) không khớp mục tiêu học Swift; kỹ năng mentee
    đã biết (Java) không được cộng điểm — chỉ thứ mentee muốn học mới tính."""
    assert sm.skill_match({"skills": ["Swift"], "goal": "Learn iOS with Swift"}, ["Swift Payments", "Banking"])[0] == 0.0
    assert sm.skill_match({"skills": ["Java"], "goal": "Muốn học microservices"}, ["Java", "Selenium"])[0] == 0.0
