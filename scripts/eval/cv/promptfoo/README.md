# CV parsing prompt eval

This eval runs the service's OpenAI CV parser with its production prompt, structured output schema, model settings, fallback and postprocessing. The prompt uses MentorHub's canonical skill names. The upload workflow checks consent and scans for embedded instructions before calling the parser.

The 20 existing synthetic PDFs use the same text extractor and label selection as the offline benchmark. The current PDF labels are provisional. Eight synthetic cases exercise sparse data, overlapping jobs, skills mentioned without evidence of experience, and embedded instructions. A case passes when OpenAI completes without fallback, skill F1 is at least 0.80, experience is correct within the fixture's tolerance, and the output omits the fixture's forbidden content. PDF experience uses the existing one-year tolerance. Synthetic cases use exact years or require `null`.

The [CV Promptfoo eval workflow](../../../../.github/workflows/cv-promptfoo.yml) runs on relevant same-repository pull requests to `main`, pushes to `main`, and manual runs. It uses the `OPENAI_API_KEY` GitHub Actions secret and publishes the JSON results as an artifact, including runs with assertion failures. Fork and Dependabot pull requests skip the live eval.

Run from the repository root with the `ai-service` Python dependencies installed, a supported Node.js version, and the repo-local `.env` or shell environment configured for OpenAI. These commands make live model calls using synthetic data.

```sh
export PROMPTFOO_PYTHON="$PWD/ai-service/.venv/bin/python"
export PROMPTFOO_DISABLE_TELEMETRY=1
"$PROMPTFOO_PYTHON" scripts/eval/cv/promptfoo/build_cases.py
npx --yes promptfoo@0.128.0 eval -c scripts/eval/cv/promptfoo/promptfooconfig.yaml \
  --no-cache -j 6 -o scripts/eval/cv/promptfoo/out/production.json
npx --yes promptfoo@0.128.0 view
```

An eval exit code of 100 means at least one assertion failed. The export still contains the full results. Latency measures the parser call including HTTP and service postprocessing. For the default GPT-6 Luna run on OpenAI, estimated cost uses reported token usage and published short-context Standard rates. [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

If you have the earlier `out/comparison.json` export, generate a chart report against its pre-change baseline with `python scripts/eval/cv/promptfoo/report.py scripts/eval/cv/promptfoo/out/production.json --baseline scripts/eval/cv/promptfoo/out/comparison.json`.
