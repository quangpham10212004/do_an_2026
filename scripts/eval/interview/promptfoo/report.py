"""Render fixed-case Promptfoo exports as a standalone HTML comparison."""
import argparse
import json
from collections import Counter
from html import escape
from math import ceil
from pathlib import Path
from statistics import mean, median

STYLE = """
* { box-sizing: border-box }
body { margin: 0 auto; max-width: 1080px; padding: 48px 24px; color: #132641;
       background: #f3f6fb; font: 16px/1.5 system-ui, sans-serif }
h1 { margin: 0; font-size: clamp(2rem, 6vw, 3.6rem); letter-spacing: -.045em }
h2 { margin: 2.1rem 0 .7rem } h3, p { margin: 0 0 .65rem }
a { color: #1d54ad }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 12px }
.chart, details { background: white; border: 1px solid #d5dfed; border-radius: 12px; padding: 16px }
.chart h3 { font-size: 1rem }
.bar { display: grid; grid-template-columns: 74px minmax(20px, 1fr) auto; gap: 8px;
       align-items: center; font-size: 14px }
.bar + .bar { margin-top: 7px }
.track { background: #eff2f7; height: 10px; border-radius: 5px; overflow: hidden }
.fill { background: #677d9a; height: 100%; min-width: 0 }
.fill.candidate { background: #1d65d1 }
details { margin: 8px 0 } summary { cursor: pointer; font-weight: 650 }
details .grid { margin-top: 12px } .muted { color: #4d607b }
.pass { color: #076344 } .fail { color: #ac303d } ul { padding-left: 20px }
strong { font-variant-numeric: tabular-nums }
"""


def h(value):
    return escape(str(value))


def load_pair(baseline, candidate):
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in (baseline, candidate)]
    before, after = [sorted(run["results"]["results"], key=lambda row: row["testIdx"]) for run in runs]
    assert runs[0]["config"]["defaultTest"]["assert"] == runs[1]["config"]["defaultTest"]["assert"]
    assert before and len({row["testIdx"] for row in before}) == len(before)
    pairs = list(zip(before, after, strict=True))
    for left, right in pairs:
        assert left["testIdx"] == right["testIdx"] and left["vars"] == right["vars"]
        assert left["testCase"]["metadata"] == right["testCase"]["metadata"]
        assert all(isinstance(row["response"].get("output"), dict) for row in (left, right))
    settings = {(row["response"]["metadata"]["model"], row["response"]["metadata"]["reasoningEffort"])
                for row in before + after}
    assert len(settings) == 1
    return pairs, settings.pop()


def chart(title, values, labels, variants, maximum=None):
    if None in values:
        return f'<section class="chart"><h3>{h(title)}</h3><p>Unavailable</p></section>'
    scale = maximum or max(values) or 1
    bars = []
    for index, (name, value, label) in enumerate(zip(variants, values, labels, strict=True)):
        style = " candidate" if index else ""
        bars.append(f'<div class="bar"><span>{h(name)}</span><div class="track" aria-hidden="true">'
                    f'<div class="fill{style}" style="width:{value / scale:.2%}"></div>'
                    f'</div><strong>{h(label)}</strong></div>')
    return f'<section class="chart"><h3>{h(title)}</h3>{"".join(bars)}</section>'


def latency(rows):
    times = sorted(row["response"]["latencyMs"] / 1000 for row in rows if row["vars"]["engine"] == "OPENAI")
    return median(times), times[ceil(.95 * len(times)) - 1]


def costs(rows):
    if all("cost" in row["response"] for row in rows):
        return sum(row["response"]["cost"] for row in rows)
    return None


def render_panel(row, label):
    out = row["response"]["output"]
    checks = row["gradingResult"]["componentResults"]
    items = "".join(f'<li class="{"pass" if check["pass"] else "fail"}">{h(check["reason"])}</li>'
                    for check in checks)
    rubric = " · ".join(f"{key} {value:g}" for key, value in out["rubric"].items())
    return (f'<section><h3>{h(label)} · {out["total"]:g}/5 · {h(out["outcome"])}</h3>'
            f'<p class="muted">{h(rubric)}</p><p lang="vi">{h(out["feedback"])}</p><ul>{items}</ul></section>')


def render_case(before, after, variants, expanded=False):
    vars_ = before["vars"]
    if before["success"] == after["success"]:
        change = "Passed both" if before["success"] else "Failed both"
    else:
        change = "Improved" if after["success"] else "Regressed"
    follow_up = ""
    if "followUp" in vars_:
        follow_up = f'<p>{h(vars_["openingTranscript"])}</p><p><strong>{h(vars_["followUp"])}</strong></p>'
    target = ""
    if "label" in vars_:
        target = f'<p class="muted">Reference score {vars_["label"]:g}/5 · tolerance ±{vars_["tolerance"]:g}</p>'
    state = " open" if expanded else ""
    return (f'<details{state}><summary>{h(before["testCase"]["description"])} · {change}</summary><br>'
            f'<p><strong>{h(vars_["question"])}</strong></p>{follow_up}<p>{h(vars_["transcript"]) or "∅"}</p>'
            f'{target}<div class="grid">{render_panel(before, variants[0])}'
            f'{render_panel(after, variants[1])}</div></details>')


def render(pairs, model, effort, recommendation, variants, focus):
    versions = list(zip(*pairs, strict=True))
    group_counts = Counter(before["testCase"]["metadata"]["group"] for before, _ in pairs)
    charts = []
    for name, size in (("All cases", len(pairs)), *group_counts.items()):
        counts = [sum(row["success"] for row in rows
                      if name == "All cases" or row["testCase"]["metadata"]["group"] == name) for rows in versions]
        charts.append(chart(f"{name} passing every assertion", counts, [f"{value}/{size}" for value in counts],
                            variants, size))
    errors = [mean(abs(row["response"]["output"]["total"] - row["vars"]["label"])
                   for row in rows if "label" in row["vars"]) for rows in versions]
    charts.append(chart("Mean absolute benchmark error", errors, [f"{value:.2f}/5" for value in errors], variants))
    for title, values in zip(("Median OpenAI-path latency", "P95 OpenAI-path latency"),
                             zip(*(latency(rows) for rows in versions), strict=True), strict=True):
        charts.append(chart(title, values, [f"{value:.2f} s" for value in values], variants))
    values = [costs(rows) for rows in versions]
    charts.append(chart("Estimated total API cost", values, [f"${value:.5f}" for value in values if value is not None],
                        variants))
    improved = [(a, b) for a, b in pairs if not a["success"] and b["success"]]
    regressed = [(a, b) for a, b in pairs if a["success"] and not b["success"]]
    failures = [(a, b) for a, b in pairs if not a["success"] and not b["success"]]
    unchanged = [(a, b) for a, b in pairs if a["success"] and b["success"]]
    labels = Counter(a["vars"]["labelSource"] for a, _ in pairs if "labelSource" in a["vars"])
    label_sources = ", ".join(f"{count} {name.lower()} labels" for name, count in labels.items())
    decision = f'<p><strong>{h(recommendation)}</strong></p>' if recommendation else ""
    sections = []
    if focus:
        sections.append("<h2>Selected cases</h2>" + "".join(
            render_case(a, b, variants, expanded=True) for a, b in pairs if a["vars"]["id"] in focus
        ))
    for title, items in (("Improved", improved), ("Regressed", regressed), ("Failed both", failures),
                         ("Passed both", unchanged)):
        sections.append(f'<h2>{title} · {len(items)}</h2>'
                        + "".join(render_case(a, b, variants) for a, b in items))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI interview grading · Promptfoo</title><style>{STYLE}</style></head><body>
<main><h1>AI interview grading</h1>
<p class="muted">Mentor verification · {len(pairs)} paired cases · {h(model)} · reasoning effort {h(effort)}</p>
{decision}
<p>{len(improved)} cases improved and {len(regressed)} regressed. A case passes when all three assertions pass.</p>
<div class="grid">{"".join(charts)}</div>
<p class="muted">Latency covers application grading through OpenAI, including HTTP and postprocessing.
Benchmark scores use {h(label_sources)}. Each version ran once per case.</p>
<p><a href="baseline.json">Baseline Promptfoo export</a> · <a href="candidate.json">Candidate Promptfoo export</a></p>
{"".join(sections)}</main></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--recommendation")
    parser.add_argument("--variants", nargs=2, default=("Baseline", "Candidate"))
    parser.add_argument("--focus", nargs="+", default=())
    args = parser.parse_args()
    pairs, settings = load_pair(args.baseline, args.candidate)
    args.output.write_text(render(pairs, *settings, args.recommendation, args.variants, args.focus), encoding="utf-8")
