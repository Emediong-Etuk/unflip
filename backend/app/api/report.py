"""Builds the clean file, the report and the files verify.py needs. Same rows in, same bytes out."""
import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from sqlalchemy import select

from ..checker import CHECKER_VERSION
from ..contract import VERSION as CONTRACT_V
from ..db import AgentCall, Row
from ..judges import VERSION as JUDGE_V
from ..orchestrator.store import recount
from ..repair import VERSION as REPAIR_V

ROOT = Path(__file__).resolve().parents[3]
VERIFY = ROOT / "verify/verify.py"
MEANING = ("This report shows that the protected parts of each answer were preserved. It does not show that the original answers were right. "
           "Changed does not mean wrong: a new answer can also correct a mistake.")


def _lines(items):
    return "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items).encode("utf-8", "surrogatepass")


def _rows(s, run):
    return s.scalars(select(Row).where(Row.run_id == run.id).order_by(Row.n)).all()


def clean_rows(rows, column):
    return [{**r.source, column: r.clean, "unflip_row": r.n, "unflip_state": r.state} for r in rows]


def files(s, run):
    rows, column = _rows(s, run), run.info["columns"]["adapted"]
    out = {"original.jsonl": _lines({"unflip_row": r.n, "prompt": r.prompt, "answer": r.original} for r in rows),
           "adapted.jsonl": _lines({"unflip_row": r.n, "prompt": r.prompt, "answer": r.adapted} for r in rows),
           "clean.jsonl": _lines(clean_rows(rows, column))}
    c = recount(s, run)
    models = {}
    for role, model in s.execute(select(AgentCall.role, AgentCall.model).where(AgentCall.run_id == run.id, AgentCall.outcome == "ok").distinct()):
        models.setdefault(role, []).append(model)
    live = run.info.get("live") or {}
    report = {
        "made_by": "Unflip", "report_version": 1, "checker_version": CHECKER_VERSION, "what_this_shows": MEANING,
        "source_file": {"name": run.filename, "sha256": run.file_sha256},
        "adaption": {k: live[k] for k in ("uploaded_id", "dataset_id", "adaption_run_id") if live.get(k)} | (run.info.get("adaption") or {}),
        "partial": bool(run.info.get("partial")), "code_only": run.code_only,
        "files": {name.split(".")[0]: {"name": name, "sha256": hashlib.sha256(data).hexdigest()} for name, data in out.items()},
        "clean_column": column, "contract": run.contract,
        "models": models, "prompt_versions": {"contract": CONTRACT_V, "judges": JUDGE_V, "repair": REPAIR_V},
        "rows_not_returned": run.info.get("missing"), "rows_without_an_original": run.info.get("unmatched", 0),
        "found_by_code": c["found"], "counts": c["final"], "answers_changed": c["changed"],
        "rows": [{"row": r.n, "code_result": r.code_result, "state": r.state, "decided_by": r.decided_by, "note": r.note,
                  "fields": r.fields, **({"votes": r.votes} if r.votes else {}),
                  **({"repair_checks": [t["result"] + (f", judges: {t['judges']}" if t.get("judges") else "") for t in r.tries]} if r.tries else {})} for r in rows]}
    out["report.json"] = (json.dumps(report, ensure_ascii=False, indent=1) + "\n").encode("utf-8", "surrogatepass")
    return out


def safe_cell(v):
    """A spreadsheet runs cells that start with these characters. A plain negative number is safe and stays as it is."""
    v = "" if v is None else str(v)
    if v[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"-\d+(?:\.\d+)?", v):
        return "'" + v
    return v


def clean_csv(s, run):
    rows = clean_rows(_rows(s, run), run.info["columns"]["adapted"])
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    names = list(dict.fromkeys(k for r in rows for k in r))
    w.writerow([safe_cell(n) for n in names])
    w.writerows([safe_cell(r.get(n)) for n in names] for r in rows)
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8", "replace")


def bundle(s, run):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files(s, run).items():
            z.writestr(name, data)
        z.writestr("verify.py", VERIFY.read_bytes())
        z.writestr("HOW_TO_CHECK.txt", "Run this in the folder with these files. It needs Python 3.9 or newer and nothing else.\n\n"
                   "python verify.py original.jsonl adapted.jsonl clean.jsonl report.json\n\n" + MEANING + "\n")
    return buf.getvalue()
