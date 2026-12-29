import io
import json
import tarfile

import polars as pl
import pytest

from app.intake import BadFile, NeedsChoice, NoOriginals, analyse, build_rows, missing_rows, read_table
from app.intake.detect import analyse_original

ROWS = [{"prompt": f"q{i}", "completion": f"a{i}", "enhanced_prompt": "", "enhanced_completion": f"A{i}", "checklist_total_score": "5"} for i in range(5)]


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()


def tar(files, gz=True):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz" if gz else "w") as t:
        for name, data in files:
            info = tarfile.TarInfo(name)
            if data is None:
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                t.addfile(info)
            else:
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
    return b.getvalue()


def parquet(rows):
    b = io.BytesIO()
    pl.DataFrame(rows).write_parquet(b)
    return b.getvalue()


@pytest.mark.parametrize("data", [
    jsonl(ROWS), json.dumps(ROWS).encode(), json.dumps({"rows": ROWS}).encode(), parquet(ROWS),
    tar([("out/part-1.parquet", parquet(ROWS[:3])), ("out/part-2.parquet", parquet(ROWS[3:]))]),
    pl.DataFrame(ROWS).write_csv().encode(), pl.DataFrame(ROWS).write_csv(separator=";").encode(),
    b"\xef\xbb\xbf" + pl.DataFrame(ROWS).write_csv().encode(), pl.DataFrame(ROWS).write_csv().encode("utf-16"),
], ids=["jsonl", "json", "wrapped", "parquet", "tar.gz", "csv", "semicolon", "bom", "utf16"])
def test_formats(data):
    rows = read_table(data)
    cols = analyse(rows)
    assert (cols["answer"], cols["adapted"], cols["prompt"]) == ("completion", "enhanced_completion", "prompt")
    got, unmatched = build_rows(rows, cols)
    assert [(r["original"], r["adapted"]) for r in got] == [(f"a{i}", f"A{i}") for i in range(5)] and unmatched == 0


BAD = {
    "empty": b"", "spaces": b"  \n ", "latin1": "prompt,completion\ncafé,é".encode("latin-1"), "zip": b"PK\x03\x04xx",
    "binary": b"\x00\x01\x02,\n" * 30, "header only": b"prompt,completion\n", "cut json": jsonl(ROWS)[:-20], "one column": b"a\nb\nc\n",
    "not rows": b"[1,2]", "cut parquet": parquet(ROWS)[:-30], "cut gzip": tar([("a.parquet", parquet(ROWS))])[:-40],
    "path traversal": tar([("../../x.parquet", parquet(ROWS))]), "absolute path": tar([("/x.parquet", parquet(ROWS))]),
    "symlink": tar([("ok.parquet", parquet(ROWS)), ("link.parquet", None)]), "bomb": tar([("a.parquet", bytes(210 * 1024 * 1024))]),
    "deep": b"[" * 100000, "too many": jsonl([{"a": "1", "b": "2"}] * 10001), "too big": b"a" * (20 * 1024 * 1024 + 1),
    "same names": b"a,a\n1,2\n",
}


@pytest.mark.parametrize("name", BAD)
def test_bad_files_get_a_helpful_message(name):
    with pytest.raises(BadFile) as e:
        read_table(BAD[name])
    assert len(str(e.value)) > 25


def test_one_row_and_ten_thousand_rows():
    assert len(read_table(jsonl(ROWS[:1]))) == 1
    assert len(read_table(jsonl([{**ROWS[0], "prompt": str(i)} for i in range(10000)]))) == 10000


def test_numbers_keep_their_written_form():
    assert read_table(b'{"a": 1.50, "b": {"x": 2}}\n{"a": 3, "b": null}')[0] == {"a": "1.50", "b": '{"x": "2"}'}


def test_school_ticket_shape_and_picker():
    rows = [{"text": f"t{i}", "label": "late", "enhanced_prompt": "", "enhanced_completion": "x", "id": str(i), "source": "s"} for i in range(4)]
    cols = analyse(rows)
    assert (cols["answer"], cols["prompt"], cols["id"]) == ("label", "text", "id")
    two = [{**r, "category": "c"} for r in rows]
    with pytest.raises(NeedsChoice) as e:
        analyse(two)
    assert [o["column"] for o in e.value.options] == ["label", "category"] and e.value.options[0]["samples"] == ["late"]
    assert analyse(two, "category")["answer"] == "category"


def test_missing_originals_match_by_id_then_prompt_never_position():
    adapted = [{"id": str(i), "prompt": f"p{i}", "enhanced_completion": f"A{i}"} for i in (3, 1, 2, 9)]
    with pytest.raises(NoOriginals):
        analyse(adapted)
    cols = {"adapted": "enhanced_completion", "prompt": "prompt", "id": "id"}
    original = [{"id": str(i), "prompt": f"p{i}", "completion": f"a{i}"} for i in range(1, 4)]
    rows, unmatched = build_rows(adapted, cols, original, analyse_original(original))
    assert [(r["original"], r["adapted"]) for r in rows] == [("a3", "A3"), ("a1", "A1"), ("a2", "A2")] and unmatched == 1
    no_id = [{k: v for k, v in r.items() if k != "id"} for r in original]
    rows, _ = build_rows(adapted, cols, no_id, analyse_original(no_id))
    assert [r["original"] for r in rows] == ["a3", "a1", "a2"]


def test_same_prompt_with_two_answers_is_not_guessed():
    original = [{"prompt": "p", "completion": "a"}, {"prompt": "p", "completion": "b"}]
    rows, unmatched = build_rows([{"prompt": "p", "enhanced_completion": "A"}], {"adapted": "enhanced_completion", "prompt": "prompt", "id": None},
                                 original, analyse_original(original))
    assert rows == [] and unmatched == 1


def test_duplicate_ids_are_ignored():
    assert analyse([{**r, "id": "1"} for r in ROWS])["id"] is None


def test_rows_that_did_not_come_back():
    original = [{"prompt": "p1", "completion": "a"}] * 3 + [{"prompt": "p2", "completion": "b"}, {"prompt": "p3", "completion": "c"}]
    back = [{"prompt": "p1", "completion": "a", "enhanced_completion": "x"}, {"prompt": "p2", "completion": "b", "enhanced_completion": "y"}]
    assert missing_rows(back, analyse(back), original, analyse_original(original)) == {
        "original_rows": 5, "returned_rows": 2, "exact_duplicate_removed": 2, "missing_no_duplicate_found": 1}


def test_a_file_that_another_tool_rewrote():
    rows = [{"question": f"q{i}", "answer": f"a{i}", "new_answer": f"A{i}"} for i in range(4)]
    assert analyse(rows) == {"adapted": "new_answer", "answer": "answer", "prompt": "question", "id": None}
