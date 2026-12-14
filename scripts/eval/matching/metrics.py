#!/usr/bin/env python3
"""
US-26 — chỉ số đánh giá AI Matching từ CSV đã chụp (capture.py) và sinh báo cáo scripts/eval/matching/out/report.md.

Năm cấu hình re-ranking: similarity; thêm rating; thêm kinh nghiệm; re-rank cũ đặt tay (5 tín hiệu); hybrid tối ưu
(production — thêm khớp kỹ năng, trọng số chọn bằng optimize.py). So sánh thêm model đa ngôn ngữ khi dữ liệu có cả
hai model, với cùng trọng số production.

Nhãn: mean(rater1, rater2) nếu đủ hai người chấm; một người => nhãn người đó; chưa ai chấm => draft_label (khi đó
mọi số liệu là TẠM THỜI). Thang 0/1/2. Precision@5: mentor "liên quan" khi nhãn ≥ 1.5. NDCG@10: gain = 2^nhãn - 1,
chiết khấu log2(rank + 1), IDCG từ toàn bộ nhãn của mentee đó.

    python3 scripts/eval/matching/metrics.py                       # in bảng
    python3 scripts/eval/matching/metrics.py --report scripts/eval/matching/out/report.md
"""
import argparse
import csv
import math
import pathlib
import random
import re
import sys
from datetime import date

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "matching-service"))

from app import config as _config  # noqa: E402  — chỉ đọc biến môi trường, không cần dependency nặng

RELEVANT_THRESHOLD = 1.5
SWITCH_MIN_GAIN = 0.05
# Trọng số production lấy thẳng từ matching-service (một nguồn sự thật, không chép tay).
CURRENT_WEIGHTS = {"similarity": _config.MATCH_WEIGHT_SIMILARITY, "skill": _config.MATCH_WEIGHT_SKILL,
                   "rating": _config.MATCH_WEIGHT_RATING, "experience": _config.MATCH_WEIGHT_EXPERIENCE,
                   "schedule": _config.MATCH_WEIGHT_SCHEDULE, "responsiveness": _config.MATCH_WEIGHT_RESPONSIVENESS}
OLD_WEIGHTS = {"similarity": 0.60, "rating": 0.15, "experience": 0.10, "schedule": 0.10, "responsiveness": 0.05}


def _weights_label(w: dict) -> str:
    return " / ".join(f"{w[k]:g}" for k in ("similarity", "skill", "rating", "experience", "schedule",
                                               "responsiveness") if k in w)


VARIANTS = {
    "similarity": ("Similarity (1.0)", {"similarity": 1.0}),
    "similarity_rating": ("+ Rating (0.8 / 0.2)", {"similarity": 0.8, "rating": 0.2}),
    "similarity_rating_experience": ("+ Kinh nghiệm (0.7 / 0.2 / 0.1)",
                                      {"similarity": 0.7, "rating": 0.2, "experience": 0.1}),
    "full": ("Re-rank cũ đặt tay, 5 tín hiệu (0.60 / 0.15 / 0.10 / 0.10 / 0.05)", OLD_WEIGHTS),
    "hybrid": (f"Hybrid tối ưu, 6 tín hiệu ({_weights_label(CURRENT_WEIGHTS)})", CURRENT_WEIGHTS),
}
NEUTRAL_RATING = 3.5
MIN_REVIEWS = 3
NEUTRAL_RESPONSIVENESS = 0.5
MAX_YEARS = 10


# ---------------------------------------------------------------- hàm thuần (có unit test)

def _num(value) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    return float(s)


def resolve_label(rater1, rater2, draft) -> tuple[float, str]:
    """(nhãn, nguồn): trung bình 2 người chấm > 1 người chấm > draft_label."""
    r1, r2 = _num(rater1), _num(rater2)
    if any(r is not None and r not in (0, 1, 2) for r in (r1, r2)):
        raise ValueError("Nhãn rater phải thuộc thang 0/1/2")
    if r1 is not None and r2 is not None:
        return (r1 + r2) / 2, "raters"
    if r1 is not None or r2 is not None:
        return (r1 if r1 is not None else r2), "one_rater"
    return float(_num(draft) or 0.0), "draft"


def precision_at_k(labels: list[float], k: int, threshold: float = RELEVANT_THRESHOLD) -> float:
    """Tỉ lệ mục liên quan (nhãn ≥ threshold) trong k vị trí đầu; danh sách ngắn hơn k vẫn chia cho k."""
    if k <= 0:
        raise ValueError("k phải > 0")
    return sum(1 for x in labels[:k] if x >= threshold) / k


def dcg_at_k(labels: list[float], k: int) -> float:
    return sum((2 ** rel - 1) / math.log2(i + 2) for i, rel in enumerate(labels[:k]))


def ndcg_at_k(ranked: list[float], all_labels: list[float], k: int) -> float:
    """NDCG@k; IDCG tính từ toàn bộ nhãn đã chấm của mentee (sắp giảm dần). Không có mục liên quan => 0."""
    ideal = dcg_at_k(sorted(all_labels, reverse=True), k)
    return 0.0 if ideal == 0 else dcg_at_k(ranked, k) / ideal


def weighted_score(f: dict, w: dict) -> float:
    """Tổng điểm trên cùng bộ đặc trưng, với trọng số của biến thể đang xét."""
    sim = max(0.0, min(1.0, float(f["similarity"])))
    rating = _num(f.get("rating_used"))
    if rating is None:
        rating = float(f["rating"]) if int(f["rating_count"]) >= MIN_REVIEWS else NEUTRAL_RATING
    exp = min(max(int(f["years_experience"]), 0) / MAX_YEARS, 1.0)
    responsive = _num(f.get("responsiveness"))
    if responsive is None:
        responsive = NEUTRAL_RESPONSIVENESS
    skill = _num(f.get("skill_match")) or 0.0
    return (w["similarity"] * sim + w.get("skill", 0) * skill + w.get("rating", 0) * (rating / 5)
            + w.get("experience", 0) * exp
            + w.get("schedule", 0) * float(f.get("availability_overlap") or 0)
            + w.get("responsiveness", 0) * responsive)


def rank_by(features: list[dict], w: dict) -> list[str]:
    """Mentor theo điểm giảm dần (hoà điểm: giữ thứ tự mentor key để tất định)."""
    ordered = sorted(features, key=lambda f: (-round(weighted_score(f, w), 4), f["mentor"]))
    return [f["mentor"] for f in ordered]


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


# ---------------------------------------------------------------- đọc dữ liệu + tính

def load(out: pathlib.Path):
    with (out / "suggestions.csv").open(encoding="utf-8") as fh:
        suggestions = list(csv.DictReader(fh))
    with (out / "features.csv").open(encoding="utf-8") as fh:
        features = list(csv.DictReader(fh))
    return suggestions, features


SUBSETS = ("all", "literal", "hard", "synonym", "paraphrase", "crosslang", "vi", "en")
KIND_LABELS = {"all": "Tất cả", "literal": "Gốc (nêu nguyên văn kỹ năng)", "hard": "Khó (gộp 3 kiểu)",
               "synonym": "Đồng nghĩa / viết tắt", "paraphrase": "Diễn đạt nhu cầu", "crosslang": "Việt ↔ Anh",
               "vi": "Mục tiêu tiếng Việt", "en": "Mục tiêu tiếng Anh"}
RANDOM_SHUFFLES = 300
SEED = 2026


def mrr(labels: list[float], threshold: float = RELEVANT_THRESHOLD) -> float:
    """Nghịch đảo hạng của mentor liên quan đầu tiên (0 nếu không có)."""
    for i, x in enumerate(labels):
        if x >= threshold:
            return 1 / (i + 1)
    return 0.0


_TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall((text or "").lower())


def bm25_scores(query: str, docs: dict[str, str], corpus: list[str], k1: float = 1.5, b: float = 0.75) -> dict[str, float]:
    """Okapi BM25 của `query` với từng tài liệu trong `docs`; IDF và độ dài trung bình tính trên `corpus`."""
    tok_corpus = [tokenize(d) for d in corpus]
    n = len(tok_corpus)
    avgdl = mean([len(d) for d in tok_corpus]) or 1.0
    df: dict[str, int] = {}
    for d in tok_corpus:
        for term in set(d):
            df[term] = df.get(term, 0) + 1
    q = tokenize(query)
    out = {}
    for key, text in docs.items():
        toks = tokenize(text)
        tf: dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        sc = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log((n - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5) + 1)
            sc += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(toks) / avgdl))
        out[key] = sc
    return out


def weighted_kappa(a: list[float], b: list[float], categories=(0, 1, 2)) -> float | None:
    """Cohen's kappa trọng số bậc hai giữa hai người chấm (thang thứ tự 0/1/2). None khi không đủ dữ liệu."""
    pairs = [(int(x), int(y)) for x, y in zip(a, b)]
    if not pairs:
        return None
    cats = list(categories)
    idx = {c: i for i, c in enumerate(cats)}
    k, n = len(cats), len(pairs)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in pairs:
        obs[idx[x]][idx[y]] += 1 / n
    row = [sum(obs[i]) for i in range(k)]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    weight = [[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)]
    num = sum(weight[i][j] * obs[i][j] for i in range(k) for j in range(k))
    den = sum(weight[i][j] * row[i] * col[j] for i in range(k) for j in range(k))
    return None if den == 0 else 1 - num / den


def evaluate(suggestions: list[dict], features: list[dict]) -> dict:
    import dataset
    mentees = {e["key"]: e for e in dataset.mentee_dicts()}
    mentors = {m["key"]: m for m in dataset.mentor_dicts()}
    labels: dict[str, dict[str, float]] = {}
    raters: list[tuple] = []
    sources = {"raters": 0, "one_rater": 0, "draft": 0}
    for r in suggestions:
        lab, src = resolve_label(r.get("rater1"), r.get("rater2"), r.get("draft_label"))
        labels.setdefault(r["mentee"], {})[r["mentor"]] = lab
        sources[src] += 1
        if _num(r.get("rater1")) is not None and _num(r.get("rater2")) is not None:
            raters.append((_num(r["rater1"]), _num(r["rater2"])))
    models = list(dict.fromkeys(f["model"] for f in features))
    feats: dict[tuple[str, str], list[dict]] = {}
    for f in features:
        feats.setdefault((f["model"], f["mentee"]), []).append(f)
    cur_model = models[0]  # capture.py ghi model production trước
    comparison_model = models[1] if len(models) > 1 else None

    def per_mentee(ranking: dict[str, list[str]], keys: list[str]) -> dict[str, dict[str, float]]:
        out = {}
        for e in keys:
            judged = labels[e]
            ranked = [judged.get(m, 0.0) for m in ranking[e]]  # mentor chưa chấm => 0 (an toàn)
            out[e] = {"p5": precision_at_k(ranked, 5), "ndcg10": ndcg_at_k(ranked, list(judged.values()), 10),
                      "mrr": mrr(ranked)}
        return out

    def summarize(per: dict[str, dict[str, float]], keys: list[str]) -> dict:
        return {"n": len(keys), **{k: mean([per[e][k] for e in keys]) for k in ("p5", "ndcg10", "mrr")}}

    all_m = sorted(labels)
    subsets = {
        "all": all_m,
        "literal": [e for e in all_m if mentees[e]["kind"] == "literal"],
        "hard": [e for e in all_m if mentees[e]["kind"] != "literal"],
        **{k: [e for e in all_m if mentees[e]["kind"] == k] for k in ("synonym", "paraphrase", "crosslang")},
        "vi": [e for e in all_m if mentees[e]["goal_language"] == "vi"],
        "en": [e for e in all_m if mentees[e]["goal_language"] == "en"],
    }
    res = {"sources": sources, "current_model": cur_model, "variants": {}, "models": {}, "baselines": {},
           "subset_sizes": {k: len(v) for k, v in subsets.items()}}
    for name, (_, weights) in VARIANTS.items():
        per = per_mentee({e: rank_by(feats[(cur_model, e)], weights) for e in all_m}, all_m)
        res["variants"][name] = {s: summarize(per, ms) for s, ms in subsets.items()}

    # Baseline không học: ngẫu nhiên (kỳ vọng), BM25 (từ khoá thuần trên mục tiêu ↔ kỹ năng + bio), chỉ skillMatch.
    corpus = {k: " ".join(m["skills"]) + " " + m["bio"] for k, m in mentors.items()}
    bm25 = {}
    for e in all_m:
        pool = [f["mentor"] for f in feats[(cur_model, e)]]
        sc = bm25_scores(mentees[e]["goal"] + " " + " ".join(mentees[e]["skills"]), {m: corpus[m] for m in pool},
                         list(corpus.values()))
        bm25[e] = sorted(pool, key=lambda m: (-round(sc[m], 6), m))
    rng = random.Random(SEED)
    rand_per = {}
    for e in all_m:
        pool = [f["mentor"] for f in feats[(cur_model, e)]]
        acc = {"p5": 0.0, "ndcg10": 0.0, "mrr": 0.0}
        for _ in range(RANDOM_SHUFFLES):
            order = pool[:]
            rng.shuffle(order)
            for k, v in per_mentee({e: order}, [e])[e].items():
                acc[k] += v / RANDOM_SHUFFLES
        rand_per[e] = acc
    base_per = {
        "random": rand_per,
        "bm25": per_mentee(bm25, all_m),
        "skill": per_mentee({e: rank_by(feats[(cur_model, e)], {"similarity": 0.0, "skill": 1.0}) for e in all_m}, all_m),
    }
    res["baselines"] = {k: {s: summarize(per, ms) for s, ms in subsets.items()} for k, per in base_per.items()}

    if comparison_model:
        for model in (cur_model, comparison_model):
            per = per_mentee({e: rank_by(feats[(model, e)], CURRENT_WEIGHTS) for e in all_m}, all_m)
            emb = per_mentee({e: rank_by(feats[(model, e)], {"similarity": 1.0}) for e in all_m}, all_m)
            res["models"][model] = {s: summarize(per, ms) for s, ms in subsets.items()}
            res["models"][model]["embedding_only"] = {s: summarize(emb, ms) for s, ms in subsets.items()}
    res["kappa"] = {"n": len(raters),
                    "kappa": weighted_kappa([a for a, _ in raters], [b for _, b in raters]) if raters else None,
                    "exact": mean([1.0 if a == b else 0.0 for a, b in raters]) if raters else None}
    # Trần Precision@5: số mentor liên quan của mỗi mentee có hạn (thường 1–3) nên P@5 tối đa < 1.
    res["p5_ceiling"] = mean([precision_at_k(sorted(labels[e].values(), reverse=True), 5) for e in all_m])
    res["n_pairs"] = len(suggestions)
    res["n_mentees"] = len(all_m)
    return res


BASELINE_LABELS = {"random": "Ngẫu nhiên (kỳ vọng)", "bm25": "BM25 (từ khoá: mục tiêu ↔ kỹ năng + bio)",
                   "skill": "Chỉ skillMatch (từ khoá + bảng đồng nghĩa)"}


def fmt(x: float) -> str:
    return f"{x:.3f}"


def tables(res: dict) -> str:
    cols = ("all", "literal", "hard", "synonym", "paraphrase", "crosslang")
    head = "| Cách xếp hạng | " + " | ".join(f"{KIND_LABELS[c]} (n={res['subset_sizes'][c]})" for c in cols) + " |"
    lines = ["NDCG@10 theo kiểu mục tiêu:", "", head, "|---|" + "---|" * len(cols)]
    rows = [(BASELINE_LABELS[k], res["baselines"][k]) for k in ("random", "bm25", "skill")]
    rows += [(label, res["variants"][name]) for name, (label, _) in VARIANTS.items()]
    for label, x in rows:
        lines.append(f"| {label} | " + " | ".join(fmt(x[c]["ndcg10"]) for c in cols) + " |")
    lines += ["", "Toàn bộ chỉ số trên tập all:", "", "| Cách xếp hạng | Precision@5 | NDCG@10 | MRR |", "|---|---|---|---|"]
    for label, x in rows:
        lines.append(f"| {label} | {fmt(x['all']['p5'])} | {fmt(x['all']['ndcg10'])} | {fmt(x['all']['mrr'])} |")
    out = "\n".join(lines)
    if res["models"]:
        mcols = ("all", "crosslang", "vi", "en")
        mrows = ["| Model | Cách xếp hạng | " + " | ".join(KIND_LABELS[c] for c in mcols) + " |",
                 "|---|---|" + "---|" * len(mcols)]
        for model, x in res["models"].items():
            mrows.append(f"| {model} | trọng số production | " + " | ".join(fmt(x[c]["ndcg10"]) for c in mcols) + " |")
            mrows.append(f"| {model} | chỉ embedding | "
                         + " | ".join(fmt(x["embedding_only"][c]["ndcg10"]) for c in mcols) + " |")
        out += "\n\nSo model embedding (NDCG@10):\n\n" + "\n".join(mrows)
    return out


def recommendation(res: dict) -> tuple[str, str]:
    """(khuyến nghị trọng số, khuyến nghị model)."""
    variants = res["variants"]
    best = max(VARIANTS, key=lambda name: variants[name]["all"]["ndcg10"])
    sim = variants["similarity"]["all"]["ndcg10"]
    weights = (f"Cấu hình có NDCG@10 cao nhất trên tập all là {VARIANTS[best][0]} "
               f"({fmt(variants[best]['all']['ndcg10'])}). So với chỉ similarity ({fmt(sim)}): re-rank cũ đặt tay "
               f"{variants['full']['all']['ndcg10'] - sim:+.3f}, hybrid tối ưu {variants['hybrid']['all']['ndcg10'] - sim:+.3f}. "
               f"Trên tập khó, BM25 đạt {fmt(res['baselines']['bm25']['hard']['ndcg10'])} so với chỉ embedding "
               f"{fmt(variants['similarity']['hard']['ndcg10'])}. Cách chọn trọng số, kiểm chứng chéo và kiểm định "
               "thống kê ở `out/optimize.md`.")
    if not res["models"] or not res["models"][res["current_model"]]["crosslang"]["n"]:
        return weights, "Cần kết quả của cả hai model trên tập Việt ↔ Anh để áp dụng ngưỡng chuyển model."
    cur, comparison = res["models"]
    d_m = res["models"][comparison]["crosslang"]["ndcg10"] - res["models"][cur]["crosslang"]["ndcg10"]
    model = (f"Trên tập Việt ↔ Anh (mục tiêu tiếng Việt, hồ sơ tiếng Anh), chênh lệch NDCG@10 của {comparison} so với "
             f"{cur} là {d_m:+.3f}. Ngưỡng tăng để cân nhắc chuyển từ model hiện tại là {SWITCH_MIN_GAIN}.")
    return weights, model


def kappa_text(res: dict) -> str:
    k = res["kappa"]
    if not k["n"]:
        return ("Chưa có cặp nào đủ hai người chấm. Sau khi hai thành viên chấm độc lập (phiếu `capture.py "
                "--rater-sheet`) và ghép bằng `merge_ratings.py`, mục này tự hiện Cohen's kappa trọng số bậc hai. "
                "Mức tham chiếu (Landis & Koch): 0,61–0,80 = đồng thuận tốt, > 0,80 = rất tốt.")
    return (f"{k['n']} cặp có đủ hai người chấm: Cohen's kappa trọng số bậc hai = **{fmt(k['kappa'])}**, tỉ lệ trùng "
            f"tuyệt đối {k['exact']:.0%}. Mức tham chiếu (Landis & Koch): 0,61–0,80 = tốt, > 0,80 = rất tốt.")


def label_sources(sources: dict) -> str:
    return "Nguồn nhãn: " + ", ".join(f"{name}: {count}" for name, count in sources.items() if count or name == "raters")


def report(res: dict) -> str:
    import dataset
    mentees = dataset.mentee_dicts()
    mentors = dataset.mentor_dicts()
    by_domain = {}
    for m in mentors:
        by_domain.setdefault(m["domain"], [0, 0])[0] += 1
    for e in mentees:
        by_domain.setdefault(e["domain"], [0, 0])[1] += 1
    src = res["sources"]
    provisional = src["draft"] > 0 or src["one_rater"] > 0
    w_rec, m_rec = recommendation(res)
    domain_rows = "\n".join(f"| {d} | {c[0]} | {c[1]} |" for d, c in sorted(by_domain.items()))
    vi = sum(1 for e in mentees if e["goal_language"] == "vi")
    notice = f"> {label_sources(src)}."
    if provisional:
        notice += ("\n> **TẠM THỜI (PROVISIONAL).** Cần hai người chấm độc lập cho mỗi cặp để xác nhận kết quả. "
                   "`matching-service/labels.json` dùng mã UUID và một trường `grade` cho bộ đánh giá embedding riêng.")
    return f"""# Đánh giá AI Matching (US-26 — PRD-AIM-1, PRD-AIM-3)

_Sinh tự động bởi `scripts/eval/matching/metrics.py --report` ngày {date.today().isoformat()}._

{notice}

## 1. Phương pháp

- Mỗi người chấm dùng một bản riêng của CSV xuất qua `capture.py --rater-sheet`, dựa trên `mentee_goal` và
  `mentor_skills`. Thang nhãn 2 = rất phù hợp, 1 = phù hợp một phần, 0 = không phù hợp.
  Ghép nhãn vào `rater1` và `rater2` trong `suggestions.csv` theo cặp mã `mentee`, `mentor`.
- **Nhãn dùng để tính**: trung bình rater1+rater2 khi có cả hai; một người chấm → nhãn người đó; chưa ai chấm → `draft_label`.
- **Precision@5**: tỉ lệ mentor liên quan (nhãn ≥ {RELEVANT_THRESHOLD}) trong 5 vị trí đầu.
  **NDCG@10**: gain `2^nhãn − 1`, chiết khấu `log2(hạng + 1)`, IDCG từ toàn bộ nhãn đã chấm của mentee. Báo cáo trung
  bình trên các mentee. Các hàm có unit test với ví dụ tính tay (`test_metrics.py`).
- Bản offline dùng chuẩn hoá văn bản và `matching_pipeline.re_rank` của matching-service trên bộ dữ liệu mẫu.
  Trùng lịch lấy từ lịch mẫu hằng tuần, bằng tỉ lệ ngày có khung rảnh giao với buổi mentee muốn học
  (chưa khai báo sở thích → 1.0). Mentor có dưới 3 đánh giá dùng mức fallback 3.5 trong bản offline.
  Thời gian phản hồi là dữ liệu giả lập theo mentor. Hàm production cho điểm 1 nếu trung vị ≤ 24 giờ,
  0.5 nếu trung vị > 24 và ≤ 72 giờ, 0 nếu > 72 giờ và 0.5 khi thiếu dữ liệu.
  Khớp kỹ năng (`skill_match`) tính bằng chính hàm production `ranking_signals.skill_match`.
  Bản `--source api` lưu thứ hạng API trong `suggestions.csv`. Bảng ablation tính lại thứ hạng từ
  tín hiệu trả về trong `features.csv` với cùng năm cấu hình.
- Cả năm cấu hình dùng cùng embedding (`{res['current_model']}`) và tập ứng viên, với các tín hiệu lần lượt là similarity,
  khớp kỹ năng, rating, kinh nghiệm, trùng lịch và thời gian phản hồi. Bảng so model dùng trọng số production
  cho cả hai model khi có dữ liệu. Ngưỡng so model trên tập Việt ↔ Anh là NDCG@10 tăng ≥ {SWITCH_MIN_GAIN}.
- Baseline không học: xếp ngẫu nhiên (kỳ vọng trên {RANDOM_SHUFFLES} hoán vị), BM25 (Okapi, k1 = 1.5, b = 0.75; truy vấn =
  mục tiêu + kỹ năng mentee, tài liệu = kỹ năng + bio mentor) và chỉ skillMatch.

## 2. Bộ dữ liệu

Pool mentor riêng cho đánh giá (`scripts/eval/matching/dataset.py`, seed vào hệ thống bằng `seed_eval.py`) —
`seed_demo.py` chỉ có 6 mentor đã duyệt, quá ít để đo NDCG@10. Mỗi lĩnh vực 15–17 mentor (nhiều hơn top-10), gồm
mentor gây nhiễu có chủ đích: bản sao kém (đúng chuyên môn, rating/lịch/phản hồi kém), mentor mới chưa có đánh giá,
mồi từ khoá (trùng chữ, khác chuyên môn) và mồi chung chung (nổi tiếng, chỉ dạy kỹ năng mềm). Mọi cặp cùng lĩnh vực
đều có nhãn nên mọi biến thể được chấm trên cùng tập.

Mentee chia hai tập. **Tập gốc** (30, `literal`): mục tiêu nêu nguyên văn tên kỹ năng của mentor ("học Spring Boot") —
từ khoá có lợi thế tự nhiên. **Tập khó** (26): mục tiêu viết như người dùng thật — `synonym` (viết tắt / biến thể /
tên tiếng Việt: k8s, ReactJS, golang, học máy), `paraphrase` (mô tả nhu cầu, không nêu công nghệ: "trang web tải quá
chậm trên điện thoại"), `crosslang` (mục tiêu tiếng Việt, hồ sơ mentor tiếng Anh). Không mục tiêu `paraphrase` nào chứa
cụm có trong bảng đồng nghĩa của skillMatch (`dataset.paraphrase_leaks()`, kiểm tra trong test). Lưu ý trung thực: cùng
một người viết tập khó và bảng đồng nghĩa, nên với `synonym`/`crosslang` từ khoá có lợi thế.

| Lĩnh vực | Mentor | Mentee |
|---|---|---|
{domain_rows}

{len(mentees)} mentee ({vi} mục tiêu tiếng Việt, {len(mentees) - vi} tiếng Anh; trình độ BEGINNER/INTERMEDIATE/ADVANCED;
có và không có sở thích lịch học). Bộ dữ liệu có {res['n_pairs']} cặp mentee–mentor.

## 3. Kết quả

{tables(res)}

Trần Precision@5 trên bộ nhãn hiện tại là **{fmt(res['p5_ceiling'])}**, tính bằng cách xếp hạng lý tưởng
cho từng mentee.

## 4. Diễn giải

- **Trọng số**: {w_rec}
- **Model**: {m_rec}
- **Đồng thuận người chấm**: {kappa_text(res)}
- Các nhãn đo độ phù hợp giữa mục tiêu và kỹ năng. Tác động của lịch và thời gian phản hồi lên hành vi
  đặt lịch cần được đo trên dữ liệu sử dụng thực tế.

## 5. Tái lập

```bash
pip install -r matching-service/requirements.txt          # sentence-transformers (+ asyncpg/starlette để import code)
python3 scripts/eval/matching/capture.py --cross-encoder
python3 scripts/eval/matching/metrics.py --report scripts/eval/matching/out/report.md
python3 scripts/eval/matching/optimize.py --report      # chọn trọng số, CV, Pareto, kiểm định → out/optimize.md
# Tuỳ chọn, đối chiếu với hệ thống đang chạy:
python3 scripts/eval/matching/seed_eval.py && python3 scripts/eval/matching/capture.py --source api --out /tmp/eval-api
# Tuỳ chọn, xuất phiếu chấm trống sang đường dẫn mới:
python3 scripts/eval/matching/capture.py --rater-sheet /tmp/rater-A.csv   # mỗi người một bản, chấm cột label
python3 scripts/eval/matching/merge_ratings.py --rater1 /tmp/rater-A.csv --rater2 /tmp/rater-B.csv
python3 -m pytest scripts/eval/matching/test_metrics.py scripts/eval/matching/test_optimize.py
```
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(HERE / "out"), help="thư mục chứa suggestions.csv + features.csv")
    parser.add_argument("--report", help="ghi báo cáo markdown (vd. scripts/eval/matching/out/report.md)")
    args = parser.parse_args(argv)
    res = evaluate(*load(pathlib.Path(args.out)))
    print(tables(res))
    for line in recommendation(res):
        print("- " + line)
    print(label_sources(res["sources"]))
    if args.report:
        path = pathlib.Path(args.report)
        if not path.is_absolute():
            path = ROOT / path
        path.write_text(report(res), encoding="utf-8")
        print(f"Đã ghi báo cáo → {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
