"""Call the live interview transcript grader and record OpenAI usage."""
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from common_eval import use_ai_service  # noqa: E402

use_ai_service()
from app import config  # noqa: E402
from app.interview import engine, openai_engine  # noqa: E402
from app.interview.models import TurnRecord  # noqa: E402
from app.llm.openai import TASK_SETTINGS, OpenAIClient  # noqa: E402
from app.verification import live, live_service  # noqa: E402

RUBRIC_FILES = {
    "baseline": "rubric-v3.txt",
    "candidate": "rubric-v4.txt",
    "rubric-v5": "rubric-v5.txt",
    "rubric-v6": "rubric-v6.txt",
    "rubric-v7": "rubric-v7.txt",
    "adaptive": None,  # the live prompt with follow-ups allowed, as production grades opening answers
}


class MeasuredTransport(httpx.HTTPTransport):
    def __init__(self):
        super().__init__()
        self.requests = 0
        self.usage = []
        self.models = set()

    def handle_request(self, request):
        self.requests += 1
        response = super().handle_request(request)
        if response.status_code == 200:
            response.read()
            try:
                body = response.json()
                self.usage.append(body.get("usage") or {})
                if body.get("model"):
                    self.models.add(body["model"])
            except ValueError:
                pass  # The service handles malformed completions.
        return response


class PreviousAnswer:
    """Supply the stored opening answer for the application's follow-up path."""

    def __init__(self, transcript):
        self.transcript = transcript

    async def fetchrow(self, _query, _interview_id, _position):
        return {"transcript": self.transcript, "evaluation": json.dumps({"flags": []})}


async def grade_case(case, adaptive=False):
    item = {key: case[key] for key in ("topic", "question", "concepts")}
    item["concepts"] = json.loads(item["concepts"])
    item["id"] = "opening"
    details = {"domain": case["domain"], "skills": [], "years": 0, "plan": [item]}
    transcript = case["transcript"].strip()[:8000]
    if "followUp" in case:
        follow_up = {**item, "id": "follow-up", "question": case["followUp"], "parentQuestionId": item["id"]}
        details["plan"].append(follow_up)
        previous = PreviousAnswer(case["openingTranscript"])
        return await live_service._evaluate_follow_up(previous, None, details, follow_up, 1, transcript)
    history = [TurnRecord(turn_no=number, strategy="OPENING", **turn)
               for number, turn in enumerate(json.loads(case.get("history", "[]")), 1)]
    return await live_service._evaluate(details, item, 0, transcript, allow_follow_up=adaptive, history=history)


def call_api(prompt, _options, context):
    if not config.OPENAI_API_KEY:
        return {"error": "Set OPENAI_API_KEY to evaluate the interview grader."}
    if prompt not in RUBRIC_FILES:
        return {"error": f"Unknown rubric variant: {prompt}"}
    filename = RUBRIC_FILES[prompt]
    system = (HERE / filename).read_text(encoding="utf-8").rstrip() if filename else openai_engine.SYSTEM_PROMPT

    with MeasuredTransport() as transport:
        _, max_tokens = TASK_SETTINGS["interview_grade"]
        client = OpenAIClient(config.OPENAI_API_KEY, config.OPENAI_BASE_URL, config.OPENAI_TEXT_MODEL,
                              min(max_tokens, config.OPENAI_TEXT_MAX_TOKENS), config.OPENAI_TEXT_TIMEOUT_SECONDS,
                              transport, reasoning_effort=config.OPENAI_TEXT_REASONING_EFFORT)
        with patch.object(engine, "get_client", return_value=client), patch.object(openai_engine, "SYSTEM_PROMPT", system):
            start = perf_counter()
            evaluation = asyncio.run(grade_case(context["vars"], prompt == "adaptive"))
            latency_ms = round((perf_counter() - start) * 1000)

    grading = live.grade([evaluation], planned=1)
    used = {key: sum(event.get(field, 0) for event in transport.usage) for key, field in (
        ("total", "total_tokens"), ("prompt", "prompt_tokens"), ("completion", "completion_tokens"),
    )}
    result = {
        "output": {**evaluation, "total": grading["total"], "outcome": grading["outcome"],
                   "requests": transport.requests},
        "latencyMs": latency_ms,
        "tokenUsage": {**used, "numRequests": transport.requests},
        "metadata": {"model": client.model, "responseModels": sorted(transport.models),
                     "reasoningEffort": client.reasoning_effort},
    }
    if transport.requests == 0:
        result["cost"] = 0
    elif (client.model == "gpt-5.4-mini" and used["total"] and
          config.OPENAI_BASE_URL.rstrip("/") == "https://api.openai.com/v1"):
        cached = sum((event.get("prompt_tokens_details") or {}).get("cached_tokens", 0) for event in transport.usage)
        result["cost"] = ((used["prompt"] - cached) * 0.75 + cached * 0.075 + used["completion"] * 4.50) / 1_000_000
    return result
