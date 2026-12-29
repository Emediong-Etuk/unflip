"""Test the public server the way a visitor uses it, and save what happened.

    python bench/smoke.py https://unflip.onrender.com evidence/smoke_production.json
"""
import datetime as dt, json, subprocess, sys, tempfile, time
from pathlib import Path

import httpx

base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2])
root = Path(__file__).parent.parent
FILES = ("original.jsonl", "adapted.jsonl", "clean.jsonl", "report.json")
steps, info = [], {}
c = httpx.Client(base_url=base, headers={"X-Unflip": "1"}, timeout=90)


def step(name, ok, note="", since=None):
    steps.append({"step": name, "ok": bool(ok), "note": note} | ({"seconds": round(time.time() - since, 2)} if since else {}))
    print("ok  " if ok else "FAIL", name, note)


def download_and_verify(rid, name):
    t = time.time()
    with tempfile.TemporaryDirectory() as d:
        for f in (*FILES, "verify.py"):
            Path(d, f).write_bytes(c.get(f"/api/runs/{rid}/files/{f}").raise_for_status().content)
        run = lambda: subprocess.run([sys.executable, "-I", "verify.py", *FILES], cwd=d, capture_output=True, text=True)
        good = run()
        step(f"{name}: verify.py passes", good.returncode == 0 and "PASS" in good.stdout, good.stdout.splitlines()[0] if good.stdout else good.stderr[-200:], t)
        lines = Path(d, "clean.jsonl").read_text(encoding="utf-8").splitlines()
        Path(d, "clean.jsonl").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        step(f"{name}: verify.py fails when a row is removed", run().returncode != 0)


t = time.time(); h = c.get("/api/health").json(); info["commit"] = h["commit"]
step("health, which also reads the database", h["ok"], since=t)
cfg = c.get("/api/config").json(); info["agents_on"] = cfg["agents"]
page = c.get("/")
step("front page and security headers", page.status_code == 200 and "content-security-policy" in page.headers and "x-content-type-options" in page.headers)

t = time.time(); rid = c.post("/api/demo").json()["id"]; r = c.get(f"/api/runs/{rid}").json()
step("See a real result", r["state"] == "done" and r["counts"]["total"] == 300, json.dumps(r["counts"]["final"]), t)
download_and_verify(rid, "real result")

t = time.time()
rid2 = c.post("/api/runs", files={"file": ("run-b.jsonl", (root / "evidence/run_b/export.jsonl").read_bytes())}, data={"code_only": "true"}).raise_for_status().json()["id"]
def wait(states, limit=120):
    end = time.time() + limit
    while time.time() < end:
        r = c.get(f"/api/runs/{rid2}").json()
        if r["state"] in states: return r
        time.sleep(1)
    return r
r = wait(("contract_ready", "failed", "needs_input"))
step("upload of a real 300-row export", r["state"] == "contract_ready", r["state"], t)
t = time.time(); c.post(f"/api/runs/{rid2}/confirm", json={"protect": [f["name"] for f in r["contract"]["protected"]]}).raise_for_status()
r = wait(("done", "review", "failed"))
step("every row checked", r["state"] in ("done", "review") and r["counts"]["total"] == 300, json.dumps(r["counts"]["found"]), t)
want = json.loads((root / "evidence/run_b/drift.json").read_text())["changed"]["any"]["changed"]
step("same number of changed rows as the independent count", r["counts"]["changed"] == want, f"{r['counts']['changed']} and {want}")
download_and_verify(rid2, "uploaded file")
other = rid2[:-1] + ("0" if rid2[-1] != "0" else "1")  # a run is private because its link has 128 random bits
step("a guessed link opens nothing", len(rid2) == 32 and c.get(f"/api/runs/{other}").status_code == 404 and c.get(f"/api/runs/{other}/files/clean.jsonl").status_code == 404)
gone = [c.request("DELETE", f"/api/runs/{x}").status_code for x in (rid, rid2)]
step("delete now", all(x < 300 for x in gone) and c.get(f"/api/runs/{rid2}").status_code == 404)

report = {"url": base, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **info, "passed": sum(s["ok"] for s in steps), "of": len(steps), "steps": steps}
out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
sys.exit(report["passed"] != report["of"])
