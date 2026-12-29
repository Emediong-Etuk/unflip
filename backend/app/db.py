import datetime as dt
import secrets

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, create_engine, event, or_
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from . import config


def now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: secrets.token_hex(16))  # 128 random bits
    # needs_input, adapting, uploaded, contract_ready, checking, judging, repairing, review, done, failed
    state: Mapped[str] = mapped_column(String(20), index=True)
    visitor: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="upload")  # upload, live, demo
    filename: Mapped[str] = mapped_column(String(200), default="")
    file_sha256: Mapped[str] = mapped_column(String(64), default="")
    code_only: Mapped[bool] = mapped_column(Boolean, default=False)
    own_key: Mapped[bool] = mapped_column(Boolean, default=False)  # the key itself is never stored
    info: Mapped[dict] = mapped_column(JSON, default=dict)
    pending: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # parsed file while a question is open
    contract: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    lease_until: Mapped[dt.datetime] = mapped_column(DateTime, default=lambda: dt.datetime(2000, 1, 1))
    lease_owner: Mapped[str] = mapped_column(String(32), default="")
    failures: Mapped[int] = mapped_column(Integer, default=0)


class Row(Base):
    __tablename__ = "rows"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    n: Mapped[int] = mapped_column(Integer, primary_key=True)
    stage: Mapped[str] = mapped_column(String(8), default="check")  # check, judge, repair, final
    prompt: Mapped[str] = mapped_column(Text)
    original: Mapped[str] = mapped_column(Text)
    adapted: Mapped[str] = mapped_column(Text)
    source: Mapped[dict] = mapped_column(JSON)
    code_result: Mapped[str | None] = mapped_column(String(8), nullable=True)
    fields: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str] = mapped_column(Text, default="")
    votes: Mapped[list] = mapped_column(JSON, default=list)
    tries: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(10), nullable=True)
    clean: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_person: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # for undo
    __table_args__ = (Index("rows_stage", "run_id", "stage", "n"),)

    @classmethod
    def changed(cls):
        """Rows whose answer changed: found by code, agreed by both judges, or found by the investigator, and so marked."""
        return or_(cls.code_result.in_(("CHANGED", "LOST")), cls.note.in_(("judges: changed", "investigator: changed")))


class Contract(Base):
    __tablename__ = "contracts"
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), primary_key=True)  # visitor, or "shared"
    contract: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class AgentCall(Base):
    __tablename__ = "agent_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    role: Mapped[str] = mapped_column(String(12))
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(20))
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)  # empty when the platform reports none
    retries: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(40))
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class Usage(Base):
    """Spending on our key. Kept after runs are deleted, with no dataset content in it."""
    __tablename__ = "usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    who: Mapped[str] = mapped_column(String(64), index=True)
    what: Mapped[str] = mapped_column(String(10))  # live, agent
    amount: Mapped[float] = mapped_column(Float, default=1)


def make_engine(url=None):
    url = url or config.DATABASE_URL
    if url.startswith("sqlite"):
        extra = {"poolclass": StaticPool} if ":memory:" in url else {}
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30}, hide_parameters=True, **extra)

        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")
        return engine
    return create_engine(url, pool_size=10, max_overflow=10, pool_pre_ping=True, hide_parameters=True,
                         connect_args={"prepare_threshold": None} if "-pooler." in url else {})  # a shared pooler may not keep prepared statements


engine = make_engine()
Session = sessionmaker(engine, expire_on_commit=False)


def init():
    if config.DATABASE_URL_UNPOOLED == config.DATABASE_URL:
        return Base.metadata.create_all(engine)
    direct = make_engine(config.DATABASE_URL_UNPOOLED)
    try:
        Base.metadata.create_all(direct)
    finally:
        direct.dispose()
