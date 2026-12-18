"""Run the application planner and measure its Chat Completions calls."""
import asyncio
import json
import os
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
from app.cv.models import ConfirmedFields  # noqa: E402
from app.interview import planner, question_bank  # noqa: E402
from app.llm import openai  # noqa: E402


class MeasuredTransport(httpx.HTTPTransport):
    def __init__(self, invalid_plan):
        super().__init__()
        self.invalid_plan = invalid_plan
        self.profiles = []
        self.usage = []
        self.models = set()
        self.statuses = []

    def handle_request(self, request):
        user_message = json.loads(request.content)["messages"][1]["content"]
        self.profiles.append(json.JSONDecoder().raw_decode(user_message.split("\n", 1)[1])[0])
        if self.invalid_plan:
            response = httpx.Response(200, json={"choices": [{
                "finish_reason": "stop", "message": {"content": '{"topics":[]}'},
            }]})
        else:
            response = super().handle_request(request)
        self.statuses.append(response.status_code)
        if response.is_success:
            response.read()
            try:
                body = response.json()
            except ValueError:
                return response
            if body.get("usage"):
                self.usage.append(body["usage"])
            if body.get("model"):
                self.models.add(body["model"])
        return response


def recorded_response(directory, prompt, case):
    filename = {"baseline": "plan-v2.json", "candidate": "plan-v3.json"}[prompt]
    export = json.loads((Path(directory) / filename).read_text(encoding="utf-8"))
    matches = [row for row in export["results"]["results"] if row["vars"] == case and row["prompt"]["raw"] == prompt]
    if len(matches) != 1:
        return {"error": f"Expected exactly one recorded {prompt} response for this case, found {len(matches)}."}
    response = matches[0]["response"]
    response["metadata"]["replayed"] = True
    return response


def call_api(prompt, _options, context):
    if prompt not in {"baseline", "candidate"}:
        return {"error": f"Unknown question prompt variant: {prompt}"}
    case = {key: context["vars"][key] for key in ("mentor", "cv", "expect", "simulateInvalidPlan")
            if key in context["vars"]}
    if directory := os.getenv("MENTOR_PLAN_EVAL_REPLAY_DIR"):
        return recorded_response(directory, prompt, case)
    if not config.OPENAI_API_KEY:
        return {"error": "Set OPENAI_API_KEY to evaluate question generation."}

    system = (HERE / f"{prompt}.txt").read_text(encoding="utf-8").rstrip("\n")
    mentor = case["mentor"]
    cv = ConfirmedFields.model_validate(case["cv"]) if "cv" in case else None
    invalid_plan = case.get("simulateInvalidPlan", False)
    _, limit = openai.TASK_SETTINGS["interview_plan"]
    with MeasuredTransport(invalid_plan) as transport:
        client = openai.OpenAIClient(
            config.OPENAI_API_KEY, config.OPENAI_BASE_URL, config.OPENAI_TEXT_MODEL,
            min(limit, config.OPENAI_TEXT_MAX_TOKENS), config.OPENAI_TEXT_TIMEOUT_SECONDS,
            transport, reasoning_effort=config.OPENAI_TEXT_REASONING_EFFORT,
        )
        with patch.object(planner, "get_client", return_value=client), patch.object(planner, "MENTOR_SYSTEM", system):
            started = perf_counter()
            plan = asyncio.run(planner.mentor_plan(mentor, cv))
            latency = round((perf_counter() - started) * 1000)

    fixed_topic = planner._from_bank(question_bank.MENTORING_TOPIC)
    fallback = planner.mentor_bank_plan(mentor.get("domain"), mentor.get("skills") or [])
    usage = {key: sum(event.get(field, 0) for event in transport.usage) for key, field in (
        ("total", "total_tokens"), ("prompt", "prompt_tokens"), ("completion", "completion_tokens"),
    )}
    result = {
        "output": {
            **plan.model_dump(by_alias=True),
            "fixedTopic": fixed_topic.model_dump(by_alias=True),
            "matchesQuestionBank": plan == fallback,
            "sentProfiles": transport.profiles,
        },
        "latencyMs": latency,
        "tokenUsage": {**usage, "numRequests": len(transport.profiles)},
        "metadata": {"model": client.model, "responseModels": sorted(transport.models),
                     "reasoningEffort": client.reasoning_effort, "httpStatuses": transport.statuses},
    }
    if invalid_plan:
        result["cost"] = 0
    elif (client.model in {"gpt-5.4-mini", "gpt-5.4-mini-2026-03-17"} and usage["total"]
          and config.OPENAI_BASE_URL.rstrip("/") == "https://api.openai.com/v1"):
        cached = sum((event.get("prompt_tokens_details") or {}).get("cached_tokens", 0) for event in transport.usage)
        result["cost"] = ((usage["prompt"] - cached) * .75 + cached * .075 + usage["completion"] * 4.50) / 1_000_000
    return result
