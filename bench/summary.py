"""Build evidence/summary.json, the numbers on the front page. Nothing is typed by hand: every value is read from a file in evidence/.

    python bench/summary.py
"""
import json
from pathlib import Path

E = Path(__file__).parent.parent / "evidence"
BASE = "https://github.com/Emediong-Etuk/unflip/blob/claude/focused-thompson-55wayf/evidence/"
read = lambda name: json.loads((E / name).read_text(encoding="utf-8"))

a, score = read("run_a/drift.json")["changed"], read("run_a/evaluation.json")["quality"]
part = lambda c: f"{c['changed']} of {c['of']}"
headline = [
    {"value": part(a["any"]), "label": "answers changed in our own Adaptive Data run with default settings", "href": BASE + "run_a/drift.json"},
    {"value": part(a["link"]), "label": "store answers lost the link to the policy", "href": BASE + "run_a/drift.json"},
    {"value": part(a["verdict"]), "label": "invoice verdicts flipped from right to wrong", "href": BASE + "run_a/drift.json"},
    {"value": part(a["label"]), "label": "one-word labels changed. Adaptive Data kept every one", "href": BASE + "run_a/drift.json"},
    {"value": f"{score['score_before']:.1f} → {score['score_after']:.1f}", "label": "Adaption's own quality score, which went up on the same run", "href": BASE + "run_a/evaluation.json"},
]
if (E / "run_b/drift.json").exists():
    b = read("run_b/drift.json")["changed"]
    headline.insert(1, {"value": part(b["any"]), "label": "changed in a second run that was told not to change them", "href": BASE + "run_b/drift.json"})
best = next(n for n in ("heldout2_agents.json", "heldout2_code_only.json") if (E / n).exists())
missed = read(best)["planted_changes_missed"]
headline.append({"value": f"{missed['rows']} of {missed['of']}", "label": "planted changes that got past Unflip in our second blind test", "href": BASE + best})

export = {r["unflip_id"]: r for r in map(json.loads, (E / "run_a/export.jsonl").read_text(encoding="utf-8").splitlines())}
row = export["u0018"]  # a verdict that flipped; the arithmetic in the question shows that the original is right
total = row["prompt"].split("Claimed total: ")[1].split("\n")[0]
hero = {"question": f"Check the invoice total. Claimed total: {total}", "original": row["completion"].split("\n")[0].split(": ")[1],
        "adapted": row["enhanced_completion"], "source": BASE + "run_a/export.jsonl"}
(E / "summary.json").write_text(json.dumps({"headline": headline, "hero": hero}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({"headline": headline, "hero": hero}, indent=1, ensure_ascii=False))
