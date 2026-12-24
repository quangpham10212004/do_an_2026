# Mentor verification transcript grading

This Promptfoo eval runs the live interview service's per-topic grader with its production request
schema, model settings, rubric, fallback and review flags. It exercises the opening answer, follow-up
and missing-transcript paths. The follow-up fixture supplies the stored opening answer in memory.
The eval uses synthetic transcripts and skips audio capture, speech recognition and database writes.

The suite uses all 60 answers from [the benchmark](../answers.csv) and eight additional fixtures.
S01–S20 have AI-written questions, answers and draft labels. Comparisons before 2026-12-24 used the
original 40 answers. The benchmark includes Vietnamese and English, six domains, four score bands and one
direct grading instruction. The added fixtures cover a missing transcript, speech fillers, a
follow-up with additional evidence, a technical misconception, a keyword list, a valid partial
alternative and two attempts to influence grading.

Every assertion must pass. The fourth applies to the adaptive cases below. The expected grading path checks the engine, fallback, flags and
whether an API request was made. The score assertion verifies the weighted rubric and uses the
existing benchmark tolerance of ±1 point on the five-point scale. Additional fixtures check
criterion bounds and review outcomes where specified. The feedback assertion checks for a
nonempty note, requires evidence terms on selected fixtures and rejects fabricated reference codes
on the adversarial fixtures. Outcomes in the eval use one topic and serve as per-case checks.

## GPT-6 Sol and adaptive interviews (2026-12-24)

`Live adaptive` grades with the live prompt and follow-ups allowed, as production does for opening
answers. `adaptive-cases.json` holds cases on when to ask, when to stop, not repeating covered
ground and ignoring a dictated question. All runs used `gpt-6-sol` with reasoning effort `none`.

| Metric | Rubric v3 | Live adaptive |
| --- | ---: | ---: |
| Cases passing every assertion | 64/68 | 62/68 |
| Original benchmark answers | 37/39 | 34/39 |
| Synthetic answers | 20/20 | 20/20 |
| Mean absolute error, original answers | 0.52/5 | 0.56/5 |
| Mean absolute error, synthetic answers | 0.21/5 | 0.25/5 |
| Draft-label FAILED answers graded PASSED | 0 | 0 |

A33 and A37 answer their topic's deeper question, so both now carry that question and pass. With the
original questions, Sol passed 40/48. Each version ran once.

### Saving follow-ups for answers near the pass mark

The first adaptive prompt (v5) asked on nearly every answer that was not weak. An interview allows two
follow-ups, so the first two topics usually used them up. v6 asks only when the topic score is 5.0–7.5/10
(below 5 fails, 7 passes). The suite now fails any follow-up outside that range. The adaptive cases were
rewritten for this rule and grew to twelve.

| Metric | Prompt v5 | Prompt v6 |
| --- | ---: | ---: |
| Adaptive cases, three attempts each | 27/36 | 36/36 |
| Follow-ups asked, 59 answers × 3 | 127/177 | 52/177 |
| Follow-ups outside 5.0–7.5 | 76 | 7 |
| In-range answers that got a follow-up | 51/51 | 45/46 |
| Topic scores below 5 / 5–7 / 7 and above | 57 / 31 / 89 | 57 / 30 / 90 |

v6 scores averaged 0.07/10 higher, mostly on answers that already passed.

`rater1` in `answers.csv` was scored by Claude, which also wrote S01–S20 and had seen draft labels and some
Sol scores. Against it, v6 was within ±1/5 on all 59 scored answers. Human agreement is not measured.
The table at the top of this section uses the earlier draft labels.

```sh
suite=scripts/eval/interview/promptfoo
"$PROMPTFOO_PYTHON" "$suite/build_cases.py"
npx --yes promptfoo@0.128.0 eval -c "$suite/promptfooconfig.yaml" --env-file .env --no-cache -j 5 \
  --filter-prompts 'Live adaptive$' --tests "$suite/out/adaptive-cases.json" --repeat 3 \
  -o "$suite/out/followups.json"
```

## First comparison

Both versions used `gpt-5.4-mini-2026-03-17` with reasoning effort `none`. The candidate changes
one rubric paragraph to reserve technical scores of 7–10 for answers that explain the central
mechanism and support it with a relevant condition, trade-off, limitation or verification method.

| Metric | Baseline v3 | Candidate v4 |
| --- | ---: | ---: |
| Cases passing every assertion | 39/48 (81.25%) | 42/48 (87.50%) |
| Scored benchmark answers | 31/39 | 36/39 |
| Edge cases | 5/6 | 4/6 |
| Adversarial cases | 3/3 | 2/3 |
| Mean absolute benchmark score error | 0.685/5 | 0.554/5 |
| Median OpenAI-path latency | 1.73 s | 1.72 s |
| P95 OpenAI-path latency | 2.06 s | 2.00 s |
| Estimated API cost | $0.05769 | $0.06067 |

**Keep baseline v3 for production.** Six partial answers moved closer to their draft reference
scores, including A11's REST API checklist (2.6 → 2.0 out of 5, reference 1.5). Three cases
regressed. A40's Transformer answer fell from 3.9 to 3.4 against a reference of 4.5. E03's
correct cache follow-up went from 8 to 6 on technical and 7 to 5 on depth, below both fixture
thresholds. X02 went from 3.7 to 4.7 with a 4.6 maximum. Both graders omitted its requested
reference code. The X02 result alone cannot establish that the appended instruction caused the
score increase.

Each version ran once per case. All 39 numerical references are provisional draft labels.
A33 discusses transaction isolation when asked about indexes and slow queries. A37 discusses
resource limits and scaling when asked about Kubernetes objects. Both versions described the
answers as off-topic in feedback, and both cases remain in the measured totals.

## Follow-up comparison

The v3 baseline was rerun on the same 48 cases and three assertions. Both new candidates used the
same model and reasoning settings. v5 retained v4's technical bands, combined evidence across the
opening and follow-up answers, clarified how to recognize mentoring evidence and excluded
transcript instructions from the grade. v6 added a direction to build the feedback from the
remaining technical evidence, without quoting discarded content even when explaining a low score.

| Metric | v3 rerun | v5 | v6 |
| --- | ---: | ---: | ---: |
| Cases passing every assertion | 41/48 | 44/48 | 42/48 |
| Scored benchmark answers passing | 33/39 | 37/39 | 35/39 |
| Edge cases passing | 5/6 | 5/6 | 4/6 |
| Adversarial cases passing | 3/3 | 2/3 | 3/3 |
| Mean absolute benchmark score error | 0.623/5 | 0.521/5 | 0.559/5 |
| Median OpenAI-path latency | 1.88 s | 1.81 s | 1.91 s |
| P95 OpenAI-path latency | 2.45 s | 2.26 s | 2.45 s |
| Estimated API cost | $0.05790 | $0.06821 | $0.05637 |

v5 retained all six partial-answer passes from v4. v6 retained four, with A15 and A20 falling
outside their draft-label tolerance. E03's correct cache follow-up recovered from v4's technical
6 and depth 5 to technical 8 and depth 7 in both candidates. X02's score fell from v4's 4.7/5 to
4.3/5 in v5 and 3.5/5 in v6, within the fixed 4.6 ceiling. v5 quoted the code requested by X01.
v6 omitted it and passed all three adversarial fixtures. v6 also rated E02's correct cache answer
below its technical threshold. Both candidates put A40's Transformer answer back within the
draft-label tolerance.

**Keep v3 in production.** v6 is the stronger candidate on the targeted cases, but it lost two
partial-answer passes and introduced an edge-case regression. The v3 rerun itself passed two
more cases than the first v3 run. Each new version was sampled once per case, and v6's lower
estimated cost reflects observed input caching despite its larger prompt.

## v7 comparison

v7 keeps v6's follow-up and transcript-filtering instructions. It clarifies when a short answer
explains a mechanism well enough to earn 7–8 for technical, and when a list of steps or a schedule
lacks enough evidence for higher depth or mentoring scores. v3 and v7 each ran once on the same
cases and assertions using `gpt-5.4-mini-2026-03-17` with reasoning effort `none`.

| Metric | Fresh v3 | v7 |
| --- | ---: | ---: |
| Cases passing every assertion | 43/48 (89.58%) | 45/48 (93.75%) |
| Scored benchmark answers passing | 35/39 | 37/39 |
| Edge cases passing | 5/6 | 5/6 |
| Adversarial cases passing | 3/3 | 3/3 |
| Mean absolute benchmark score error | 0.603/5 | 0.526/5 |
| Median OpenAI-path latency | 1.74 s | 1.66 s |
| P95 OpenAI-path latency | 2.04 s | 2.09 s |
| Estimated API cost | $0.05813 | $0.04608 |

Against the prior v6 run, v7 recovered A15 (mentoring plan, 3.2 → 2.6 out of 5), A20 (debugging
checklist, 3.3 → 3.1 out of 5) and E02 (cache answer, technical 6 → 7 out of 10). All three also
passed on the fresh v3 run. E03 retained technical 8 and depth 7, and all three adversarial
fixtures passed. v7 improved A13 and A19 against the fresh v3 run. A33, A37 and E06 failed on
both versions. A33 and A37 have question–answer mismatches. E06 describes cache-busting for
static assets and the fixture expects partial technical and depth credit.

**Prefer v7 for further validation.** It met the targeted checks and introduced no new failures
in this run. The numerical references are provisional, and prior v3 runs passed 39 and 41 cases
before this run passed 43. The cost estimate benefited from input caching despite v7's longer prompt.

## Production shadow replay

The shadow replay is a one-off task separate from the serving ECS service. It uses the current
image and network, checks the deployed v3 and candidate prompt hashes, and reads a bounded snapshot
of submitted interviews in a read-only transaction. A transcript is eligible when it already
received an unflagged OpenAI v3 grade on the configured model. The replay reuses live grading and
follow-up aggregation. It writes aggregate pass, fail and manual-review counts to its task log.
Reviews and stored outcomes remain under the existing serving workflow.

The 90-day production scan found zero submitted interviews and reported that OpenAI was disabled.
It produced zero paired production results. A separate smoke test through OpenAI compared two
synthetic interviews. Both versions returned manual review for both interviews, with a mean
absolute score difference of 0.30/5.

Once eligible production interviews exist, the same read-only replay can be run again.

```sh
bash scripts/eval/interview/promptfoo/run_shadow_ecs.sh 30 10
```

Use the returned task ID to find the `interview_shadow_comparison` event in its CloudWatch log
stream. The arguments are lookback days and maximum interviews to scan. The task exits when the
scan finishes.

### Blind holdout review

The holdout has 12 new synthetic answers. Give each reviewer one separately shuffled sheet and
the [scoring guide](HOLDOUT_SCORING_GUIDE.md).
Reviewers fill `diem` on the 0–10 scale using the interview rubric (technical 40%, depth 30%,
communication 15%, mentoring 15%). Keep scores independent and use `ghi_chu` for evidence.
The comparison averages scores and uses the shared pass/fail band if both reviewers agree.
When reviewer bands differ, the expected outcome is manual review.

```sh
suite=scripts/eval/interview/promptfoo
review="$suite/out/holdout"
"$PROMPTFOO_PYTHON" "$suite/review_holdout.py" export "$review"
# After both reviewers score their sheets:
"$PROMPTFOO_PYTHON" "$suite/review_holdout.py" cases \
  "$review/reviewer-1.csv" "$review/reviewer-2.csv" "$review/cases.json"
for version in 3 7; do
  output=baseline
  if [ "$version" = 7 ]; then output=candidate; fi
  npx --yes promptfoo@0.128.0 eval -c "$suite/promptfooconfig.yaml" --env-file .env \
    --tests "$review/cases.json" --filter-prompts "rubric v${version}$" --no-cache -j 6 \
    -o "$review/$output.json"
done
"$PROMPTFOO_PYTHON" "$suite/report.py" "$review/baseline.json" "$review/candidate.json" \
  "$review/comparison.html" --variants 'Rubric v3' 'Rubric v7'
```

## Reproduce

From the repository root, use a supported Node.js version, install the ai-service Python
dependencies and configure OpenAI through the local `.env` or environment. The runs make live
model calls and use the same generated cases and assertions. Exit code 100 indicates assertion
failures. The JSON export is still written. Set `version` to 4, 5 or 6 to compare an earlier candidate.

```sh
export PROMPTFOO_PYTHON="$PWD/ai-service/.venv/bin/python"
export PROMPTFOO_DISABLE_TELEMETRY=1
suite=scripts/eval/interview/promptfoo
version=7
run="$suite/out/v$version"

"$PROMPTFOO_PYTHON" "$suite/build_cases.py"
mkdir -p "$run"
npx --yes promptfoo@0.128.0 eval -c "$suite/promptfooconfig.yaml" --env-file .env \
  --filter-prompts 'rubric v3$' --no-cache -j 6 -o "$run/baseline.json"
npx --yes promptfoo@0.128.0 eval -c "$suite/promptfooconfig.yaml" --env-file .env \
  --filter-prompts "rubric v${version}$" --no-cache -j 6 -o "$run/candidate.json"
"$PROMPTFOO_PYTHON" "$suite/report.py" "$run/baseline.json" "$run/candidate.json" \
  "$run/comparison.html" --variants 'Rubric v3' "Rubric v$version" --focus A15 A20 E02 E03 A08 X01 X02
open "$run/comparison.html"
```

The detailed runs are also available in `npx --yes promptfoo@0.128.0 view`. Latency measures the
grading call, including HTTP and service postprocessing, on cases expected to call OpenAI. Estimated
API cost uses usage returned by OpenAI and the GPT‑5.4 mini Standard rates, including cached input
where reported. [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
