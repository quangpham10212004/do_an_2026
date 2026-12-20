"""Evaluate the production enrichment engine at a fixed conversation state."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from provider import measure  # noqa: E402

from app.enrichment import openai_engine  # noqa: E402
from app.enrichment.models import Exchange, MenteeContext  # noqa: E402


def call_api(prompt, _options, context):
    variables = context["vars"]
    mentee = MenteeContext.model_validate_json(variables["mentee"])
    history = [Exchange.model_validate(item) for item in json.loads(variables["history"])]
    task = variables["task"]
    if prompt not in {"baseline", "candidate"}:
        return {"error": f"Unknown prompt variant: {prompt}"}

    def run(client):
        if task == "enrichment_goal":
            goal, fallback = openai_engine.summarize_goal(client, mentee, history)
            return {"goal": goal, "fallback": fallback}

        system = openai_engine.QUESTION_PROMPT
        if prompt == "baseline":
            system = (HERE / "question-baseline.txt").read_text(encoding="utf-8").strip()
        with patch.object(openai_engine, "QUESTION_PROMPT", system):
            question, fallback = openai_engine.next_question(client, mentee, history)
        return {**question.model_dump(), "fallback": fallback}

    return measure(task, run)
