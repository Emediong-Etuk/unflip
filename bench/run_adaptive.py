"""Run Adaptive Data on the benchmark and save everything as evidence.

    ADAPTION_API_KEY must be in the environment. Nothing starts if A + B exceed the credit cap.
    python bench/run_adaptive.py estimate
    python bench/run_adaptive.py run [run_a | run_b | run_c]
"""
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from adaption import Adaption, RateLimitError

ROOT = Path(__file__).parent.parent
DATA = ROOT / "bench/data/original.jsonl"
MAX_CREDITS = 20
MAPPING = {"prompt": "prompt", "completion": "completion"}
BLUEPRINT = (
    "The original answers have already been checked. Improve wording only. Never change, drop or add to: "
    "a classification label (reply with the label only); the VERDICT and CORRECT_VALUE lines and the three-line format "
    "of invoice checks; any number, unit, amount or link."
)
RUNS = {"run_a": {}, "run_b": {"brand_controls": {"blueprint": BLUEPRINT}}, "run_c": {}}
REAL = ROOT / "bench/data/real.jsonl"  # run C: rows other people wrote, default settings


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(folder, name, obj):
    (folder / name).write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")


def load(folder):
    p = folder / "meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def main(mode, only=None):
    client, metas = Adaption(), {}
    chosen = {k: v for k, v in RUNS.items() if only in (None, k)}
    for name, extra in RUNS.items():
        folder = ROOT / "evidence" / name
        folder.mkdir(parents=True, exist_ok=True)
        meta, data = load(folder), REAL if name == "run_c" else DATA
        if "uploaded_dataset_id" not in meta:  # a fresh dataset per run, so no saved settings leak across
            up = client.datasets.upload_file(str(data))
            meta = {"run": name, "uploaded_dataset_id": up.dataset_id, "uploaded_at": now(),
                    "input_sha256": hashlib.sha256(data.read_bytes()).hexdigest(), "settings": extra}
            save(folder, "meta.json", meta)
        while client.datasets.get_status(meta["uploaded_dataset_id"]).row_count is None:
            time.sleep(3)
        if "estimated_credits" not in meta:  # an estimate also counts towards the launch limit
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
    for name, extra in chosen.items():
        folder, meta = ROOT / "evidence" / name, metas[name]
        if "run_id" not in meta:
            key = f"unflip-bench-{name}-{meta['uploaded_dataset_id']}"
            while True:  # Adaption limits launches per hour. Wait as long as it asks, then try again.
                try:
                    r = client.with_options(max_retries=0).datasets.adapt(
                        meta["uploaded_dataset_id"], column_mapping=MAPPING,
                        job_specification={"max_rows": 300, "idempotency_key": key}, **extra)
                    break
                except RateLimitError as e:
                    wait = int((re.search(r"after (\d+) seconds", str(e)) or [0, 600])[1]) + 10
                    print(name, "launch limit reached, waiting", wait, "seconds", flush=True)
                    time.sleep(wait)
            meta.update(run_id=r.run_id, dataset_id=r.dataset_id, idempotency_key=key, started_at=now())
            save(folder, "meta.json", meta)
        print(name, "running, dataset", meta["dataset_id"])
    for name in chosen:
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
    main(*(sys.argv[1:3] or ["estimate"]))
