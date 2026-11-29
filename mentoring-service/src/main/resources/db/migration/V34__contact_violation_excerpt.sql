-- Nội dung phát hiện (đã che) của mỗi lượt vi phạm thông tin liên hệ, để admin thấy người dùng thực sự viết gì thay vì chỉ loại.
-- Đã qua MessageRules.mask (SĐT, email, đường dẫn ngoài, tài khoản mạng xã hội đều bị che), tối đa 200 ký tự. Lượt cũ trước migration
-- này để NULL (giao diện chỉ hiện tên loại thông tin liên hệ).
ALTER TABLE contact_violations ADD COLUMN IF NOT EXISTS masked_excerpt TEXT;
