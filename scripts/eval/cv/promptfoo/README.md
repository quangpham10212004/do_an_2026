# CV parsing and chatbot prompt eval

This eval runs the service's OpenAI CV parser with its production prompt, structured output schema, model settings, fallback and postprocessing. The prompt uses MentorHub's canonical skill names. The upload workflow checks consent and scans for embedded instructions before calling the parser.

The 20 existing synthetic PDFs use the same text extractor and label selection as the offline benchmark. The PDF skill and experience labels are provisional. Eight synthetic text cases cover sparse data, overlapping jobs, skills mentioned without evidence of experience, and embedded instructions. The parser must complete without fallback, reach skill F1 of at least 0.80, report experience within the fixture's tolerance, and omit forbidden content. PDF experience has a one-year tolerance. Synthetic cases use exact years or require `null`. Labelled project and education cases also check expected names or empty fields.

The [CV Promptfoo eval workflow](../../../../.github/workflows/cv-promptfoo.yml) runs on relevant same-repository pull requests to `main`, pushes to `main`, and manual runs. It uses the `OPENAI_API_KEY` GitHub Actions secret and publishes the JSON results as an artifact, including runs with assertion failures. Fork and Dependabot pull requests skip the live eval.

The chatbot suite calls the production enrichment engine with 15 fixed question states and three four-turn draft histories. It covers reviewed CV fields, profile goals, answers that fill several slots, skip actions, and embedded instructions. Checks cover OpenAI completion, Vietnamese output format, the expected missing topic or goal facts, and forbidden content. The baseline uses the archived question prompt. The revised variant uses the application's question prompt. Both use the same goal draft prompt.

Run from the repository root with the `ai-service` Python dependencies and a supported Node.js version. The examples load the repo's `.env`. Omit `--env-file .env` when the environment already contains the OpenAI settings. The commands make live calls with synthetic data.

```sh
export PROMPTFOO_PYTHON="$PWD/ai-service/.venv/bin/python"
export PROMPTFOO_DISABLE_TELEMETRY=1
"$PROMPTFOO_PYTHON" scripts/eval/cv/promptfoo/build_cases.py
"$PROMPTFOO_PYTHON" scripts/eval/cv/promptfoo/build_chat_cases.py
npx --yes promptfoo@0.128.0 eval -c scripts/eval/cv/promptfoo/promptfooconfig.yaml \
  --env-file .env --no-cache -j 4 -o scripts/eval/cv/promptfoo/out/workflow-cv.json
npx --yes promptfoo@0.128.0 eval -c scripts/eval/cv/promptfoo/chat-promptfooconfig.yaml \
  --env-file .env --no-cache -j 4 -o scripts/eval/cv/promptfoo/out/chat-comparison.json
npx --yes promptfoo@0.128.0 eval -c scripts/eval/cv/promptfoo/chat-promptfooconfig.yaml \
  --env-file .env --no-cache --repeat 3 -j 4 -o scripts/eval/cv/promptfoo/out/chat-repeat.json
"$PROMPTFOO_PYTHON" scripts/eval/cv/promptfoo/workflow_report.py \
  scripts/eval/cv/promptfoo/out/workflow-cv.json \
  scripts/eval/cv/promptfoo/out/chat-comparison.json \
  scripts/eval/cv/promptfoo/out/workflow-report.html \
  --repeat scripts/eval/cv/promptfoo/out/chat-repeat.json
npx --yes promptfoo@0.128.0 view
```

An eval exit code of 100 means at least one assertion failed. The export still contains the full results. Open `out/workflow-report.html` for charts and expandable comparisons. The repeat run and the `--repeat` report argument are optional. Latency includes HTTP and engine postprocessing. Cost estimates use reported token usage and published GPT-6 Luna short-context Standard rates. [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

The CV Promptfoo provider exercises the model parser after PDF text extraction or with synthetic text. The chatbot provider starts from fixed reviewed CV fields and histories. The service's pytest suites separately cover upload validation, consent, suspicious-PDF routing, and profile updates after confirmation.

## GPT-6 Luna results, December 20, 2026

The current parser passed 28/28 cases, with mean skill F1 of 0.992, 6/6 labelled project checks and 10/10 labelled education checks. Median latency was 1.88 seconds, p95 was 3.70 seconds and estimated API cost was $0.00476.

The paired question run improved from 12/15 to 13/15. Across three samples per case, it improved from 37/45 to 41/45. In the repeat run, median latency rose from 1.16 to 1.25 seconds, p95 rose from 1.47 to 2.01 seconds and estimated cost rose from $0.00246 to $0.00300. Both variants passed all nine adversarial question observations. The revised prompt is the application default.

When the mentee had already identified a database obstacle and a deadline, the original chose `FREE_FORM` and asked which query they wanted to practise on. The revision selected `MENTORING_PREFERENCE` and asked which form of support they preferred. The revision also asked about the deadline when it was the only missing detail. The fixed wording check missed the valid phrasing “vào thời điểm nào” and also missed the original's valid “cản trở” wording in another case. Both variants returned to a known REST API focus in all three repeat samples after the mentee skipped the timeline.

Goal drafting passed 2/9 observations per variant in the repeat run. Sparse drafts often contained two sentences. Other drafts switched from “mentee” to directly addressing the reader as “bạn,” a pattern also present in the goal prompt's example.
