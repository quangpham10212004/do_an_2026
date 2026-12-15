#!/usr/bin/env python3
"""
US-26 — ghép phiếu chấm của hai người chấm độc lập vào cột rater1 / rater2 của suggestions.csv.

Quy trình:
    python3 scripts/eval/matching/capture.py --rater-sheet /tmp/rater-A.csv     # xuất phiếu trống (ẩn điểm, hạng, nhãn nháp)
    cp /tmp/rater-A.csv /tmp/rater-B.csv                                       # mỗi người một bản, chấm cột `label` 0/1/2
    python3 scripts/eval/matching/merge_ratings.py --rater1 /tmp/rater-A.csv --rater2 /tmp/rater-B.csv
    python3 scripts/eval/matching/metrics.py --report scripts/eval/matching/out/report.md   # kappa + kết quả chính thức

Ô `label` để trống thì giữ nguyên giá trị đang có trong suggestions.csv. Nhãn ngoài 0/1/2 hoặc cặp không có trong
suggestions.csv → dừng, không ghi gì.
"""
import argparse
import csv
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def read_sheet(path: pathlib.Path) -> dict[tuple[str, str], str]:
    with path.open(encoding="utf-8-sig") as fh:   # Excel lưu CSV kèm BOM
        rows = list(csv.DictReader(fh))
    out = {}
    for r in rows:
        label = (r.get("label") or "").strip()
        if not label:
            continue
        if label not in ("0", "1", "2"):
            raise ValueError(f"{path.name}: nhãn '{label}' của ({r['mentee']}, {r['mentor']}) không thuộc 0/1/2")
        out[(r["mentee"], r["mentor"])] = label
    return out


def merge(suggestions: list[dict], sheets: dict[str, dict[tuple[str, str], str]]) -> int:
    """Ghi nhãn vào suggestions (tại chỗ). Trả về số ô đã cập nhật."""
    index = {(r["mentee"], r["mentor"]): r for r in suggestions}
    for column, sheet in sheets.items():
        unknown = [pair for pair in sheet if pair not in index]
        if unknown:
            raise ValueError(f"{column}: {len(unknown)} cặp không có trong suggestions.csv, vd. {unknown[0]}")
    changed = 0
    for column, sheet in sheets.items():
        for pair, label in sheet.items():
            if index[pair].get(column) != label:
                index[pair][column] = label
                changed += 1
    return changed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rater1", type=pathlib.Path)
    parser.add_argument("--rater2", type=pathlib.Path)
    parser.add_argument("--suggestions", type=pathlib.Path, default=HERE / "out" / "suggestions.csv")
    args = parser.parse_args(argv)
    sheets = {col: read_sheet(p) for col, p in (("rater1", args.rater1), ("rater2", args.rater2)) if p}
    if not sheets:
        parser.error("cần ít nhất --rater1 hoặc --rater2")
    with args.suggestions.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields, rows = reader.fieldnames, list(reader)
    changed = merge(rows, sheets)
    with args.suggestions.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    both = sum(1 for r in rows if r.get("rater1") and r.get("rater2"))
    print(f"Đã cập nhật {changed} ô; {both}/{len(rows)} cặp có đủ hai người chấm → {args.suggestions}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
