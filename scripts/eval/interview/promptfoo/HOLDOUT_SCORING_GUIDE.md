# Hướng dẫn chấm 12 câu phỏng vấn MentorHub

Mỗi người dùng một phiếu riêng và tự chấm cả 12 câu. Đọc `cau_hoi` và `cau_tra_loi`, rồi chấm
bốn tiêu chí dưới đây từ **0 đến 10**. Điền **một điểm tổng** vào cột `diem`. Có thể ghi một lý do
ngắn vào `ghi_chu`. Khi lưu, chọn CSV UTF-8 và giữ nguyên cột `id`.

## Cách cho điểm

| Tiêu chí | 0–2 | 3–6 | 7–10 |
| --- | --- | --- | --- |
| **Kỹ thuật · 40%** | Sai trọng tâm, có lỗi cơ bản hoặc thiếu nội dung liên quan | Đúng một phần hoặc nêu hướng làm còn chung chung | Trả lời đúng trọng tâm và giải thích cơ chế, điều kiện áp dụng hoặc đánh đổi |
| **Chiều sâu · 30%** | Hầu như thiếu lý do hoặc ví dụ | Có lý do hoặc ví dụ, nhưng cách ra quyết định hay kiểm chứng còn mơ hồ | Giải thích rõ vì sao chọn cách làm, cách kiểm chứng, phương án khác hoặc kết quả cụ thể |
| **Giao tiếp · 15%** | Khó hiểu hoặc khó theo dõi | Hiểu được ý chính dù trình bày còn rời rạc | Mạch lạc, có trình tự và dùng từ phù hợp người nghe |
| **Hướng dẫn · 15%** | Thiếu bằng chứng về cách hướng dẫn người học | Có gợi ý, chia bước hoặc phản hồi hữu ích | Có cách dạy phù hợp trình độ và cách kiểm tra người học hiểu hoặc tiến bộ |

Chọn đầu khoảng khi bằng chứng còn ít, chọn cuối khoảng khi bằng chứng rõ và đầy đủ. Chấm theo
nội dung người trả lời thực sự đưa ra. Một câu ngắn, một ví dụ giả định có lập luận tốt, hoặc một
cách làm đúng khác bảng gợi ý đều có thể đạt điểm cao. Bỏ qua từ đệm và lỗi chép lời nhỏ.

**Điểm tổng = Kỹ thuật × 0,40 + Chiều sâu × 0,30 + Giao tiếp × 0,15 + Hướng dẫn × 0,15.**

Ví dụ, bốn điểm **7, 6, 8, 4** theo thứ tự trên cho điểm tổng **6,4/10**. Làm tròn điểm tổng đến
một chữ số thập phân và ghi `6.4` vào `diem`.

## Gợi ý đọc từng câu

| ID | Điều cần tìm trong câu trả lời |
| --- | --- |
| H01 | API đặt lịch có cách đặt tên tài nguyên, chọn mã HTTP, phân trang và quản lý phiên bản hợp lý. Ghi nhận cách xử lý yêu cầu gửi lại nếu có. |
| H02 | Nêu khi nào nên dùng cache, xử lý cache miss và cập nhật cache khi dữ liệu gốc đổi. Ghi nhận lập luận về dữ liệu cũ hoặc cách đo hiệu quả. |
| H03 | Phân biệt xác thực với phân quyền. Tìm cơ chế bảo vệ tài nguyên và ví dụ kiểm tra một người có quyền truy cập dữ liệu của người khác hay không. |
| H04 | Giải thích loại state nào nên giữ trong component, chia sẻ qua Context hoặc quản lý bằng thư viện. Tìm lý do theo phạm vi sử dụng hoặc tần suất cập nhật. |
| H05 | Liên hệ một chỉ số hiệu năng với nguyên nhân, cách cải thiện và cách đo lại. Chấp nhận mô tả đúng ý nghĩa của chỉ số bằng lời. |
| H06 | Tìm cách giảm kích thước image, tận dụng layer cache và chạy container an toàn. Xem giải pháp đưa ra có tác động đến image cuối hay không. |
| H07 | Tìm chỉ số cần theo dõi, điều kiện cảnh báo và hành động khi có sự cố. Ghi nhận cách xác nhận sự cố hoặc hướng dẫn người trực xử lý. |
| H08, H09 | Dùng cùng tiêu chí cho hai câu. Xem chỉ số có phản ánh hiệu quả trên nhóm hiếm không, vì sao chọn chỉ số đó và cách đánh giá có giữ được dữ liệu đại diện không. |
| H10 | Tìm cách chia trách nhiệm giữa giao diện, ViewModel và tầng dữ liệu. Ghi nhận luồng đọc hoặc đồng bộ khi mất mạng và giới hạn được nêu rõ. |
| H11 | Tìm lộ trình phù hợp cho người mới, bài tập hoặc dự án tăng dần độ khó, cách phản hồi và cách kiểm tra tiến bộ để điều chỉnh. |
| H12 | Tìm cách thu thập dấu hiệu, đặt và kiểm chứng giả thuyết, rồi xác nhận bản sửa qua kiểm thử tái hiện hoặc kiểm thử hồi quy. |

Gợi ý dùng để nhận diện bằng chứng. Điểm từng tiêu chí dựa trên chất lượng của phần trả lời cho
câu hỏi đó. Hai người hoàn tất phiếu riêng trước khi trao đổi điểm.
