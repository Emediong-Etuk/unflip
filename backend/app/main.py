import asyncio
import datetime as dt
import hashlib
import json
import logging
import math
import os
import re
import tempfile
from contextlib import asynccontextmanager
from functools import wraps
from pathlib import Path
from typing import Literal

import adaption
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text

from . import config, db
from .adaption_client import AdaptiveData, HostedModels, user_message
from .api import report
from .db import AgentCall, Event, Row, Run, Session, Usage, now
from .intake import BadFile, NeedsChoice, NoOriginals, analyse, read_table
from .intake.detect import analyse_original
from .intake.read import MAX_BYTES
from .orchestrator import Worker, recount
from .orchestrator.store import agent_calls_left, live_credits_left, remember, say, set_info, today, used
from .security.limits import COOKIE, RateLimit, network_id, new_cookie, safe_logs, visitor_id

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
safe_logs()
for noisy in ("httpx", "httpcore", "adaption", "uvicorn.access"):  # run links are private, so requests are not logged
    logging.getLogger(noisy).setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(os.environ.get("UNFLIP_STATIC", ROOT / "frontend/dist"))
EVIDENCE = ROOT / "evidence"
DEMO_REAL = EVIDENCE / "run_c/result.json"
DEMO = Path(os.environ.get("UNFLIP_DEMO", EVIDENCE / "demo_run.json"))
limits = RateLimit()
KEY = os.environ.get("ADAPTION_API_KEY")
worker = Worker(models=HostedModels(KEY) if KEY else None, adaptive=AdaptiveData(KEY) if KEY else None)


@asynccontextmanager
async def lifespan(_):
    safe_logs()  # again, now that the web server has added its own handlers
    db.init()
    worker.start()
    yield
    await run_in_threadpool(worker.stop)


app = FastAPI(title="Unflip", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def guard(request: Request, call_next):
    api = request.url.path.startswith("/api/")
    if api and request.method not in ("GET", "HEAD"):
        # A page on another site cannot add this header without a CORS permission we never give.
        if request.headers.get("x-unflip") != "1" or request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return JSONResponse({"error": "This request did not come from Unflip."}, 403)
        length = request.headers.get("content-length", "" if "transfer-encoding" in request.headers else "0")
        if not length.isdigit():
            return JSONResponse({"error": "The request has no size, so it was refused."}, 411)
        if int(length) > 2 * MAX_BYTES + 100_000:
            return JSONResponse({"error": "This file is over 20 MB, the limit on the public site."}, 413)
    if api and not limits.allow(network_id(request), "api", 600, 60):
        return JSONResponse({"error": "Too many requests. Wait a minute and try again."}, 429, headers={"Retry-After": "60"})
    cookie = request.cookies.get(COOKIE)
    fresh = None if visitor_id(cookie) else new_cookie()
    request.state.visitor = visitor_id(fresh or cookie)
    response = await call_next(request)
    if fresh and api:
        response.set_cookie(COOKIE, fresh, max_age=30 * 86400, httponly=True, samesite="lax", secure=config.COOKIE_SECURE)
    response.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                             "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "Cross-Origin-Opener-Policy": "same-origin"})
    if config.COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if api:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex"
    elif request.url.path.startswith("/r/"):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@app.exception_handler(HTTPException)
async def http_error(_, e):
    return JSONResponse({"error": e.detail}, e.status_code)


@app.exception_handler(BadFile)
async def bad_file(_, e):
    return JSONResponse({"error": str(e)}, 400)


@app.exception_handler(Exception)
async def crash(_, e):
    logging.getLogger("unflip").error("request failed: %s", type(e).__name__, exc_info=e)
    return JSONResponse({"error": "Something went wrong on our side. Your run is safe. Try again."}, 500)


# ------------------------------------------------------------------ helpers

def find(s, run_id):
    run = s.get(Run, run_id) if re.fullmatch(r"[0-9a-f]{32}", run_id) else None
    if not run or run.kind == "seed" or (run.expires_at and run.expires_at < now()):
        raise HTTPException(404, "This run does not exist or was deleted. Runs are deleted after 24 hours.")
    return run


def limit(request, what, n, seconds, message):
    if not limits.allow(network_id(request), what, n, seconds):
        raise HTTPException(429, message)


def new_run(request, **values):
    return Run(visitor=request.state.visitor, expires_at=now() + dt.timedelta(hours=config.KEEP_HOURS), **values)


def view(s, run):
    calls = [dict(r._mapping) for r in s.execute(
        select(AgentCall.role, AgentCall.model, AgentCall.prompt_version, func.count().label("calls"), func.sum(AgentCall.retries).label("retries"),
               func.sum(AgentCall.tokens_in).label("tokens_in"), func.sum(AgentCall.tokens_out).label("tokens_out"),
               func.avg(AgentCall.latency_ms).label("latency_ms"), func.sum(AgentCall.cost).label("cost"))
        .where(AgentCall.run_id == run.id).group_by(AgentCall.role, AgentCall.model, AgentCall.prompt_version).order_by(AgentCall.role))]
    for c in calls:
        c["latency_ms"] = int(c["latency_ms"] or 0)
        c["outcomes"] = {o: n for o, n in s.execute(select(AgentCall.outcome, func.count()).where(
            AgentCall.run_id == run.id, AgentCall.role == c["role"], AgentCall.model == c["model"],
            AgentCall.prompt_version == c["prompt_version"]).group_by(AgentCall.outcome))}
    info = run.info or {}
    return {"id": run.id, "state": run.state, "kind": run.kind, "filename": run.filename, "code_only": run.code_only, "error": run.error,
            "contract": run.contract, "counts": recount(s, run), "calls": calls,
            "ask": info.get("ask"), "total": info.get("total"), "unmatched": info.get("unmatched"), "missing": info.get("missing"),
            "quality": info.get("quality"), "partial": info.get("partial"), "waiting": info.get("waiting"), "live": info.get("live"),
            "adapted_column": (info.get("columns") or {}).get("adapted"), "adaption": info.get("adaption"), "sent_back": info.get("sent_back"), "examples": info.get("examples"),
            "expires_at": run.expires_at.isoformat() + "Z" if run.expires_at else None}


def examples(s, run):
    out = []
    for field in (run.contract or {}).get("protected", []):
        out.append(field["name"])
    rows = s.scalars(select(Row).where(Row.run_id == run.id).order_by(Row.n).limit(200)).all()
    from .checker import extract
    shown, seen = [], set()
    main = [f for f in run.contract["protected"] if not f.get("fallback")]
    for r in rows:  # one example of each kind of answer first
        hits = {f["name"]: extract(f, r.original)[:1] for f in main
                if extract(f, r.original) and not (f["extract"]["type"] == "whole" and f["allowed_values"] and
                                                   r.original.strip().casefold() not in {v.casefold() for v in f["allowed_values"]})}
        key = tuple(sorted(hits))
        if key not in seen or len(rows) - len(shown) <= 3:
            seen.add(key)
            shown.append({"n": r.n, "prompt": r.prompt[:300], "answer": r.original[:600], "values": {k: v[0][:200] for k, v in hits.items()}})
        if len(shown) == 3:
            break
    for r in rows:
        if len(shown) >= 3:
            break
        if r.n not in {x["n"] for x in shown}:
            shown.append({"n": r.n, "prompt": r.prompt[:300], "answer": r.original[:600], "values": {}})
    return shown


def accept(s, run, rows, original=None, answer_column=None, original_column=None):
    """Try to queue the rows. When something is unclear, keep the parsed file and ask one simple question."""
    try:
        ocols = analyse_original(original, original_column) if original else None
        try:
            cols = analyse(rows, answer_column)
        except NeedsChoice:
            if not original:
                raise
            cols = None
        except NoOriginals:
            if not original:
                raise
            cols = None
        if original and cols is None:
            from .intake.detect import ADAPTED, IDS, PROMPTS, _pick
            names = list(rows[0])
            cols = {"adapted": _pick(names, ADAPTED), "prompt": _pick(names, PROMPTS), "id": _pick(names, IDS)}
            if not cols["adapted"]:
                raise NoOriginals("no_adapted")
        worker.add_rows(s, run, rows, cols, original, ocols)
        run.state = "uploaded"
        set_info(run, ask=None)
        say(s, run.id, "intake", f"Read {run.info['total']} rows. Original answers come from “{(ocols or cols).get('answer') or cols.get('answer')}”.")
    except NeedsChoice as e:
        which = "original" if original and (original_column is None) and _asks_original(original) else "export"
        run.state, run.pending = "needs_input", {"rows": rows, "original": original}
        set_info(run, ask={"type": "column", "file": which, "options": e.options,
                           "text": "Which column holds your original answers?"})
    except NoOriginals as e:
        run.state, run.pending = "needs_input", {"rows": rows, "original": None}
        if str(e) == "no_adapted":
            raise BadFile("This file has no new answers in it. Unflip needs the file you downloaded after an Adaptive Data run, "
                          "which has a column called enhanced_completion. If another tool rewrote your answers, name that column new_answer.")
        set_info(run, ask={"type": "original", "text": "This export does not include your original answers, so there is nothing to compare with. "
                                                       "Add the file you uploaded to Adaption."})


def _asks_original(original):
    try:
        analyse_original(original)
        return False
    except NeedsChoice:
        return True
    except NoOriginals:
        return False


reading = asyncio.Semaphore(2)


def few_at_once(handler):
    """A 5,000-row file takes about 50 MB while it is read. Two at once is the most a small server should hold."""
    @wraps(handler)
    async def inner(*a, **k):
        async with reading:
            return await handler(*a, **k)
    return inner


async def read_upload(file):
    data = await file.read(MAX_BYTES + 1)
    return data, await run_in_threadpool(read_table, data)


# ------------------------------------------------------------------ API

@app.get("/api/health")
def health():
    with Session() as s:
        s.execute(text("select 1"))
    return {"ok": True, "commit": os.environ.get("RENDER_GIT_COMMIT", "local")}


@app.get("/api/config")
def settings(request: Request):
    with Session() as s:
        mine = used(s, "live", network_id(request))
        left = min(config.LIVE_PER_VISITOR - mine, config.LIVE_PER_DAY - used(s, "live"))
        credits, calls = live_credits_left(s) >= 1, max(0, agent_calls_left(s))
    numbers = json.loads((EVIDENCE / "summary.json").read_text()) if (EVIDENCE / "summary.json").exists() else None
    return {"agents": worker.models is not None, "agent_calls_left": calls, "demo": DEMO.exists(), "demo_real": DEMO_REAL.exists(), "live": {"available": worker.adaptive is not None, "wait_minutes": max(0, math.ceil((worker.no_live_until - now()).total_seconds() / 60)), "rows": config.LIVE_ROWS,
            "left": max(0, left) if credits else 0}, "keep_hours": config.KEEP_HOURS, "numbers": numbers,
            "videos": {n: (STATIC / f"videos/{n}.mp4").exists() for n in ("pitch", "walkthrough")}}


@app.post("/api/runs")
@few_at_once
async def upload(request: Request, file: UploadFile = File(...), original: UploadFile | None = File(None), code_only: bool = Form(False)):
    limit(request, "upload", 30, 3600, "You have checked many files this hour. Try again later.")
    data, rows = await read_upload(file)
    first = (await read_upload(original))[1] if original and original.filename else None

    def save():
        with Session() as s:
            run = new_run(request, kind="upload", state="needs_input", filename=Path(file.filename or "export").name[:200],
                          file_sha256=hashlib.sha256(data).hexdigest(), code_only=code_only, info={})
            s.add(run)
            s.flush()
            accept(s, run, rows, first)
            s.commit()
            return {"id": run.id}
    out = await run_in_threadpool(save)
    worker.wake.set()
    return out


class Column(BaseModel):
    column: str = Field(max_length=300)


@app.post("/api/runs/{run_id}/column")
def choose_column(run_id: str, body: Column):
    with Session() as s:
        run = find(s, run_id)
        ask = (run.info or {}).get("ask") or {}
        if run.state != "needs_input" or ask.get("type") != "column":
            raise HTTPException(409, "This question was already answered.")
        if body.column not in [o["column"] for o in ask["options"]]:
            raise HTTPException(400, "Pick one of the columns shown.")
        p = run.pending
        if ask["file"] == "original":
            accept(s, run, p["rows"], p["original"], original_column=body.column)
        else:
            accept(s, run, p["rows"], p.get("original"), answer_column=body.column)
        s.commit()
    worker.wake.set()
    return {"ok": True}


@app.post("/api/runs/{run_id}/original")
@few_at_once
async def add_original(run_id: str, file: UploadFile = File(...)):
    _, first = await read_upload(file)

    def save():
        with Session() as s:
            run = find(s, run_id)
            if run.state != "needs_input":
                raise HTTPException(409, "This run already has its original answers.")
            accept(s, run, run.pending["rows"], first)
            s.commit()
    await run_in_threadpool(save)
    worker.wake.set()
    return {"ok": True}


OWN_KEY_ROWS = 300


class Live(BaseModel):
    rows: list[dict[str, str]] | None = None
    api_key: str | None = Field(None, max_length=300, repr=False)


@app.post("/api/live")
def live(request: Request, body: Live):
    """Run Adaptive Data on up to 20 rows, then check the result. A visitor's own key stays in memory."""
    return begin_live(request, body.rows, body.api_key)


@app.post("/api/live-file")
@few_at_once
async def live_file(request: Request, file: UploadFile = File(...), api_key: str = Form("", max_length=300)):
    _, rows = await read_upload(file)
    return await run_in_threadpool(begin_live, request, [{k: v or "" for k, v in r.items()} for r in rows], api_key or None)


def begin_live(request, rows, api_key):
    who = network_id(request)
    if api_key and not re.fullmatch(r"[\x21-\x7e]{8,300}", api_key):
        raise HTTPException(400, "This does not look like an Adaption key. Copy it again without spaces.")
    if not api_key and worker.adaptive is None:
        raise HTTPException(503, "Live runs are not available right now. Open the finished real result instead.")
    if not api_key and worker.no_live_until > now():
        raise HTTPException(429, "Adaption limits how many runs our account can start each hour, and they are used up. Use your own key, or open the finished real result.")
    if rows is None:
        bench = [json.loads(x) for x in (ROOT / "bench/data/original.jsonl").read_text(encoding="utf-8").splitlines()]
        rows = [{k: r[k] for k in ("prompt", "completion")} for r in bench[:config.LIVE_ROWS]]
    most = OWN_KEY_ROWS if api_key else config.LIVE_ROWS
    if not rows or len(rows) > most:
        raise HTTPException(400, f"A live run takes 1 to {most} rows. For more, run Adaptive Data yourself and drop the export here.")
    try:
        cols = analyse_original(rows)
    except (NeedsChoice, NoOriginals):
        cols = None
    if not cols or not cols["prompt"]:
        raise HTTPException(400, "Name the two columns “prompt” and “completion”, then try again.")
    if sum(len(v) for r in rows for v in r.values()) > (1_000_000 if api_key else 100_000):
        raise HTTPException(400, "These rows are too long for a live run. Use shorter examples.")
    ready = [{"unflip_id": f"live{i:03d}", "prompt": r.get(cols["prompt"], ""), "completion": r.get(cols["answer"], "")} for i, r in enumerate(rows, 1)]
    with Session() as s:
        if not api_key:
            if used(s, "live", who) >= config.LIVE_PER_VISITOR:
                raise HTTPException(429, f"You have used your {config.LIVE_PER_VISITOR} live runs for today. Open the finished real result, or use your own key.")
            if used(s, "live") >= config.LIVE_PER_DAY or live_credits_left(s) < 1:
                raise HTTPException(429, "The shared live runs are used up. Open the finished real result, or use your own key.")
            s.add(Usage(day=today(), who=who, what="live"))
        run = new_run(request, kind="live", state="adapting", filename="live run", own_key=bool(api_key), pending={"rows": ready},
                      info={"live": {"mapping": {"prompt": "prompt", "completion": "completion"}, "rows": len(ready)}})
        s.add(run)
        s.flush()
        if api_key:
            worker.add_key(run.id, api_key)  # before the commit, so no worker sees the run without it
        s.commit()
    worker.wake.set()
    return {"id": run.id}


@app.post("/api/demo")
def demo(request: Request, example: Literal["own", "real"] = "own"):
    """A private copy of our finished real run, so that a visitor can also try the decisions."""
    path = DEMO_REAL if example == "real" else DEMO
    if not path.exists():
        raise HTTPException(503, "The finished result is not published yet.")
    limit(request, "demo", 40, 3600, "You have opened the example many times. Try again later.")
    saved = json.loads(path.read_text(encoding="utf-8"))
    with Session() as s:
        run = new_run(request, kind="demo", state=saved["state"], filename=saved["filename"], file_sha256=saved["file_sha256"],
                      contract=saved["contract"], info=saved["info"], finished_at=now())
        s.add(run)
        s.flush()
        s.add_all(Row(run_id=run.id, **r) for r in saved["rows"])
        s.add_all(AgentCall(run_id=run.id, **c) for c in saved["calls"])
        s.add_all(Event(run_id=run.id, **e) for e in saved["events"])
        s.commit()
        return {"id": run.id}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    with Session() as s:
        run = find(s, run_id)
        if run.state == "contract_ready" and run.contract and not run.info.get("examples"):
            set_info(run, examples=examples(s, run))
            s.commit()
        return view(s, run)


class Confirm(BaseModel):
    protect: list[str] = Field(max_length=20)
    share: bool = False


@app.post("/api/runs/{run_id}/confirm")
def confirm(run_id: str, body: Confirm):
    with Session() as s:
        run = find(s, run_id)
        if run.state != "contract_ready":
            raise HTTPException(409, "This run has already started.")
        keep = [f for f in run.contract["protected"] if f["name"] in body.protect]
        if not [f for f in keep if f["kind"] != "polarity"]:
            raise HTTPException(400, "Leave at least one thing switched on, or there is nothing to check.")
        run.contract = {**run.contract, "protected": keep}
        remember(s, run.info["fingerprint"], run.visitor, run.contract, body.share)
        say(s, run.id, "contract", "You confirmed what must not change.")
        run.state = "checking"
        s.commit()
    worker.wake.set()
    return {"ok": True}


FILTERS = {"changed": lambda: Row.changed(), "lost": lambda: Row.code_result == "LOST", "unclear": lambda: Row.code_result == "UNSURE", "kept": lambda: Row.state == "KEPT",
           "fixed": lambda: Row.state.in_(("REPAIRED", "ORIGINAL_RESTORED")), "repaired": lambda: Row.state == "REPAIRED",
           "you": lambda: Row.state == "NEEDS_YOU", "decided": lambda: Row.decided_by == "person"}


def row_view(r):
    return {"n": r.n, "prompt": r.prompt[:3000], "original": r.original[:20000], "adapted": r.adapted[:20000],
            "clean": (r.clean or "")[:20000] if r.state in ("REPAIRED",) else None, "code_result": r.code_result, "fields": r.fields, "note": r.note,
            "votes": r.votes, "tries": [{k: v for k, v in t.items() if k != "answer"} for t in r.tries], "state": r.state,
            "decided_by": r.decided_by, "can_undo": r.before_person is not None}


@app.get("/api/runs/{run_id}/rows")
def get_rows(run_id: str, show: str = "changed", offset: int = 0, limit: int = 20):
    if show not in FILTERS or offset < 0 or not 1 <= limit <= 50:
        raise HTTPException(400, "Unknown filter.")
    with Session() as s:
        find(s, run_id)
        q = select(Row).where(Row.run_id == run_id, FILTERS[show]())
        total = s.scalar(select(func.count()).select_from(q.subquery()))
        return {"total": total, "rows": [row_view(r) for r in s.scalars(q.order_by(Row.n).offset(offset).limit(limit))]}


@app.get("/api/runs/{run_id}/tiles")
def tiles(run_id: str):
    """One letter per row, for the grid: . waiting, k kept, c changed, l lost, u unsure, r repaired, o original back, y needs you, a accepted."""
    with Session() as s:
        find(s, run_id)
        final = {"KEPT": "k", "REPAIRED": "r", "ORIGINAL_RESTORED": "o", "ACCEPTED_BY_USER": "a", "NEEDS_YOU": "y"}
        code = {"CHANGED": "c", "LOST": "l", "UNSURE": "u", None: "."}
        rows = s.execute(select(Row.n, Row.state, Row.code_result).where(Row.run_id == run_id).order_by(Row.n))
        return {"tiles": "".join(final.get(st) or code.get(c, ".") for _, st, c in rows)}


class Decision(BaseModel):
    choice: str = Field(pattern="^(original|new|undo)$")


@app.post("/api/runs/{run_id}/rows/{n}/decision")
def decide(run_id: str, n: int, body: Decision):
    with Session() as s:
        run = find(s, run_id)
        if run.state not in ("review", "done"):
            raise HTTPException(409, "Wait until the check has finished.")
        row = s.scalar(select(Row).where(Row.run_id == run_id, Row.n == n).with_for_update())
        if not row:
            raise HTTPException(404, "This row does not exist.")
        if body.choice == "undo":
            if not row.before_person:
                raise HTTPException(409, "There is nothing to undo.")
            row.state, row.decided_by, row.clean = (row.before_person[k] for k in ("state", "decided_by", "clean"))
            row.before_person = None
        else:
            if row.before_person is None:
                row.before_person = {"state": row.state, "decided_by": row.decided_by, "clean": row.clean}
            row.decided_by = "person"
            row.state, row.clean = ("ORIGINAL_RESTORED", row.original) if body.choice == "original" else ("ACCEPTED_BY_USER", row.adapted)
        s.flush()
        waiting = s.scalar(select(func.count()).where(Row.run_id == run_id, Row.state == "NEEDS_YOU"))
        run.state = "review" if waiting else "done"
        s.commit()
        return {"row": row_view(row), "counts": recount(s, run), "state": run.state}


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str, request: Request, after: int = 0):
    """Live updates. The page falls back to polling /feed when this does not connect."""
    seen = None

    def read(last):
        nonlocal seen
        with Session() as s:
            # Every save moves the lease, so one small read is enough while nothing happens.
            mark = s.execute(select(Run.state, Run.lease_until, Run.lease_owner).where(Run.id == run_id)).first()
            if mark and mark == seen:
                return [], None, None
            run = find(s, run_id)
            seen = mark
            new = [{"id": e.id, "kind": e.kind, "text": e.text, "row": e.row} for e in
                   s.scalars(select(Event).where(Event.run_id == run_id, Event.id > last).order_by(Event.id).limit(200))]
            return new, run.state, recount(s, run)

    async def stream():
        last, before, quiet = after, None, 0
        for _ in range(1200):  # 10 minutes, then the browser reconnects
            if await request.is_disconnected():
                return
            try:
                new, state, counts = await run_in_threadpool(read, last)
            except HTTPException:
                yield "event: gone\ndata: {}\n\n"
                return
            if state is None:
                state, counts = before
            if new:
                last = new[-1]["id"]
            if new or (state, counts) != before:
                before, quiet = (state, counts), 0
                yield f"id: {last}\ndata: {json.dumps({'events': new, 'state': state, 'counts': counts})}\n\n"
            else:
                quiet += 1
                if quiet % 30 == 0:
                    yield ": still here\n\n"
            if state in ("done", "review", "failed") and quiet > 1:
                yield "event: end\ndata: {}\n\n"
                return
            await asyncio.sleep(0.5 if quiet < 10 else 1)
    await run_in_threadpool(read, after)  # 404 before the stream starts
    seen = None
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/api/runs/{run_id}/feed")
def feed(run_id: str, after: int = 0):
    with Session() as s:
        run = find(s, run_id)
        new = s.scalars(select(Event).where(Event.run_id == run_id, Event.id > after).order_by(Event.id).limit(200)).all()
        return {"events": [{"id": e.id, "kind": e.kind, "text": e.text, "row": e.row} for e in new], "state": run.state, "counts": recount(s, run)}


TYPES = {"clean.jsonl": "application/x-ndjson", "original.jsonl": "application/x-ndjson", "adapted.jsonl": "application/x-ndjson",
         "report.json": "application/json", "clean.csv": "text/csv; charset=utf-8", "verify.py": "text/x-python", "unflip.zip": "application/zip"}


@app.get("/api/runs/{run_id}/files/{name}")
def download(run_id: str, name: str):
    if name not in TYPES:
        raise HTTPException(404, "This file does not exist.")
    with Session() as s:
        run = find(s, run_id)
        if run.state not in ("review", "done"):
            raise HTTPException(409, "Wait until the check has finished.")
        data = (report.clean_csv(s, run) if name == "clean.csv" else report.VERIFY.read_bytes() if name == "verify.py"
                else report.bundle(s, run) if name == "unflip.zip" else report.files(s, run)[name])
    return Response(data, media_type=TYPES[name], headers={"Content-Disposition": f'attachment; filename="{name}"'})


class SendBack(BaseModel):
    api_key: str | None = Field(None, max_length=300, repr=False)


@app.post("/api/runs/{run_id}/send-back")
def send_back(run_id: str, body: SendBack, request: Request):
    """Store the clean file on Adaption exactly as it is, ready for AutoScientist."""
    with Session() as s:
        run = find(s, run_id)
        if run.state not in ("review", "done"):
            raise HTTPException(409, "Wait until the check has finished.")
        if (run.info or {}).get("sent_back"):
            return run.info["sent_back"]
        if body.api_key:
            client = AdaptiveData(body.api_key)
        else:
            raise HTTPException(400, "Add your Adaption key, so the clean file goes to your own account.")
        cols = run.info["columns"]
        if not cols.get("prompt"):
            raise HTTPException(400, "This file has no question column, so Adaption cannot train on it.")
        limit(request, "send", 10, 3600, "Too many uploads this hour. Try again later.")
        data = report.files(s, run)["clean.jsonl"]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / f"unflip-clean-{run.id[:8]}.jsonl"
            path.write_bytes(data)
            try:
                dataset = client.upload_raw(path, cols["prompt"], cols["adapted"])
            except adaption.APIError as e:
                raise HTTPException(502, user_message(e))
        result = {"dataset_id": dataset, "sha256": hashlib.sha256(data).hexdigest()}
        set_info(run, sent_back=result)
        s.commit()
        return result


@app.delete("/api/runs/{run_id}")
def remove(run_id: str):
    with Session() as s:
        run = find(s, run_id)
        s.execute(delete(Run).where(Run.id == run.id))  # rows, events and calls go with it
        s.commit()
    worker.keys.pop(run_id, None)
    return {"deleted": True}


@app.get("/{path:path}")
def page(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found.")
    if path.startswith("evidence/"):
        target = (ROOT / path).resolve()
        if target.is_file() and target.is_relative_to(EVIDENCE.resolve()):
            return FileResponse(target, media_type="application/json" if target.suffix == ".json" else "text/plain; charset=utf-8")
        raise HTTPException(404, "Not found.")
    target = (STATIC / path).resolve()
    if path and target.is_file() and target.is_relative_to(STATIC.resolve()):
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "public, max-age=300"
        return FileResponse(target, headers={"Cache-Control": cache})
    if (STATIC / "index.html").exists() and (path == "" or re.fullmatch(r"r/[0-9a-f]{32}", path)):
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
    raise HTTPException(404, "Not found.")
