"""Render paired Promptfoo results as a standalone chart and case report."""

import argparse
import json
import math
from html import escape
from pathlib import Path
from statistics import mean, median

STYLE = """
* { box-sizing: border-box }
body { margin: 0 auto; padding: 36px 24px; max-width: 1080px; color: #162638; background: #f4f7fa;
       font: 16px/1.5 system-ui, sans-serif }
h1, h2, h3 { line-height: 1.2; margin: 0 0 .6rem }
h2 { margin-top: 1.8rem }
p { margin: 0 0 .7rem }
.muted { color: #4a5867 }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(275px,1fr)); gap: 14px }
.chart, details { background: white; border: 1px solid #d8e0e8; border-radius: 12px; padding: 16px }
.chart h3 { font-size: 1rem }
.bar { display: grid; grid-template-columns: 76px minmax(25px,1fr) auto; gap: 9px; align-items: center; font-size: 14px }
.bar + .bar { margin-top: 6px }
.track { background: #edf2f6; border-radius: 3px; height: 12px }
.fill { background: #64748b; border-radius: 3px; height: 100% }
.candidate { background: #087f78 }
.value { font-variant-numeric: tabular-nums }
details { margin: 8px 0 }
summary { cursor: pointer; font-weight: 600 }
.cases { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px,1fr)); gap: 16px; margin-top: 12px }
.pass { color: #086548 }
.fail { color: #9b2c38 }
ul { padding-left: 21px; margin: 0 }
"""


def clean(value):
    return escape(str(value))


def component(row, name):
    return next(check for check in row["gradingResult"]["componentResults"]
                if check["assertion"]["metric"] == name)


def chart(title, values, labels, variants, maximum=None):
    if any(value is None for value in values):
        return f'<section class="chart"><h3>{clean(title)}</h3><p>Unavailable</p></section>'
    scale = maximum or max(values) or 1
    rows = []
    for index, (name, value, label) in enumerate(zip(variants, values, labels, strict=True)):
        style = " candidate" if index else ""
        rows.append(f'<div class="bar"><span>{name}</span><div class="track" aria-hidden="true">'
                    f'<div class="fill{style}" style="width:{100 * value / scale:.2f}%"></div></div>'
                    f'<strong class="value">{clean(label)}</strong></div>')
    return f'<section class="chart"><h3>{clean(title)}</h3>{"".join(rows)}</section>'


def case_panel(row, title):
    check_results = row["gradingResult"]["componentResults"]
    checks = "".join(f'<li class="{"pass" if check["pass"] else "fail"}">'
                     f'{clean(check["reason"])}</li>' for check in check_results)
    output = row["response"]["output"]
    skills = ", ".join(output["skills"]) or "None"
    return f"<section><h3>{title}</h3><p><strong>Skills</strong> {clean(skills)}</p><ul>{checks}</ul></section>"


def render(export, baseline=None):
    runs = (baseline or export, export)
    labels = ("baseline", "production" if baseline else "candidate")
    variants = ("Previous", "Production" if baseline else "Candidate")
    versions = [sorted((r for r in run["results"]["results"] if r["prompt"]["raw"] == label),
                       key=lambda r: r["testIdx"]) for run, label in zip(runs, labels, strict=True)]
    before, after = versions
    models = {row["response"]["metadata"]["model"] for row in before + after}
    if not before or len(models) != 1 or len(before) != len(after):
        raise ValueError("Expected a complete comparison on one model")
    if runs[0]["config"]["defaultTest"]["assert"] != export["config"]["defaultTest"]["assert"]:
        raise ValueError("Expected the same assertions in both runs")
    pairs = list(zip(before, after, strict=True))
    if len({r["testIdx"] for r in before}) != len(before) or any(a["vars"] != b["vars"] for a, b in pairs):
        raise ValueError("Expected one result per case and matching inputs")

    groups = list(dict.fromkeys(row["testCase"]["metadata"]["group"] for row in before))
    panels = []
    for group in ["All cases", *groups]:
        subset = [[r for r in rows if group == "All cases" or r["testCase"]["metadata"]["group"] == group]
                  for rows in versions]
        count = len(subset[0])
        passes = [sum(r["success"] for r in rows) for rows in subset]
        panels.append(chart(f"{group} passing every check", passes, [f"{n}/{count}" for n in passes], variants, count))

    f1 = [mean(component(r, "Skill F1")["score"] for r in rows) for rows in versions]
    panels.append(chart("Mean skill F1 per CV", f1, [f"{n:.3f}" for n in f1], variants, 1))
    times = [sorted(r["latencyMs"] / 1000 for r in rows) for rows in versions]
    for title, values in (("Median parser latency", [median(items) for items in times]),
                          ("95th percentile parser latency", [items[math.ceil(.95 * len(items)) - 1] for items in times])):
        panels.append(chart(title, values, [f"{n:.2f} s" for n in values], variants))
    costs = [sum(r["cost"] for r in rows) if all("cost" in r["response"] for r in rows) else None for rows in versions]
    panels.append(chart("Estimated API cost per variant", costs, [f"${n:.5f}" for n in costs if n is not None], variants))

    cases = []
    for current, candidate in pairs:
        status = "Passed → passed" if current["success"] else "Failed → failed"
        if current["success"] != candidate["success"]:
            status = "Failed → passed" if candidate["success"] else "Passed → failed"
        current_f1 = component(current, "Skill F1")["score"]
        candidate_f1 = component(candidate, "Skill F1")["score"]
        if current_f1 != candidate_f1:
            status += f" · skill F1 {current_f1:.3f} → {candidate_f1:.3f}"
        title = clean(current["testCase"]["description"])
        case = (f"<details><summary>{title} · {status}</summary><div class='cases'>"
                f"{case_panel(current, variants[0])}{case_panel(candidate, variants[1])}</div></details>")
        cases.append((current["success"] == candidate["success"], -abs(candidate_f1 - current_f1), case))
    cases.sort()
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CV parsing prompt comparison</title><style>{STYLE}</style>
<main><h1>CV parsing prompt comparison</h1>
<p class="muted">{len(before)} shared cases · {clean(models.pop())} · {clean(export['evalId'])}</p>
<h2>Results</h2><div class="charts">{''.join(panels)}</div>
<h2>Case results</h2><p class="muted">The PDF labels are provisional. Cases with score changes appear first.</p>
{''.join(case for _, _, case in cases)}</main></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--baseline", type=Path, help="Compare a production run to an earlier baseline export")
    args = parser.parse_args()
    baseline = json.loads(args.baseline.read_text()) if args.baseline else None
    report = args.export.with_suffix(".html")
    report.write_text(render(json.loads(args.export.read_text()), baseline), encoding="utf-8")
    print(report)
