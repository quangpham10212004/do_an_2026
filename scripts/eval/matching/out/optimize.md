# Chiến lược re-ranking tối ưu — chọn trọng số bằng tối ưu có ràng buộc + kiểm chứng chéo

_Sinh tự động bởi `scripts/eval/matching/optimize.py --report` ngày 2026-12-11._

> Nguồn nhãn: raters: 0, one_rater: 0, draft: 896.
> **TẠM THỜI (PROVISIONAL)** — nhãn nháp do người viết bộ dữ liệu chấm theo nội dung. Hai người chấm độc lập cần điền `rater1`/`rater2` rồi chạy lại để xác nhận.

## 1. Kết luận

**Trọng số được chọn:** Semantic similarity 0.6 · Khớp kỹ năng 0.225 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05.

- Bộ dữ liệu: 56 mentee, 896 cặp có nhãn (mọi mentor cùng lĩnh vực), embedding `paraphrase-multilingual-MiniLM-L12-v2`.
- Kiểm soát rò rỉ: chênh lệch "khớp lịch" trung bình giữa cặp nhãn 2 và nhãn 0 = 0.031
  (sở thích lịch của mentee được hoán vị — `dataset.py`; trước khi hoán vị là 0.71, làm thổi phồng mọi cấu hình nặng về lịch).
- Không gian tìm kiếm: 26208 bộ trọng số trên simplex (bước 0.025), ràng buộc similarity ≥ 0.3,
  similarity + khớp kỹ năng ≥ 0.6, mỗi tín hiệu ≥ 0.025 (PRD-MATCH-3: mọi tín hiệu đều tham gia).
- Quy tắc chọn (khai báo trước): NDCG@10 ≥ max − 0.01, rồi UTILITY lớn nhất. UTILITY = trung bình (khớp lịch,
  rating/5, phản hồi) của top-5 — đại diện cho khả năng mentee đặt được buổi học với mentor được gợi ý.
- Kiểm chứng chéo 5-fold phân tầng theo kiểu mục tiêu × 10 lần (50 lượt chọn): trọng số chọn trên train có trung bình
  Semantic similarity 0.514 · Khớp kỹ năng 0.2795 · Rating 0.1185 · Kinh nghiệm 0.032 · Khớp lịch 0.0255 · Phản hồi 0.0305; độ lệch chuẩn lớn nhất 0.077 — quy tắc chọn ổn định.
- Re-rank chạy 0.32 ms cho 50 ứng viên (trung vị, code production `re_rank`).

## 2. So sánh trên toàn bộ dữ liệu

| Chỉ số | Chỉ semantic similarity (retrieval thuần) | Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | **Tối ưu (đề xuất)** |
|---|---|---|---|
| NDCG@10 | 0.831 | 0.643 | **0.855** |
| NDCG@5 | 0.773 | 0.527 | **0.801** |
| MRR | 0.849 | 0.614 | **0.891** |
| Precision@3 | 0.506 | 0.345 | **0.548** |
| Mentor không liên quan trong top-5 ↓ | 0.493 | 0.611 | **0.486** |
| Khớp lịch top-5 | 0.166 | 0.346 | **0.207** |
| Rating/5 top-5 | 0.837 | 0.906 | **0.876** |
| Phản hồi top-5 | 0.629 | 0.823 | **0.775** |
| UTILITY top-5 | 0.544 | 0.692 | **0.619** |

### NDCG@10 theo kiểu mục tiêu

| Kiểu mục tiêu | n | Chỉ semantic similarity (retrieval thuần) | Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | **Tối ưu** |
|---|---|---|---|---|
| Tất cả | 56 | 0.831 | 0.643 | **0.855** |
| Gốc (nêu nguyên văn kỹ năng) | 30 | 0.908 | 0.760 | **0.933** |
| Khó (gộp) | 26 | 0.741 | 0.508 | **0.765** |
| Đồng nghĩa / viết tắt | 9 | 0.808 | 0.593 | **0.915** |
| Diễn đạt nhu cầu | 12 | 0.679 | 0.501 | **0.645** |
| Việt ↔ Anh | 5 | 0.770 | 0.375 | **0.781** |

Tập gốc: mục tiêu nêu nguyên văn tên kỹ năng; tập khó: đồng nghĩa / diễn đạt nhu cầu / mục tiêu tiếng Việt ↔ hồ sơ
tiếng Anh (xem `out/report.md` §2). Baseline BM25 và ngẫu nhiên ở `out/report.md` §3.

## 3. Kiểm định thống kê (ghép cặp theo mentee, n = 56)

| So với | Chỉ số | Chênh lệch | 95% CI (bootstrap) | p (hoán vị) |
|---|---|---|---|---|
| Chỉ semantic similarity (retrieval thuần) | NDCG@10 | +0.024 | [-0.019, +0.068] | 0.2960 |
| Chỉ semantic similarity (retrieval thuần) | MRR | +0.043 | [-0.017, +0.103] | 0.1755 |
| Chỉ semantic similarity (retrieval thuần) | Không liên quan top-5 | -0.007 | [-0.043, +0.029] | 0.8505 |
| Chỉ semantic similarity (retrieval thuần) | UTILITY | +0.076 | [+0.055, +0.098] | 0.0000 |
| Chỉ semantic similarity (retrieval thuần) | Khớp lịch top-5 | +0.041 | [+0.007, +0.077] | 0.0328 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | NDCG@10 | +0.211 | [+0.158, +0.267] | 0.0000 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | MRR | +0.278 | [+0.192, +0.369] | 0.0000 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | Không liên quan top-5 | -0.125 | [-0.168, -0.082] | 0.0000 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | UTILITY | -0.072 | [-0.093, -0.054] | 0.0000 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | Khớp lịch top-5 | -0.139 | [-0.179, -0.102] | 0.0000 |

Chênh lệch dương = cấu hình tối ưu tốt hơn (riêng "Không liên quan top-5": âm là tốt hơn). p < 0.05 = khác biệt có ý
nghĩa thống kê. Bootstrap 10000 mẫu; kiểm định hoán vị dấu 10000 lần.

## 4. Kiểm chứng chéo — đo khả năng tổng quát

| Cấu hình | NDCG@10 (test) | MRR (test) | UTILITY (test) | Không liên quan top-5 (test) |
|---|---|---|---|---|
| Chỉ semantic similarity (retrieval thuần) | 0.830 | 0.849 | 0.544 | 0.493 |
| Re-rank cũ, đặt tay (0.60/0.15/0.10/0.10/0.05) | 0.643 | 0.614 | 0.692 | 0.611 |
| Quy tắc tối ưu (học trên train) | 0.835 | 0.863 | 0.620 | 0.491 |

**Overfit nếu tối ưu thuần NDCG@10:** điểm trên train 0.864 nhưng trên test chỉ
0.854 (chênh +0.010). Trên toàn bộ dữ liệu, NDCG@10
cao nhất có thể đạt là 0.864 với Semantic similarity 0.625 · Khớp kỹ năng 0.25 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 — con số in-sample này
không dùng để báo cáo vì đã "nhìn" nhãn. Đây là lý do quy tắc chọn dùng ngưỡng ε và mục tiêu UTILITY độc lập với nhãn.

## 5. Biên Pareto giữa độ liên quan và khả năng đặt lịch

| NDCG@10 | UTILITY | Trọng số |
|---|---|---|
| 0.864 | 0.600 | Semantic similarity 0.625 · Khớp kỹ năng 0.25 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.863 | 0.603 | Semantic similarity 0.6 · Khớp kỹ năng 0.275 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.861 | 0.604 | Semantic similarity 0.575 · Khớp kỹ năng 0.3 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.859 | 0.606 | Semantic similarity 0.55 · Khớp kỹ năng 0.325 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.859 | 0.608 | Semantic similarity 0.6 · Khớp kỹ năng 0.25 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.858 | 0.613 | Semantic similarity 0.5 · Khớp kỹ năng 0.35 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.858 | 0.618 | Semantic similarity 0.55 · Khớp kỹ năng 0.25 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.858 | 0.618 | Semantic similarity 0.45 · Khớp kỹ năng 0.4 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.857 | 0.619 | Semantic similarity 0.525 · Khớp kỹ năng 0.275 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.855 | 0.619 | Semantic similarity 0.6 · Khớp kỹ năng 0.225 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.853 | 0.621 | Semantic similarity 0.5 · Khớp kỹ năng 0.3 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.852 | 0.621 | Semantic similarity 0.475 · Khớp kỹ năng 0.325 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.852 | 0.621 | Semantic similarity 0.525 · Khớp kỹ năng 0.25 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.851 | 0.622 | Semantic similarity 0.625 · Khớp kỹ năng 0.2 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.851 | 0.622 | Semantic similarity 0.5 · Khớp kỹ năng 0.275 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.851 | 0.623 | Semantic similarity 0.45 · Khớp kỹ năng 0.3 · Rating 0.15 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.850 | 0.624 | Semantic similarity 0.5 · Khớp kỹ năng 0.25 · Rating 0.15 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.850 | 0.624 | Semantic similarity 0.525 · Khớp kỹ năng 0.225 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.850 | 0.625 | Semantic similarity 0.45 · Khớp kỹ năng 0.325 · Rating 0.125 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.848 | 0.625 | Semantic similarity 0.5 · Khớp kỹ năng 0.3 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.847 | 0.626 | Semantic similarity 0.45 · Khớp kỹ năng 0.35 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.847 | 0.627 | Semantic similarity 0.5 · Khớp kỹ năng 0.25 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.846 | 0.627 | Semantic similarity 0.375 · Khớp kỹ năng 0.45 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.846 | 0.627 | Semantic similarity 0.6 · Khớp kỹ năng 0.2 · Rating 0.075 · Kinh nghiệm 0.05 · Khớp lịch 0.05 · Phản hồi 0.025 |
| 0.846 | 0.628 | Semantic similarity 0.45 · Khớp kỹ năng 0.325 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.846 | 0.628 | Semantic similarity 0.525 · Khớp kỹ năng 0.25 · Rating 0.1 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.845 | 0.629 | Semantic similarity 0.4 · Khớp kỹ năng 0.4 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.844 | 0.630 | Semantic similarity 0.65 · Khớp kỹ năng 0.15 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.843 | 0.632 | Semantic similarity 0.625 · Khớp kỹ năng 0.125 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.025 |
| 0.841 | 0.632 | Semantic similarity 0.6 · Khớp kỹ năng 0.175 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.841 | 0.634 | Semantic similarity 0.55 · Khớp kỹ năng 0.2 · Rating 0.125 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.840 | 0.635 | Semantic similarity 0.575 · Khớp kỹ năng 0.175 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.839 | 0.637 | Semantic similarity 0.575 · Khớp kỹ năng 0.175 · Rating 0.125 · Kinh nghiệm 0.05 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.839 | 0.644 | Semantic similarity 0.55 · Khớp kỹ năng 0.175 · Rating 0.15 · Kinh nghiệm 0.05 · Khớp lịch 0.05 · Phản hồi 0.025 |
| 0.830 | 0.646 | Semantic similarity 0.55 · Khớp kỹ năng 0.2 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.827 | 0.647 | Semantic similarity 0.55 · Khớp kỹ năng 0.2 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.025 |
| 0.824 | 0.648 | Semantic similarity 0.5 · Khớp kỹ năng 0.175 · Rating 0.225 · Kinh nghiệm 0.025 · Khớp lịch 0.025 · Phản hồi 0.05 |
| 0.823 | 0.650 | Semantic similarity 0.575 · Khớp kỹ năng 0.15 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.822 | 0.651 | Semantic similarity 0.525 · Khớp kỹ năng 0.15 · Rating 0.225 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.025 |
| 0.821 | 0.651 | Semantic similarity 0.55 · Khớp kỹ năng 0.175 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.818 | 0.652 | Semantic similarity 0.525 · Khớp kỹ năng 0.175 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.818 | 0.653 | Semantic similarity 0.5 · Khớp kỹ năng 0.2 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.817 | 0.653 | Semantic similarity 0.65 · Khớp kỹ năng 0.1 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.816 | 0.654 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.2 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.815 | 0.657 | Semantic similarity 0.625 · Khớp kỹ năng 0.1 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.812 | 0.659 | Semantic similarity 0.525 · Khớp kỹ năng 0.2 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.05 |
| 0.811 | 0.660 | Semantic similarity 0.5 · Khớp kỹ năng 0.2 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.075 |
| 0.808 | 0.661 | Semantic similarity 0.45 · Khớp kỹ năng 0.25 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.05 |
| 0.807 | 0.662 | Semantic similarity 0.55 · Khớp kỹ năng 0.175 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.1 |
| 0.807 | 0.662 | Semantic similarity 0.525 · Khớp kỹ năng 0.225 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.075 |
| 0.804 | 0.665 | Semantic similarity 0.575 · Khớp kỹ năng 0.175 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.125 |
| 0.804 | 0.665 | Semantic similarity 0.55 · Khớp kỹ năng 0.15 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.05 |
| 0.801 | 0.665 | Semantic similarity 0.45 · Khớp kỹ năng 0.175 · Rating 0.25 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.800 | 0.668 | Semantic similarity 0.475 · Khớp kỹ năng 0.15 · Rating 0.25 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.05 |
| 0.798 | 0.668 | Semantic similarity 0.525 · Khớp kỹ năng 0.15 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.05 |
| 0.797 | 0.669 | Semantic similarity 0.475 · Khớp kỹ năng 0.275 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.1 |
| 0.795 | 0.670 | Semantic similarity 0.5 · Khớp kỹ năng 0.2 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.1 |
| 0.795 | 0.672 | Semantic similarity 0.45 · Khớp kỹ năng 0.25 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.075 |
| 0.794 | 0.672 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.15 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.075 |
| 0.794 | 0.672 | Semantic similarity 0.45 · Khớp kỹ năng 0.275 · Rating 0.025 · Kinh nghiệm 0.05 · Khớp lịch 0.1 · Phản hồi 0.1 |
| 0.789 | 0.674 | Semantic similarity 0.45 · Khớp kỹ năng 0.25 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.1 |
| 0.789 | 0.675 | Semantic similarity 0.525 · Khớp kỹ năng 0.175 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.1 |
| 0.787 | 0.678 | Semantic similarity 0.475 · Khớp kỹ năng 0.175 · Rating 0.175 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.075 |
| 0.779 | 0.679 | Semantic similarity 0.4 · Khớp kỹ năng 0.2 · Rating 0.225 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.075 |
| 0.779 | 0.681 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.1 |
| 0.774 | 0.681 | Semantic similarity 0.5 · Khớp kỹ năng 0.175 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.1 |
| 0.774 | 0.681 | Semantic similarity 0.55 · Khớp kỹ năng 0.175 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.771 | 0.683 | Semantic similarity 0.5 · Khớp kỹ năng 0.2 · Rating 0.025 · Kinh nghiệm 0.05 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.770 | 0.684 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.765 | 0.685 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.764 | 0.687 | Semantic similarity 0.5 · Khớp kỹ năng 0.175 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.759 | 0.687 | Semantic similarity 0.45 · Khớp kỹ năng 0.2 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.759 | 0.687 | Semantic similarity 0.475 · Khớp kỹ năng 0.175 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.125 |
| 0.758 | 0.689 | Semantic similarity 0.5 · Khớp kỹ năng 0.175 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.1 |
| 0.753 | 0.690 | Semantic similarity 0.475 · Khớp kỹ năng 0.2 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.747 | 0.690 | Semantic similarity 0.5 · Khớp kỹ năng 0.175 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.746 | 0.691 | Semantic similarity 0.45 · Khớp kỹ năng 0.2 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.743 | 0.691 | Semantic similarity 0.475 · Khớp kỹ năng 0.175 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.741 | 0.691 | Semantic similarity 0.425 · Khớp kỹ năng 0.2 · Rating 0.075 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.739 | 0.693 | Semantic similarity 0.525 · Khớp kỹ năng 0.15 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.1 |
| 0.735 | 0.693 | Semantic similarity 0.4 · Khớp kỹ năng 0.225 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.728 | 0.694 | Semantic similarity 0.375 · Khớp kỹ năng 0.225 · Rating 0.075 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.723 | 0.694 | Semantic similarity 0.575 · Khớp kỹ năng 0.1 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.722 | 0.696 | Semantic similarity 0.4 · Khớp kỹ năng 0.225 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.05 · Phản hồi 0.275 |
| 0.718 | 0.696 | Semantic similarity 0.4 · Khớp kỹ năng 0.2 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.225 |
| 0.716 | 0.696 | Semantic similarity 0.4 · Khớp kỹ năng 0.2 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.125 · Phản hồi 0.175 |
| 0.715 | 0.698 | Semantic similarity 0.375 · Khớp kỹ năng 0.225 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.25 |
| 0.713 | 0.698 | Semantic similarity 0.35 · Khớp kỹ năng 0.25 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.075 · Phản hồi 0.275 |
| 0.707 | 0.700 | Semantic similarity 0.4 · Khớp kỹ năng 0.2 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.225 |
| 0.696 | 0.702 | Semantic similarity 0.55 · Khớp kỹ năng 0.1 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.692 | 0.702 | Semantic similarity 0.5 · Khớp kỹ năng 0.1 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.685 | 0.702 | Semantic similarity 0.425 · Khớp kỹ năng 0.175 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.1 · Phản hồi 0.225 |
| 0.684 | 0.704 | Semantic similarity 0.475 · Khớp kỹ năng 0.125 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.679 | 0.705 | Semantic similarity 0.6 · Khớp kỹ năng 0.075 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.679 | 0.708 | Semantic similarity 0.6 · Khớp kỹ năng 0.05 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.675 | 0.708 | Semantic similarity 0.525 · Khớp kỹ năng 0.1 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.15 |
| 0.667 | 0.709 | Semantic similarity 0.55 · Khớp kỹ năng 0.075 · Rating 0.05 · Kinh nghiệm 0.05 · Khớp lịch 0.15 · Phản hồi 0.125 |
| 0.657 | 0.711 | Semantic similarity 0.5 · Khớp kỹ năng 0.1 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.15 |
| 0.652 | 0.711 | Semantic similarity 0.55 · Khớp kỹ năng 0.05 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.1 |
| 0.651 | 0.712 | Semantic similarity 0.6 · Khớp kỹ năng 0.05 · Rating 0.025 · Kinh nghiệm 0.05 · Khớp lịch 0.15 · Phản hồi 0.125 |
| 0.649 | 0.712 | Semantic similarity 0.525 · Khớp kỹ năng 0.075 · Rating 0.075 · Kinh nghiệm 0.05 · Khớp lịch 0.15 · Phản hồi 0.125 |
| 0.642 | 0.713 | Semantic similarity 0.55 · Khớp kỹ năng 0.05 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.635 | 0.714 | Semantic similarity 0.475 · Khớp kỹ năng 0.125 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.2 |
| 0.633 | 0.714 | Semantic similarity 0.6 · Khớp kỹ năng 0.025 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.625 | 0.714 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.1 |
| 0.623 | 0.715 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.125 · Kinh nghiệm 0.025 · Khớp lịch 0.125 · Phản hồi 0.125 |
| 0.621 | 0.716 | Semantic similarity 0.575 · Khớp kỹ năng 0.05 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.15 |
| 0.620 | 0.718 | Semantic similarity 0.6 · Khớp kỹ năng 0.025 · Rating 0.075 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.125 |
| 0.607 | 0.720 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.1 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.125 |
| 0.600 | 0.720 | Semantic similarity 0.6 · Khớp kỹ năng 0.025 · Rating 0.05 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.15 |
| 0.588 | 0.722 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.025 · Kinh nghiệm 0.05 · Khớp lịch 0.175 · Phản hồi 0.15 |
| 0.567 | 0.722 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.025 · Kinh nghiệm 0.05 · Khớp lịch 0.15 · Phản hồi 0.175 |
| 0.562 | 0.723 | Semantic similarity 0.575 · Khớp kỹ năng 0.025 · Rating 0.025 · Kinh nghiệm 0.025 · Khớp lịch 0.15 · Phản hồi 0.2 |

Hình: `out/pareto.png` (xám = mọi bộ trọng số trong lưới, xanh = biên Pareto, đỏ = bộ được chọn).

## 6. Ablation — vai trò của từng tín hiệu

| Bỏ tín hiệu | NDCG@10 | NDCG@5 | MRR | UTILITY | Không liên quan top-5 |
|---|---|---|---|---|---|
| (không bỏ — đầy đủ) | 0.855 | 0.801 | 0.891 | 0.619 | 0.486 |
| − Semantic similarity | 0.741 | 0.675 | 0.755 | 0.651 | 0.539 |
| − Khớp kỹ năng | 0.779 | 0.707 | 0.798 | 0.649 | 0.525 |
| − Rating | 0.847 | 0.806 | 0.879 | 0.613 | 0.475 |
| − Kinh nghiệm | 0.841 | 0.799 | 0.869 | 0.613 | 0.479 |
| − Khớp lịch | 0.858 | 0.806 | 0.895 | 0.608 | 0.482 |
| − Phản hồi | 0.870 | 0.819 | 0.888 | 0.575 | 0.475 |

## 7. Độ nhạy

Dời từng trọng số ±0.025 (bù đều cho các tín hiệu còn lại): NDCG@10 thay đổi tối đa 0.019, UTILITY thay đổi tối
đa 0.010. Nghiệm không nằm trên một "đỉnh nhọn" của lưới.

## 8. Đối chứng cross-encoder

| Cấu hình | NDCG@10 | MRR | UTILITY | Độ trễ |
|---|---|---|---|---|
| Re-rank tối ưu (bi-encoder + tín hiệu) | 0.855 | 0.891 | 0.619 | 0.32 ms / 50 ứng viên |
| Chỉ cross-encoder | 0.704 | 0.671 | 0.542 | ≈ 1912 ms / 50 ứng viên |
| Cross-encoder thay similarity trong công thức | 0.780 | 0.784 | 0.571 | như trên |

Model `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` đo trên CPU (38.24 ms/cặp).

Cross-encoder huấn luyện cho tìm kiếm đoạn văn web (mMARCO) không chuyển tốt sang so khớp hồ sơ mentor–mentee, và
chậm hơn re-rank tuyến tính hàng nghìn lần trên CPU — nên không đưa vào production. Hướng mở: fine-tune cross-encoder
trên nhãn thật thu từ phản hồi "Không phù hợp" (US-36) khi đủ dữ liệu.

## 9. Tái lập

```bash
python3 scripts/eval/matching/capture.py --cross-encoder
python3 scripts/eval/matching/optimize.py --report
python3 -m pytest scripts/eval/matching/test_metrics.py scripts/eval/matching/test_optimize.py
```
