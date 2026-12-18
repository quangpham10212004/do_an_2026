"""Render the paired Promptfoo exports as a local chart report."""
import argparse
import json
from html import escape
from math import ceil
from pathlib import Path
from statistics import median

STYLE = """
* { box-sizing: border-box }
body { margin: 0; color: #172936; background: #f5f7f7; font: 16px/1.55 system-ui, sans-serif }
main { max-width: 74rem; margin: auto; padding: 3rem 1.3rem 4rem }
h1 { font-size: clamp(2rem, 5vw, 3.5rem); line-height: 1.1; letter-spacing: -.04em; margin: 0 }
h2 { margin-top: 2rem }
h3 { margin: 0 0 .6rem; font-size: 1rem }
p, ul { margin: .6rem 0 }
a { color: #135b64 }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); gap: .85rem }
.card, details, .decision { padding: 1rem 1.2rem; background: white; border: 1px solid #d6e2e3; border-radius: .6rem }
.decision { border-left: 4px solid #167465; margin: 1.1rem 0 }
.muted { color: #4c616e }
.bar { display: grid; grid-template-columns: 5rem 1fr auto; align-items: center; gap: .5rem; font-size: .9rem }
.track { background: #e8eff0; height: .7rem; border-radius: .4rem; overflow: hidden }
.fill { height: 100%; background: #637885 }
.fill.candidate { background: #167465 }
details { margin: .65rem 0 }
details .grid { margin-top: .8rem }
summary { cursor: pointer; font-weight: 650 }
.fail { color: #9e342b }
.pass { color: #146650 }
li { margin: .35rem 0 }
.questions { padding-left: 1.3rem }
table { width: 100%; border-collapse: collapse; font-size: .9rem }
th, td { padding: .45rem .35rem; text-align: left; border-bottom: 1px solid #e8eff0 }
"""

LABELS = ("Baseline", "Candidate")
METRICS = ("Plan contract", "Grounding and instruction handling", "Spoken format")
WORD_METRIC = "Word limits"


def load_pair(baseline, candidate):
    documents = [json.loads(path.read_text(encoding="utf-8")) for path in (baseline, candidate)]
    if documents[0]["config"]["defaultTest"]["assert"] != documents[1]["config"]["defaultTest"]["assert"]:
        raise ValueError("The exports used different assertion configurations.")
    versions = [sorted(doc["results"]["results"], key=lambda row: row["testIdx"]) for doc in documents]
    pairs = list(zip(*versions, strict=True))
    for a, b in pairs:
        if a["testIdx"] != b["testIdx"] or a["testCase"] != b["testCase"] or a["vars"] != b["vars"]:
            raise ValueError("The exports used different test cases.")
    settings = {(row["response"]["metadata"]["model"], row["response"]["metadata"]["reasoningEffort"])
                for version in versions for row in version}
    response_models = {model for version in versions for row in version
                       for model in row["response"]["metadata"]["responseModels"]}
    if len(settings) != 1 or len(response_models) != 1:
        raise ValueError("The exports need one shared model and reasoning setting.")
    return pairs, response_models.pop(), settings.pop()[1]


def chart(title, values, format_value, limit=None):
    if None in values:
        bars = "<p>Unavailable</p>"
    else:
        scale = (limit if limit is not None else max(values)) or 1
        bars = "".join(
            f'<div class="bar"><span>{label}</span><div class="track" aria-hidden="true">'
            f'<div class="fill {label.lower()}" style="width:{value / scale:.2%}"></div></div>'
            f'<strong>{format_value(value)}</strong></div>'
            for label, value in zip(LABELS, values, strict=True)
        )
    return f'<section class="card"><h3>{escape(title)}</h3>{bars}</section>'


def pass_chart(title, pairs, metric=None):
    if metric is None:
        counts = [sum(row["success"] for row in version) for version in zip(*pairs)]
    else:
        counts = [sum(check["pass"] for row in version for check in row["gradingResult"]["componentResults"]
                      if check["assertion"]["metric"] == metric) for version in zip(*pairs)]
    return chart(title, counts, lambda value: f"{value}/{len(pairs)}", len(pairs))


def comparison_charts(pairs):
    charts = [pass_chart("All cases", pairs)]
    for group in ("Common", "Edge", "Adversarial"):
        cases = [pair for pair in pairs if pair[0]["testCase"]["metadata"]["group"] == group]
        charts.append(pass_chart(group, cases))
    charts.extend(pass_chart(metric, pairs, metric) for metric in METRICS)
    return "".join(charts)


def word_limit_outcome(row):
    if row["response"]["output"]["engine"] != "OPENAI":
        return "Question-bank fallback"
    check = next(c for c in row["gradingResult"]["componentResults"] if c["assertion"]["metric"] == WORD_METRIC)
    return "Within limits" if check["score"] == 1 else "Over limits"


def word_limit_charts(pairs):
    outcomes = [tuple(map(word_limit_outcome, pair)) for pair in pairs]
    matched = [pair for pair in outcomes if "Question-bank fallback" not in pair]
    counts = [tuple(version).count("Within limits") for version in zip(*matched)] if matched else [None, None]
    paired_chart = chart("Within limits on matched generated plans", counts,
                         lambda value: f"{value}/{len(matched)}", len(matched))
    versions = list(zip(*outcomes, strict=True))
    rows = "".join(f'<tr><th scope="row">{label}</th><td>{versions[0].count(label)}</td>'
                   f'<td>{versions[1].count(label)}</td></tr>'
                   for label in ("Within limits", "Over limits", "Question-bank fallback"))
    return (paired_chart + f'<section class="card"><h3>Word counts across all {len(pairs)} cases</h3>'
            '<table><thead><tr><th scope="col">Outcome</th><th scope="col">Baseline</th>'
            f'<th scope="col">Candidate</th></tr></thead><tbody>{rows}</tbody></table></section>')


def api_charts(live_pairs):
    times = [sorted(row["response"]["latencyMs"] / 1_000 for row in version) for version in zip(*live_pairs)]
    cost = []
    for version in zip(*live_pairs):
        costs = [row["response"].get("cost") for row in version]
        cost.append(None if None in costs else sum(costs))
    return "".join((
        chart("Median planner latency", [median(t) for t in times], lambda v: f"{v:.2f} s"),
        chart("P95 planner latency", [t[ceil(.95 * len(t)) - 1] for t in times], lambda v: f"{v:.2f} s"),
        chart("Estimated API cost", cost, lambda v: f"${v:.5f}"),
    ))


def render_case(pair):
    a, b = pair
    change = {(True, True): "Passed both", (False, True): "Improved", (True, False): "Regressed",
              (False, False): "Failed both"}[a["success"], b["success"]]
    panels = []
    for label, row in zip(LABELS, pair, strict=True):
        components = row["gradingResult"]["componentResults"]
        checks = "".join(
            f'<li class="{"pass" if c["pass"] else "fail"}">{escape(c["reason"])}</li>'
            for c in components if c["assertion"]["metric"] != WORD_METRIC
        )
        word_check = next(c for c in components if c["assertion"]["metric"] == WORD_METRIC)
        output = row["response"]["output"]
        questions = "".join(
            f'<li><strong>{escape(t["name"])}</strong> ({t["source"]})<br>{escape(t["question"])}'
            f'<br><span class="muted">{escape(t["followUp"])}</span></li>'
            for t in output["topics"]
        )
        panels.append(f'<section><h3>{label} · {output["engine"]}</h3><ul>{checks}</ul>'
                      f'<p class="muted"><strong>Word limits</strong> · {escape(word_check["reason"])}</p>'
                      f'<ol class="questions" lang="vi">{questions}</ol></section>')
    return (f'<details><summary>{escape(a["testCase"]["description"])} · {change}</summary>'
            f'<div class="grid">{"".join(panels)}</div></details>')


def render(pairs, model, effort, recommendation, paths):
    improved = sum(not a["success"] and b["success"] for a, b in pairs)
    regressed = sum(a["success"] and not b["success"] for a, b in pairs)
    ordered = sorted(pairs, key=lambda pair: pair[0]["success"] == pair[1]["success"])
    live_pairs = [pair for pair in pairs if not pair[0]["vars"].get("simulateInvalidPlan")]
    live_charts = pass_chart("Overall pass", live_pairs) + "".join(
        pass_chart(title, live_pairs, metric)
        for title, metric in zip(("Valid generated plan", *METRICS[1:]), METRICS, strict=True)
    )
    replayed = all(row["response"]["metadata"].get("replayed") for pair in pairs for row in pair)
    sample_note = ("Promptfoo rescored the original model outputs. Latency and cost come from the original calls."
                   if replayed else "Each version ran once per case using the same assertions.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Interview question generation · Promptfoo</title><style>{STYLE}</style></head><body><main>
<h1>Interview question generation</h1>
<p class="muted">MentorHub voice planner · {len(pairs)} paired synthetic profiles · {escape(model)} · reasoning effort {escape(effort)}</p>
<p class="decision">{escape(recommendation)}</p>
<p>{improved} cases improved and {regressed} regressed. {sample_note}</p>
<h2 id="live-cases">Live model cases · {len(live_pairs)}</h2>
<p class="muted">These charts exclude the simulated invalid model response.</p>
<div class="grid">{live_charts}</div>
<h2>Full suite · {len(pairs)} cases</h2>
<div class="grid">{comparison_charts(pairs)}</div>
<h2>Word limits</h2>
<p class="muted">The 36-word opening and 25-word follow-up limits are scored separately from the overall pass.
The matched chart uses the profiles where both versions produced a generated plan.</p>
<div class="grid">{word_limit_charts(pairs)}</div>
<h2>Latency and cost</h2>
<div class="grid">{api_charts(live_pairs)}</div>
<p class="muted">Planner latency includes the model call, validation and fallback. The simulated invalid response is excluded.
Cost uses reported tokens at GPT-5.4 mini Standard rates. <a href="https://developers.openai.com/api/docs/models/gpt-5.4-mini">Model pricing</a></p>
<p><a href="{escape(paths[0].name)}">Baseline Promptfoo JSON</a> · <a href="{escape(paths[1].name)}">Candidate Promptfoo JSON</a></p>
<h2>Question plans by case</h2>
{"".join(render_case(pair) for pair in ordered)}
</main></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--recommendation", default="")
    args = parser.parse_args()
    paths = (args.baseline, args.candidate)
    pairs, model, effort = load_pair(*paths)
    args.output.write_text(render(pairs, model, effort, args.recommendation, paths), encoding="utf-8")
