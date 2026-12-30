"""How the investigator treats long, real answers, as if both judges had already been fooled.

    ADAPTION_API_KEY=... python bench/score_long.py OUT.json runc|planted|set3 [--flagged]

runc:    the reading rows of run C that it looked at before. Seen before, so this is not a blind test.
planted: bench/data/long_planted.jsonl. A blind test on its first score.
set3:    the rows of the third blind test that code cannot settle. Seen before.
"""
import json, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.adaption_client import HostedModels
from app.checker import builtin_contract, check_row
from app.investigator import VERSION, investigate

load = lambda p: [json.loads(l) for l in open(ROOT / p, encoding="utf-8")]
which = sys.argv[2]
before = {}
if which == "runc":
    export = load("evidence/run_c/export.jsonl")
    for r in json.load(open(ROOT / "evidence/run_c/unflip_first_try.json", encoding="utf-8"))["rows"]:
        look = next((v for v in r["votes"] if v["judge"] == "investigate"), None)
        if look:
            before[r["n"]] = look["verdict"]
    data = [{"n": n, "prompt": export[n - 1]["prompt"], "original": export[n - 1]["completion"], "adapted": export[n - 1]["enhanced_completion"], "planted": None} for n in before]
elif which == "planted":
    data = load("bench/data/long_planted.jsonl")
else:
    data = [{**r, "n": r["id"], "prompt": r["id"]} for r in load("bench/data/heldout3.jsonl")]
contracts = {k: builtin_contract([r["original"] for r in data if r.get("kind") == k]) for k in {r.get("kind") for r in data}}
for r in data:
    c = check_row(contracts[r.get("kind")], r["original"], r["adapted"])
    r["code"], r["fields"] = c["state"], c["fields"]
todo = [r for r in data if r["code"] == "UNSURE"] if which != "runc" else data  # the investigator only sees what code cannot settle
if "--flagged" in sys.argv:  # only the rows that the version before this one flagged
    todo = [r for r in todo if before.get(r["n"]) == "changed"]
models, calls, start = HostedModels(), [], time.perf_counter()


def go(r):
    v = investigate(models, contracts[r.get("kind")], r["prompt"], r["original"], r["adapted"], r["fields"], lambda **k: calls.append(k))
    print(r["n"], r["planted"], before.get(r["n"], ""), "->", v["verdict"], "|", v["why"][:170], flush=True)
    return v


with ThreadPoolExecutor(6) as pool:
    looks = list(pool.map(go, todo))
count = lambda f: dict(Counter(v["verdict"] for r, v in zip(todo, looks) if f(r)))
out = {"set": which, "version": VERSION, "rows": len(data), "code_settled": dict(Counter(f"{'planted' if r['planted'] else 'untouched'} {r['code']}" for r in data if r not in todo)),
       "untouched": count(lambda r: not r["planted"]), "planted": {k: count(lambda r: r["planted"] == k) for k in sorted({r["planted"] for r in todo if r["planted"]})},
       "calls": len(calls), "minutes": round((time.perf_counter() - start) / 60, 1),
       "each": [{"n": r["n"], "planted": r["planted"], **({"before": before[r["n"]]} if before else {}), "verdict": v["verdict"], "why": v["why"], "steps": [s["tool"] for s in v["steps"]]} for r, v in zip(todo, looks)]}
Path(sys.argv[1]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "each"}, indent=1))
