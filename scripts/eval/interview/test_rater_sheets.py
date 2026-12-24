import pytest

from rater_sheets import merge, read_scores, sheet_rows


def test_sheet_hides_labels_and_keeps_every_answer():
    rows = [{"id": f"A{i}", "domain": "backend", "topic": "t", "answer": "a", "draft_label": "3", "band": "3-5"}
            for i in range(5)]
    rows[0]["question"] = "own"
    out = sheet_rows(rows, {("backend", "t"): "q"}, seed=1)
    assert {r["id"]: r["cau_hoi"] for r in out} == {"A0": "own", **{f"A{i}": "q" for i in range(1, 5)}}
    assert sorted(r["id"] for r in out) == [r["id"] for r in rows]
    assert all("draft_label" not in r and "band" not in r and r["diem"] == "" for r in out)


def test_read_scores_accepts_bom_and_decimal_comma(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text('id,diem\nA1,"7,5"\nA2,\n', encoding="utf-8-sig")
    assert read_scores(path) == {"A1": "7.5"}
    path.write_text("id,diem\nA1,11\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_scores(path)


def test_merge_rejects_unknown_id_without_writing():
    rows = [{"id": "A1", "rater1": "", "rater2": ""}]
    with pytest.raises(ValueError):
        merge(rows, {"rater1": {"A1": "5"}, "rater2": {"Z9": "1"}})
    assert rows[0]["rater1"] == ""
    assert merge(rows, {"rater1": {"A1": "5"}}) == 1 and rows[0]["rater1"] == "5"
