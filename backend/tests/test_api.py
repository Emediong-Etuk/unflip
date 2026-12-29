import csv
import datetime as dt
import io
import json
import logging
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import adaption
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import config, db, main
from app.adaption_client.chat import PerMinute
from app.db import Usage
from app.orchestrator import store
from app.orchestrator.store import today
from app.security.limits import HideKeys, RateLimit, SafeFormatter, network_id

H = {"X-Unflip": "1"}
SECRET_KEY = "adp-visitor-SECRET-0123456789"


@pytest.fixture
def client(sessions, monkeypatch):
    from app.orchestrator import Worker
    w = Worker(session=sessions)
    monkeypatch.setattr(main, "Session", sessions)
    monkeypatch.setattr(main, "worker", w)
    monkeypatch.setattr(main, "limits", RateLimit())
    monkeypatch.setattr(main.db, "init", lambda: None)
    with TestClient(main.app, headers=H, raise_server_exceptions=False) as c:
        yield c


def export(n=40, extra=()):
    rows = [{"prompt": f"q{i}", "completion": ["billing", "access"][i % 2], "enhanced_completion": ["billing", "access"][(i // 10 % 2 + i) % 2]} for i in range(n)]
    return "".join(json.dumps(r) + "\n" for r in [*rows, *extra]).encode()


def send(c, data, **form):
    return c.post("/api/runs", files={"file": ("export.jsonl", data)}, data=form)


def until(c, rid, *states):
    for _ in range(200):
        r = c.get(f"/api/runs/{rid}").json()
        if r["state"] in states:
            return r
        time.sleep(0.05)
    raise AssertionError(r)


def finished(c, data=None, **form):
    rid = send(c, data or export(), **form).json()["id"]
    r = until(c, rid, "contract_ready")
    assert c.post(f"/api/runs/{rid}/confirm", json={"protect": [f["name"] for f in r["contract"]["protected"]]}).status_code == 200
    return rid, until(c, rid, "done", "review")


def test_whole_path_and_verify(client, tmp_path):
    rid, r = finished(client, export(extra=[{"prompt": "x", "completion": "billing", "enhanced_completion": "This is about billing I think, not sure"}]))
    assert r["counts"]["changed"] == 20 and r["counts"]["final"] == {"KEPT": 20, "ORIGINAL_RESTORED": 20, "NEEDS_YOU": 1} and r["state"] == "review"
    assert client.get(f"/api/runs/{rid}/tiles").json()["tiles"].count("o") == 20
    row = client.get(f"/api/runs/{rid}/rows?show=you").json()["rows"][0]
    done = client.post(f"/api/runs/{rid}/rows/{row['n']}/decision", json={"choice": "new"}).json()
    assert done["state"] == "done" and done["row"]["state"] == "ACCEPTED_BY_USER"
    back = client.post(f"/api/runs/{rid}/rows/{row['n']}/decision", json={"choice": "undo"}).json()
    assert back["state"] == "review" and back["row"]["state"] == "NEEDS_YOU"
    client.post(f"/api/runs/{rid}/rows/{row['n']}/decision", json={"choice": "original"})
    client.post(f"/api/runs/{rid}/rows/11/decision", json={"choice": "new"})  # the owner may prefer a new answer that code flagged
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/runs/{rid}/files/unflip.zip").content))
    z.extractall(tmp_path)
    p = subprocess.run([sys.executable, "-I", "verify.py", "original.jsonl", "adapted.jsonl", "clean.jsonl", "report.json"], cwd=tmp_path, capture_output=True, text=True)
    assert p.returncode == 0 and "Decided by a person, which code cannot re-derive: 2" in p.stdout, p.stdout
    assert "does not show that the original answers were right" in json.loads((tmp_path / "report.json").read_text())["what_this_shows"]


def test_code_result_for_every_filter(client):
    rid, _ = finished(client)
    for show in main.FILTERS:
        assert client.get(f"/api/runs/{rid}/rows?show={show}").status_code == 200
    assert client.get(f"/api/runs/{rid}/rows?show=all;drop").status_code == 400


def test_column_question_and_missing_originals(client):
    rows = "".join(json.dumps({"text": f"t{i}", "label": "a", "category": "b", "enhanced_completion": "a"}) + "\n" for i in range(5)).encode()
    rid = send(client, rows).json()["id"]
    r = client.get(f"/api/runs/{rid}").json()
    assert r["ask"]["type"] == "column" and {o["column"] for o in r["ask"]["options"]} == {"label", "category"}
    assert client.post(f"/api/runs/{rid}/column", json={"column": "text"}).status_code == 400
    client.post(f"/api/runs/{rid}/column", json={"column": "label"})
    until(client, rid, "contract_ready")
    bare = "".join(json.dumps({"prompt": f"p{i}", "enhanced_completion": "a"}) + "\n" for i in range(5)).encode()
    rid = send(client, bare).json()["id"]
    assert client.get(f"/api/runs/{rid}").json()["ask"]["type"] == "original"
    original = "".join(json.dumps({"prompt": f"p{i}", "completion": "a"}) + "\n" for i in range(6)).encode()
    assert client.post(f"/api/runs/{rid}/original", files={"file": ("o.jsonl", original)}).status_code == 200
    assert until(client, rid, "contract_ready")["missing"]["missing_no_duplicate_found"] == 1


@pytest.mark.parametrize("data", [b"", b"PK\x03\x04", b"hello", b'{"prompt":"a","completion":"b"}\n{"prompt":"c","completion":"d"}'])
def test_bad_uploads_say_what_to_do(client, data):
    r = send(client, data)
    assert r.status_code == 400 and len(r.json()["error"]) > 30


def test_request_without_a_size_is_refused(client):
    assert client.post("/api/live", content=iter([b"{}"])).status_code == 411


def test_other_sites_cannot_post(client):
    assert client.post("/api/demo", headers={"X-Unflip": ""}).status_code == 403
    assert client.post("/api/demo", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_run_links_are_private_and_unguessable(client):
    rid, _ = finished(client)
    assert len(rid) == 32
    for bad in (rid[:-1] + ("0" if rid[-1] != "0" else "1"), "1", "%", rid.upper() + "'"):
        for path in ("", "/rows", "/tiles", "/feed", "/files/clean.jsonl", "/events"):
            assert client.get(f"/api/runs/{bad}{path}").status_code == 404
    r = client.get(f"/api/runs/{rid}")
    assert r.headers["x-robots-tag"] == "noindex" and r.headers["cache-control"] == "no-store" and "default-src 'none'" in r.headers["content-security-policy"]


def test_delete_now_removes_every_trace(client, sessions):
    rid, _ = finished(client)
    assert client.delete(f"/api/runs/{rid}").json() == {"deleted": True}
    assert client.get(f"/api/runs/{rid}").status_code == 404
    with sessions() as s:
        for t in ("rows", "events", "agent_calls"):
            assert s.execute(select(func.count()).select_from(db.Base.metadata.tables[t]).where(db.Base.metadata.tables[t].c.run_id == rid)).scalar() == 0


def test_runs_expire(client, sessions):
    from app.orchestrator.store import cleanup
    rid, _ = finished(client)
    with sessions() as s:
        s.get(db.Run, rid).expires_at = db.now() - dt.timedelta(seconds=1)
        s.commit()
        assert client.get(f"/api/runs/{rid}").status_code == 404
        cleanup(s)
        assert s.execute(select(func.count()).select_from(db.Row)).scalar() == 0


def test_csv_cannot_run_formulas_but_negatives_survive(client):
    extra = [{"prompt": p, "completion": "billing", "enhanced_completion": "billing"} for p in ("=1+1", "+SUM(A1)", "-2+3", "@x", "\tx", "-5.25", "-5")]
    rid, _ = finished(client, export(extra=extra))
    got = [r["prompt"] for r in csv.DictReader(io.StringIO(client.get(f"/api/runs/{rid}/files/clean.csv").content.decode("utf-8-sig"), newline=""))][-7:]
    assert got == ["'=1+1", "'+SUM(A1)", "'-2+3", "'@x", "'\tx", "-5.25", "-5"]
    exact = [json.loads(x)["prompt"] for x in client.get(f"/api/runs/{rid}/files/clean.jsonl").text.split("\n") if x][-7:]
    assert exact == [e["prompt"] for e in extra]


class StubAdaptive:
    """Behaves like Adaption's API for one live run."""
    def __init__(self, fail=None):
        self.sent, self.started, self.fail, self.polls = None, [], fail, 0

    def upload(self, path):
        self.sent = [json.loads(x) for x in Path(path).read_text().splitlines()]
        return "ds-up"

    def status(self, dataset_id):
        if dataset_id == "ds-up":
            return {"status": "awaiting_input", "row_count": 20, "percent": None, "error": None}
        self.polls += 1
        return {"status": self.fail or ("running" if self.polls < 2 else "succeeded"), "row_count": 20, "percent": 50, "error": None}

    def start(self, dataset_id, mapping, rows, key, blueprint=None):
        self.started.append(key)
        return {"dataset_id": "ds-new", "run_id": "r1", "minutes": 1.0, "credits": 1}

    def download(self, dataset_id):
        assert dataset_id == "ds-new"  # not the uploaded one
        rows = self.sent[:10] if self.fail else self.sent
        return "".join(json.dumps({**r, "enhanced_completion": r["completion"]}) + "\n" for r in reversed(rows)).encode()

    def evaluation(self, dataset_id):
        return {"status": "succeeded", "score_before": 5.0, "score_after": 8.0}


@pytest.mark.parametrize("fail", [None, "failed"])
def test_live_run(client, monkeypatch, fail):
    stub = StubAdaptive(fail)
    monkeypatch.setattr(main.worker, "adaptive", stub)
    rid = client.post("/api/live", json={}).json()["id"]
    for _ in range(300):
        r = client.get(f"/api/runs/{rid}").json()
        if r["state"] == "contract_ready":
            break
        with main.Session() as s:  # skip the waits between polls
            s.execute(update(db.Run).where(db.Run.lease_owner == "").values(lease_until=dt.datetime(2000, 1, 1)))
            s.commit()
        time.sleep(0.02)
    assert r["state"] == "contract_ready" and stub.started == [f"unflip-{rid}"] and r["live"]["dataset_id"] == "ds-new"
    assert r["partial"] is bool(fail) and r["total"] == (10 if fail else 20)


class LaunchLimit(adaption.RateLimitError):
    status_code = 429

    def __init__(self):
        Exception.__init__(self, "Rate limit exceeded for launch requests. Retry after 1800 seconds.")


@pytest.mark.parametrize("own_key", [False, True])
def test_launch_limit_is_explained_and_costs_nothing(client, sessions, monkeypatch, own_key):
    stub = StubAdaptive()

    def refuse(*a, **k):
        raise LaunchLimit
    stub.start = refuse
    monkeypatch.setattr(main.worker, "adaptive", stub)
    monkeypatch.setattr(main.worker, "no_live_until", db.now())
    if own_key:
        monkeypatch.setattr(main.worker, "add_key", lambda rid, key: main.worker.keys.update({rid: (None, stub)}))
    rid = client.post("/api/live", json={"api_key": "pt_live_test_key"} if own_key else {}).json()["id"]
    for _ in range(100):
        r = client.get(f"/api/runs/{rid}").json()
        if r["state"] == "failed":
            break
        time.sleep(0.05)
    assert "30 minutes" in r["error"]
    with sessions() as s:
        assert not s.query(Usage).filter_by(what="credits").count()
    # Someone else's key running into its own limit must not close live runs for everybody.
    assert client.get("/api/config").json()["live"]["wait_minutes"] == (0 if own_key else 30)
    assert client.post("/api/live", json={}).status_code == (200 if own_key else 429)


def test_model_calls_stay_under_the_limit():
    t, starts = [0.0], []
    p = PerMinute(24, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
    for _ in range(100):
        p.wait()
        starts.append(t[0])
        t[0] += 0.1
    assert max(sum(a <= x < a + 60 for x in starts) for a in starts) == 24 and t[0] < 260


def test_some_model_calls_are_kept_for_new_files():
    t, slept = [0.0], []
    p = PerMinute(24, clock=lambda: t[0], sleep=lambda s: (slept.append(s), t.__setitem__(0, t[0] + s)))
    for _ in range(20):
        p.wait(keep=4)
    for _ in range(4):
        p.wait()  # a new file goes straight through
    assert not slept
    t[0] = 1.0
    p.wait(keep=4)  # a judge waits until fewer than 20 calls are in the last minute
    assert t[0] > 60


def test_live_limits(client, monkeypatch, sessions):
    assert client.post("/api/live", json={}).status_code == 503  # no key on this server
    monkeypatch.setattr(main.worker, "adaptive", StubAdaptive())
    assert client.post("/api/live", json={"rows": [{"prompt": "a", "completion": "b"}] * 21}).status_code == 400
    assert [client.post("/api/live", json={}).status_code for _ in range(3)] == [200, 200, 429]
    with sessions() as s:
        s.add(Usage(day=today(), who="x", what="credits", amount=config.LIVE_CREDITS_PER_DAY))
        s.commit()
    r = client.post("/api/live", json={}, headers={"X-Forwarded-For": "9.9.9.9"})
    assert r.status_code == 429 and "finished real result" in r.json()["error"]


def written(caplog):
    """What the log handlers would really write."""
    out = []
    for r in caplog.records:
        HideKeys().filter(r)
        out.append(SafeFormatter().format(r))
    return "\n".join(out)


def test_dataset_rows_never_reach_the_logs(client, sessions, monkeypatch, caplog):
    private = "PRIVATE-PATIENT-NOTE"
    with sessions() as s:
        db.Event.__table__.drop(s.connection())  # makes the next insert fail with the row data in its message
        s.commit()
    r = client.post("/api/runs", files={"file": ("e.jsonl", export(extra=[{"prompt": private, "completion": private, "enhanced_completion": private}]))})
    assert r.status_code == 500 and private not in r.text
    assert "message hidden" in written(caplog) and private not in written(caplog)
    assert db.make_engine("sqlite:///:memory:").hide_parameters


def test_visitor_key_is_never_stored_or_logged(client, sessions, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    from app.orchestrator import worker as w

    class Boom(StubAdaptive):
        def __init__(self, key):
            super().__init__()
            self.key = key

        def upload(self, path):
            raise RuntimeError(f"Authorization: Bearer {self.key}")
    monkeypatch.setattr(w, "AdaptiveData", Boom)
    r = client.post("/api/live", json={"api_key": SECRET_KEY})
    rid = r.json()["id"]
    time.sleep(1)
    shown = r.text + client.get(f"/api/runs/{rid}").text + client.get(f"/api/runs/{rid}/feed").text
    assert SECRET_KEY not in shown
    with sessions() as s:
        for t in db.Base.metadata.sorted_tables:
            assert SECRET_KEY not in str(s.execute(select(t)).all())
    assert any(r.exc_info for r in caplog.records)  # the failure was logged, so the next line means something
    assert SECRET_KEY not in written(caplog)
    assert client.post("/api/live", json={"api_key": "bad key"}).text.count("bad key") == 0


def test_own_key_after_restart_asks_again(client, sessions):
    with sessions() as s:
        run = db.Run(visitor="v", kind="live", state="adapting", own_key=True, info={"live": {}}, pending={"rows": []})
        s.add(run)
        s.commit()
        rid = run.id
    assert "only kept in memory" in until(client, rid, "failed")["error"]


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main.limits, "allow", lambda who, what, n, sec: what != "upload")
    assert send(client, export()).status_code == 429


def test_static_paths_cannot_escape(client):
    for p in ("/../backend/app/config.py", "/evidence/../README.md", "/evidence/%2e%2e/README.md", "/evidence/..%2fREADME.md", "/%2e%2e/%2e%2e/etc/passwd"):
        assert client.get(p).status_code == 404


def test_two_files_of_the_same_shape(client):
    finished(client)
    rid = send(client, export(30)).json()["id"]
    assert until(client, rid, "contract_ready")["contract"]["source"] == "remembered"


def test_event_stream(client):
    rid, _ = finished(client)
    with client.stream("GET", f"/api/runs/{rid}/events") as r:
        body = "".join(r.iter_text())
    assert "Code checked every row" in body and "event: end" in body


@pytest.mark.parametrize("text", ["postgres://u:p@h/d?sslmode=require", " postgresql://u:p@h/d?sslmode=require\n", "psql 'postgresql://u:p@h/d?sslmode=require'"])
def test_database_address_can_be_pasted_as_copied(text):
    assert config.database_url(text) == "postgresql+psycopg://u:p@h/d?sslmode=require"
    assert config.database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_our_key_has_a_lifetime_limit(client, monkeypatch, sessions):
    monkeypatch.setattr(main.worker, "adaptive", StubAdaptive())
    assert config.LIVE_CREDITS_TOTAL + config.AGENT_CALLS_TOTAL * 0.0025 + 9 <= 30  # what the owner allows, with our own runs A, B and C
    with sessions() as s:  # spent on earlier days, so today's limits are untouched
        s.add_all([Usage(day="2026-12-01", who="x", what="credits", amount=config.LIVE_CREDITS_TOTAL),
                   Usage(day="2026-12-01", who="x", what="agent", amount=config.AGENT_CALLS_TOTAL)])
        s.commit()
        assert store.live_credits_left(s) == 0 and store.agent_calls_left(s) == 0
    assert client.get("/api/config").json()["live"]["left"] == 0
    assert client.post("/api/live", json={}).status_code == 429


def test_a_quiet_stream_reads_one_small_line(client, sessions):
    """Watching a run cost the free server six queries twice a second, even while nothing happened."""
    from sqlalchemy import event
    rid, _ = finished(client)
    asked = []
    engine = sessions.kw["bind"]

    def note(conn, cur, sql, *rest):
        if "rows" in sql and "count(" in sql:
            asked.append(sql)
    event.listen(engine, "before_cursor_execute", note)
    try:
        with client.stream("GET", f"/api/runs/{rid}/events") as r:
            body = "".join(r.iter_text())
    finally:
        event.remove(engine, "before_cursor_execute", note)
    assert "event: end" in body and len(asked) == 2  # once before the stream starts and once for the first message


def test_the_second_example_and_the_unclear_filter(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DEMO_REAL", tmp_path / "none.json")
    assert client.get("/api/config").json()["demo_real"] is False
    assert client.post("/api/demo?example=real").status_code == 503
    assert client.post("/api/demo?example=other").status_code in (400, 422)
    monkeypatch.setattr(main, "DEMO_REAL", main.DEMO)  # the same format
    rid = client.post("/api/demo?example=real").json()["id"]
    got = client.get(f"/api/runs/{rid}/rows?show=unclear").json()
    assert all(r["code_result"] == "UNSURE" for r in got["rows"])


def test_the_front_page_starts_with_the_same_real_row(client):
    """The page shows this row before the server has answered."""
    text = (main.ROOT / "frontend/src/Landing.tsx").read_text(encoding="utf-8")
    start = text.index("const EXAMPLE = ") + len("const EXAMPLE = ")
    assert json.loads(text[start:text.index("};", start) + 1]) == client.get("/api/config").json()["numbers"]["hero"]
