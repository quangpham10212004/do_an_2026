"""Export blind holdout sheets or build Promptfoo cases from two completed reviews."""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from rater_sheets import read_scores, sheet_rows  # noqa: E402
from run_eval import OUTCOMES, TOLERANCE, live, read_csv, rubric, topic_of, write_csv  # noqa: E402

from build_cases import case  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("directory", type=Path)
    build = sub.add_parser("cases")
    build.add_argument("rater1", type=Path)
    build.add_argument("rater2", type=Path)
    build.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = read_csv(HERE / "holdout_answers.csv")
    if args.command == "export":
        questions = {(row["domain"], row["topic"]): topic_of(row).question for row in rows}
        args.directory.mkdir(parents=True, exist_ok=True)
        sheets = [args.directory / f"reviewer-{n}.csv" for n in (1, 2)]
        if any(sheet.exists() for sheet in sheets):
            parser.error("choose a fresh directory to preserve any completed scores")
        for n, sheet in enumerate(sheets, start=1):
            write_csv(sheet, sheet_rows(rows, questions, seed=700 + n))
        return

    first, second = read_scores(args.rater1), read_scores(args.rater2)
    expected = {row["id"] for row in rows}
    for index, sheet in enumerate((first, second), start=1):
        if sheet.keys() != expected:
            parser.error(f"reviewer {index} needs all {len(expected)} holdout IDs and no extra IDs")
    cases = []
    for row in rows:
        a, b = (float(sheet[row["id"]]) / 2 for sheet in (first, second))
        label = (a + b) / 2
        band_a, band_b = (live.band(rubric.round1(score)) for score in (a, b))
        outcome = OUTCOMES[band_a] if band_a == band_b else "UNCLEAR"
        cases.append(case(row, "Holdout", label=label, labelSource="RATERS", tolerance=TOLERANCE, outcome=outcome,
                          reviewer1=a, reviewer2=b))
    args.output.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
