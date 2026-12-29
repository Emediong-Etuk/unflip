"""Put run C, the Adaptive Data run on real public rows, through all of Unflip with its agents, and save what happened.

    ADAPTION_API_KEY=... python bench/unflip_real.py evidence/run_c/unflip.json

What the contract agent suggests is confirmed as it is, the way a visitor would press the button without changing anything.
"""
import json, os, sys, tempfile, time
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/run_c.db")  # bench/save_demo.py can read it afterwards
os.environ.setdefault("UNFLIP_MAX_JUDGED_ROWS", "100000")
from sqlalchemy import select
from app import db
from app.adaption_client import HostedModels
from app.checker import CHECKER_VERSION
from app.orchestrator import Worker

kinds = {r["prompt"].strip(): r["kind"] for r in map(json.loads, open(ROOT / "bench/data/real.jsonl", encoding="utf-8"))}
rows = [json.loads(l) for l in open(ROOT / "evidence/run_c/export.jsonl", encoding="utf-8") if l.strip()]
db.init()
worker = Worker(models=HostedModels())
with db.Session() as s:
    run = db.Run(state="uploaded", visitor="bench", filename="run_c_export.jsonl", info={}, code_only=False)
    s.add(run)
    s.flush()
    worker.add_rows(s, run, rows)
    s.commit()
    rid = run.id
started = time.perf_counter()
while True:
    if worker.tick():
        continue
    with db.Session() as s:
        run = s.get(db.Run, rid)
        if run.state == "contract_ready":
            run.state = "checking"
            s.commit()
            continue
        if run.state not in ("uploaded", "checking", "judging", "repairing"):
            break
    time.sleep(1)
with db.Session() as s:
    run = s.get(db.Run, rid)
    out = list(s.scalars(select(db.Row).where(db.Row.run_id == rid).order_by(db.Row.n)))
    calls = list(s.scalars(select(db.AgentCall).where(db.AgentCall.run_id == rid)))
    by_kind = lambda f: {k: dict(Counter(f(r) for r in out if kinds[r.prompt.strip()] == k)) for k in ("maths", "bank", "reading")}
    looks = [v for r in out for v in r.votes if v["judge"] == "investigate"]
    result = {
        "checker_version": CHECKER_VERSION, "contract": run.contract, "state": run.state, "minutes": round((time.perf_counter() - started) / 60, 1),
        "code_found": by_kind(lambda r: r.code_result), "ended_as": by_kind(lambda r: r.state),
        "investigator": {"rows": len(looks), "verdicts": dict(Counter(v["verdict"] for v in looks)), "steps": dict(Counter(x["tool"] for v in looks for x in v["steps"]))},
        "agent_calls": dict(Counter(c.role for c in calls)), "agent_tokens": sum(c.tokens_in + c.tokens_out for c in calls),
        "rows": [{"n": r.n, "id": rows[r.n - 1].get("id"), "kind": kinds[r.prompt.strip()], "code": r.code_result, "state": r.state, "note": r.note, "votes": r.votes,
                  "fields": [f for f in r.fields if f["state"] != "KEPT"], **({"clean": r.clean} if r.state == "REPAIRED" else {})} for r in out if r.code_result != "KEPT"],
    }
Path(sys.argv[1]).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("run", rid, "in", os.environ["DATABASE_URL"])
print(json.dumps({k: v for k, v in result.items() if k not in ("rows", "contract")}, indent=1))
