"""The agent that picks its own tools. What matters most is what it cannot do: it can never keep a row by itself."""
import pytest
from sqlalchemy import select
from test_pipeline import MAYBE, add_run, drain, rows_of, verify, vote

from app import config
from app.adaption_client import AgentUnavailable
from app.checker import builtin_contract
from app.db import AgentCall, Event
from app.investigator import MAX_STEPS, investigate, use

PAIR = [("The ferry carries 40 cars.", "The ferry carries 40 goats.")]


def script(*steps):
    left = iter(steps)
    return lambda user: next(left)


def end(verdict, why="cars became goats"):
    return {"tool": "finish", "verdict": verdict, "why": why}


def look(fake, reply, pair=PAIR[0]):
    calls, m = [], fake(investigate=reply)
    return investigate(m, builtin_contract([pair[0]]), "q", *pair, [], lambda **k: calls.append(k)), calls, m


def test_it_uses_the_tools_it_picks_and_sees_their_results(fake):
    out, calls, m = look(fake, script({"tool": "numbers", "why": "a"}, {"tool": "find", "text": "40", "why": "b"}, end("changed")))
    assert out["verdict"] == "changed" and [s["tool"] for s in out["steps"]] == ["numbers", "find"] and len(calls) == 3
    assert '"next_word": "goats"' in m.seen[1][1] and '"next_word"' not in m.seen[0][1]


def test_it_must_look_before_it_decides(fake):
    out, _, m = look(fake, script(end("same"), {"tool": "numbers"}, end("same")))
    assert out["verdict"] == "same" and "Use at least one tool" in m.seen[1][1]
    assert look(fake, lambda u: end("same"))[0]["verdict"] == "cannot_tell"


def test_it_cannot_run_forever_or_break_the_run(fake):
    out, calls, _ = look(fake, lambda u: {"tool": "numbers"})
    assert out["verdict"] == "cannot_tell" and len(calls) == MAX_STEPS + 1
    assert look(fake, lambda u: "no json")[0]["verdict"] == "cannot_tell"
    assert look(fake, lambda u: {"tool": "delete_everything"})[0]["verdict"] == "cannot_tell"


@pytest.mark.parametrize("tool", ["numbers", "negations", "word_differences", "links", "find"])
def test_tools_take_any_text(tool):
    for a, b in (("", ""), ("not 5 cars https://a.example/b", "٣ cars"), ("(((" * 500, "\x00\\")):
        assert set(use(tool, "(((", a, b))
    assert use("negations", "", "Do not eat. Drink.", "Eat.") == {"original": ["Do not eat."], "adapted": []}
    assert use("links", "", "See https://a.example/b", "") == {"original": ["a.example/b"], "adapted": []}


@pytest.mark.parametrize("a,b,look_says,state", [
    ("same", "same", "same", "KEPT"), ("same", "same", "detail", "KEPT"), ("same", "changed", "detail", "NEEDS_YOU"), ("cannot_tell", "same", "detail", "NEEDS_YOU"), ("same", "same", "changed", "ORIGINAL_RESTORED"), ("same", "same", "cannot_tell", "NEEDS_YOU"),
    ("same", "changed", "same", "NEEDS_YOU"), ("cannot_tell", "same", "same", "NEEDS_YOU"),
    ("same", "changed", "changed", "ORIGINAL_RESTORED"), ("same", "changed", "cannot_tell", "NEEDS_YOU"), ("changed", "changed", "same", "ORIGINAL_RESTORED"),
])
def test_it_can_only_make_a_decision_stricter(fake, sessions, make_worker, tmp_path, a, b, look_says, state):
    m = fake(judge_a=vote(a), judge_b=vote(b), investigate=script({"tool": "word_differences"}, end(look_says)))
    rid = add_run(sessions, [("billing", MAYBE)] + [("billing", "billing"), ("access", "access")] * 5)
    drain(make_worker(models=m))
    row = rows_of(sessions, rid)[0]
    assert row.code_result == "UNSURE" and row.state == state
    assert row.decided_by == {"KEPT": "judges", "NEEDS_YOU": None}.get(state, "code")
    assert (row.votes[-1]["judge"] == "investigate") == (not a == b == "changed")  # when both say "changed" there is nothing to add
    with sessions() as s:
        text = " ".join(s.scalars(select(Event.text).where(Event.run_id == rid)))
    assert ("investigator found a change" in text) == (look_says == "changed")
    assert verify(sessions, rid, tmp_path).returncode == 0


def test_a_run_goes_on_when_no_investigator_is_available(fake, sessions, make_worker):
    def gone(user):
        raise AgentUnavailable("HTTP 404", temporary=False)
    rid = add_run(sessions, [("billing", MAYBE)] + [("billing", "billing"), ("access", "access")] * 5)
    drain(make_worker(models=fake(judge_a=vote("same"), judge_b=vote("same"), investigate=gone)))
    row = rows_of(sessions, rid)[0]
    assert row.state == "KEPT" and len(row.votes) == 2
    with sessions() as s:
        assert "unavailable" in s.scalar(select(AgentCall.outcome).where(AgentCall.role == "investigate"))


def test_the_site_keeps_itself_awake_only_until_the_last_day(make_worker, monkeypatch):
    from app.orchestrator import worker as w
    seen, worker = [], make_worker()
    monkeypatch.setattr(config, "PUBLIC_URL", "https://site.example")

    def get(url, timeout):
        seen.append(url)
        if len(seen) == 3:
            worker.stop_flag.set()
        raise w.httpx.ConnectError("down")
    monkeypatch.setattr(w.httpx, "get", get)
    monkeypatch.setattr(config, "KEEP_AWAKE_UNTIL", "2000-01-01")
    worker._keep_awake(every=0)
    assert seen == []
    monkeypatch.setattr(config, "KEEP_AWAKE_UNTIL", "2999-01-01")
    worker._keep_awake(every=0)
    assert seen == ["https://site.example/api/health"] * 3
