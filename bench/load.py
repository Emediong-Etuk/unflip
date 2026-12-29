"""Many people checking large files at once.

    python bench/load.py http://localhost:8000 20 5000 evidence/load_local.json
"""
import json, statistics, sys, threading, time
from datetime import datetime, timezone
from pathlib import Path
import httpx

base, people, size, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
rows = [json.loads(l) for l in open(Path(__file__).parent / "data/original.jsonl", encoding="utf-8")]
data = "".join(json.dumps({"prompt": f"{i} {rows[i % 300]['prompt']}", "completion": rows[i % 300]["completion"], "enhanced_completion":
               rows[i % 300]["completion"] + (" We are happy to help with anything else you need." * 5 if rows[i % 300]["kind"] == "policy" else "")}) + "\n" for i in range(size)).encode()
results, problems, api = [], [], []


def person(n):
    try:
        with httpx.Client(base_url=base, headers={"X-Unflip": "1", "X-Forwarded-For": f"10.0.0.{n}"}, timeout=120) as c:
            def call(method, url, **kw):
                t = time.perf_counter()
                r = c.request(method, url, **kw)
                api.append(time.perf_counter() - t)
                r.raise_for_status()
                return r.json()
            start = time.perf_counter()
            rid = call("POST", "/api/runs", files={"file": ("e.jsonl", data)}, data={"code_only": "true"})["id"]
            while (r := call("GET", f"/api/runs/{rid}"))["state"] != "contract_ready":
                time.sleep(1)
            ready = time.perf_counter()
            call("POST", f"/api/runs/{rid}/confirm", json={"protect": [f["name"] for f in r["contract"]["protected"]]})
            while (r := call("GET", f"/api/runs/{rid}"))["state"] not in ("done", "review", "failed"):
                time.sleep(1)
            assert r["state"] != "failed" and sum(r["counts"]["final"].values()) == size, r
            results.append((ready - start, time.perf_counter() - ready))
            call("DELETE", f"/api/runs/{rid}")
    except Exception as e:
        problems.append(f"{type(e).__name__}: {e}"[:200])


threads = [threading.Thread(target=person, args=(n,)) for n in range(people)]
t = time.perf_counter()
[x.start() for x in threads]; [x.join() for x in threads]
q = lambda v, p: round(sorted(v)[min(len(v) - 1, int(p * len(v)))], 2) if v else None
report = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "target": base, "people_at_once": people, "rows_each": size, "file_mb": round(len(data) / 1e6, 1),
          "finished": len(results), "errors": problems, "wall_seconds": round(time.perf_counter() - t, 1),
          "seconds_until_ready_to_confirm": {"p50": q([a for a, _ in results], .5), "p95": q([a for a, _ in results], .95)},
          "seconds_to_check": {"p50": q([b for _, b in results], .5), "p95": q([b for _, b in results], .95)},
          "seconds_per_request": {"p50": q(api, .5), "p95": q(api, .95), "max": q(api, 1), "requests": len(api)}}
Path(out).write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=1))
