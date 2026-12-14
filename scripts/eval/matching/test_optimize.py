"""Unit test cho optimize.py — lưới trọng số, quy tắc chọn, biên Pareto, kiểm định (ví dụ tính tay).

    python3 -m pytest scripts/eval/matching/test_optimize.py
"""
import pathlib
import sys

import numpy as np
import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import optimize as opt  # noqa: E402


def test_simplex_grid_sums_to_one_and_respects_constraints():
    W = opt.simplex_grid()
    assert W.shape[1] == len(opt.SIGNALS)
    assert np.allclose(W.sum(1), 1.0)
    assert (W[:, 0] >= opt.MIN_SIMILARITY - 1e-9).all()
    assert (W[:, 0] + W[:, 1] >= opt.MIN_CONTENT - 1e-9).all()
    assert (W >= opt.MIN_EACH - 1e-9).all()
    # mọi phần tử là bội của STEP
    assert np.allclose(np.round(W / opt.STEP), W / opt.STEP)


def test_simplex_grid_small_case_is_complete():
    # 2 điểm trên mỗi trục không ràng buộc: số bộ (a1..a6) nguyên ≥ 0 tổng 2 = C(7, 5) = 21
    W = opt.simplex_grid(step=0.5, min_similarity=0, min_content=0, min_each=0)
    assert len(W) == 21


def test_rank_matrix_breaks_ties_like_production():
    # điểm bằng nhau sau làm tròn 4 chữ số → rating hiệu lực cao hơn đứng trước, rồi tới thứ tự key
    scores = np.array([[0.50001], [0.5], [0.7]])
    order = opt.rank_matrix(scores, np.array([4.0, 4.5, 3.0]))
    assert order[:, 0].tolist() == [2, 1, 0]


def test_select_prefers_utility_within_epsilon_of_best_relevance():
    W = np.array([[1.0, 0, 0, 0, 0, 0], [0.8, 0, 0.2, 0, 0, 0], [0.5, 0, 0.5, 0, 0, 0]])
    table = {"ndcg10": np.array([[0.90, 0.895, 0.70]]), "utility": np.array([[0.50, 0.70, 0.90]])}
    # bộ 2 kém bộ 1 0.005 ≤ ε nhưng utility cao hơn; bộ 3 utility cao nhất nhưng tụt relevance quá ε
    assert opt.select(table, W, epsilon=0.01) == 1
    assert opt.select(table, W, epsilon=0.0) == 0


def test_pareto_front_drops_dominated_points():
    rel = np.array([0.9, 0.8, 0.85, 0.7])
    util = np.array([0.5, 0.9, 0.4, 0.8])
    # (0.85, 0.4) bị (0.9, 0.5) trội; (0.7, 0.8) bị (0.8, 0.9) trội
    assert sorted(opt.pareto_front(rel, util).tolist()) == [0, 1]


def test_sign_flip_and_bootstrap():
    assert opt.sign_flip_p(np.zeros(10)) == 1.0
    strong = np.full(30, 0.05)
    assert opt.sign_flip_p(strong, n=2000) < 0.001
    lo, hi = opt.bootstrap_ci(strong, n=500)
    assert lo == pytest.approx(0.05) and hi == pytest.approx(0.05)
    noisy = np.array([0.1, -0.1] * 15)
    assert opt.sign_flip_p(noisy, n=2000) > 0.5


def test_per_mentee_metrics_hand_computed():
    """3 mentor, nhãn [2, 0, 1]; trọng số chỉ similarity → thứ tự theo similarity."""
    rows = [
        {"mentor": "a", "similarity": "0.2", "skill_match": "0", "rating": "5", "rating_count": "10",
         "rating_used": "5", "years_experience": "0", "availability_overlap": "1", "responsiveness": "1"},
        {"mentor": "b", "similarity": "0.9", "skill_match": "0", "rating": "3", "rating_count": "10",
         "rating_used": "3", "years_experience": "0", "availability_overlap": "0", "responsiveness": "0"},
        {"mentor": "c", "similarity": "0.5", "skill_match": "0", "rating": "4", "rating_count": "10",
         "rating_used": "4", "years_experience": "0", "availability_overlap": "0.5", "responsiveness": "0.5"},
    ]
    m = opt.Mentee("e", rows, {"a": 2, "b": 0, "c": 1})
    out = opt.per_mentee_metrics(m, np.array([[1.0, 0, 0, 0, 0, 0]]))
    # thứ tự b(0), c(1), a(2): DCG = 0 + 1/log2(3) + 3/2; IDCG = 3 + 1/log2(3)
    dcg = 1 / np.log2(3) + 1.5
    assert out["ndcg10"][0] == pytest.approx(dcg / (3 + 1 / np.log2(3)))
    assert out["mrr"][0] == pytest.approx(1 / 3)          # mục liên quan (≥ 1.5) đầu tiên ở hạng 3
    assert out["irrelevant5"][0] == pytest.approx(1 / 3)  # 1 trong 3 mentor có nhãn 0
    assert out["schedule5"][0] == pytest.approx(0.5)


def test_selected_weights_match_production_config():
    """Trọng số mặc định của matching-service phải đúng là nghiệm optimize.py ghi ra (out/weights.json)."""
    import json
    import metrics
    path = HERE / "out" / "weights.json"
    if not path.exists():
        pytest.skip("chưa chạy optimize.py --report")
    chosen = json.loads(path.read_text(encoding="utf-8"))
    cur = metrics.CURRENT_WEIGHTS
    mapping = {"similarity": "similarity", "skillMatch": "skill", "rating": "rating", "experience": "experience",
               "scheduleFit": "schedule", "responsiveness": "responsiveness"}
    assert {k: round(cur[v], 4) for k, v in mapping.items()} == chosen


def test_stratified_folds_partition_and_cover_every_kind():
    rows = lambda m: [{"mentor": m, "similarity": "0.5", "rating": "4", "rating_count": "5", "rating_used": "4",
                       "years_experience": "1", "availability_overlap": "1", "responsiveness": "1"}]
    kinds = ["literal"] * 10 + ["synonym"] * 5 + ["paraphrase"] * 5
    mentees = [opt.Mentee(f"e{i}", rows("a"), {"a": 2}, k) for i, k in enumerate(kinds)]
    folds = opt.stratified_folds(mentees, 5, np.random.default_rng(0))
    assert sorted(int(i) for f in folds for i in f) == list(range(20))
    for f in folds:
        assert {mentees[i].kind for i in f} == {"literal", "synonym", "paraphrase"}
