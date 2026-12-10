"""
Façade chọn engine parse CV: OpenAI khi có API key VÀ người dùng đồng ý gửi CV ra ngoài (US-19),
ngược lại rule-based; OpenAI lỗi => fallback rule-based.
CV chứa mẫu prompt injection (cv/safety.py) => luôn rule-based và bị làm sạch.
"""
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from app import engines
from app.cv import openai_parser, rule_based, safety
from app.cv.extractor import extract_text
from app.cv.models import ParsedCv
from app.llm.openai import get_client


@dataclass(frozen=True)
class CvParseResult:
    raw_text: str
    parsed: ParsedCv
    engine: str
    fallback_used: bool
    flags: tuple[str, ...] = ()


def engine_for(preferred: str | None, allow_external: bool) -> str:
    """
    US-19 — không có đồng ý gửi AI bên ngoài => luôn RULE_BASED, KHÔNG hỏi tới client OpenAI. Dùng chung cho
    parse CV và mọi lượt chatbot enrichment của CV đó.
    """
    return engines.select(preferred) if allow_external else engines.RULE_BASED


def _parse(engine: str, pdf_bytes: bytes) -> CvParseResult:
    text = extract_text(pdf_bytes)
    flags = safety.scan(text)
    if flags:
        # CV chứa câu lệnh nhắm vào AI: không gửi văn bản này tới OpenAI.
        engine = engines.RULE_BASED
    if engine == engines.OPENAI:
        parsed, fallback = openai_parser.parse(get_client("cv"), text)
    else:
        parsed, fallback = rule_based.parse(text), False
    if flags or fallback:
        parsed = safety.sanitize(parsed)
    return CvParseResult(raw_text=text, parsed=parsed, engine=engine, fallback_used=fallback, flags=tuple(flags))


async def parse(preferred: str | None, pdf_bytes: bytes, allow_external: bool) -> CvParseResult:
    return await run_in_threadpool(_parse, engine_for(preferred, allow_external), pdf_bytes)
