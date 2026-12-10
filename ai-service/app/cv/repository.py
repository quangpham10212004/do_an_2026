"""Truy cập bảng cv_documents (ai_db)."""
import json
from uuid import UUID

import asyncpg

from app.cv.models import ConfirmedFields, ParsedCv
from app.db import Db

OPENAI_PROVIDER = "OPENAI"


async def insert(conn: Db, user_id: UUID, file_name: str, storage_path: str, raw_text: str, parsed: ParsedCv,
                 engine: str, consent_external_ai: bool) -> asyncpg.Record:
    # CV mới là bản đang dùng: bỏ dấu "đã chọn" của các bản cũ (không có dấu = bản mới nhất còn file).
    await conn.execute("UPDATE cv_documents SET is_active = false WHERE user_id = $1 AND is_active", user_id)
    return await conn.fetchrow(
        """INSERT INTO cv_documents (user_id, file_name, storage_path, raw_text, parsed_json, engine,
                                     consent_external_ai, external_ai_provider)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING *""",
        user_id, file_name, storage_path, raw_text, parsed.model_dump_json(by_alias=True), engine,
        consent_external_ai, OPENAI_PROVIDER if consent_external_ai else None)


def allows_openai(cv: asyncpg.Record) -> bool:
    return cv["consent_external_ai"] and cv["external_ai_provider"] == OPENAI_PROVIDER


async def find(conn: Db, cv_id: UUID) -> asyncpg.Record | None:
    return await conn.fetchrow("SELECT * FROM cv_documents WHERE id = $1", cv_id)


def parsed_of(cv: asyncpg.Record) -> ParsedCv:
    return ParsedCv.model_validate(json.loads(cv["parsed_json"]))


def confirmed_of(cv: asyncpg.Record) -> ConfirmedFields | None:
    """US-20 — trường người dùng đã duyệt; None nếu chưa duyệt (kể cả CV tải trước Sprint 2)."""
    raw = cv["confirmed_fields"]
    return None if raw is None else ConfirmedFields.model_validate(json.loads(raw))


def chat_context_of(cv: asyncpg.Record) -> ParsedCv:
    """Ngữ cảnh CV cho chatbot: trường đã duyệt; hội thoại cũ (bắt đầu trước bước duyệt) dùng kết quả parse."""
    confirmed = confirmed_of(cv)
    return confirmed.as_parsed() if confirmed is not None else parsed_of(cv)


async def set_confirmed(conn: Db, cv_id: UUID, fields: ConfirmedFields) -> asyncpg.Record:
    return await conn.fetchrow(
        """UPDATE cv_documents SET confirmed_fields = $2, confirmed_at = now() WHERE id = $1 RETURNING *""",
        cv_id, fields.model_dump_json(by_alias=True))


async def latest_for_user(conn: Db, user_id: UUID) -> asyncpg.Record | None:
    return await conn.fetchrow(
        "SELECT * FROM cv_documents WHERE user_id = $1 ORDER BY created_at DESC LIMIT 1", user_id)


async def confirmed_for_external_ai(conn: Db, user_id: UUID) -> ConfirmedFields | None:
    """
    v2.1 — ngữ cảnh soạn câu hỏi phỏng vấn: trường đã xác nhận của CV mới nhất mà người dùng ĐỒNG Ý gửi AI bên ngoài
    (US-19); CV không đồng ý hoặc chưa xác nhận => None (câu hỏi không dựa vào CV).
    """
    cv = await conn.fetchrow(
        """SELECT confirmed_fields FROM cv_documents
            WHERE user_id = $1 AND consent_external_ai AND external_ai_provider = $2 AND confirmed_fields IS NOT NULL
            ORDER BY created_at DESC LIMIT 1""", user_id, OPENAI_PROVIDER)
    return None if cv is None else confirmed_of(cv)


async def list_for_user(conn: Db, user_id: UUID) -> list[asyncpg.Record]:
    return await conn.fetch(
        """SELECT d.id, d.file_name, d.created_at, d.consent_external_ai, d.external_ai_provider, d.purged_at, d.is_active,
                  COALESCE(c.added_skills, '{}') AS added_skills
             FROM cv_documents d LEFT JOIN enrichment_conversations c ON c.cv_id = d.id
            WHERE d.user_id = $1 ORDER BY d.created_at DESC""", user_id)


async def set_active(conn: Db, user_id: UUID, cv_id: UUID) -> None:
    """Đánh dấu một CV là bản đang dùng (bỏ dấu các bản khác của cùng người dùng). Gọi trong transaction."""
    await conn.execute("UPDATE cv_documents SET is_active = false WHERE user_id = $1 AND is_active", user_id)
    await conn.execute("UPDATE cv_documents SET is_active = true WHERE id = $1 AND user_id = $2", cv_id, user_id)


async def delete(conn: Db, cv_id: UUID) -> None:
    await conn.execute("DELETE FROM cv_documents WHERE id = $1", cv_id)


async def purge_before(conn: Db, before) -> list[asyncpg.Record]:
    """
    US-45 (PRD-CV-6) — CV tải lên trước `before` chưa bị xoá dữ liệu: xoá văn bản gốc; kết quả parse giữ lại chỉ khi người
    dùng đã xác nhận (confirmed_fields — thay parsed_json bằng chính phần đã xác nhận), ngược lại xoá. Trả (id, user_id,
    storage_path) để xoá file sau transaction.
    """
    return await conn.fetch(
        """UPDATE cv_documents
              SET raw_text = '', purged_at = now(),
                  parsed_json = CASE WHEN confirmed_fields IS NULL THEN '{}'::jsonb ELSE parsed_json END
            WHERE purged_at IS NULL AND created_at < $1
        RETURNING id, user_id, storage_path""", before)
