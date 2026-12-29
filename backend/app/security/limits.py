"""Rate limits and visitor identity. All on the server; the interface only repeats them."""
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

from .. import config

COOKIE = "unflip_visitor"


def new_cookie():
    raw = secrets.token_hex(16)
    return f"{raw}.{_sign(raw)}"


def _sign(raw):
    return hmac.new(config.SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]


def visitor_id(cookie):
    raw, _, sig = (cookie or "").partition(".")
    return hashlib.sha256(raw.encode()).hexdigest()[:32] if raw and hmac.compare_digest(sig, _sign(raw)) else None


def network_id(request):
    """A keyed hash of the address, so no address is stored. Render's proxy puts the real client first."""
    forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = forwarded or (request.client.host if request.client else "")
    return hmac.new(config.SECRET.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


class RateLimit:
    def __init__(self):
        self.hits, self.lock = defaultdict(deque), threading.Lock()

    def allow(self, who, what, limit, seconds):
        t = time.monotonic()
        with self.lock:
            if len(self.hits) > 20000:
                self.hits.clear()
            q = self.hits[(who, what)]
            while q and q[0] < t - seconds:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(t)
            return True


class HideKeys:
    """Log filter: removes anything that looks like a key or an Authorization header."""

    def filter(self, record):
        import re
        msg = record.getMessage()
        safe = re.sub(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?(?:bearer\s+)?|api[-_]?key['\"]?\s*[:=]\s*['\"]?|bearer\s+)[^\s'\",}]+", r"\1[hidden]", msg)
        if safe != msg:
            record.msg, record.args = safe, ()
        return True
