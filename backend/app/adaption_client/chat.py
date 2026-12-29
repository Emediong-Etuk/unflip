"""Hosted chat models. Agents get no tools and may only answer with JSON that fits a schema."""
import json
import re
import threading
import time
from collections import deque
from dataclasses import dataclass

import adaption
from pydantic import BaseModel, ValidationError

from .. import config


class AgentUnavailable(Exception):
    """The model could not be reached. temporary=True means trying later may work."""

    def __init__(self, message, temporary=True):
        super().__init__(message)
        self.temporary = temporary


class BadReply(Exception):
    """The model answered, twice, with something that does not fit the schema."""


@dataclass
class AgentReply:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""


class PerMinute:
    """Waits so that no more than `limit` calls start in any 60 seconds. One key shares one of these."""

    def __init__(self, limit, clock=time.monotonic, sleep=time.sleep):
        self.limit, self.clock, self.sleep = limit, clock, sleep
        self.starts, self.lock = deque(), threading.Lock()

    def wait(self, keep=0):
        """keep: how many starts to leave free for more urgent calls."""
        limit = max(1, self.limit - keep)
        while True:
            with self.lock:
                t = self.clock()
                while self.starts and t - self.starts[0] >= 60:
                    self.starts.popleft()
                if len(self.starts) < limit:
                    self.starts.append(t)
                    return
                pause = 60 - (t - self.starts[len(self.starts) - limit]) + 0.05  # the extra keeps rounding from ever giving a wait of zero
            self.sleep(pause)


class HostedModels:
    """Calls Adaption's hosted models with one key."""

    def __init__(self, api_key=None):
        # The SDK backs off with jitter and honours Retry-After on 429 and 5xx.
        self.client = adaption.Adaption(api_key=api_key, max_retries=2, timeout=40)
        self.pace = PerMinute(config.MODEL_CALLS_PER_MINUTE)
        self._models, self.spare = None, {}
        self._lock = threading.Lock()

    def models(self):
        with self._lock:
            if self._models is None:
                try:
                    have = {m.id for m in self.client.models.list(type="hosted").data}
                except adaption.APIStatusError as e:
                    raise AgentUnavailable(f"model list: HTTP {e.status_code}", e.status_code in (408, 409, 429) or e.status_code >= 500)
                except adaption.APIError as e:
                    raise AgentUnavailable(f"model list: {type(e).__name__}")
                chosen, self.spare = {}, {}
                for role, wanted in config.MODELS.items():
                    options = [m.strip() for m in wanted.split(",") if m.strip() in have]
                    if role == "judge_b":  # the two judges must be different models
                        options = [m for m in options if m != chosen.get("judge_a")]
                    if role in ("investigate", "repair"):  # no model may judge its own repair, or look into its own judgement
                        options = [m for m in options if m not in (chosen.get("judge_a"), chosen.get("judge_b"))]
                    if role in ("contract", "investigate", "repair"):  # the judges never change model, so they can never become the same one
                        self.spare[role] = options[1:2]
                    chosen[role] = options[0] if options else None
                self._models = chosen
            return self._models

    def complete(self, role, system, user):
        model = self.models()[role]
        if not model:
            raise AgentUnavailable(f"no hosted model available for {role}", temporary=False)
        keep = 0 if role == "contract" else config.CALLS_KEPT_FOR_FIRST_STEP
        try:
            return self._call(model, system, user, keep, retries=0 if self.spare.get(role) else None)
        except AgentUnavailable as e:
            if not e.temporary or not self.spare.get(role):
                raise
        return self._call(self.spare[role][0], system, user, keep)

    def _call(self, model, system, user, keep=0, retries=None):
        client = self.client if retries is None else self.client.with_options(max_retries=retries)
        self.pace.wait(keep)
        try:
            r = client.chat.completions.create(
                model=model, temperature=0, max_completion_tokens=6000, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        except adaption.APIStatusError as e:
            raise AgentUnavailable(f"HTTP {e.status_code}", e.status_code in (408, 409, 429) or e.status_code >= 500)
        except adaption.APIError as e:
            raise AgentUnavailable(type(e).__name__)
        usage = r.usage
        text = (r.choices[0].message.content if r.choices else "") or ""
        return AgentReply(text, usage.prompt_tokens if usage else 0, usage.completion_tokens if usage else 0, model)


def parse(text, schema):
    text = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return schema.model_validate(json.loads(text[start:end + 1]))


def ask(models, role, version, system, user, schema: type[BaseModel], log):
    """One call, plus one retry that shows the model its error. log(**fields) records the call."""
    started, tin, tout, problem = time.monotonic(), 0, 0, ""
    name = ""
    for attempt in range(2):
        try:
            name = models.models()[role] or "none"
            reply = models.complete(role, system, user + problem)
        except AgentUnavailable as e:
            log(role=role, model=name or "unknown", prompt_version=version, latency_ms=int((time.monotonic() - started) * 1000),
                tokens_in=tin, tokens_out=tout, retries=attempt, outcome=f"unavailable: {e}"[:40])
            raise
        name = reply.model or name
        tin, tout = tin + reply.tokens_in, tout + reply.tokens_out
        try:
            result = parse(reply.text, schema)
        except (ValueError, ValidationError, RecursionError) as e:
            problem = f"\n\nYour last reply could not be used: {str(e)[:500]}\nReply again with only the JSON object."
            continue
        log(role=role, model=name, prompt_version=version, latency_ms=int((time.monotonic() - started) * 1000),
            tokens_in=tin, tokens_out=tout, retries=attempt, outcome="ok")
        return result
    log(role=role, model=name, prompt_version=version, latency_ms=int((time.monotonic() - started) * 1000),
        tokens_in=tin, tokens_out=tout, retries=1, outcome="bad reply twice")
    raise BadReply(role)
