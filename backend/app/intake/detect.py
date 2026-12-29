"""Work out which columns are which, and match rows. Never by position: exports are reordered."""
from collections import Counter, defaultdict

# The first three come from Adaption. The others are for files that another tool or model rewrote.
ADAPTED = ("enhanced_completion", "adapted_completion", "enhanced_answer", "new_answer", "rewritten_answer")
PROMPTS = ("prompt", "instruction", "question", "input", "text", "query", "user", "message")
ANSWERS = ("completion", "answer", "label", "output", "response", "target", "category", "verdict", "class")
IDS = ("unflip_id", "id", "row_id", "uuid", "uid", "example_id")
# Columns Adaption adds. They are never the owner's answer.
PLATFORM = ("enhanced_", "checklist_", "reasoning_trace", "prompt_safety", "response_safety", "original_reasoning", "quality_")


class NeedsChoice(Exception):
    def __init__(self, options):
        self.options = options


class NoOriginals(Exception):
    pass


def _pick(names, wanted):
    lower = {n.lower().strip(): n for n in names}
    return next((lower[w] for w in wanted if w in lower), None)


def _filled(rows, col):
    return sum(1 for r in rows if (r.get(col) or "").strip())


def analyse(rows, answer_column=None):
    """{'adapted','answer','prompt','id'} column names. Raises NeedsChoice or NoOriginals."""
    names = list(rows[0])
    adapted = _pick(names, ADAPTED)
    prompt = _pick(names, PROMPTS)
    rid = _pick(names, IDS)
    if rid and len({r[rid] for r in rows}) != len(rows):
        rid = None  # duplicate or missing ids cannot identify a row
    if not adapted:
        raise NoOriginals("no_adapted")
    own = [n for n in names if not n.lower().startswith(PLATFORM) and n not in (adapted, rid) and _filled(rows, n)]
    out = {"adapted": adapted, "prompt": prompt, "id": rid}
    if answer_column:
        if answer_column not in own:
            raise NoOriginals("bad_choice")
        return {**out, "answer": answer_column}
    likely = [n for n in own if n.lower().strip() in ANSWERS and n != prompt]
    if len(likely) == 1:
        return {**out, "answer": likely[0]}
    options = likely or [n for n in own if n != prompt]
    if not options:
        raise NoOriginals("no_answers")
    raise NeedsChoice([{"column": n, "samples": [s[:120] for s in dict.fromkeys(r[n] for r in rows if (r.get(n) or "").strip())][:3]}
                       for n in options])


def analyse_original(rows, answer_column=None):
    """Columns of a separate original file, which has no adapted column."""
    names = list(rows[0])
    prompt, rid = _pick(names, PROMPTS), _pick(names, IDS)
    if rid and len({r[rid] for r in rows}) != len(rows):
        rid = None
    if answer_column and answer_column in names:
        return {"prompt": prompt, "id": rid, "answer": answer_column}
    likely = [n for n in names if n.lower().strip() in ANSWERS and n != prompt and _filled(rows, n)]
    if len(likely) == 1:
        return {"prompt": prompt, "id": rid, "answer": likely[0]}
    options = likely or [n for n in names if n not in (prompt, rid) and _filled(rows, n)]
    if not options:
        raise NoOriginals("no_answers")
    raise NeedsChoice([{"column": n, "samples": [s[:120] for s in dict.fromkeys(r[n] for r in rows if (r.get(n) or "").strip())][:3]}
                       for n in options])


def _index(rows, col):
    seen = defaultdict(list)
    for r in rows:
        if (r.get(col) or "").strip():
            seen[r[col].strip()].append(r)
    return seen


def build_rows(rows, cols, original=None, original_cols=None):
    """Rows ready for checking, plus how many adapted rows could not be matched to an original."""
    out, unmatched = [], 0
    by_id = by_prompt = None
    if original:
        shared_id = cols["id"] and original_cols["id"] and cols["id"].lower() == original_cols["id"].lower()
        by_id = _index(original, original_cols["id"]) if shared_id else {}
        by_prompt = _index(original, original_cols["prompt"]) if cols["prompt"] and original_cols["prompt"] else {}
    for n, r in enumerate(rows, 1):
        answer = r.get(cols.get("answer")) if cols.get("answer") else None
        if original:
            hits = by_id.get((r.get(cols["id"]) or "").strip(), []) if cols["id"] else []
            hits = hits or by_prompt.get((r.get(cols["prompt"]) or "").strip(), [])
            answers = {h[original_cols["answer"]] for h in hits}
            if len(answers) == 1:
                answer = answers.pop()
            elif not cols.get("answer"):   # no match, or the same prompt has different answers
                unmatched += 1
                continue
        if not (answer or "").strip():
            unmatched += 1
            continue
        out.append({"n": n, "prompt": (r.get(cols["prompt"]) or "") if cols["prompt"] else "",
                    "original": answer, "adapted": r.get(cols["adapted"]) or "", "source": r})
    return out, unmatched


def missing_rows(rows, cols, original, ocols):
    """Rows of the original file that did not come back, and why as far as we can tell."""
    if not ocols["prompt"] or not cols["prompt"]:
        return None
    key = lambda r, p, a: ((r.get(p) or "").strip(), (r.get(a) or "").strip() if a else "")
    use_answer = cols.get("answer")
    before = Counter(key(r, ocols["prompt"], ocols["answer"] if use_answer else None) for r in original)
    after = Counter(key(r, cols["prompt"], use_answer) for r in rows)
    duplicate = sum(min(n - 1, n - after[k]) for k, n in before.items() if after[k] >= 1 and n > after[k])
    gone = sum(n for k, n in before.items() if not after[k])
    return {"original_rows": len(original), "returned_rows": len(rows), "exact_duplicate_removed": duplicate, "missing_no_duplicate_found": gone}
