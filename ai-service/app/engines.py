"""Giữ lựa chọn RULE_BASED đã lưu, hoặc dùng OpenAI khi có API key."""
from app.llm.openai import get_client

OPENAI = "OPENAI"
RULE_BASED = "RULE_BASED"


def select(preferred: str | None) -> str:
    if preferred == RULE_BASED:
        return RULE_BASED
    return OPENAI if get_client().enabled else RULE_BASED
