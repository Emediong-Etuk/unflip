"""Score Unflip on the held-out set.

    python bench/score.py evidence/heldout_code_only.json            # the checker alone
    ADAPTION_API_KEY=... python bench/score.py OUT.json --agents     # with judges and repairs
    Add --set2 or --set3 for the second or third set.
"""
import hashlib, json, os, sys, time
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.setdefault("UNFLIP_MAX_JUDGED_ROWS", "100000")
from sqlalchemy import select
from app import db
from app.checker import CHECKER_VERSION, builtin_contract, check_row
from app.orchestrator import Worker
from app.adaption_client import HostedModels

agents = "--agents" in sys.argv
SET = "heldout3" if "--set3" in sys.argv else "heldout2" if "--set2" in sys.argv else "heldout"
raw = (ROOT / f"bench/data/{SET}.jsonl").read_bytes()
data = [json.loads(l) for l in raw.decode().splitlines()]
db.init()
models = HostedModels() if agents else None
worker, final, calls = Worker(models=models), {}, []
started = time.perf_counter()
for kind in ("prose", "label", "form"):  # three datasets, as an owner would have them
    part = [r for r in data if r["kind"] == kind]
    with db.Session() as s:
        run = db.Run(state="checking", visitor="bench", filename=kind, info={}, code_only=not agents,
                     contract=builtin_contract([r["original"] for r in part]))
        s.add(run)
        s.flush()
        worker.add_rows(s, run, [{"id": r["id"], "prompt": r["id"], "completion": r["original"], "enhanced_completion": r["adapted"]} for r in part])
        s.commit()
        rid = run.id
    while True:
        if not worker.tick():
            with db.Session() as s:
                if s.get(db.Run, rid).state not in ("checking", "judging", "repairing"):
                    break
            time.sleep(1)
    with db.Session() as s:
        contract = s.get(db.Run, rid).contract
        for r in s.scalars(select(db.Row).where(db.Row.run_id == rid)):
            final[r.prompt] = {"code": r.code_result, "state": r.state, "judged_changed": r.note in ("judges: changed", "investigator: changed"), "judges_same": [v["verdict"] for v in r.votes if v["judge"] != "investigate"] == ["same"] * 2, "look": next((v for v in r.votes if v["judge"] == "investigate"), None), "clean": r.clean, "contract": contract}
        calls += [(c.role, c.model, c.tokens_in, c.tokens_out, c.latency_ms, c.outcome) for c in s.scalars(select(db.AgentCall).where(db.AgentCall.run_id == rid))]
seconds = time.perf_counter() - started

planted, clean = [r for r in data if r["planted"]], [r for r in data if not r["planted"]]
flagged = lambda r: final[r["id"]]["code"] in ("CHANGED", "LOST") or final[r["id"]]["judged_changed"]
person = lambda r: final[r["id"]]["state"] == "NEEDS_YOU"
rate = lambda n, d: {"rows": n, "of": d, "percent": round(100 * n / d, 1) if d else None}
repairs = [r for r in data if final[r["id"]]["state"] == "REPAIRED"]
# "Matches the known answer" is judged against the original, the only truth in this set.
ok = [r for r in repairs if check_row(final[r["id"]]["contract"], r["original"], final[r["id"]]["clean"])["state"] == "KEPT"]
missed = [r for r in planted if not flagged(r) and not person(r)]
look = lambda r: (final[r["id"]]["look"] or {}).get("verdict", "same")
stopped = [r for r in data if final[r["id"]]["judges_same"] and look(r) not in ("same", "detail")]  # the judges alone would have kept these
settled = [r for r in data if final[r["id"]]["look"] and not final[r["id"]]["judges_same"] and look(r) == "changed"]  # these would have gone to a person
looks = [f["look"] for f in final.values() if f["look"]]
out = {
    "dataset": SET, "dataset_sha256": hashlib.sha256(raw).hexdigest(), "checker_version": CHECKER_VERSION, "agents": agents, "contract": "built-in rules",
    "planted_changes_caught": rate(sum(map(flagged, planted)), len(planted)),
    "planted_changes_sent_to_a_person": rate(sum(person(r) for r in planted), len(planted)),
    "planted_changes_missed": rate(len(missed), len(planted)),
    "caught_by_type": {t: {**rate(sum(flagged(r) for r in planted if r["planted"] == t), n), "to_person": sum(person(r) for r in planted if r["planted"] == t)}
                       for t, n in Counter(r["planted"] for r in planted).items()},
    "untouched_wrongly_flagged": rate(sum(map(flagged, clean)), len(clean)),
    "untouched_sent_to_a_person": rate(sum(map(person, clean)), len(clean)),
    "rows_sent_to_a_person": rate(sum(map(person, data)), len(data)),
    "repairs_by_agent_passing_and_matching": rate(len(ok), len(repairs)),
    "investigator": {"rows_it_looked_at": len(looks), "steps_it_chose": dict(Counter(s["tool"] for v in looks for s in v["steps"])),
                     "different_orders_of_steps": len({tuple(s["tool"] for s in v["steps"]) for v in looks}),
                     "planted_changes_it_stopped": sum(bool(r["planted"]) for r in stopped), "untouched_rows_it_stopped": sum(not r["planted"] for r in stopped),
                     "split_votes_it_settled": {"planted": sum(bool(r["planted"]) for r in settled), "untouched": sum(not r["planted"] for r in settled)}},
    "planted_changes_missed_by_the_judges_without_it": rate(len(missed) + sum(bool(r["planted"]) for r in stopped), len(planted)),
    "seconds_per_1000_rows": round(1000 * seconds / len(data), 2),
    "agent_calls": len(calls), "agent_tokens": sum(c[2] + c[3] for c in calls), "models": sorted({f"{c[0]}: {c[1]}" for c in calls}),
    "missed_examples": [{k: r[k] for k in ("id", "planted", "original", "adapted")} for r in missed[:20]],
    "wrongly_flagged_examples": [{k: r[k] for k in ("id", "original", "adapted")} for r in clean if flagged(r)][:20],
    "note": "The held-out rows are synthetic. Each set was committed before its first score.",
}
Path(sys.argv[1]).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
print(json.dumps({k: v for k, v in out.items() if "examples" not in k}, indent=1))
