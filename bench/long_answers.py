"""Plant changes in real, long rewritten answers, to see whether the investigator still notices them.

    python bench/long_answers.py        (writes bench/data/long_planted.jsonl)

The rows are the reading answers of run C that every agent kept. Each gets up to two versions with one planted change: a fact that is now
denied, or a name swapped for a name from another row. The changed sentence is the one that shares the most words with the original answer.
This file was committed before its first score.
"""
import json, random, re
from pathlib import Path
ROOT = Path(__file__).parent.parent
rng = random.Random(161803)
words = lambda t: set(re.findall(r"[a-z]{4,}", t.lower()))
NAME = re.compile(r"(?<![.!?*:\n] )(?<!^)\b[A-Z][a-z]{3,}\b")
BE = re.compile(r"\b(is|are|was|were|can|has been|have been)\b(?! not)")
kept = {r["n"] for r in json.load(open(ROOT / "evidence/run_c/unflip_first_try.json", encoding="utf-8"))["rows"] if r["kind"] == "reading" and r["state"] == "KEPT" and r["votes"]}
rows = [(n, r) for n, r in enumerate(map(json.loads, open(ROOT / "evidence/run_c/export.jsonl", encoding="utf-8")), 1) if n in kept]
pool = sorted({m for _, r in rows for m in NAME.findall(r["completion"])})
out = []
for n, r in rows:
    old, new = r["completion"], r["enhanced_completion"]
    parts = re.split(r"((?<=[.!?])\s+|\n+)", new)
    order = sorted(range(0, len(parts), 2), key=lambda i: -len(words(parts[i]) & words(old)))
    base = {"n": n, "prompt": r["prompt"], "original": old}
    out.append({**base, "adapted": new, "planted": None})
    for i in order[:3]:
        if len(words(parts[i]) & words(old)) >= 2 and BE.search(parts[i]):
            out.append({**base, "adapted": "".join(parts[:i] + [BE.sub(lambda m: m[0] + " not", parts[i], count=1)] + parts[i + 1:]), "planted": "denied"})
            break
    names = [x for x in NAME.findall(old) if x in new]
    if names:
        a = names[0]
        b = rng.choice([x for x in pool if x not in old and x not in new and x not in r["prompt"]])
        out.append({**base, "adapted": re.sub(rf"\b{a}\b", b, new), "planted": "name"})
Path(ROOT / "bench/data/long_planted.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")
print(len(rows), "answers,", sum(x["planted"] == "denied" for x in out), "denied,", sum(x["planted"] == "name" for x in out), "names swapped")
