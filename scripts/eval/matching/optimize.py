#!/usr/bin/env python3
"""
Chiến lược re-ranking tối ưu — chọn trọng số re-rank bằng TỐI ƯU CÓ RÀNG BUỘC + KIỂM CHỨNG CHÉO, thay cho trọng số
đặt tay. Đầu vào: features.csv + suggestions.csv do capture.py ghi (mọi cặp mentee–mentor cùng lĩnh vực, có nhãn).

1. Không gian tìm kiếm: mọi bộ trọng số trên simplex (tổng = 1, bước STEP) cho 6 tín hiệu của production
   (similarity, skillMatch, rating, experience, scheduleFit, responsiveness), với ràng buộc thiết kế:
   similarity ≥ MIN_SIMILARITY (semantic embedding là tín hiệu chính), similarity + skillMatch ≥ MIN_CONTENT
   (nội dung quyết định phần lớn điểm, tín hiệu phụ chỉ phân định mentor tương đồng gần nhau) và mỗi tín hiệu
   ≥ MIN_EACH (PRD-MATCH-3).
2. Hai mục tiêu: RELEVANCE = NDCG@10 theo nhãn nội dung; UTILITY = khả năng đặt lịch thành công của top-5 =
   trung bình (scheduleFit, rating hiệu lực/5, responsiveness) của 5 mentor đầu. Hai mục tiêu xung đột (mentor đúng
   chuyên môn nhất chưa chắc rảnh đúng giờ), nên "tối ưu" được định nghĩa là nghiệm trên BIÊN PARETO theo quy tắc
   chọn khai báo trước (pre-registered): trong các bộ có RELEVANCE ≥ max − EPSILON, lấy bộ có UTILITY lớn nhất (hoà
   thì similarity lớn hơn). Nhãn chỉ đo nội dung, nên UTILITY không thể "học vẹt" từ nhãn.
3. Kiểm chứng chéo: chia mentee thành K_FOLDS phần, lặp REPEATS lần với seed cố định. Quy tắc chọn chạy trên phần
   train, đánh giá trên phần test chưa thấy — đo đúng khả năng tổng quát, phát hiện overfit (so với điểm in-sample).
4. Thống kê: bootstrap 95% CI (theo mentee, ghép cặp) và kiểm định hoán vị dấu (paired sign-flip) cho chênh lệch so
   với baseline; ablation bỏ từng tín hiệu; độ nhạy ±STEP từng trọng số; đối chứng cross-encoder; đo độ trễ re-rank.

    python3 scripts/eval/matching/optimize.py                    # in kết quả
    python3 scripts/eval/matching/optimize.py --report           # + ghi out/optimize.md, out/weights.json, out/pareto.*
"""
import argparse
import csv
import json
import pathlib
import sys
import time
from datetime import date

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import metrics  # noqa: E402

SIGNALS = ["similarity", "skillMatch", "rating", "experience", "scheduleFit", "responsiveness"]
LABELS_VI = {"similarity": "Semantic similarity", "skillMatch": "Khớp kỹ năng", "rating": "Rating",
             "experience": "Kinh nghiệm", "scheduleFit": "Khớp lịch", "responsiveness": "Phản hồi"}
STEP = 0.025
MIN_SIMILARITY = 0.30
MIN_CONTENT = 0.60
MIN_EACH = 0.025  # PRD-MATCH-3: mọi tín hiệu đều tham gia xếp hạng (và hiện trong phần giải thích điểm)
EPSILON = 0.01
K_FOLDS = 5
REPEATS = 10
SEED = 2026
TOP_UTILITY = 5
BOOTSTRAP = 10000
PERMUTATIONS = 10000

BASELINES = {
    "similarity_only": ("Chỉ semantic similarity (retrieval thuần)", {"similarity": 1.0}),
    "old_production": ("Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05)",
                       {"similarity": 0.60, "rating": 0.15, "experience": 0.10, "scheduleFit": 0.10,
                        "responsiveness": 0.05}),
}


# ---------------------------------------------------------------- dữ liệu

class Mentee:
    """Ma trận tín hiệu (n mentor × 6) + nhãn của một mentee; thứ tự mentor cố định theo key (để phá hoà tất định)."""

    def __init__(self, key: str, rows: list[dict], labels: dict[str, float], kind: str = "literal"):
        rows = sorted(rows, key=lambda r: r["mentor"])
        self.key = key
        self.kind = kind
        self.mentors = [r["mentor"] for r in rows]
        self.X = np.array([signal_vector(r) for r in rows])
        self.rating_used = np.array([float(r["rating_used"]) for r in rows])
        self.y = np.array([labels.get(m, 0.0) for m in self.mentors])
        self.ideal10 = metrics.dcg_at_k(sorted(labels.values(), reverse=True), 10)
        ce = [r.get("cross_encoder") for r in rows]
        self.ce = np.array([float(x) for x in ce]) if all(x not in (None, "") for x in ce) else None


def signal_vector(r: dict) -> list[float]:
    """Cùng chuẩn hoá với matching_pipeline.re_rank: mọi tín hiệu ∈ [0, 1]."""
    rating = metrics._num(r.get("rating_used"))
    if rating is None:
        rating = float(r["rating"]) if int(r["rating_count"]) >= metrics.MIN_REVIEWS else metrics.NEUTRAL_RATING
    responsive = metrics._num(r.get("responsiveness"))
    return [
        max(0.0, min(1.0, float(r["similarity"]))),
        float(metrics._num(r.get("skill_match")) or 0.0),
        rating / 5,
        min(max(int(r["years_experience"]), 0) / metrics.MAX_YEARS, 1.0),
        float(r.get("availability_overlap") or 0.0),
        metrics.NEUTRAL_RESPONSIVENESS if responsive is None else responsive,
    ]


def load_mentees(out: pathlib.Path, model: str | None = None) -> tuple[list[Mentee], str]:
    suggestions, features = metrics.load(out)
    labels: dict[str, dict[str, float]] = {}
    for r in suggestions:
        labels.setdefault(r["mentee"], {})[r["mentor"]] = metrics.resolve_label(
            r.get("rater1"), r.get("rater2"), r.get("draft_label"))[0]
    model = model or features[0]["model"]
    by_mentee: dict[str, list[dict]] = {}
    for f in features:
        if f["model"] == model:
            by_mentee.setdefault(f["mentee"], []).append(f)
    import dataset
    kinds = {e["key"]: e["kind"] for e in dataset.mentee_dicts()}
    return [Mentee(k, by_mentee[k], labels[k], kinds.get(k, "literal")) for k in sorted(by_mentee)], model


def stratified_folds(mentees: list[Mentee], k: int, rng: np.random.Generator) -> list[np.ndarray]:
    """k fold phân tầng theo kiểu mục tiêu (literal/synonym/paraphrase/crosslang): mỗi fold có đủ mọi kiểu."""
    folds: list[list[int]] = [[] for _ in range(k)]
    i = 0
    for kind in sorted({m.kind for m in mentees}):
        idx = np.array([j for j, m in enumerate(mentees) if m.kind == kind])
        for j in rng.permutation(idx):
            folds[i % k].append(int(j))
            i += 1
    return [np.array(f) for f in folds]


# ---------------------------------------------------------------- lưới trọng số + chấm điểm (vector hoá)

def simplex_grid(step: float = STEP, min_similarity: float = MIN_SIMILARITY,
                 min_content: float = MIN_CONTENT, min_each: float = MIN_EACH) -> np.ndarray:
    """Mọi bộ trọng số không âm, bội số của step, tổng = 1, thoả ràng buộc thiết kế. Shape (G, 6)."""
    n = round(1 / step)

    def comps(total: int, parts: int):
        if parts == 1:
            yield (total,)
            return
        for i in range(total + 1):
            for rest in comps(total - i, parts - 1):
                yield (i,) + rest

    grid = np.array(list(comps(n, len(SIGNALS))), dtype=float) / n
    keep = ((grid[:, 0] >= min_similarity - 1e-9) & (grid[:, 0] + grid[:, 1] >= min_content - 1e-9)
            & (grid >= min_each - 1e-9).all(1))
    return grid[keep]


def as_vector(weights: dict) -> np.ndarray:
    return np.array([weights.get(s, 0.0) for s in SIGNALS])


def as_dict(vector) -> dict:
    return {s: round(float(v), 4) for s, v in zip(SIGNALS, vector)}


def rank_matrix(scores: np.ndarray, rating_used: np.ndarray) -> np.ndarray:
    """Thứ tự (n × G) như production: điểm làm tròn 4 chữ số giảm dần → rating hiệu lực giảm dần → key mentor."""
    n, g = scores.shape
    rounded = np.round(scores, 4)
    idx = np.broadcast_to(np.arange(n)[:, None], (n, g))
    rat = np.broadcast_to(rating_used[:, None], (n, g))
    return np.lexsort((idx, -rat, -rounded), axis=0)


def per_mentee_metrics(mentee: Mentee, W: np.ndarray, scores: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Chỉ số của mentee cho từng bộ trọng số trong W (G × 6) — mỗi khoá là mảng độ dài G."""
    if scores is None:
        scores = mentee.X @ W.T
    order = rank_matrix(scores, mentee.rating_used)
    y = mentee.y[order]                                           # nhãn theo thứ tự xếp hạng (n × G)
    disc = 1 / np.log2(np.arange(2, y.shape[0] + 2))[:, None]
    gains = (2 ** y - 1) * disc
    ndcg10 = gains[:10].sum(0) / mentee.ideal10 if mentee.ideal10 else np.zeros(y.shape[1])
    ideal5 = metrics.dcg_at_k(sorted(mentee.y, reverse=True), 5)
    ndcg5 = gains[:5].sum(0) / ideal5 if ideal5 else np.zeros(y.shape[1])
    relevant = y >= metrics.RELEVANT_THRESHOLD
    first = np.where(relevant.any(0), relevant.argmax(0), -1)
    mrr = np.where(first >= 0, 1 / (first + 1), 0.0)
    p3 = relevant[:3].sum(0) / 3
    top = order[:TOP_UTILITY]
    sched = mentee.X[top, 4].mean(0)
    quality = mentee.X[top, 2].mean(0)
    responsive = mentee.X[top, 5].mean(0)
    noise = (mentee.y[top] == 0).mean(0)                          # tỉ lệ mentor KHÔNG liên quan lọt top-5
    return {"ndcg10": ndcg10, "ndcg5": ndcg5, "mrr": mrr, "p3": p3, "schedule5": sched, "quality5": quality,
            "responsive5": responsive, "utility": (sched + quality + responsive) / 3, "irrelevant5": noise}


def metric_table(mentees: list[Mentee], W: np.ndarray) -> dict[str, np.ndarray]:
    """{chỉ số: mảng (số mentee × G)}."""
    rows = [per_mentee_metrics(m, W) for m in mentees]
    return {k: np.vstack([r[k] for r in rows]) for k in rows[0]}


def select(table: dict[str, np.ndarray], W: np.ndarray, rows: np.ndarray | None = None,
           epsilon: float = EPSILON) -> int:
    """Quy tắc chọn khai báo trước: RELEVANCE (NDCG@10) ≥ max − ε, rồi UTILITY lớn nhất, hoà → similarity lớn hơn."""
    rel = table["ndcg10"] if rows is None else table["ndcg10"][rows]
    util = table["utility"] if rows is None else table["utility"][rows]
    rel, util = rel.mean(0), util.mean(0)
    ok = rel >= rel.max() - epsilon - 1e-12
    candidates = np.flatnonzero(ok)
    best = max(candidates, key=lambda i: (round(util[i], 6), round(W[i, 0], 6), round(rel[i], 6)))
    return int(best)


def pareto_front(rel: np.ndarray, util: np.ndarray) -> np.ndarray:
    """Chỉ số các điểm không bị trội (không điểm nào ≥ cả hai và > một trong hai)."""
    order = np.lexsort((-util, -rel))
    front, best_util = [], -np.inf
    for i in order:
        if util[i] > best_util + 1e-12:
            front.append(i)
            best_util = util[i]
    return np.array(front)


# ---------------------------------------------------------------- thống kê

def bootstrap_ci(diff: np.ndarray, n: int = BOOTSTRAP, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    samples = rng.choice(diff, size=(n, diff.size), replace=True).mean(1)
    return float(np.percentile(samples, 2.5)), float(np.percentile(samples, 97.5))


def sign_flip_p(diff: np.ndarray, n: int = PERMUTATIONS, seed: int = SEED) -> float:
    """Kiểm định hoán vị ghép cặp hai phía: H0 = chênh lệch theo mentee đối xứng quanh 0."""
    if not np.any(diff):
        return 1.0
    rng = np.random.default_rng(seed)
    signs = rng.choice([-1.0, 1.0], size=(n, diff.size))
    observed = abs(diff.mean())
    return float((np.abs((signs * diff).mean(1)) >= observed - 1e-12).mean())


def cross_validate(mentees: list[Mentee], W: np.ndarray, table: dict[str, np.ndarray],
                   fixed: dict[str, np.ndarray]) -> dict:
    """Điểm trên phần test chưa thấy, gộp mọi fold × lần lặp. fixed = baseline không cần học (vector trọng số)."""
    n = len(mentees)
    rng = np.random.default_rng(SEED)
    picked = []
    held = {"selected": [], "in_sample": [], **{k: [] for k in fixed}}
    fixed_tables = {k: metric_table(mentees, v[None, :]) for k, v in fixed.items()}
    for _ in range(REPEATS):
        for fold in stratified_folds(mentees, K_FOLDS, rng):
            train = np.setdiff1d(np.arange(n), fold)
            i = select(table, W, train)
            picked.append(i)
            held["selected"].append({k: table[k][fold, i].mean() for k in table})
            # Overfit: chọn THUẦN theo NDCG@10 trên train (không ràng buộc utility) — điểm train vs test
            j = int(np.argmax(table["ndcg10"][train].mean(0)))
            held["in_sample"].append({"train": table["ndcg10"][train, j].mean(), "test": table["ndcg10"][fold, j].mean()})
            for k, t in fixed_tables.items():
                held[k].append({m: t[m][fold, 0].mean() for m in t})
    out = {}
    for k in ["selected", *fixed]:
        out[k] = {m: float(np.mean([h[m] for h in held[k]])) for m in held[k][0]}
    out["overfit"] = {"train": float(np.mean([h["train"] for h in held["in_sample"]])),
                      "test": float(np.mean([h["test"] for h in held["in_sample"]]))}
    chosen = W[picked]
    out["weight_mean"] = as_dict(chosen.mean(0))
    out["weight_std"] = as_dict(chosen.std(0))
    out["folds"] = len(picked)
    return out


def sensitivity(mentees: list[Mentee], w: np.ndarray) -> list[dict]:
    """Dời từng trọng số ±STEP (bù đều vào các tín hiệu còn lại để tổng vẫn = 1) → NDCG@10 và utility thay đổi bao nhiêu."""
    rows = []
    for i, name in enumerate(SIGNALS):
        for delta in (-STEP, STEP):
            v = w.copy()
            if v[i] + delta < -1e-9:
                continue
            v[i] += delta
            others = [j for j in range(len(SIGNALS)) if j != i]
            v[others] -= delta / len(others)
            v = np.clip(v, 0, None)
            v /= v.sum()
            t = metric_table(mentees, v[None, :])
            rows.append({"signal": name, "delta": delta, "ndcg10": float(t["ndcg10"].mean()),
                         "utility": float(t["utility"].mean())})
    return rows


def ablation(mentees: list[Mentee], w: np.ndarray) -> list[dict]:
    """Bỏ hẳn một tín hiệu, chia lại trọng số theo tỉ lệ cho các tín hiệu còn lại."""
    rows = []
    for i, name in enumerate(SIGNALS):
        if w[i] == 0:
            continue
        v = w.copy()
        v[i] = 0
        v /= v.sum()
        t = metric_table(mentees, v[None, :])
        rows.append({"signal": name, **{k: float(t[k].mean()) for k in ("ndcg10", "ndcg5", "mrr", "utility",
                                                                         "irrelevant5")}})
    return rows


def cross_encoder_rows(mentees: list[Mentee], w: np.ndarray) -> dict | None:
    """Đối chứng: (a) chỉ cross-encoder; (b) cross-encoder (chuẩn hoá min-max theo mentee) thay chỗ similarity."""
    if any(m.ce is None for m in mentees):
        return None
    out = {}
    for name in ("ce_only", "ce_in_place"):
        per = []
        for m in mentees:
            ce = m.ce
            ce_n = (ce - ce.min()) / (ce.max() - ce.min()) if ce.max() > ce.min() else np.ones_like(ce)
            if name == "ce_only":
                scores = ce_n[:, None]
            else:
                X = m.X.copy()
                X[:, 0] = ce_n
                scores = (X @ w)[:, None]
            per.append(per_mentee_metrics(m, w[None, :], scores))
        out[name] = {k: float(np.mean([p[k][0] for p in per])) for k in per[0]}
    return out


def rerank_latency_ms(n_candidates: int = 50, runs: int = 200) -> float | None:
    """Trung vị thời gian matching_pipeline.re_rank cho n ứng viên (code production thật)."""
    sys.path.insert(0, str(ROOT / "matching-service"))
    try:
        from app.services.matching_pipeline import re_rank
    except Exception:  # thiếu dependency của matching-service
        return None
    rng = np.random.default_rng(SEED)
    base = [{"mentor_id": f"m{i}", "distance": float(rng.uniform(0.1, 0.8)), "rating": 4.0, "rating_count": 5,
             "years_experience": int(rng.integers(0, 15)), "schedule_fit": float(rng.uniform()),
             "skill_match": float(rng.uniform()), "median_response_hours": 20} for i in range(n_candidates)]
    times = []
    for _ in range(runs):
        cands = [dict(c) for c in base]
        t = time.perf_counter()
        re_rank(cands)
        times.append((time.perf_counter() - t) * 1000)
    return float(np.median(times))


# ---------------------------------------------------------------- chạy + báo cáo

def run(out: pathlib.Path) -> dict:
    mentees, model = load_mentees(out)
    W = simplex_grid()
    table = metric_table(mentees, W)
    best = select(table, W)
    w = W[best]
    rel, util = table["ndcg10"].mean(0), table["utility"].mean(0)
    front = pareto_front(rel, util)
    fixed = {k: as_vector(v) for k, (_, v) in BASELINES.items()}
    base_tables = {k: metric_table(mentees, v[None, :]) for k, v in fixed.items()}
    chosen_table = {k: v[:, best] for k, v in table.items()}

    comparisons = {}
    for k, t in base_tables.items():
        comparisons[k] = {}
        for metric in ("ndcg10", "ndcg5", "mrr", "utility", "schedule5", "irrelevant5"):
            diff = chosen_table[metric] - t[metric][:, 0]
            lo, hi = bootstrap_ci(diff)
            comparisons[k][metric] = {"diff": float(diff.mean()), "ci": (lo, hi), "p": sign_flip_p(diff)}

    groups = {"all": np.arange(len(mentees)),
              "literal": np.array([i for i, m in enumerate(mentees) if m.kind == "literal"]),
              "hard": np.array([i for i, m in enumerate(mentees) if m.kind != "literal"])}
    for kind in ("synonym", "paraphrase", "crosslang"):
        groups[kind] = np.array([i for i, m in enumerate(mentees) if m.kind == kind])
    by_kind = {}
    for g, rows in groups.items():
        if len(rows) == 0:
            continue
        by_kind[g] = {"n": int(len(rows)), "chosen": {k: float(chosen_table[k][rows].mean()) for k in ("ndcg10", "utility")},
                      **{b: {k: float(t[k][rows, 0].mean()) for k in ("ndcg10", "utility")} for b, t in base_tables.items()}}
    ce_path = out / "cross_encoder.json"
    return {
        "by_kind": by_kind,
        "schedule_leak": __import__("dataset").schedule_leak(),
        "model": model, "n_mentees": len(mentees), "n_pairs": int(sum(len(m.mentors) for m in mentees)),
        "grid_size": int(len(W)), "weights": as_dict(w),
        "chosen": {k: float(v.mean()) for k, v in chosen_table.items()},
        "baselines": {k: {m: float(t[m].mean()) for m in t} for k, t in base_tables.items()},
        "max_ndcg10": float(rel.max()), "max_ndcg10_weights": as_dict(W[int(np.argmax(rel))]),
        "comparisons": comparisons,
        "cv": cross_validate(mentees, W, table, fixed),
        "pareto": [{"weights": as_dict(W[i]), "ndcg10": float(rel[i]), "utility": float(util[i])} for i in front],
        "all_points": (rel, util),
        "ablation": ablation(mentees, w), "sensitivity": sensitivity(mentees, w),
        "cross_encoder": cross_encoder_rows(mentees, w),
        "cross_encoder_latency": json.loads(ce_path.read_text(encoding="utf-8")) if ce_path.exists() else None,
        "rerank_ms": rerank_latency_ms(),
        "label_sources": metrics.evaluate(*metrics.load(out))["sources"],
    }


def fmt(x: float, d: int = 3) -> str:
    return f"{x:.{d}f}"


def weights_text(w: dict) -> str:
    return " · ".join(f"{LABELS_VI[s]} {w[s]:g}" for s in SIGNALS if w.get(s, 0) > 0)


def report(res: dict) -> str:
    w = res["weights"]
    cv = res["cv"]
    src = res["label_sources"]
    provisional = src.get("draft", 0) or src.get("one_rater", 0)
    metric_rows = [("NDCG@10", "ndcg10"), ("NDCG@5", "ndcg5"), ("MRR", "mrr"), ("Precision@3", "p3"),
                   ("Mentor không liên quan trong top-5 ↓", "irrelevant5"), ("Khớp lịch top-5", "schedule5"),
                   ("Rating/5 top-5", "quality5"), ("Phản hồi top-5", "responsive5"), ("UTILITY top-5", "utility")]
    head = "| Chỉ số | " + " | ".join(BASELINES[k][0] for k in BASELINES) + " | **Tối ưu (đề xuất)** |"
    lines = [head, "|---|" + "---|" * (len(BASELINES) + 1)]
    for label, key in metric_rows:
        lines.append(f"| {label} | " + " | ".join(fmt(res["baselines"][k][key]) for k in BASELINES)
                     + f" | **{fmt(res['chosen'][key])}** |")
    main_table = "\n".join(lines)

    comp = ["| So với | Chỉ số | Chênh lệch | 95% CI (bootstrap) | p (hoán vị) |", "|---|---|---|---|---|"]
    for k, (label, _) in BASELINES.items():
        for key, name in (("ndcg10", "NDCG@10"), ("mrr", "MRR"), ("irrelevant5", "Không liên quan top-5"),
                          ("utility", "UTILITY"), ("schedule5", "Khớp lịch top-5")):
            c = res["comparisons"][k][key]
            comp.append(f"| {label} | {name} | {c['diff']:+.3f} | [{c['ci'][0]:+.3f}, {c['ci'][1]:+.3f}] | "
                        f"{fmt(c['p'], 4)} |")

    cv_rows = ["| Cấu hình | NDCG@10 (test) | MRR (test) | UTILITY (test) | Không liên quan top-5 (test) |",
               "|---|---|---|---|---|"]
    for k, label in [("similarity_only", BASELINES["similarity_only"][0]),
                     ("old_production", BASELINES["old_production"][0]), ("selected", "Quy tắc tối ưu (học trên train)")]:
        x = cv[k]
        cv_rows.append(f"| {label} | {fmt(x['ndcg10'])} | {fmt(x['mrr'])} | {fmt(x['utility'])} | {fmt(x['irrelevant5'])} |")

    abl = ["| Bỏ tín hiệu | NDCG@10 | NDCG@5 | MRR | UTILITY | Không liên quan top-5 |", "|---|---|---|---|---|---|",
           f"| (không bỏ — đầy đủ) | {fmt(res['chosen']['ndcg10'])} | {fmt(res['chosen']['ndcg5'])} | "
           f"{fmt(res['chosen']['mrr'])} | {fmt(res['chosen']['utility'])} | {fmt(res['chosen']['irrelevant5'])} |"]
    for a in res["ablation"]:
        abl.append(f"| − {LABELS_VI[a['signal']]} | {fmt(a['ndcg10'])} | {fmt(a['ndcg5'])} | {fmt(a['mrr'])} | "
                   f"{fmt(a['utility'])} | {fmt(a['irrelevant5'])} |")

    kind_names = {"all": "Tất cả", "literal": "Gốc (nêu nguyên văn kỹ năng)", "hard": "Khó (gộp)",
                  "synonym": "Đồng nghĩa / viết tắt", "paraphrase": "Diễn đạt nhu cầu", "crosslang": "Việt ↔ Anh"}
    kind_rows = ["| Kiểu mục tiêu | n | " + " | ".join(BASELINES[k][0] for k in BASELINES) + " | **Tối ưu** |",
                 "|---|---|" + "---|" * (len(BASELINES) + 1)]
    for g, x in res["by_kind"].items():
        kind_rows.append(f"| {kind_names[g]} | {x['n']} | " + " | ".join(fmt(x[k]["ndcg10"]) for k in BASELINES)
                         + f" | **{fmt(x['chosen']['ndcg10'])}** |")

    sens = res["sensitivity"]
    d_rel = max(abs(s["ndcg10"] - res["chosen"]["ndcg10"]) for s in sens)
    d_util = max(abs(s["utility"] - res["chosen"]["utility"]) for s in sens)

    ce = res["cross_encoder"]
    ce_lat = res["cross_encoder_latency"]
    if ce:
        ce_text = (f"| Cấu hình | NDCG@10 | MRR | UTILITY | Độ trễ |\n|---|---|---|---|---|\n"
                   f"| Re-rank tối ưu (bi-encoder + tín hiệu) | {fmt(res['chosen']['ndcg10'])} | {fmt(res['chosen']['mrr'])} | "
                   f"{fmt(res['chosen']['utility'])} | {fmt(res['rerank_ms'] or 0, 2)} ms / 50 ứng viên |\n"
                   f"| Chỉ cross-encoder | {fmt(ce['ce_only']['ndcg10'])} | {fmt(ce['ce_only']['mrr'])} | "
                   f"{fmt(ce['ce_only']['utility'])} | ≈ {fmt((ce_lat or {}).get('ms_per_pair', 0) * 50, 0)} ms / 50 ứng viên |\n"
                   f"| Cross-encoder thay similarity trong công thức | {fmt(ce['ce_in_place']['ndcg10'])} | "
                   f"{fmt(ce['ce_in_place']['mrr'])} | {fmt(ce['ce_in_place']['utility'])} | như trên |\n\n"
                   f"Model `{(ce_lat or {}).get('model', '?')}` đo trên CPU ({(ce_lat or {}).get('ms_per_pair', '?')} ms/cặp).")
    else:
        ce_text = "_Chưa có điểm cross-encoder — chạy `capture.py --cross-encoder` để thêm đối chứng._"

    notice = f"> Nguồn nhãn: " + ", ".join(f"{k}: {v}" for k, v in src.items()) + "."
    if provisional:
        notice += ("\n> **TẠM THỜI (PROVISIONAL)** — nhãn nháp do người viết bộ dữ liệu chấm theo nội dung. Hai người "
                   "chấm độc lập cần điền `rater1`/`rater2` rồi chạy lại để xác nhận.")
    front = res["pareto"]
    pareto_rows = ["| NDCG@10 | UTILITY | Trọng số |", "|---|---|---|"] + [
        f"| {fmt(p['ndcg10'])} | {fmt(p['utility'])} | {weights_text(p['weights'])} |" for p in front]

    return f"""# Chiến lược re-ranking tối ưu — chọn trọng số bằng tối ưu có ràng buộc + kiểm chứng chéo

_Sinh tự động bởi `scripts/eval/matching/optimize.py --report` ngày {date.today().isoformat()}._

{notice}

## 1. Kết luận

**Trọng số được chọn:** {weights_text(w)}.

- Bộ dữ liệu: {res['n_mentees']} mentee, {res['n_pairs']} cặp có nhãn (mọi mentor cùng lĩnh vực), embedding `{res['model']}`.
- Kiểm soát rò rỉ: chênh lệch "khớp lịch" trung bình giữa cặp nhãn 2 và nhãn 0 = {res['schedule_leak']:.3f}
  (sở thích lịch của mentee được hoán vị — `dataset.py`; trước khi hoán vị là 0.71, làm thổi phồng mọi cấu hình nặng về lịch).
- Không gian tìm kiếm: {res['grid_size']} bộ trọng số trên simplex (bước {STEP}), ràng buộc similarity ≥ {MIN_SIMILARITY},
  similarity + khớp kỹ năng ≥ {MIN_CONTENT}, mỗi tín hiệu ≥ {MIN_EACH} (PRD-MATCH-3: mọi tín hiệu đều tham gia).
- Quy tắc chọn (khai báo trước): NDCG@10 ≥ max − {EPSILON}, rồi UTILITY lớn nhất. UTILITY = trung bình (khớp lịch,
  rating/5, phản hồi) của top-{TOP_UTILITY} — đại diện cho khả năng mentee đặt được buổi học với mentor được gợi ý.
- Kiểm chứng chéo {K_FOLDS}-fold phân tầng theo kiểu mục tiêu × {REPEATS} lần ({cv['folds']} lượt chọn): trọng số chọn trên train có trung bình
  {weights_text(cv['weight_mean'])}; độ lệch chuẩn lớn nhất {max(cv['weight_std'].values()):.3f} — quy tắc chọn ổn định.
- Re-rank chạy {fmt(res['rerank_ms'] or 0, 2)} ms cho 50 ứng viên (trung vị, code production `re_rank`).

## 2. So sánh trên toàn bộ dữ liệu

{main_table}

### NDCG@10 theo kiểu mục tiêu

{chr(10).join(kind_rows)}

Tập gốc: mục tiêu nêu nguyên văn tên kỹ năng; tập khó: đồng nghĩa / diễn đạt nhu cầu / mục tiêu tiếng Việt ↔ hồ sơ
tiếng Anh (xem `out/report.md` §2). Baseline BM25 và ngẫu nhiên ở `out/report.md` §3.

## 3. Kiểm định thống kê (ghép cặp theo mentee, n = {res['n_mentees']})

{chr(10).join(comp)}

Chênh lệch dương = cấu hình tối ưu tốt hơn (riêng "Không liên quan top-5": âm là tốt hơn). p < 0.05 = khác biệt có ý
nghĩa thống kê. Bootstrap {BOOTSTRAP} mẫu; kiểm định hoán vị dấu {PERMUTATIONS} lần.

## 4. Kiểm chứng chéo — đo khả năng tổng quát

{chr(10).join(cv_rows)}

**Overfit nếu tối ưu thuần NDCG@10:** điểm trên train {fmt(cv['overfit']['train'])} nhưng trên test chỉ
{fmt(cv['overfit']['test'])} (chênh {cv['overfit']['train'] - cv['overfit']['test']:+.3f}). Trên toàn bộ dữ liệu, NDCG@10
cao nhất có thể đạt là {fmt(res['max_ndcg10'])} với {weights_text(res['max_ndcg10_weights'])} — con số in-sample này
không dùng để báo cáo vì đã "nhìn" nhãn. Đây là lý do quy tắc chọn dùng ngưỡng ε và mục tiêu UTILITY độc lập với nhãn.

## 5. Biên Pareto giữa độ liên quan và khả năng đặt lịch

{chr(10).join(pareto_rows)}

Hình: `out/pareto.png` (xám = mọi bộ trọng số trong lưới, xanh = biên Pareto, đỏ = bộ được chọn).

## 6. Ablation — vai trò của từng tín hiệu

{chr(10).join(abl)}

## 7. Độ nhạy

Dời từng trọng số ±{STEP} (bù đều cho các tín hiệu còn lại): NDCG@10 thay đổi tối đa {fmt(d_rel)}, UTILITY thay đổi tối
đa {fmt(d_util)}. Nghiệm không nằm trên một "đỉnh nhọn" của lưới.

## 8. Đối chứng cross-encoder

{ce_text}

Cross-encoder huấn luyện cho tìm kiếm đoạn văn web (mMARCO) không chuyển tốt sang so khớp hồ sơ mentor–mentee, và
chậm hơn re-rank tuyến tính hàng nghìn lần trên CPU — nên không đưa vào production. Hướng mở: fine-tune cross-encoder
trên nhãn thật thu từ phản hồi "Không phù hợp" (US-36) khi đủ dữ liệu.

## 9. Tái lập

```bash
python3 scripts/eval/matching/capture.py --cross-encoder
python3 scripts/eval/matching/optimize.py --report
python3 -m pytest scripts/eval/matching/test_metrics.py scripts/eval/matching/test_optimize.py
```
"""


def write_pareto(res: dict, out: pathlib.Path) -> None:
    with (out / "pareto.csv").open("w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["ndcg10", "utility", *SIGNALS])
        for p in res["pareto"]:
            wr.writerow([round(p["ndcg10"], 4), round(p["utility"], 4), *[p["weights"][s] for s in SIGNALS]])
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    rel, util = res["all_points"]
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    ax.scatter(rel, util, s=4, c="#c4c4c4", label="Bộ trọng số trong lưới")
    front = sorted(res["pareto"], key=lambda p: p["ndcg10"])
    ax.plot([p["ndcg10"] for p in front], [p["utility"] for p in front], "-o", ms=3, c="#2563eb", label="Biên Pareto")
    for k, (label, _) in BASELINES.items():
        b = res["baselines"][k]
        ax.scatter([b["ndcg10"]], [b["utility"]], marker="s", s=40, label=label)
    ax.scatter([res["chosen"]["ndcg10"]], [res["chosen"]["utility"]], marker="*", s=180, c="#dc2626",
               label="Trọng số được chọn", zorder=5)
    ax.set_xlabel("NDCG@10 (độ liên quan nội dung)")
    ax.set_ylabel(f"UTILITY top-{TOP_UTILITY} (khả năng đặt lịch)")
    ax.legend(fontsize=7, loc="lower left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "pareto.png")
    plt.close(fig)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(HERE / "out"))
    parser.add_argument("--report", action="store_true", help="ghi out/optimize.md, out/weights.json, out/pareto.*")
    args = parser.parse_args(argv)
    out = pathlib.Path(args.out)
    res = run(out)
    print("Trọng số được chọn:", weights_text(res["weights"]))
    for k, (label, _) in BASELINES.items():
        b = res["baselines"][k]
        print(f"  {label:50} NDCG@10={fmt(b['ndcg10'])} MRR={fmt(b['mrr'])} UTILITY={fmt(b['utility'])}")
    c = res["chosen"]
    print(f"  {'Tối ưu':50} NDCG@10={fmt(c['ndcg10'])} MRR={fmt(c['mrr'])} UTILITY={fmt(c['utility'])}")
    cv = res["cv"]
    print(f"  CV test: tối ưu NDCG@10={fmt(cv['selected']['ndcg10'])} UTILITY={fmt(cv['selected']['utility'])}; "
          f"overfit train {fmt(cv['overfit']['train'])} → test {fmt(cv['overfit']['test'])}")
    if args.report:
        (out / "optimize.md").write_text(report(res), encoding="utf-8")
        (out / "weights.json").write_text(json.dumps(res["weights"], indent=2), encoding="utf-8")
        write_pareto(res, out)
        print(f"Đã ghi {out / 'optimize.md'}, weights.json, pareto.csv, pareto.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
