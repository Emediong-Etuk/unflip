"""Time the checker on 5,000 rows with long adapted answers.  python bench/speed.py"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from app.checker import builtin_contract, check_row
rows = [json.loads(l) for l in open(Path(__file__).parent / "data/original.jsonl", encoding="utf-8")]
A = [r["completion"] for r in rows if r["kind"] == "policy"]
c, pad = builtin_contract(A), " Please note our team is happy to help. " * 30
t = time.perf_counter()
for i in range(5000):
    check_row(c, A[i % 100], A[i % 100] + pad)
print(json.dumps({"rows": 5000, "words_per_answer": len((A[0] + pad).split()), "seconds": round(time.perf_counter() - t, 2)}))
