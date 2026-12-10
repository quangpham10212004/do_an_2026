"""OpenAI Chat Completions với Structured Outputs và kiểm tra nghiệp vụ bằng Pydantic."""
from functools import lru_cache
import logging
from time import monotonic
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app import config

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
MAX_ATTEMPTS = 2
TASK_SETTINGS = {
    # (dùng model nhanh, giới hạn token hoàn thành)
    "cv": (True, 1500),
    "enrichment_question": (True, 200),
    "enrichment_goal": (True, 600),
    "interview_grade": (False, 800),
    "interview_summary": (True, 650),
    "interview_plan": (False, 2000),
}


@lru_cache
def _structured_output(model_cls: type[BaseModel]) -> dict:
    schema = model_cls.model_json_schema(by_alias=False)

    def make_strict(node: dict) -> None:
        node.pop("default", None)
        if node.get("type") == "object":
            fields = node.get("properties", {})
            node["additionalProperties"] = False
            node["required"] = list(fields)
            for field in fields.values():
                make_strict(field)
        for child in node.get("$defs", {}).values():
            make_strict(child)
        for variant in node.get("anyOf", []):
            make_strict(variant)
        if "items" in node:
            make_strict(node["items"])

    make_strict(schema)
    return {"type": "json_schema", "json_schema": {"name": model_cls.__name__.lstrip("_"),
                                                  "strict": True, "schema": schema}}


class OpenAIClient:
    def __init__(self, api_key: str, base_url: str, model: str, max_tokens: int = 4000,
                 timeout: float = 30, transport: httpx.BaseTransport | None = None,
                 *, reasoning_effort: str = "none"):
        self.model = model
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self._http = None
        if api_key:
            self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport,
                                      headers={"Authorization": f"Bearer {api_key}"})

    @property
    def enabled(self) -> bool:
        return self._http is not None

    def json(self, system: str, user: str, model_cls: type[T], example: str) -> T | None:
        if self._http is None:
            return None
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system
                 + "\n\nVí dụ về nội dung JSON đầu ra:\n" + example},
                {"role": "user", "content": user},
            ],
            "response_format": _structured_output(model_cls),
            "max_completion_tokens": self.max_tokens,
            "reasoning_effort": self.reasoning_effort,
            "verbosity": "low",
            "stream": False,
        }
        deadline = monotonic() + self.timeout
        for attempt in range(1, MAX_ATTEMPTS + 1):
            remaining = deadline - monotonic()
            if remaining <= 0:
                return None
            started = monotonic()
            try:
                res = self._http.post("/chat/completions", json=body, timeout=min(remaining, self.timeout / 2))
            except httpx.RequestError as e:
                log.warning("OpenAI request failed (attempt %s): %s", attempt, type(e).__name__)
                continue
            if res.status_code != 200:
                log.warning("OpenAI API error status=%s request_id=%s", res.status_code, res.headers.get("x-request-id"))
                if res.status_code == 429 or res.status_code >= 500:
                    continue
                return None  # 400/401/402/422: thử lại vô ích
            try:
                response = res.json()
                choice = response["choices"][0]
                message = choice["message"]
                content = message.get("content")
                finish_reason = choice.get("finish_reason")
                refusal = message.get("refusal")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                log.warning("Unexpected OpenAI response shape")
                return None
            log.info("OpenAI completion task=%s model=%s attempt=%d latency_ms=%.0f finish=%s usage=%s",
                     model_cls.__name__, response.get("model", self.model), attempt, (monotonic() - started) * 1000,
                     finish_reason, response.get("usage"))
            if refusal or finish_reason != "stop":
                log.warning("OpenAI did not complete JSON output for %s", model_cls.__name__)
                return None
            if not isinstance(content, str) or not content.strip():
                log.warning("OpenAI returned empty content (attempt %s)", attempt)
                continue
            try:
                return model_cls.model_validate_json(content)
            except ValidationError as e:
                log.warning("Invalid OpenAI JSON for %s (%s validation errors)", model_cls.__name__, e.error_count())
                return None
        return None


def get_client(task: str | None = None) -> OpenAIClient:
    fast, max_tokens = TASK_SETTINGS.get(task, (False, config.OPENAI_TEXT_MAX_TOKENS))
    model = config.OPENAI_FAST_TEXT_MODEL if fast else config.OPENAI_TEXT_MODEL
    effort = config.OPENAI_FAST_TEXT_REASONING_EFFORT if fast else config.OPENAI_TEXT_REASONING_EFFORT
    return _client_for(config.OPENAI_API_KEY, config.OPENAI_BASE_URL, model,
                       min(max_tokens, config.OPENAI_TEXT_MAX_TOKENS), config.OPENAI_TEXT_TIMEOUT_SECONDS, effort)


@lru_cache(maxsize=12)
def _client_for(api_key: str, base_url: str, model: str, max_tokens: int, timeout: float, effort: str) -> OpenAIClient:
    return OpenAIClient(api_key, base_url, model, max_tokens, timeout, reasoning_effort=effort)
