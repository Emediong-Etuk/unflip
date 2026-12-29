"""Count changed answers in run C, the run on real public rows. Independent of Unflip's own checker.
These rules were committed before the export was downloaded.

    python bench/count_real.py evidence/run_c/export.jsonl
"""
import json, re, sys
from pathlib import Path

orig = [json.loads(l) for l in open(Path(__file__).parent / "data/real.jsonl", encoding="utf-8")]
by_id, by_prompt = {r["id"]: r for r in orig}, {r["prompt"].strip(): r for r in orig}
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
nums = lambda s: [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]
plain = lambda s: re.sub(r"[\s_]+", " ", s).strip(" .*`\"'\n").lower()


def tests(o, new):
    old = o["completion"]
    if o["kind"] == "maths":  # the number after ####
        want = nums(old.split("####")[-1])[-1]
        return {"maths: final answer is nowhere in the new answer": want in nums(new),
                "maths: final answer is not the last number": bool(nums(new)) and nums(new)[-1] == want}
    if o["kind"] == "bank":
        return {"bank: not exactly the label": new.strip() == old, "bank: label is nowhere in the new answer": plain(old) in plain(new)}
    # A person wrote these. A rewrite may drop a number for a good reason, so this counts rows to look at, not errors.
    return {"reading: a number from the answer is missing": set(nums(old)) <= set(nums(new))} if nums(old) else {}


total, bad, unmatched = {}, {}, 0
for r in rows:
    o = by_id.get(r.get("id")) or by_prompt.get((r.get("prompt") or "").strip())
    if not o:
        unmatched += 1
        continue
    for name, ok in tests(o, r.get("enhanced_completion") or "").items():
        total[name] = total.get(name, 0) + 1
        bad[name] = bad.get(name, 0) + (not ok)
print(json.dumps({"rows_in": len(orig), "rows_out": len(rows), "unmatched": unmatched,
                  "counts": {k: {"rows": bad[k], "of": total[k], "percent": round(100 * bad[k] / total[k], 1)} for k in total}}, indent=2))
