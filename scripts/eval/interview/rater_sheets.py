#!/usr/bin/env python3
"""
US-24 — phiếu chấm mù cho bộ đánh giá AI Interview và ghép điểm của hai người chấm vào answers.csv.

    python scripts/eval/interview/rater_sheets.py export            # tạo 2 phiếu trong scripts/eval/phieu-cham/
    # mỗi người chấm MỘT phiếu, độc lập, điền cột diem (0–10, cho phép lẻ 0.5)
    python scripts/eval/interview/rater_sheets.py merge --rater1 <phiếu 1> --rater2 <phiếu 2>
    python scripts/eval/interview/run_eval.py

Phiếu ẩn nhãn nháp, dải điểm và điểm của AI; thứ tự câu được xáo (cố định theo seed) để không đoán được dải điểm.
"""
import argparse
import csv
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from common_eval import num, read_csv, use_ai_service, write_csv  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ANSWERS = HERE / "answers.csv"
SHEETS = HERE.parent / "phieu-cham"
FIELDS = ["id", "linh_vuc", "chu_de", "cau_hoi", "cau_tra_loi", "diem", "ghi_chu"]


def sheet_rows(rows: list[dict], questions: dict[tuple[str, str], str], seed: int) -> list[dict]:
    out = [{"id": r["id"], "linh_vuc": r["domain"], "chu_de": r["topic"], "cau_hoi": r.get("question") or questions[(r["domain"], r["topic"])],
            "cau_tra_loi": r["answer"], "diem": "", "ghi_chu": ""} for r in rows]
    random.Random(seed).shuffle(out)
    return out


def read_scores(path: pathlib.Path) -> dict[str, str]:
    """id -> điểm đã điền; ô trống bỏ qua. utf-8-sig: Excel lưu CSV kèm BOM."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        out = {}
        for r in csv.DictReader(f):
            text = (r.get("diem") or "").strip().replace(",", ".")
            if not text:
                continue
            value = num(text)
            if not 0 <= value <= 10:
                raise ValueError(f"{path.name}: điểm '{text}' của {r['id']} ngoài thang 0–10")
            out[r["id"]] = f"{value:g}"
    return out


def merge(rows: list[dict], sheets: dict[str, dict[str, str]]) -> int:
    index = {r["id"]: r for r in rows}
    for column, sheet in sheets.items():
        unknown = [i for i in sheet if i not in index]
        if unknown:
            raise ValueError(f"{column}: id không có trong answers.csv: {unknown[:5]}")
    changed = 0
    for column, sheet in sheets.items():
        for i, value in sheet.items():
            if index[i].get(column) != value:
                index[i][column] = value
                changed += 1
    return changed


def export(out_dir: pathlib.Path) -> None:
    use_ai_service()
    from app.interview import rule_based

    rows = read_csv(ANSWERS)
    questions = {(r["domain"], r["topic"]): rule_based.find_topic(r["domain"], r["topic"]).question for r in rows}
    out_dir.mkdir(parents=True, exist_ok=True)
    for rater in (1, 2):
        path = out_dir / f"phong-van-nguoi-cham-{rater}.csv"
        if path.exists():
            raise SystemExit(f"{path} đã tồn tại — không ghi đè phiếu có thể đang chấm dở")
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(sheet_rows(rows, questions, seed=rater))
        print(f"Đã tạo {path}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("export").add_argument("--out", type=pathlib.Path, default=SHEETS)
    m = sub.add_parser("merge")
    m.add_argument("--rater1", type=pathlib.Path)
    m.add_argument("--rater2", type=pathlib.Path)
    args = parser.parse_args(argv)
    if args.command == "export":
        export(args.out)
        return 0
    sheets = {c: read_scores(p) for c, p in (("rater1", args.rater1), ("rater2", args.rater2)) if p}
    if not sheets:
        parser.error("cần ít nhất --rater1 hoặc --rater2")
    rows = read_csv(ANSWERS)
    changed = merge(rows, sheets)
    write_csv(ANSWERS, rows)
    both = sum(1 for r in rows if r["rater1"] and r["rater2"])
    print(f"Đã cập nhật {changed} ô; {both}/{len(rows)} câu có đủ hai người chấm → {ANSWERS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
