-- Chế tài mở rộng admin áp cùng lúc với kết luận WARNED của báo cáo tin nhắn (trước đây chỉ nhét vào ghi chú xử lý).
-- Tài khoản bị hạn chế / đình chỉ do auth-service giữ; cột này chỉ ghi lại để hiện lại trên hồ sơ kiểm duyệt.
ALTER TABLE message_reports ADD COLUMN IF NOT EXISTS sanction TEXT
    CHECK (sanction IS NULL OR sanction IN ('RESTRICTED_7D', 'SUSPENDED'));
