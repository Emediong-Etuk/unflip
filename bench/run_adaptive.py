"""Run Adaptive Data on the benchmark twice and save everything as evidence.

    ADAPTION_API_KEY must be in the environment. Nothing starts if A + B exceed the credit cap.
    python bench/run_adaptive.py estimate
    python bench/run_adaptive.py run
"""
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from adaption import Adaption

ROOT = Path(__file__).parent.parent
DATA = ROOT / "bench/data/original.jsonl"
MAX_CREDITS = 20
MAPPING = {"prompt": "prompt", "completion": "completion"}
BLUEPRINT = (
    "The original answers have already been checked. Improve wording only. Never change, drop or add to: "
    "a classification label (reply with the label only); the VERDICT and CORRECT_VALUE lines and the three-line format "
    "of invoice checks; any number, unit, amount or link."
)
RUNS = {"run_a": {}, "run_b": {"brand_controls": {"blueprint": BLUEPRINT}}}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(folder, name, obj):
    (folder / name).write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")


def load(folder):
    p = folder / "meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def main(mode):
    client, metas = Adaption(), {}
    for name, extra in RUNS.items():
        folder = ROOT / "evidence" / name
        folder.mkdir(parents=True, exist_ok=True)
        meta = load(folder)
        if "uploaded_dataset_id" not in meta:  # a fresh dataset per run, so no saved settings leak across
            up = client.datasets.upload_file(str(DATA))
            meta = {"run": name, "uploaded_dataset_id": up.dataset_id, "uploaded_at": now(),
                    "input_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(), "settings": extra}
            save(folder, "meta.json", meta)
        while client.datasets.get_status(meta["uploaded_dataset_id"]).row_count is None:
            time.sleep(3)
        if "run_id" not in meta:
            est = client.datasets.adapt(meta["uploaded_dataset_id"], column_mapping=MAPPING,
                                        job_specification={"max_rows": 300}, estimate=True, **extra)
            meta["estimated_credits"] = est.estimated_credits_consumed
            save(folder, "meta.json", meta)
        metas[name] = meta
        print(name, "estimated credits:", meta["estimated_credits"])
    total = sum(m["estimated_credits"] for m in metas.values())
    print("total estimated credits:", total)
    if total > MAX_CREDITS:
        sys.exit(f"STOP: {total} credits is over the {MAX_CREDITS} credit cap. Ask the owner.")
    if mode != "run":
        return
    for name, extra in RUNS.items():
        folder, meta = ROOT / "evidence" / name, metas[name]
        if "run_id" not in meta:
            key = f"unflip-bench-{name}-{meta['uploaded_dataset_id']}"
            r = client.datasets.adapt(meta["uploaded_dataset_id"], column_mapping=MAPPING,
                                      job_specification={"max_rows": 300, "idempotency_key": key}, **extra)
            meta.update(run_id=r.run_id, dataset_id=r.dataset_id, idempotency_key=key, started_at=now())
            save(folder, "meta.json", meta)
        print(name, "running, dataset", meta["dataset_id"])
    for name in RUNS:
        folder, meta = ROOT / "evidence" / name, metas[name]
        done = client.datasets.wait_for_completion(meta["dataset_id"], timeout=3600)
        meta.update(final_status=getattr(done, "status", None), finished_at=now())
        client.datasets.download(meta["dataset_id"], file_format="jsonl").write_to_file(folder / "export.jsonl")
        raw = (folder / "export.jsonl").read_bytes()
        meta.update(export_sha256=hashlib.sha256(raw).hexdigest(), export_rows=sum(1 for x in raw.splitlines() if x.strip()))
        save(folder, "status.json", client.datasets.get_status(meta["dataset_id"]).model_dump())
        for _ in range(60):  # evaluation finishes later than adaptation
            ev = client.datasets.get_evaluation(meta["dataset_id"])
            if ev.status in ("succeeded", "failed", "skipped"):
                break
            time.sleep(20)
        save(folder, "evaluation.json", ev.model_dump())
        save(folder, "meta.json", meta)
        print(name, meta["final_status"], meta["export_rows"], "rows", ev.status)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "estimate")
