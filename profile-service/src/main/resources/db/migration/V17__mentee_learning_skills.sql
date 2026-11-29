-- Kỹ năng mentee MUỐN HỌC (khác `skills` = kỹ năng đã có). Đưa vào text embedding của mentee nên matching-service
-- (role matching_reader, đã có SELECT ở mức bảng) đọc cột này để gợi ý đúng mentor dạy điều mentee muốn học.
ALTER TABLE mentee_profiles
    ADD COLUMN IF NOT EXISTS learning_skills TEXT[] NOT NULL DEFAULT '{}';
