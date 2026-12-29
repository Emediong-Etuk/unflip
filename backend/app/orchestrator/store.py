"""Small database helpers shared by the worker and the API."""
import datetime as dt

from sqlalchemy import case, delete, func, select

from .. import config
from ..db import Contract, Event, Row, Run, Usage, now

FINAL = ("KEPT", "REPAIRED", "ORIGINAL_RESTORED", "ACCEPTED_BY_USER", "NEEDS_YOU")


def say(s, run_id, kind, text, row=None):
    s.add(Event(run_id=run_id, kind=kind, text=text, row=row))


def set_info(run, **changes):
    run.info = {**(run.info or {}), **changes}  # a new dict, so SQLAlchemy sees the change


def today():
    return now().date().isoformat()


def used(s, what, who=None, amount=False):
    q = select(func.coalesce(func.sum(Usage.amount), 0) if amount else func.count()).where(Usage.day == today(), Usage.what == what)
    return s.scalar(q.where(Usage.who == who) if who else q)


def left_on_our_key(s, what, per_day, total):
    """What visitors may still spend: the daily limit or what is left of the lifetime limit, whichever is smaller."""
    ever = s.scalar(select(func.coalesce(func.sum(Usage.amount), 0)).where(Usage.what == what))
    return max(0, min(per_day - used(s, what, amount=True), total - ever))


def live_credits_left(s):
    return left_on_our_key(s, "credits", config.LIVE_CREDITS_PER_DAY, config.LIVE_CREDITS_TOTAL)


def agent_calls_left(s):
    return int(left_on_our_key(s, "agent", config.DAILY_AGENT_CALLS, config.AGENT_CALLS_TOTAL))


def recount(s, run):
    """Totals always come from the rows, never from a running counter."""
    found, final, changed, total = {}, {}, 0, 0
    each = select(Row.code_result, Row.state, case((Row.changed(), 1), else_=0).label("was")).where(Row.run_id == run.id).subquery()
    for code, state, was, n in s.execute(select(each.c.code_result, each.c.state, each.c.was, func.count())
                                         .group_by(each.c.code_result, each.c.state, each.c.was)):
        total += n
        changed += n * was
        if code:
            found[code] = found.get(code, 0) + n
        if state:
            final[state] = final.get(state, 0) + n
    return {"found": found, "final": final, "changed": changed, "total": total}


def remember(s, fp, visitor, contract, share):
    for owner in [visitor] + (["shared"] if share else []):
        old = s.get(Contract, (fp, owner))
        if old:
            old.contract = contract
        elif owner:
            s.add(Contract(fingerprint=fp, owner=owner, contract=contract))


def recall(s, fp, visitor):
    c = s.get(Contract, (fp, visitor)) or s.get(Contract, (fp, "shared"))
    return c.contract if c else None


def cleanup(s):
    """Really deletes expired runs with their rows, events and calls, and old saved contracts and usage."""
    s.execute(delete(Run).where(Run.expires_at.is_not(None), Run.expires_at < now()))
    s.execute(delete(Contract).where(Contract.owner != "shared", Contract.created_at < now() - dt.timedelta(hours=config.KEEP_HOURS)))
    s.execute(delete(Usage).where(Usage.day < (now() - dt.timedelta(days=30)).date().isoformat()))
    s.commit()
