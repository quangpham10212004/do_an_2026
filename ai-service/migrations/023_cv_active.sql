-- 023 — CV "đang dùng" (AI dùng bản này để gợi ý và điền hồ sơ). Không có CV nào được đánh dấu = bản mới nhất còn file.
-- Tải CV mới lên thì bỏ dấu của các bản cũ (bản mới là bản đang dùng); người dùng chọn lại bằng PUT /api/ai/cv/{id}/active.
ALTER TABLE cv_documents ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT false;
CREATE UNIQUE INDEX IF NOT EXISTS uq_cv_documents_active_per_user ON cv_documents (user_id) WHERE is_active;
