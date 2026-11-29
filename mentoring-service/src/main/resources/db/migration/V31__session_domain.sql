-- Lĩnh vực của phiên (mã trong danh mục lĩnh vực, chữ thường) = lĩnh vực chính của mentor lúc đặt lịch.
-- profile-service dùng để hiện "Phiên đã dạy" và đánh giá theo từng lĩnh vực (GET /internal/mentors/{id}/domain-stats).
-- Phiên tạo trước migration này có domain NULL: được tính vào lĩnh vực chính hiện tại của mentor.
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS domain TEXT;
CREATE INDEX IF NOT EXISTS sessions_mentor_domain ON sessions (mentor_id, domain) WHERE status = 'COMPLETED';
