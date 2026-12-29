"""A hand-made export for tests and screenshots of the interface. SYNTHETIC: it is not an Adaption run and is never shown as one."""
import json, random
from pathlib import Path
HERE = Path(__file__).parent
rng = random.Random(7)
rows = [json.loads(l) for l in open(HERE / "data/original.jsonl", encoding="utf-8")]
out = []
for i, r in enumerate(rows[:120]):
    old, new = r["completion"], r["completion"]
    if r["kind"] == "ticket":
        new = [old, f"Thanks for getting in touch. This looks like a {old} question, and we will help you today.",
               "Thanks for getting in touch. We are sorry for the trouble and will look into it today."][i % 3]
    elif r["kind"] == "invoice":
        new = old.replace("REASON: The", "REASON: After adding every line, the") if i % 4 else old.replace("VERDICT: CORRECT", "VERDICT: INCORRECT")
    else:
        new = old + " Our team is happy to help." if i % 5 else old.replace("https://help.example.com", "our help page at example")
    out.append({**{k: r[k] for k in ("unflip_id", "prompt", "completion")}, "enhanced_prompt": "", "enhanced_completion": new})
rng.shuffle(out)
target = HERE.parent / "frontend/e2e/fixtures/synthetic_export.jsonl"
target.write_text("".join(json.dumps(r) + "\n" for r in out), encoding="utf-8")
print(len(out), "rows")
