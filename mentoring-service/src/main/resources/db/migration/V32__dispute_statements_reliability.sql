-- Tranh chấp: (1) lời kể / bằng chứng bổ sung của từng bên, (2) admin "ghi nhận vào độ tin cậy" của bên có lỗi.

-- (1) Người mở tranh chấp đã có mô tả + link ở bảng disputes; bảng này giữ lời kể của bên CÒN LẠI (và phần bổ sung của
-- người mở) — mỗi bên một dòng, gửi lại thì ghi đè.
CREATE TABLE IF NOT EXISTS dispute_statements (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dispute_id     UUID NOT NULL REFERENCES disputes (id) ON DELETE CASCADE,
    party          TEXT NOT NULL CHECK (party IN ('MENTEE', 'MENTOR')),
    description    TEXT NOT NULL,
    evidence_links TEXT[] NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (dispute_id, party)
);

-- (2) Bên bị ghi nhận lỗi khi admin kết luận với recordReliability = true (NULL = không ghi nhận).
-- MENTOR → thêm một strike MENTOR_DISPUTE (tính vào ngưỡng tạm dừng như mọi strike);
-- MENTEE → phiên được tính là mentee không đúng giờ khi tính tỉ lệ đúng giờ trên trang hồ sơ mentee.
ALTER TABLE disputes ADD COLUMN IF NOT EXISTS reliability_party TEXT CHECK (reliability_party IN ('MENTOR', 'MENTEE'));

ALTER TABLE mentor_strikes DROP CONSTRAINT IF EXISTS mentor_strikes_reason_check;
ALTER TABLE mentor_strikes ADD CONSTRAINT mentor_strikes_reason_check
    CHECK (reason IN ('MENTOR_CANCEL', 'MENTOR_NO_SHOW', 'MENTOR_DISPUTE'));
