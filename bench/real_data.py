"""300 real rows that other people wrote, from three openly licensed datasets. Not one of them is made up by us.

    python bench/real_data.py      # writes bench/data/real.jsonl

- openai/gsm8k, MIT: school maths with a worked answer that ends in "#### number"
- PolyAI/banking77, CC BY 4.0: messages from bank customers with the kind of request
- databricks/databricks-dolly-15k, CC BY-SA 3.0: questions about a given text, answered by people

Rows are drawn with a fixed seed. Only length decides what is left out. Two edits, both made
before the run: the calculator marks "<<...>>" are taken out of gsm8k, and the bank rows list the 77 categories, so the task is fair.
"""
import hashlib, json, random, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

OUT = Path(__file__).parent / "data/real.jsonl"
API = "https://datasets-server.huggingface.co/rows?"


def page(dataset, split, offset, config="default"):
    q = urllib.parse.urlencode({"dataset": dataset, "config": config, "split": split, "offset": offset, "length": 100})
    for wait in (2, 5, 10, 20):
        try:
            return json.load(urllib.request.urlopen(API + q, timeout=30))
        except OSError as e:
            print(dataset, offset, e, file=sys.stderr)
            time.sleep(wait)
    raise SystemExit("the dataset server did not answer")


def draw(rng, dataset, split, total, want, make, config="default", pages=5):
    found = []
    for offset in rng.sample(range(0, total - 100, 100), pages):
        p = page(dataset, split, offset, config)
        found += [r for r in (make(x["row"], p["features"], x["row_idx"]) for x in p["rows"]) if r]
    return rng.sample(found, want)


def maths(r, _, i):
    return {"id": f"gsm8k-test-{i}", "prompt": r["question"], "completion": re.sub(r"<<.*?>>", "", r["answer"]), "kind": "maths"}


def bank(r, features, i):
    names = next(f for f in features if f["name"] == "label")["type"]["names"]
    label = names[r["label"]]
    return {"id": f"banking77-test-{i}", "prompt": "What is this bank customer asking about? Reply with one category only.\nCategories: " + ", ".join(names) + "\n\nCustomer: " + r["text"], "completion": label, "kind": "bank"}


def dolly(r, _, i):
    if r["category"] != "closed_qa" or not r["context"] or len(r["context"]) > 1500 or not 20 <= len(r["response"]) <= 600:
        return None
    return {"id": f"dolly-{i}", "prompt": f"{r['instruction']}\n\nText:\n{r['context']}", "completion": r["response"], "kind": "reading"}


if __name__ == "__main__":
    rng = random.Random(20261229)
    rows = (draw(rng, "openai/gsm8k", "test", 1319, 100, maths, "main") + draw(rng, "PolyAI/banking77", "test", 3080, 100, bank)
            + draw(rng, "databricks/databricks-dolly-15k", "train", 15011, 100, dolly, pages=16))
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    OUT.write_bytes(data)
    print(len(rows), "rows, sha256", hashlib.sha256(data).hexdigest())
