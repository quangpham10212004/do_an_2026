"""Chart CV extraction and paired chatbot Promptfoo exports."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

from report import STYLE, chart, clean, component

VERSIONS = ("Original", "Revised")
TASK_LABELS = {"enrichment_question": "Next question", "enrichment_goal": "Career goal draft"}


def load(path):
    export = json.loads(path.read_text(encoding="utf-8"))
    return export["evalId"], export["results"]["results"]


def rate(title, series, names, passes=lambda row: row["success"]):
    totals = [sum(passes(row) for row in rows) for rows in series]
    size = len(series[0])
    return chart(title, totals, [f"{n}/{size}" for n in totals], names, size)


def metrics(series, names):
    seconds = [sorted(row["latencyMs"] / 1000 for row in rows) for rows in series]
    panels = []
    for title, values in (
        ("Median latency", [median(times) for times in seconds]),
        ("95th percentile latency", [times[ceil(len(times) * .95) - 1] for times in seconds]),
    ):
        panels.append(chart(title, values, [f"{n:.2f} s" for n in values], names))
    costs = [sum(row["response"]["cost"] for row in rows)
             if all("cost" in row["response"] for row in rows) else None for rows in series]
    panels.append(chart("Estimated API cost for this set", costs,
                        [f"${n:.5f}" for n in costs if n is not None], names))
    return "".join(panels)


def output_panel(title, row):
    output = row["response"]["output"]
    if "question" in output:
        response = f'<p class="muted">{clean(output["slot"])}</p><p>{clean(output["question"])}</p>'
    elif "goal" in output:
        response = f'<p>{clean(output["goal"])}</p>'
    else:
        skills = ", ".join(output["skills"]) or "None"
        projects = ", ".join(project["name"] for project in output["projects"]) or "None"
        education = "; ".join(output["education"]) or "None"
        response = f'<p><strong>Skills</strong> {clean(skills)}</p><p><strong>Projects</strong> {clean(projects)}</p>'
        response += f'<p><strong>Education</strong> {clean(education)}</p>'
    checks = "".join(f'<li class="{"pass" if check["pass"] else "fail"}">'
                     f'{clean(check["assertion"]["metric"])}. {clean(check["reason"])}</li>'
                     for check in row["gradingResult"]["componentResults"])
    return f'<section><h3>{title}</h3>{response}<ul>{checks}</ul></section>'


def details(rows, names):
    description = clean(rows[0]["testCase"]["description"])
    status = " → ".join("Passed" if row["success"] else "Failed" for row in rows)
    panels = "".join(output_panel(name, row) for name, row in zip(names, rows, strict=True))
    return f"<details><summary>{description} · {status}</summary><div class='cases'>{panels}</div></details>"


def paired(chatbot):
    original, revised = [
        sorted((row for row in chatbot if row["prompt"]["raw"] == variant), key=lambda row: row["testIdx"])
        for variant in ("baseline", "candidate")
    ]
    if not original or len(original) != len(revised) or len({r["testIdx"] for r in original}) != len(original):
        raise ValueError("Expected one result for each variant per chatbot case.")
    if any(before["testIdx"] != after["testIdx"] or before["testCase"] != after["testCase"]
           for before, after in zip(original, revised, strict=True)):
        raise ValueError("Expected the same cases and assertions for both chatbot variants.")
    return original, revised


def render(cv_path, chat_path, repeat_path=None):
    cv_id, cv = load(cv_path)
    chat_id, chatbot = load(chat_path)
    original, revised = paired(chatbot)
    repeat_sections = []
    repeat_note = ""
    repeats = []
    if repeat_path:
        repeat_id, repeats = load(repeat_path)
        repeated = paired(repeats)
        if any(row["testCase"] not in [r["testCase"] for r in original] for row in repeated[0]):
            raise ValueError("Expected the repeat run to use the same cases and assertions.")
        for task, title in TASK_LABELS.items():
            series = [[row for row in rows if row["vars"]["task"] == task] for rows in repeated]
            panels = rate("Observations passing every check", series, VERSIONS) + metrics(series, VERSIONS)
            repeat_sections.append(f'<h3>{title}</h3><div class="charts">{panels}</div>')
        repeat_note = f' · Repeat {clean(repeat_id)}'
    models = {row["response"]["metadata"]["model"] for row in cv + chatbot + repeats}
    if len(models) != 1:
        raise ValueError("Expected one model across the exports.")

    chat_sections = []
    for task, title in TASK_LABELS.items():
        results = [[row for row in rows if row["vars"]["task"] == task] for rows in (original, revised)]
        chart_html = rate("Cases passing every check", results, VERSIONS)
        for group in dict.fromkeys(row["testCase"]["metadata"]["group"] for row in results[0]):
            grouped = [[row for row in rows if row["testCase"]["metadata"]["group"] == group] for rows in results]
            chart_html += rate(f"{group} cases", grouped, VERSIONS)
        if task == "enrichment_question":
            chart_html += rate("Asked about a missing detail", results, VERSIONS,
                               lambda row: component(row, "Grounded and useful")["pass"])
        chart_html += metrics(results, VERSIONS)
        pairs = sorted(zip(*results, strict=True), key=lambda pair: pair[0]["success"] == pair[1]["success"])
        examples = "".join(details(pair, VERSIONS) for pair in pairs)
        note = ("<p class='muted'>Both variants use the same goal draft prompt.</p>" if
                task == "enrichment_goal" else "<p class='muted'>Both variants received the same reviewed CV and chat history.</p>")
        chat_sections.append(f'<h2 id="{task}">{title}</h2>{note}<div class="charts">{chart_html}</div>{examples}')

    cv_panels = rate("Cases passing every check", [cv], ["Current"])
    f1 = mean(component(row, "Skill F1")["score"] for row in cv)
    cv_panels += chart("Mean skill F1", [f1], [f"{f1:.3f}"], ["Current"], 1)
    for field in ("Projects", "Education"):
        labelled = [row for row in cv if f"expected{field}" in row["vars"]]
        cv_panels += rate(f"{field} on labelled cases", [labelled], ["Current"],
                          lambda row: component(row, field)["pass"])
    cv_panels += metrics([cv], ["Current"])
    cv_examples = "".join(details([row], ["Current"]) for row in sorted(cv, key=lambda row: row["success"]))
    repeat_html = (f'<h2 id="repeat">Repeat run</h2><p class="muted">Three samples per case and variant.</p>'
                   f'{"".join(repeat_sections)}' if repeat_sections else "")
    repeat_link = ' · <a href="#repeat">Repeat run</a>' if repeat_sections else ""
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CV and chatbot evaluation</title><style>{STYLE}</style>
<main><h1>CV and chatbot evaluation</h1>
<p class="muted">Promptfoo · {clean(models.pop())} · synthetic data</p>
<nav><a href="#enrichment_question">Next question</a> · <a href="#enrichment_goal">Goal draft</a>
· <a href="#cv">CV extraction</a>{repeat_link}</nav>
{repeat_html}
{''.join(chat_sections)}
<h2 id="cv">CV extraction</h2><p class="muted">20 text PDFs and 8 extracted-text cases. PDF skill and experience labels are provisional.
Project checks look for labelled names and education checks look for labelled institutions or fields of study.</p>
<div class="charts">{cv_panels}</div>{cv_examples}
<h2>Runs</h2><p class="muted">Chatbot {clean(chat_id)} · CV {clean(cv_id)}{repeat_note}</p>
</main></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cv", type=Path)
    parser.add_argument("chat", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--repeat", type=Path, help="Add charts for the three-sample paired run")
    args = parser.parse_args()
    args.html.write_text(render(args.cv, args.chat, args.repeat), encoding="utf-8")
