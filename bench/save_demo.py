"""Save a finished run from the database as the file behind the "See a real result" button.

    python bench/save_demo.py RUN_ID OUTPUT.json      (DATABASE_URL must point at the database)
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from sqlalchemy import select
from app.db import AgentCall, Event, Row, Run, Session

def fields(obj, skip):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in skip}

with Session() as s:
    run = s.get(Run, sys.argv[1])
    assert run and run.state in ("review", "done"), "the run is not finished"
    of = lambda t, order: s.scalars(select(t).where(t.run_id == run.id).order_by(order))
    info = {k: v for k, v in run.info.items() if k not in ("examples", "ask", "waiting")}
    out = {"state": run.state, "filename": run.filename, "file_sha256": run.file_sha256, "contract": run.contract, "info": info,
           "rows": [fields(r, {"run_id"}) for r in of(Row, Row.n)],
           "calls": [fields(c, {"id", "run_id", "at"}) for c in of(AgentCall, AgentCall.id)],
           "events": [fields(e, {"id", "run_id", "at"}) for e in of(Event, Event.id)]}
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(out["rows"]), "rows saved")
