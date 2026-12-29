import os


def _int(name, default):
    return int(os.environ.get(name, default))


DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./unflip.db")
if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]

# Preferred hosted models, best first. At startup the first ones the key can reach are used.
MODELS = {
    "contract": os.environ.get("UNFLIP_CONTRACT_MODEL", "glm-5.3-flash,qwen4-35b-a3b,gemma-4-31b-it"),
    "judge_a": os.environ.get("UNFLIP_JUDGE_A_MODEL", "gemma-4-31b-it,glm-5.3-flash"),
    "judge_b": os.environ.get("UNFLIP_JUDGE_B_MODEL", "qwen4-35b-a3b,deepseek-v4.1-flash-1017"),
    "repair": os.environ.get("UNFLIP_REPAIR_MODEL", "nemotron-SEA-LION-v4.8-120b-a12b,glm-5.3-flash,deepseek-v4.1-flash-1017"),
}
LEASE_SECONDS = _int("UNFLIP_LEASE_SECONDS", 30)
WORKERS = _int("UNFLIP_WORKERS", 3)
MODEL_CALLS_PER_MINUTE = _int("UNFLIP_MODEL_CALLS_PER_MINUTE", 24)  # Adaption's Free plan allows 25
JUDGE_CONCURRENCY = _int("UNFLIP_JUDGE_CONCURRENCY", 6)
KEEP_HOURS = _int("UNFLIP_KEEP_HOURS", 24)
MAX_JUDGED_ROWS = _int("UNFLIP_MAX_JUDGED_ROWS", 150)       # per run on the shared key
DAILY_AGENT_CALLS = _int("UNFLIP_DAILY_AGENT_CALLS", 4000)  # shared key, all visitors
LIVE_ROWS = _int("UNFLIP_LIVE_ROWS", 20)
LIVE_PER_VISITOR = _int("UNFLIP_LIVE_PER_VISITOR", 2)
LIVE_PER_DAY = _int("UNFLIP_LIVE_PER_DAY", 40)
LIVE_CREDITS_PER_DAY = float(os.environ.get("UNFLIP_LIVE_CREDITS_PER_DAY", "10"))
COOKIE_SECURE = os.environ.get("UNFLIP_COOKIE_SECURE", "0") == "1"
SECRET = os.environ.get("UNFLIP_SECRET", "local-development-only")
