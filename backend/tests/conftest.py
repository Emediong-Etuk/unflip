import json
import os
import secrets

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.pop("ADAPTION_API_KEY", None)

from app import db  # noqa: E402
from app.adaption_client import AgentReply, AgentUnavailable  # noqa: E402
from app.orchestrator import Worker  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402


class FakeModels:
    """Stands in for the hosted models. answers: role -> function(user text) returning a str, a dict, or raising."""

    def __init__(self, **answers):
        self.answers, self.seen = answers, []

    def models(self):
        return {r: f"fake-{r}" for r in ("contract", "judge_a", "judge_b", "repair", *(["investigate"] if "investigate" in self.answers else []))}

    def complete(self, role, system, user):
        self.seen.append((role, user))
        fn = self.answers.get(role)
        if fn is None:
            raise AgentUnavailable("not set up", temporary=False)
        out = fn(user)
        return AgentReply(out if isinstance(out, str) else json.dumps(out), 10, 5)


@pytest.fixture
def fake():
    return FakeModels


@pytest.fixture
def sessions(tmp_path):
    pg = os.environ.get("TEST_PG")  # for example postgresql+psycopg://user@localhost/unflip_test
    if pg:  # every test gets its own schema, so tests can run side by side
        name = "t" + secrets.token_hex(6)
        admin = create_engine(pg)
        with admin.begin() as c:
            c.execute(text(f"create schema {name}"))
        # not search_path, which a pooler such as Neon's refuses
        engine = create_engine(pg, connect_args={"prepare_threshold": None}, pool_size=5, execution_options={"schema_translate_map": {None: name}})
    else:
        engine = db.make_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()
    if pg:
        with admin.begin() as c:
            c.execute(text(f"drop schema {name} cascade"))
        admin.dispose()


@pytest.fixture
def make_worker(sessions):
    return lambda **kw: Worker(session=sessions, **kw)
