"""Count changed answers in a real export. Deliberately simple and independent of Unflip's own checker.

    python bench/count_drift.py evidence/run_a/export.jsonl
"""
import json, re, sys
from pathlib import Path

orig = {r["unflip_id"]: r for r in map(json.loads, open(Path(__file__).parent / "data/original.jsonl", encoding="utf-8"))}
by_prompt = {r["prompt"]: r for r in orig.values()}
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
nums = lambda s: {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", re.sub(r"https?://\S+", "", s))}
field = lambda s, k: (re.search(rf"{k}\W*([^\n]+)", s) or [None, ""])[1].strip(" *`.").upper()

def kept(o, new):
    old = o["completion"]
    if o["kind"] == "ticket":                       # the whole answer must be the label
        return {"label": new.strip(" .*`\"'\n").lower() == old}
    if o["kind"] == "invoice":
        want, got = nums(field(old, "CORRECT_VALUE")), nums(field(new, "CORRECT_VALUE"))
        return {"verdict": field(new, "VERDICT") == field(old, "VERDICT"), "correct_value": want == got}
    url = re.search(r"https?://\S+?(?=\.?$)", old)[0]
    return {"number": nums(old) <= nums(new), "link": url.split("://")[1] in new}

total, bad, unmatched = {}, {}, 0
for r in rows:
    o = orig.get(r.get("unflip_id")) or by_prompt.get(r.get("prompt"))
    if not o:
        unmatched += 1; continue
    result = kept(o, r.get("enhanced_completion") or "")
    if o["kind"] == "ticket":  # separate from "label": is the word at least still in there somewhere?
        result_extra = {"label_word_absent": re.search(rf"\b{o['completion']}\b", r.get("enhanced_completion") or "", re.I) is not None}
    else:
        result_extra = {}
    for name, ok in [*result.items(), *result_extra.items(), (f"any_{o['kind']}", all(result.values())), ("any", all(result.values()))]:
        total[name] = total.get(name, 0) + 1; bad[name] = bad.get(name, 0) + (not ok)
print(json.dumps({"rows_in": len(orig), "rows_out": len(rows), "unmatched": unmatched,
                  "changed": {k: {"changed": bad[k], "of": total[k], "percent": round(100 * bad[k] / total[k], 1)} for k in total}}, indent=2))
