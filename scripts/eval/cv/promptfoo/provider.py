"""Run the service's OpenAI CV parser and collect request usage for Promptfoo."""

import sys
from pathlib import Path
from time import perf_counter

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from common_eval import use_ai_service  # noqa: E402

use_ai_service()
from app import config  # noqa: E402
from app.cv.openai_parser import parse  # noqa: E402
from app.llm.openai import TASK_SETTINGS, OpenAIClient  # noqa: E402


class MeasuredTransport(httpx.HTTPTransport):
    def __init__(self):
        super().__init__()
        self.requests = 0
        self.usage = []

    def handle_request(self, request):
        self.requests += 1
        response = super().handle_request(request)
        if response.status_code == 200:
            response.read()
            try:
                self.usage.append(response.json().get("usage") or {})
            except ValueError:
                pass  # The service client handles malformed completions.
        return response


def measure(task, run):
    if not config.OPENAI_API_KEY:
        return {"error": "Set OPENAI_API_KEY to evaluate the OpenAI workflow."}

    with MeasuredTransport() as transport:
        _, max_tokens = TASK_SETTINGS[task]
        client = OpenAIClient(config.OPENAI_API_KEY, config.OPENAI_BASE_URL, config.OPENAI_FAST_TEXT_MODEL,
                              min(max_tokens, config.OPENAI_TEXT_MAX_TOKENS), config.OPENAI_TEXT_TIMEOUT_SECONDS,
                              transport, reasoning_effort=config.OPENAI_FAST_TEXT_REASONING_EFFORT)
        start = perf_counter()
        output = run(client)
        latency_ms = round((perf_counter() - start) * 1000)

    used = {key: sum(usage.get(field, 0) for usage in transport.usage) for key, field in (
        ("total", "total_tokens"), ("prompt", "prompt_tokens"), ("completion", "completion_tokens"),
    )}
    result = {
        "output": output,
        "latencyMs": latency_ms,
        "tokenUsage": {**used, "numRequests": transport.requests},
        "metadata": {"model": client.model},
    }
    if client.model == "gpt-6-luna" and transport.usage and config.OPENAI_BASE_URL.rstrip("/") == "https://api.openai.com/v1":
        details = [usage.get("prompt_tokens_details") or {} for usage in transport.usage]
        cached = sum(detail.get("cached_tokens", 0) for detail in details)
        writes = sum(detail.get("cache_write_tokens", 0) for detail in details)
        result["cost"] = ((used["prompt"] - cached - writes) * 0.10 + cached * 0.01
                          + writes * 0.125 + used["completion"] * 0.50) / 1_000_000
    return result


def call_api(_prompt, _options, context):
    def run(client):
        parsed, fallback = parse(client, context["vars"]["cv"])
        return {**parsed.model_dump(), "fallback": fallback}

    return measure("cv", run)
