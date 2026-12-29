import os
import re


def _int(name, default):
    return int(os.environ.get(name, default))


def database_url(text):
    """Accepts what hosts let you copy, such as psql 'postgresql://...', with spaces or quotes around it."""
    found = re.search(r"postgres(?:ql)?://[^\s'\"]+", text)
    return "postgresql+psycopg://" + found[0].split("://", 1)[1] if found else text.strip()


DATABASE_URL = database_url(os.environ.get("DATABASE_URL") or "sqlite:///./unflip.db")
# Neon gives a pooled and a direct address. Tables are created through the direct one, all other work goes through the pool.
DATABASE_URL_UNPOOLED = database_url(os.environ.get("DATABASE_URL_UNPOOLED") or DATABASE_URL.replace("-pooler.", "."))

# Preferred hosted models, best first. At startup the first ones the key can reach are used.
MODELS = {
    "contract": os.environ.get("UNFLIP_CONTRACT_MODEL", "glm-5.3-flash,qwen4-35b-a3b,gemma-4-31b-it"),
    "judge_a": os.environ.get("UNFLIP_JUDGE_A_MODEL", "gemma-4-31b-it,glm-5.3-flash"),
    "judge_b": os.environ.get("UNFLIP_JUDGE_B_MODEL", "qwen4-35b-a3b,deepseek-v4.1-flash-1017"),
    "investigate": os.environ.get("UNFLIP_INVESTIGATE_MODEL", "deepseek-v4.1-flash-1017,nemotron-SEA-LION-v4.8-120b-a12b,glm-5.3-flash"),
    "repair": os.environ.get("UNFLIP_REPAIR_MODEL", "glm-5.3-flash,nemotron-SEA-LION-v4.8-120b-a12b,deepseek-v4.1-flash-1017"),
}
# The free server sleeps after 15 quiet minutes. Until this day it opens its own address every 10 minutes, so nobody has
# to wait for it to wake up. Render's 750 free hours a month are shared by all of an owner's free sites, and when they run out every
# one of them stops. The owner chose the last day of judging.
PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", "")
KEEP_AWAKE_UNTIL = os.environ.get("UNFLIP_KEEP_AWAKE_UNTIL", "2027-01-08")
LEASE_SECONDS = _int("UNFLIP_LEASE_SECONDS", 30)
WORKERS = _int("UNFLIP_WORKERS", 3)              # take any run, and may wait a long time for a model
FIRST_STEP_WORKERS = _int("UNFLIP_FIRST_STEP_WORKERS", 2)  # only read new files, so nobody waits behind other people's repairs
CODE_WORKERS = _int("UNFLIP_CODE_WORKERS", 1)    # only take work that needs no model
MODEL_CALLS_PER_MINUTE = _int("UNFLIP_MODEL_CALLS_PER_MINUTE", 24)  # Adaption's Free plan allows 25
CALLS_KEPT_FOR_FIRST_STEP = _int("UNFLIP_CALLS_KEPT_FOR_FIRST_STEP", 4)  # of those, never used for judging or repairing
JUDGE_CONCURRENCY = _int("UNFLIP_JUDGE_CONCURRENCY", 6)
KEEP_HOURS = _int("UNFLIP_KEEP_HOURS", 24)
MAX_JUDGED_ROWS = _int("UNFLIP_MAX_JUDGED_ROWS", 150)       # per run on the shared key
DAILY_AGENT_CALLS = _int("UNFLIP_DAILY_AGENT_CALLS", 4000)  # shared key, all visitors
LIVE_ROWS = _int("UNFLIP_LIVE_ROWS", 20)
LIVE_PER_VISITOR = _int("UNFLIP_LIVE_PER_VISITOR", 2)
LIVE_PER_DAY = _int("UNFLIP_LIVE_PER_DAY", 40)
LIVE_CREDITS_PER_DAY = float(os.environ.get("UNFLIP_LIVE_CREDITS_PER_DAY", "10"))
# Never spend more than this on our key, over the whole life of the site. The owner allows 30 credits in total, and our own runs took 9.
LIVE_CREDITS_TOTAL = float(os.environ.get("UNFLIP_LIVE_CREDITS_TOTAL", "16"))
AGENT_CALLS_TOTAL = _int("UNFLIP_AGENT_CALLS_TOTAL", 2000)  # counted as 5 credits, which is more than they should cost
COOKIE_SECURE = os.environ.get("UNFLIP_COOKIE_SECURE", "0") == "1"
SECRET = os.environ.get("UNFLIP_SECRET", "local-development-only")
