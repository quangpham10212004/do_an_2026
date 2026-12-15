# Hướng dẫn chấm cho bộ đánh giá

Mục đích: thay nhãn nháp bằng điểm của **hai người chấm độc lập**, để số liệu trong báo cáo hết "PROVISIONAL".

Nguyên tắc chung:

- Mỗi người chấm một phiếu riêng, **không bàn bạc** và không xem điểm của AI hay của người kia.
- Người chấm nên là người không viết bộ dữ liệu và không viết bộ chấm (nhờ bạn học, anh chị đi làm càng tốt).
- Mở CSV bằng Excel, lưu lại đúng định dạng CSV UTF-8.

## 1. Phỏng vấn AI (40 câu, khoảng 40 phút)

Phiếu: `phieu-cham/phong-van-nguoi-cham-1.csv`, `-2.csv`. Điền cột `diem` từ 0 đến 10 (được lẻ 0.5):

| Tiêu chí | Trọng số | 0–2 | 3–6 | 7–10 |
|---|---|---|---|---|
| Kỹ thuật | 40% | Sai hoặc lạc đề | Đúng nhưng chung chung | Đúng, nêu được đánh đổi và giới hạn |
| Kinh nghiệm | 30% | Không có ví dụ cụ thể | Một ví dụ, ít chi tiết | Dự án thực tế, số liệu, giải thích quyết định |
| Giao tiếp | 15% | Khó theo dõi | Dễ hiểu | Có cấu trúc, phù hợp người mới |
| Hướng dẫn | 15% | Không có góc nhìn hướng dẫn | Có một số chỉ dẫn | Kế hoạch rõ để dạy, gỡ vướng cho mentee |

## 2. AI Matching (234 cặp, khoảng 60 đến 90 phút)

Phiếu: `phieu-cham/matching-nguoi-cham-1.csv`, `-2.csv`. Đọc mục tiêu của mentee và kỹ năng của mentor, điền cột
`label`: **2** = rất phù hợp, **1** = phù hợp một phần, **0** = không phù hợp. Không xét giá, điểm đánh giá hay lịch.

## 3. Ghép điểm và chạy lại

```bash
python scripts/eval/interview/rater_sheets.py merge --rater1 scripts/eval/phieu-cham/phong-van-nguoi-cham-1.csv --rater2 scripts/eval/phieu-cham/phong-van-nguoi-cham-2.csv
python scripts/eval/interview/run_eval.py

python scripts/eval/matching/merge_ratings.py --rater1 scripts/eval/phieu-cham/matching-nguoi-cham-1.csv --rater2 scripts/eval/phieu-cham/matching-nguoi-cham-2.csv
python scripts/eval/matching/metrics.py --report scripts/eval/matching/out/report.md
```

Trọng số matching hiện tại được tối ưu trên nhãn nháp; sau khi có nhãn thật nên chạy lại `matching/optimize.py`.
