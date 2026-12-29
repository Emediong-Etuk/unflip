"""Adaptive Data runs, one small step at a time so that a restart never repeats a paid step."""
import json
import math
import re

import adaption


def is_temporary(e):
    if isinstance(e, adaption.APIStatusError):
        return e.status_code in (408, 409, 429) or e.status_code >= 500
    return isinstance(e, adaption.APIConnectionError)


def user_message(e):
    """Plain words. Never includes the request, headers or key."""
    code = getattr(e, "status_code", None)
    if code in (401, 403):
        return "Adaption did not accept this key. Check that it is active, then start again."
    if code == 402:
        return "This Adaption account does not have enough credits for the run."
    if code == 429 or (code or 0) >= 500 or code is None:
        return "Adaption is busy or cannot be reached right now."
    return f"Adaption refused the request (code {code})."


def launch_wait(e):
    """Seconds until Adaption accepts another launch, or None when this is not its hourly launch limit."""
    if getattr(e, "status_code", None) != 429 or "launch" not in str(e):
        return None
    found = re.search(r"after (\d+) seconds", str(e))
    return int(found[1]) if found else 3600


def expected_credits(rows):
    """1 credit per 100 rows, rounded up. A separate estimate would use one of the few launches Adaption allows each hour."""
    return math.ceil(rows / 100)


class AdaptiveData:
    def __init__(self, api_key=None):
        self.ds = adaption.Adaption(api_key=api_key, max_retries=4, timeout=120).datasets

    def upload(self, path):
        return self.ds.upload_file(str(path)).dataset_id

    def upload_raw(self, path, prompt, completion):
        """Stored exactly as it is, ready for AutoScientist. Nothing is rewritten a second time."""
        return self.ds.upload_file(str(path), processing_mode="raw", column_mapping={"prompt": prompt, "completion": completion}).dataset_id

    def status(self, dataset_id):
        s = self.ds.get_status(dataset_id)
        return {"status": s.status, "row_count": s.row_count, "percent": s.progress.percent if s.progress else None,
                "error": s.error_data.message if s.error_data else None}

    def start(self, dataset_id, mapping, rows, key, blueprint=None):
        extra = {"brand_controls": {"blueprint": blueprint}} if blueprint else {}
        r = self.ds.adapt(dataset_id, column_mapping=mapping, job_specification={"max_rows": rows, "idempotency_key": key}, **extra)
        return {"dataset_id": r.dataset_id, "run_id": r.run_id, "minutes": r.estimated_minutes, "credits": r.estimated_credits_consumed}

    def download(self, dataset_id):
        return self.ds.download(dataset_id, file_format="jsonl").read()

    def evaluation(self, dataset_id):
        e = self.ds.get_evaluation(dataset_id)
        q = e.quality
        return {"status": e.status, "score_before": q.score_before if q else None, "score_after": q.score_after if q else None}


def as_data(obj):
    """Dataset text is untrusted, so agents only ever see it as a JSON value."""
    return json.dumps(obj, ensure_ascii=False, indent=1)
