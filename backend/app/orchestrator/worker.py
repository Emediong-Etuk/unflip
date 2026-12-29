"""The run state machine. Every step saves its result before the next one starts, so a restart loses nothing.

A worker holds a lease on a run while it works. If the process dies, the lease runs out and another worker
continues from the last saved row. No agent sets a final state here: agents return opinions or text, and only
check_row() or a person moves a row to a final state. Two agreeing judges are the one exception the design allows,
for rows the checker has said it cannot settle, and those rows are listed separately in the report.
"""
import copy
import datetime as dt
import json
import logging
import math
import secrets
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from pathlib import Path

import adaption
import httpx
from sqlalchemy import and_, func, or_, select, true, update

from .. import config
from ..adaption_client import AdaptiveData, AgentUnavailable, HostedModels, expected_credits, is_temporary, launch_wait, user_message
from ..checker import CHANGED, KEPT, LOST, check_row, set_regex_engine
from ..contract import fingerprint, propose
from ..db import AgentCall, Row, Run, Session, Usage, now
from ..intake import BadFile, analyse, build_rows, missing_rows, read_table
from ..intake.detect import analyse_original
from ..investigator import investigate
from ..judges import judge
from ..repair import repair
from ..security.regex import re2_finditer
from .store import agent_calls_left, cleanup, live_credits_left, recall, recount, say, set_info, today

set_regex_engine(re2_finditer)
log = logging.getLogger("unflip.worker")
ACTIVE = ("adapting", "uploaded", "checking", "judging", "repairing")
CHUNK = 250
AGENT_BATCH = 30
MAX_FAILURES = 6


class LostLease(Exception):
    pass


class Pause(Exception):
    def __init__(self, text):
        self.text = text


class Worker:
    def __init__(self, session=Session, models=None, adaptive=None):
        """models / adaptive: clients on the server's own key, or None when there is no key."""
        self.Session, self.models, self.adaptive = session, models, adaptive
        self.keys = {}          # run id -> clients on a visitor's own key. Memory only, never saved.
        self.name = secrets.token_hex(8)
        self.held, self.stop_flag, self.threads = set(), threading.Event(), []
        self.wake = threading.Event()
        self.no_live_until = now()  # set when Adaption says our account has used its launches for this hour

    # ------------------------------------------------------------ keys

    def add_key(self, run_id, api_key):
        self.keys[run_id] = (HostedModels(api_key), AdaptiveData(api_key))

    def clients(self, run):
        if run.own_key:
            if run.id not in self.keys:
                raise BadFile("Your key was only kept in memory, and the server restarted. Start again with your key.")
            return self.keys[run.id]
        return self.models, self.adaptive

    def agents_for(self, run):
        """None means code only."""
        if run.code_only:
            return None
        return self.clients(run)[0]

    # ------------------------------------------------------------ threads

    def start(self):
        lanes = ["any"] * config.WORKERS + ["first"] * config.FIRST_STEP_WORKERS + ["code"] * config.CODE_WORKERS
        for i, lane in enumerate(lanes):
            self.threads.append(threading.Thread(target=self._loop, args=(lane,), daemon=True, name=f"worker-{i}-{lane}"))
        self.threads.append(threading.Thread(target=self._heartbeat, daemon=True, name="heartbeat"))
        if config.PUBLIC_URL:
            self.threads.append(threading.Thread(target=self._keep_awake, daemon=True, name="keep-awake"))
        for t in self.threads:
            t.start()

    def stop(self):
        self.stop_flag.set()
        self.wake.set()
        for t in self.threads:
            t.join(timeout=20)
        with self.Session() as s:  # hand work over at once instead of waiting for the lease to run out
            s.execute(update(Run).where(Run.lease_owner == self.name).values(lease_until=dt.datetime(2000, 1, 1), lease_owner=""))
            s.commit()

    def _loop(self, lane):
        while not self.stop_flag.is_set():
            try:
                worked = self.tick(lane)
            except Exception:
                log.exception("worker step failed")
                worked = False
            if not worked:
                self.wake.wait(1)
                self.wake.clear()

    def _keep_awake(self, every=600):
        while not self.stop_flag.wait(every) and today() <= config.KEEP_AWAKE_UNTIL:
            try:
                httpx.get(config.PUBLIC_URL + "/api/health", timeout=15)
            except httpx.HTTPError:
                log.info("could not reach our own address")

    def _heartbeat(self):
        last_cleanup = 0
        while not self.stop_flag.wait(config.LEASE_SECONDS / 3):
            try:
                with self.Session() as s:
                    if self.held:
                        s.execute(update(Run).where(Run.id.in_(list(self.held)), Run.lease_owner == self.name)
                                  .values(lease_until=now() + dt.timedelta(seconds=config.LEASE_SECONDS)))
                        s.commit()
                    if time.monotonic() - last_cleanup > 600:
                        cleanup(s)
                        last_cleanup = time.monotonic()
            except Exception:
                log.exception("heartbeat failed")

    # ------------------------------------------------------------ one step

    def _takes(self, lane):
        """What a worker of this lane may claim. Models can take a minute to answer, so runs that wait for them must
        never hold every worker: a file that needs no model, or has just arrived, would stand still behind them."""
        if lane == "any":
            return true()
        no_model = or_(Run.state == "checking", Run.code_only)
        if self.models is None:
            no_model = or_(no_model, ~Run.own_key)
        no_model = and_(no_model, Run.state != "adapting")
        return no_model if lane == "code" else or_(no_model, Run.state == "uploaded")

    def claim(self, lane="any"):
        with self.Session() as s:
            run = s.scalar(select(Run).where(Run.state.in_(ACTIVE), Run.lease_until < now(), self._takes(lane))
                           .order_by(Run.lease_until).limit(1).with_for_update(skip_locked=True))
            if not run:
                return None
            # The WHERE repeats the lease test for SQLite, which has no row locks.
            got = s.execute(update(Run).where(Run.id == run.id, Run.lease_until == run.lease_until)
                            .values(lease_owner=self.name, lease_until=now() + dt.timedelta(seconds=config.LEASE_SECONDS)))
            s.commit()
            return run.id if got.rowcount else None

    def tick(self, lane="any"):
        """Claim a run, do one bounded piece of work, release it. Returns False when there was nothing to do."""
        run_id = self.claim(lane)
        if not run_id:
            return False
        self.held.add(run_id)
        release_at = now()
        try:
            with self.Session() as s:
                run = s.get(Run, run_id)
                step = {"adapting": self._adapt, "uploaded": self._contract, "checking": self._check,
                        "judging": self._judge, "repairing": self._repair}[run.state]
                delay = step(s, run)
                if run.failures and not delay:
                    self._save(s, run, failures=0)
                    set_info(run, waiting=None)
                    s.commit()
                release_at = now() + dt.timedelta(seconds=delay or 0)
        except LostLease:
            log.info("lease moved to another worker")
        except Pause as p:
            release_at = self._pause(run_id, p.text)
        except BadFile as e:
            self._fail(run_id, str(e))
        except Exception as e:
            log.error("step failed: %s", type(e).__name__, exc_info=not isinstance(e, adaption.AdaptionError))
            release_at = self._pause(run_id, "Something went wrong on our side. Trying again shortly.")
        finally:
            self.held.discard(run_id)
            with self.Session() as s:
                s.execute(update(Run).where(Run.id == run_id, Run.lease_owner == self.name).values(lease_until=release_at, lease_owner=""))
                s.commit()
        return True

    def _save(self, s, run, **values):
        """Commit only while this worker still holds the lease."""
        values.setdefault("lease_until", now() + dt.timedelta(seconds=config.LEASE_SECONDS))
        s.flush()
        got = s.execute(update(Run).where(Run.id == run.id, Run.lease_owner == self.name).values(**values)
                        .execution_options(synchronize_session=False))
        if not got.rowcount:
            s.rollback()
            raise LostLease
        s.commit()
        s.refresh(run)

    def _pause(self, run_id, text):
        with self.Session() as s:
            run = s.get(Run, run_id)
            if not run:
                return now()
            run.failures += 1
            wait = min(600, 10 * 2 ** (run.failures - 1))
            if run.failures > MAX_FAILURES:
                if run.state in ("judging", "repairing"):
                    self._give_up_agents(s, run)
                    s.commit()
                    return now()
                s.commit()
                self._fail(run_id, text.replace(" Trying again shortly.", "") + " We tried several times and stopped. Nothing was lost; start again later.")
                return now()
            set_info(run, waiting={"text": text, "until": (now() + dt.timedelta(seconds=wait)).isoformat() + "Z"})
            say(s, run_id, "wait", f"{text} Next try in {wait} seconds.")
            s.commit()
            return now() + dt.timedelta(seconds=wait)

    def _give_up_agents(self, s, run):
        """Models stayed down. Code results stand; open rows go to the person with the original answer in place."""
        for row in s.scalars(select(Row).where(Row.run_id == run.id, Row.stage.in_(("judge", "repair")))):
            if row.stage == "repair":
                self._final(row, "ORIGINAL_RESTORED", "code", row.original)
            else:
                self._final(row, "NEEDS_YOU", None, row.original, "Not reviewed: the AI judges could not be reached.")
        run.failures = 0
        set_info(run, waiting=None)
        say(s, run.id, "wait", "The AI models could not be reached. Code checks are complete, and open rows are saved for you.")
        self._finish(s, run)

    def _fail(self, run_id, text):
        with self.Session() as s:
            run = s.get(Run, run_id)
            if run:
                run.state, run.error, run.finished_at = "failed", text, now()
                say(s, run_id, "error", text)
                s.commit()
        self.keys.pop(run_id, None)

    def _logger(self, run, row=None):
        """Saves each agent call in its own transaction, from any thread."""
        run_id, who, own = run.id, run.visitor, run.own_key

        def write(**call):
            with self.Session() as s:
                if s.get(Run, run_id):
                    s.add(AgentCall(run_id=run_id, row=row, **call))
                if not own:
                    s.add(Usage(day=today(), who=who, what="agent", amount=1 + call.get("retries", 0)))
                s.commit()
        return write

    @staticmethod
    def _final(row, state, by, clean, note=None):
        row.stage, row.state, row.decided_by, row.clean = "final", state, by, clean
        if note is not None:
            row.note = note

    # ------------------------------------------------------------ live run

    def _adapt(self, s, run):
        live, client = dict(run.info["live"]), self.clients(run)[1]
        if client is None:
            raise BadFile("Live runs are not available because this server has no Adaption key.")

        def keep(**more):
            live.update(more)
            set_info(run, live=dict(live))
            self._save(s, run)

        try:
            if not live.get("uploaded_id"):
                with tempfile.TemporaryDirectory() as d:
                    path = Path(d) / f"unflip-{run.id[:8]}.jsonl"
                    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in run.pending["rows"]), encoding="utf-8")
                    keep(uploaded_id=client.upload(path))
                say(s, run.id, "adapt", f"Sent {len(run.pending['rows'])} rows to Adaption.")
                keep()
            if not live.get("dataset_id"):
                st = client.status(live["uploaded_id"])
                if st["status"] == "failed":
                    raise BadFile("Adaption could not read these rows. " + (st["error"] or ""))
                if st["row_count"] is None:
                    return 2
                n = len(run.pending["rows"])
                expected = expected_credits(n)
                if not run.own_key and expected > live_credits_left(s):
                    raise BadFile("The shared credits for live runs are used up. Open the finished real result, or use your own key.")
                # The key makes a repeat of this call return the first launch instead of paying again.
                begun = client.start(live["uploaded_id"], live["mapping"], n, key=f"unflip-{run.id}")
                if not run.own_key:
                    s.add(Usage(day=today(), who=run.visitor, what="credits", amount=begun["credits"] or expected))
                say(s, run.id, "adapt", f"Adaptive Data started. Adaption estimates {begun['minutes']:g} minutes.")
                keep(dataset_id=begun["dataset_id"], adaption_run_id=begun["run_id"], minutes=begun["minutes"], credits=begun["credits"])
            st = client.status(live["dataset_id"])
            if st["percent"] != live.get("percent"):
                keep(percent=st["percent"])
            if st["status"] in ("pending", "running", "awaiting_input"):
                if st["status"] == "awaiting_input" and live.get("idle", 0) > 20:
                    raise BadFile("Adaption is waiting for a setting this run did not send, so it stopped.")
                keep(idle=live.get("idle", 0) + 1 if st["status"] == "awaiting_input" else 0)
                return 5
            rows = read_table(client.download(live["dataset_id"]))
            partial = st["status"] == "failed"
            try:
                quality = client.evaluation(live["dataset_id"])
            except adaption.APIError:
                quality = None
        except adaption.APIError as e:
            wait = launch_wait(e)
            if wait and wait > 60:
                minutes = f"about {math.ceil(wait / 60)} minutes"
                if run.own_key:
                    raise BadFile(f"Adaption limits how many runs an account can start each hour. Try again in {minutes}.")
                self.no_live_until = now() + dt.timedelta(seconds=wait)
                raise BadFile("Adaption limits how many runs our account can start each hour, and they are used up. "
                              f"Try again in {minutes}, use your own key, or open the finished real result.")
            if is_temporary(e):
                raise Pause(user_message(e))
            raise BadFile(user_message(e))
        self.add_rows(s, run, rows, original=run.pending["rows"])
        set_info(run, partial=partial, quality=quality)
        say(s, run.id, "adapt", f"Adaption stopped early. Only {len(rows)} rows came back, so this result is partial." if partial
            else f"Adaption returned {len(rows)} rows.")
        self._save(s, run, state="uploaded")

    def add_rows(self, s, run, rows, cols=None, original=None, ocols=None):
        """Match rows and queue them for checking. Used by uploads and live runs."""
        if original and not ocols:
            ocols = analyse_original(original)
        if not cols:
            cols = analyse(rows) if not original else None
        if not cols:
            try:
                cols = analyse(rows)
            except Exception:
                from ..intake.detect import ADAPTED, IDS, PROMPTS, _pick
                names = list(rows[0])
                cols = {"adapted": _pick(names, ADAPTED), "prompt": _pick(names, PROMPTS), "id": _pick(names, IDS)}
                if not cols["adapted"]:
                    raise BadFile("The file from Adaption has no new answers in it.")
        ready, unmatched = build_rows(rows, cols, original, ocols)
        if not ready:
            raise BadFile("None of the rows could be matched to an original answer. Check that both files come from the same dataset.")
        s.add_all(Row(run_id=run.id, n=r["n"], prompt=r["prompt"], original=r["original"], adapted=r["adapted"], source=r["source"]) for r in ready)
        run.pending = None
        set_info(run, columns=cols, names=list(rows[0]), unmatched=unmatched, total=len(ready),
                 missing=missing_rows(rows, cols, original, ocols) if original else None)

    # ------------------------------------------------------------ contract

    def _contract(self, s, run):
        pairs = [tuple(r) for r in s.execute(select(Row.prompt, Row.original).where(Row.run_id == run.id).order_by(Row.n))]
        fp = fingerprint(run.info["names"], [a for _, a in pairs])
        saved = recall(s, fp, run.visitor)
        if saved:
            run.contract = {**saved, "source": "remembered"}
            say(s, run.id, "contract", "This file has the same shape as one you checked before, so the same protection is suggested.")
        else:
            events = []
            models = self.agents_for(run) if run.own_key or agent_calls_left(s) else None
            run.contract = propose(pairs, models, self._logger(run), lambda k, t: events.append((k, t)))
            for kind, text in events:
                say(s, run.id, kind, text)
            names = ", ".join(f["plain_label"].lower() for f in run.contract["protected"] if not f.get("fallback"))
            say(s, run.id, "contract", f"Suggested what must not change: {names or 'every number and link'}.")
        set_info(run, fingerprint=fp)
        self._save(s, run, state="contract_ready")

    # ------------------------------------------------------------ checking

    def _check(self, s, run):
        rows = s.scalars(select(Row).where(Row.run_id == run.id, Row.stage == "check").order_by(Row.n).limit(CHUNK)).all()
        if not rows:
            c = recount(s, run)["found"]
            say(s, run.id, "check", f"Code checked every row: {c.get('KEPT', 0)} kept, {c.get('CHANGED', 0)} changed, "
                f"{c.get('LOST', 0)} lost, {c.get('UNSURE', 0)} unsure.")
            self._save(s, run, state="judging")
            return
        code_only = run.code_only or (self.models is None and not run.own_key)
        for row in rows:
            r = check_row(run.contract, row.original, row.adapted)
            row.code_result, row.fields, row.note = r["state"], r["fields"], r["note"]
            if r["state"] == KEPT:
                self._final(row, "KEPT", "code", row.adapted)
            elif r["state"] in (CHANGED, LOST):
                row.stage = "repair"
            elif code_only:
                self._final(row, "NEEDS_YOU", None, row.original, "Not reviewed: code alone could not settle this row.")
            else:
                row.stage = "judge"
        self._save(s, run)

    # ------------------------------------------------------------ judging

    def _budget(self, s, run):
        """How many more rows may use agents on our key."""
        if run.own_key:
            return 10**9
        judged = s.scalar(select(func.count(func.distinct(AgentCall.row))).where(AgentCall.run_id == run.id, AgentCall.row.is_not(None)))
        return max(0, min(config.MAX_JUDGED_ROWS - judged, agent_calls_left(s) // 4))

    def _parallel(self, run, rows, work):
        """work(contract, prompt, original, adapted, fields, log) runs in other threads. A database session must stay in one
        thread, so they get plain values, copied here, and never the run or the row itself."""
        contract = copy.deepcopy(run.contract)
        with ThreadPoolExecutor(config.JUDGE_CONCURRENCY) as pool:
            jobs = {pool.submit(work, contract, row.prompt, row.original, row.adapted, copy.deepcopy(row.fields), self._logger(run, row.n)): row
                    for row in rows}
            down = None
            for job in as_completed(jobs):  # saved as they arrive, so one slow answer does not hold up the rest
                if job.cancelled():
                    continue
                try:
                    yield jobs[job], job.result()
                except AgentUnavailable as e:
                    down = e
                if down or self.stop_flag.is_set():
                    for waiting in jobs:
                        waiting.cancel()
            if down:
                raise Pause("The AI models are busy.")

    def _judge(self, s, run):
        rows = s.scalars(select(Row).where(Row.run_id == run.id, Row.stage == "judge").order_by(Row.n).limit(AGENT_BATCH)).all()
        if not rows:
            self._save(s, run, state="repairing")
            return
        models = self.agents_for(run)
        left = self._budget(s, run)
        rows = rows[:left]
        if not rows:
            open_rows = s.scalars(select(Row).where(Row.run_id == run.id, Row.stage == "judge")).all()
            for row in open_rows:
                self._final(row, "NEEDS_YOU", None, row.original, "Not reviewed: the shared limit for AI judges was reached.")
            say(s, run.id, "judge", f"The shared limit for AI judges was reached. {len(open_rows)} rows are saved for you.")
            self._save(s, run)
            return

        def work(*args):
            result = judge(models, *args)
            if result[0] == "unavailable" and any(v.get("temporary") for v in result[1]):
                raise AgentUnavailable("both judges")
            if result[0] in ("same", "person"):  # an agent that picks its own tools looks again. It can only make things stricter
                look = investigate(models, *args, agreed=result[0] == "same")
                if look["verdict"] == "unavailable" and look.get("temporary"):
                    raise AgentUnavailable("investigator")
                if look["verdict"] != "unavailable":
                    decision = "found" if look["verdict"] == "changed" else "doubt" if result[0] == "same" and look["verdict"] not in ("same", "detail") else result[0]
                    return decision, result[1] + [look]
            return result

        for row, (decision, votes) in self._parallel(run, rows, work):
            row.votes = votes
            if decision == "same":
                look = votes[-1] if votes[-1]["judge"] == "investigate" else None
                self._final(row, "KEPT", "judges", row.adapted)
                say(s, run.id, "judge", f"Both judges say row {row.n} still has the same answer" + ("." if not look else f", and the investigator found only a side detail that differs after {len(look['steps'])} checks." if look["verdict"] == "detail" else f", and the investigator agrees after {len(look['steps'])} checks."), row.n)
            elif decision == "changed":
                row.stage, row.note = "repair", "judges: changed"
                say(s, run.id, "judge", f"Both judges say the answer in row {row.n} changed.", row.n)
            elif decision == "found":
                row.stage, row.note = "repair", "investigator: changed"
                say(s, run.id, "judge", f"Row {row.n}: the investigator found a change after {len(votes[-1]['steps'])} checks and sent it to be repaired.", row.n)
            elif decision == "doubt":
                why = "Both judges say the answer is the same, but the investigator could not confirm it."
                self._final(row, "NEEDS_YOU", None, row.original, why)
                say(s, run.id, "judge", f"Row {row.n}: {why} Saved for you.", row.n)
            else:
                said = [v["verdict"] for v in votes if v["judge"] != "investigate"]
                if "void" in said:
                    why = "A judge quoted words that are not in the text, so that vote does not count."
                elif {"unavailable", "unusable"} & set(said):
                    why = "One judge gave no usable answer, and one vote never decides."
                elif "cannot_tell" in said:
                    why = "The judges could not tell."
                else:
                    why = "Judge A and Judge B disagree."
                self._final(row, "NEEDS_YOU", None, row.original, why)
                say(s, run.id, "judge", f"Row {row.n}: {why} Saved for you.", row.n)
            self._save(s, run)  # one row at a time, so a restart repeats at most the calls in flight

    # ------------------------------------------------------------ repair

    def _repair(self, s, run):
        rows = s.scalars(select(Row).where(Row.run_id == run.id, Row.stage == "repair").order_by(Row.n).limit(AGENT_BATCH)).all()
        if not rows:
            self._finish(s, run)
            self._save(s, run)
            return
        models = self.agents_for(run)
        left = self._budget(s, run) if models is not None else 0
        if left:
            rows = rows[:left]
        elif models is not None:
            models = None
            if not run.info.get("repair_limited"):
                set_info(run, repair_limited=True)
                say(s, run.id, "repair", "The shared limit for AI repairs was reached. The remaining changed rows get their original answer back.")

        for row, (state, clean, tries) in self._parallel(run, rows, partial(repair, models)):
            row.tries = tries
            # The checker has the last word, on the exact text that will be exported.
            if state == "REPAIRED" and check_row(run.contract, row.original, clean)["state"] != KEPT:
                state, clean = "ORIGINAL_RESTORED", row.original
            self._final(row, state, "code", clean)
            if tries:
                say(s, run.id, "repair", f"Row {row.n}: the repair passed the code check and both judges." if state == "REPAIRED" else
                    f"Row {row.n}: the repair did not pass, so the original answer is back.", row.n)
            self._save(s, run)

    def _finish(self, s, run):
        s.flush()
        waiting = s.scalar(select(func.count()).where(Row.run_id == run.id, Row.state == "NEEDS_YOU"))
        run.state, run.finished_at = ("review" if waiting else "done"), now()
        say(s, run.id, "done", f"Finished. {waiting} rows need you." if waiting else "Finished. Nothing is waiting for you.")
