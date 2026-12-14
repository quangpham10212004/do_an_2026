# Đánh giá AI Matching (US-26 — PRD-AIM-1, PRD-AIM-3)

_Sinh tự động bởi `scripts/eval/matching/metrics.py --report` ngày 2026-12-11._

> Nguồn nhãn: raters: 0, draft: 896.
> **TẠM THỜI (PROVISIONAL).** Cần hai người chấm độc lập cho mỗi cặp để xác nhận kết quả. `matching-service/labels.json` dùng mã UUID và một trường `grade` cho bộ đánh giá embedding riêng.

## 1. Phương pháp

- Mỗi người chấm dùng một bản riêng của CSV xuất qua `capture.py --rater-sheet`, dựa trên `mentee_goal` và
  `mentor_skills`. Thang nhãn 2 = rất phù hợp, 1 = phù hợp một phần, 0 = không phù hợp.
  Ghép nhãn vào `rater1` và `rater2` trong `suggestions.csv` theo cặp mã `mentee`, `mentor`.
- **Nhãn dùng để tính**: trung bình rater1+rater2 khi có cả hai; một người chấm → nhãn người đó; chưa ai chấm → `draft_label`.
- **Precision@5**: tỉ lệ mentor liên quan (nhãn ≥ 1.5) trong 5 vị trí đầu.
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
- Cả năm cấu hình dùng cùng embedding (`paraphrase-multilingual-MiniLM-L12-v2`) và tập ứng viên, với các tín hiệu lần lượt là similarity,
  khớp kỹ năng, rating, kinh nghiệm, trùng lịch và thời gian phản hồi. Bảng so model dùng trọng số production
  cho cả hai model khi có dữ liệu. Ngưỡng so model trên tập Việt ↔ Anh là NDCG@10 tăng ≥ 0.05.
- Baseline không học: xếp ngẫu nhiên (kỳ vọng trên 300 hoán vị), BM25 (Okapi, k1 = 1.5, b = 0.75; truy vấn =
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
| backend | 17 | 16 |
| data | 16 | 12 |
| devops | 15 | 9 |
| frontend | 16 | 12 |
| mobile | 15 | 7 |

56 mentee (35 mục tiêu tiếng Việt, 21 tiếng Anh; trình độ BEGINNER/INTERMEDIATE/ADVANCED;
có và không có sở thích lịch học). Bộ dữ liệu có 896 cặp mentee–mentor.

## 3. Kết quả

NDCG@10 theo kiểu mục tiêu:

| Cách xếp hạng | Tất cả (n=56) | Gốc (nêu nguyên văn kỹ năng) (n=30) | Khó (gộp 3 kiểu) (n=26) | Đồng nghĩa / viết tắt (n=9) | Diễn đạt nhu cầu (n=12) | Việt ↔ Anh (n=5) |
|---|---|---|---|---|---|---|
| Ngẫu nhiên (kỳ vọng) | 0.388 | 0.400 | 0.374 | 0.387 | 0.369 | 0.360 |
| BM25 (từ khoá: mục tiêu ↔ kỹ năng + bio) | 0.751 | 0.924 | 0.552 | 0.599 | 0.644 | 0.249 |
| Chỉ skillMatch (từ khoá + bảng đồng nghĩa) | 0.716 | 0.891 | 0.513 | 0.777 | 0.272 | 0.616 |
| Similarity (1.0) | 0.831 | 0.908 | 0.741 | 0.808 | 0.679 | 0.770 |
| + Rating (0.8 / 0.2) | 0.818 | 0.909 | 0.713 | 0.776 | 0.711 | 0.607 |
| + Kinh nghiệm (0.7 / 0.2 / 0.1) | 0.775 | 0.884 | 0.649 | 0.709 | 0.658 | 0.519 |
| Re-rank cũ đặt tay, 5 tín hiệu (0.60 / 0.15 / 0.10 / 0.10 / 0.05) | 0.646 | 0.760 | 0.515 | 0.593 | 0.514 | 0.375 |
| Hybrid tối ưu, 6 tín hiệu (0.6 / 0.225 / 0.075 / 0.025 / 0.025 / 0.05) | 0.855 | 0.933 | 0.765 | 0.915 | 0.645 | 0.781 |

Toàn bộ chỉ số trên tập all:

| Cách xếp hạng | Precision@5 | NDCG@10 | MRR |
|---|---|---|---|
| Ngẫu nhiên (kỳ vọng) | 0.126 | 0.388 | 0.316 |
| BM25 (từ khoá: mục tiêu ↔ kỹ năng + bio) | 0.300 | 0.751 | 0.765 |
| Chỉ skillMatch (từ khoá + bảng đồng nghĩa) | 0.314 | 0.716 | 0.751 |
| Similarity (1.0) | 0.343 | 0.831 | 0.849 |
| + Rating (0.8 / 0.2) | 0.336 | 0.818 | 0.829 |
| + Kinh nghiệm (0.7 / 0.2 / 0.1) | 0.296 | 0.775 | 0.799 |
| Re-rank cũ đặt tay, 5 tín hiệu (0.60 / 0.15 / 0.10 / 0.10 / 0.05) | 0.261 | 0.646 | 0.614 |
| Hybrid tối ưu, 6 tín hiệu (0.6 / 0.225 / 0.075 / 0.025 / 0.025 / 0.05) | 0.354 | 0.855 | 0.891 |

So model embedding (NDCG@10):

| Model | Cách xếp hạng | Tất cả | Việt ↔ Anh | Mục tiêu tiếng Việt | Mục tiêu tiếng Anh |
|---|---|---|---|---|---|
| paraphrase-multilingual-MiniLM-L12-v2 | trọng số production | 0.855 | 0.781 | 0.863 | 0.842 |
| paraphrase-multilingual-MiniLM-L12-v2 | chỉ embedding | 0.831 | 0.770 | 0.825 | 0.840 |
| all-MiniLM-L6-v2 | trọng số production | 0.800 | 0.337 | 0.757 | 0.872 |
| all-MiniLM-L6-v2 | chỉ embedding | 0.757 | 0.122 | 0.689 | 0.870 |

Trần Precision@5 trên bộ nhãn hiện tại là **0.400**, tính bằng cách xếp hạng lý tưởng
cho từng mentee.

## 4. Diễn giải

- **Trọng số**: Cấu hình có NDCG@10 cao nhất trên tập all là Hybrid tối ưu, 6 tín hiệu (0.6 / 0.225 / 0.075 / 0.025 / 0.025 / 0.05) (0.855). So với chỉ similarity (0.831): re-rank cũ đặt tay -0.184, hybrid tối ưu +0.024. Trên tập khó, BM25 đạt 0.552 so với chỉ embedding 0.741. Cách chọn trọng số, kiểm chứng chéo và kiểm định thống kê ở `out/optimize.md`.
- **Model**: Trên tập Việt ↔ Anh (mục tiêu tiếng Việt, hồ sơ tiếng Anh), chênh lệch NDCG@10 của all-MiniLM-L6-v2 so với paraphrase-multilingual-MiniLM-L12-v2 là -0.444. Ngưỡng tăng để cân nhắc chuyển từ model hiện tại là 0.05.
- **Đồng thuận người chấm**: Chưa có cặp nào đủ hai người chấm. Sau khi hai thành viên chấm độc lập (phiếu `capture.py --rater-sheet`) và ghép bằng `merge_ratings.py`, mục này tự hiện Cohen's kappa trọng số bậc hai. Mức tham chiếu (Landis & Koch): 0,61–0,80 = đồng thuận tốt, > 0,80 = rất tốt.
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
