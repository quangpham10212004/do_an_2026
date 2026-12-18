"""Replay a bounded sample of submitted v3 interviews without writing to the database."""
import argparse
import asyncio
import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from urllib.parse import quote

import asyncpg

from app import config
from app.interview import openai_engine, rubric
from app.verification import live, live_service

BASELINE = "openai-interview-rubric-v3"
BASELINE_HASH = "6ecdd360ebe03daed2841f8ebab98ded7b0f829780dc8dcddb185b6f40fa2234"
CANDIDATE_HASH = "ede5f04643c816ec0b39c2f98f3cbfc1709024d3940d983c951fe790f0934068"
RECENT_INTERVIEWS = """
SELECT id, (details - 'turns')::text AS details FROM mentor_live_interviews
WHERE status = 'SUBMITTED' AND submitted_at >= now() - ($1::int * interval '1 day')
ORDER BY submitted_at DESC, id DESC LIMIT $2
"""
ANSWERS = """
SELECT position, topic, transcript, evaluation::text FROM mentor_live_answers
WHERE interview_id = $1 ORDER BY position
"""


class ShadowUnavailable(Exception):
    pass


class StoredAnswers:
    """Supply the existing opening evaluation to the live follow-up grader."""

    def __init__(self, rows):
        self.rows = {row["position"]: row for row in rows}

    async def fetchrow(self, _sql, _interview_id, position):
        return self.rows[position]


def digest(prompt):
    return sha256(prompt.encode("utf-8")).hexdigest()


def eligible(rows, graded, model):
    if not rows or any(item["flags"] for item in graded):
        return False
    for row in rows:
        grade = json.loads(row["evaluation"])
        if (grade.get("promptVersion") != BASELINE or grade.get("engine") != "OPENAI" or
                grade.get("model") != model or grade.get("fallbackUsed") or grade["flags"] or
                not row["transcript"].strip() or rubric.detect_injection(row["transcript"])):
            return False
    return True


async def replay(details, rows, model):
    baseline = live_service._graded_topics(details["plan"], rows)
    if not eligible(rows, baseline, model):
        return None, "ineligible"
    candidate_rows = []
    stored = StoredAnswers(rows)
    for row in rows:
        position = row["position"]
        item = details["plan"][position]
        if item.get("parentQuestionId"):
            grade = await live_service._evaluate_follow_up(stored, None, details, item, position, row["transcript"])
        else:
            grade = await live_service._evaluate(details, item, position, row["transcript"])
        if grade.get("engine") != "OPENAI" or grade.get("fallbackUsed") or grade.get("model") != model:
            return None, "candidate_unavailable"
        candidate_rows.append({**row, "evaluation": json.dumps(grade)})
    candidate = live_service._graded_topics(details["plan"], candidate_rows)
    planned, _ = live.plan_progress(details["plan"], details["index"])
    return (live.grade(baseline, len(planned)), live.grade(candidate, len(planned))), None


async def snapshot(days, limit):
    db_url = os.getenv("AI_DB_URL")
    if not db_url:
        password = quote(os.environ["DB_APP_PASSWORD"], safe="")
        db_url = f"postgresql://mentorhub_app:{password}@{os.environ['DB_HOST']}:5432/ai_db?sslmode=require"
    conn = await asyncpg.connect(db_url, timeout=10, command_timeout=10)
    try:
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            interviews = await conn.fetch(RECENT_INTERVIEWS, days, limit)
            return [(json.loads(row["details"]), await conn.fetch(ANSWERS, row["id"])) for row in interviews]
    finally:
        await conn.close()


async def run(prompt, days, limit):
    model = config.OPENAI_TEXT_MODEL
    if openai_engine.PROMPT_VERSION != BASELINE or digest(openai_engine.SYSTEM_PROMPT.rstrip()) != BASELINE_HASH:
        raise ShadowUnavailable("deployed_baseline_mismatch")
    if digest(prompt) != CANDIDATE_HASH:
        raise ShadowUnavailable("candidate_prompt_mismatch")
    sample = await snapshot(days, limit)
    outcomes = Counter()
    skipped = Counter()
    changes = []
    start = perf_counter()
    with patch.object(openai_engine, "SYSTEM_PROMPT", prompt):
        for details, rows in sample:
            if not config.OPENAI_API_KEY:
                skipped["openai_disabled"] += 1
                continue
            result, skip = await replay(details, rows, model)
            if skip:
                skipped[skip] += 1
                continue
            baseline, candidate = result
            outcomes[(baseline["outcome"], candidate["outcome"])] += 1
            changes.append(abs(candidate["total"] - baseline["total"]))
    return {
        "event": "interview_shadow_comparison", "baseline": "v3", "candidate": "v7", "model": model,
        "window_days": days, "records_scanned": len(sample), "paired_interviews": len(changes),
        "openai_enabled": bool(config.OPENAI_API_KEY),
        "skipped": dict(skipped), "outcome_changes": sum(n for (a, b), n in outcomes.items() if a != b),
        "outcomes": [{"v3": a, "v7": b, "count": n} for (a, b), n in sorted(outcomes.items())],
        "mean_absolute_score_delta_out_of_5": round(sum(changes) / len(changes), 3) if changes else None,
        "elapsed_seconds": round(perf_counter() - start, 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", type=Path)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if not (1 <= args.days <= 90 and 1 <= args.limit <= 50):
        parser.error("use 1–90 days and a limit of 1–50 interviews")
    try:
        prompt = args.prompt.read_text(encoding="utf-8").rstrip()
        print(json.dumps(asyncio.run(run(prompt, args.days, args.limit))))
    except ShadowUnavailable as exc:
        print(json.dumps({"event": "interview_shadow_failed", "error": str(exc)}))
        raise SystemExit(1) from None
    except Exception as exc:
        print(json.dumps({"event": "interview_shadow_failed", "error": type(exc).__name__}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
