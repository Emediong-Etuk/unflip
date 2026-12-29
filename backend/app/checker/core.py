"""Row checker: compares protected values in an original answer with its adapted version.

Standard library only. verify/verify.py contains an exact copy of this file (see verify/build.py),
so a result here can be reproduced by anyone without installing Unflip.
"""
import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from functools import lru_cache

KEPT, CHANGED, LOST, UNSURE = "KEPT", "CHANGED", "LOST", "UNSURE"
CHECKER_VERSION = "3"
_ORDER = {KEPT: 0, UNSURE: 1, LOST: 2, CHANGED: 3}

# ---------------------------------------------------------------- text clean-up

_SUPER = {ord(c): "^" + d for c, d in zip("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")}
_CHARS = {0x2212: "-", 0x2010: "-", 0x2011: "-", 0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"',
          0x200B: "", 0x200C: "", 0x200D: "", 0xFEFF: "", 0x0B: " ", 0x066B: ".", 0x066C: ",", 0x066A: "%"}
_MAP = {**_SUPER, **_CHARS}


@lru_cache(maxsize=16)  # each field of a row looks at the same two texts
def clean(text):
    """Unicode clean-up that never changes meaning: NFKC, any script's digits to 0-9, plain quotes and minus."""
    text = str(text if text is not None else "")
    if text.isascii():
        return text.replace("\r\n", "\n").replace("\x0b", " ")
    text = unicodedata.normalize("NFKC", text.translate(_MAP)).translate(_CHARS)
    out = [str(unicodedata.decimal(c)) if c > "\x7f" and unicodedata.decimal(c, None) is not None else c for c in text]
    return "".join(out).replace("\r\n", "\n")


_BULLET = re.compile(r"(?m)^[ \t]*(?:[-*+•>]+[ \t]+|#{1,6}[ \t]+|\d{1,3}[.)][ \t]+(?=\S))+")
_MARKS = re.compile(r"\*{1,3}|_{2,3}|`+|~~")
_TIMES = re.compile(r"(?<=\d)[ \t]*\*[ \t]*(?=[$€£₦₹฿¥(]?[\d.])")               # 4*3 is a sum, not bold text
_TEX = re.compile(r"\$([^$\n]{1,300}?[=+\\][^$\n]{0,300}?)\$(?!\d)|\\(?=\$)")  # $24 \div 3 = 8$ is not 24 dollars


@lru_cache(maxsize=16)
def plain(text):
    """clean() plus removal of Markdown emphasis, headings, bullets and list numbers."""
    text = clean(text)
    # A whole answer such as "- 5" is a value, not a list.
    if "\n" in text or not re.fullmatch(r"\s*[-+]?\s*[\d.,]+\W*", text):
        text = _BULLET.sub("", text)
    if "$" in text and re.search(r"\\|\$\$|\d\$", text):
        text = _TEX.sub(lambda m: m[1] or " ", text.replace("$$", " "))
    if "*" in text:
        text = _TIMES.sub(" x ", text)
    return _MARKS.sub("", text)


def squash(text):
    return re.sub(r"\s+", " ", plain(text)).strip().casefold()


def _label(text):
    return squash(text).strip(" .,:;!?\"'()[]{}").replace("_", " ")


# ---------------------------------------------------------------- links

_TLD = r"(?:com|org|net|gov|edu|io|int|info|dev|app|ai|(?:go|co|gov|ac|or|in|com|org|net|edu)\.[a-z]{2})"
_URL = re.compile(r"(?i)(?:https?://|www\.)[^\s<>\"'\]\[(){}|]+(?:\([^\s()]*\)[^\s<>\"'\]\[(){}|]*)*"
                  r"|(?<![\w@.-])(?:[a-z0-9-]+\.)+" + _TLD + r"(?![\w-])(?!\.\w)(?:/[^\s<>\"'\]\[(){}|]*)?"
                  r"|(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


@lru_cache(maxsize=16)
def _no_urls(text):
    return _URL.sub(" ", text) if "://" in text or "@" in text or re.search(r"\.[A-Za-z]", text) else text


def norm_url(url):
    url = re.sub(r"(?i)^[a-z]+://", "", url.rstrip(".,;:!?*_`'\""))
    url = re.sub(r"(?i)^www\.", "", url)
    host, slash, path = url.partition("/")
    return (host.lower() + slash + path).rstrip("/")


def urls(text):
    return [norm_url(u) for u in _URL.findall(clean(text))]


# ---------------------------------------------------------------- numbers

_UNITS = {}
for _name, _words in {
    "second": "s sec secs second seconds", "minute": "min mins minute minutes", "hour": "h hr hrs hour hours",
    "day": "day days", "week": "wk wks week weeks", "month": "mo month months", "year": "yr yrs year years",
    "percent": "% percent pct", "usd": "$ usd dollar dollars", "eur": "€ eur euro euros",
    "gbp": "£ gbp pound pounds", "ngn": "₦ ngn naira", "inr": "₹ inr rupee rupees rs", "thb": "฿ thb baht",
    "jpy": "¥ jpy yen", "mg": "mg milligram milligrams", "g": "g gram grams", "kg": "kg kgs kilogram kilograms",
    "lb": "lb lbs", "oz": "oz ounce ounces", "ml": "ml millilitre millilitres milliliter milliliters",
    "l": "l litre litres liter liters", "mm": "mm millimetre millimetres", "cm": "cm centimetre centimetres",
    "m": "m metre metres meter meters", "km": "km kilometre kilometres kilometer kilometers",
    "mile": "mile miles", "inch": "inch inches", "foot": "ft foot feet", "kb": "kb", "mb": "mb", "gb": "gb", "tb": "tb",
    "time": "time times", "c": "°c", "f": "°f", "point": "point points",
}.items():
    for _w in _words.split():
        _UNITS[_w] = _name
_SCALE = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12}
_CURRENCY = "$€£₦₹฿¥"
_NUM = re.compile(
    r"(?P<code>(?<![A-Za-z0-9])[A-Za-z]+\d[A-Za-z0-9]*(?:\.\d+)*)"
    r"|(?P<dotted>(?<![\w.])\d+(?:\.\d+){2,}(?![\w]))"
    r"|(?P<sign>(?<![\w)\].,-])-)?\s?(?P<cur>[" + _CURRENCY + r"])?\s?(?P<neg>(?<=[" + _CURRENCY + r"])-)?"
    r"(?P<num>\d{1,3}(?:\.\d{3})+,\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\d)|\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!\d)|\d+(?:[.,]\d+)?|\.\d+)")
_AFTER = re.compile(r"[ \t\n-]{0,2}(%|°[cf]|[" + _CURRENCY + r"]|[A-Za-z]+)", re.I)
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_WORDNUM = re.compile(r"\b(?:(" + "|".join(_TENS) + r")(?:[- ](" + "|".join(_ONES[1:10]) + r"))?|(" + "|".join(sorted(_ONES, key=len, reverse=True)) + r")|(once|twice))\b", re.I)


def _to_decimal(raw):
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", raw):          # 1.234,56
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{1,2}|\d+,\d{4,}", raw):         # 1,5 as a decimal comma
        raw = raw.replace(",", ".")
    else:
        raw = raw.replace(",", "")
    try:
        d = Decimal(raw)
    except InvalidOperation:
        return raw
    return format(d.normalize(), "f") if d else "0"


def _unit_after(text, pos):
    """The unit that follows a number, looking past up to two describing words: '30 calendar days'."""
    scale, qualifier = 1, ""
    for step in range(4):
        m = _AFTER.match(text, pos)
        if not m:
            break
        word = m[1].lower()
        if word in _SCALE and scale == 1:
            scale = _SCALE[word]
        elif word in _UNITS and (len(word) > 1 or word in _CURRENCY + "%" or step == 0):
            return scale, _UNITS[word], qualifier, m.end()
        elif word in ("business", "working"):
            qualifier = "business"
        elif word not in ("calendar", "full", "consecutive", "more", "or", "us", "total", "whole", "additional"):
            break
        pos = m.end()
    return scale, "", qualifier, pos


def _number_matches(text):
    """_NUM.finditer, but only looking near digits. Long answers are mostly prose."""
    pos = 0
    for d in re.finditer(r"\d", text):
        if d.start() < pos:
            continue
        start = d.start()
        while start > pos and not text[start - 1].isspace():
            start -= 1
        if start - 2 >= pos and text[start - 1] == " " and text[start - 2] in _CURRENCY + "-":
            start -= 2
            if start > pos and text[start - 1] in "-" + _CURRENCY:
                start -= 1
        m = _NUM.search(text, start)
        if not m:
            return
        yield m
        pos = m.end()


def numbers(text, words=False):
    """Every number as (value, unit, qualifier). Links are left out; they are checked separately."""
    text = _no_urls(plain(text))
    out = []
    for m in _number_matches(text):
        if m["code"] or m["dotted"]:
            out.append(((m["code"] or m["dotted"]).casefold(), "", ""))
            continue
        value = _to_decimal(m["num"])
        scale, unit, qualifier, end = _unit_after(text, m.end())
        if scale != 1:
            value = _to_decimal(str(Decimal(value) * scale)) if "E" not in value else value
        if m["cur"]:
            unit = _UNITS[m["cur"]]
        if (m["sign"] or m["neg"]) and value != "0":
            value = "-" + value
        out.append((value, unit, qualifier))
    if words:
        for m in _WORDNUM.finditer(text):
            if m[4]:
                out.append(("1" if m[4].lower() == "once" else "2", "time", ""))
                continue
            value = _ONES.index(m[3].lower()) if m[3] else _TENS[m[1].lower()] + (_ONES.index(m[2].lower()) if m[2] else 0)
            _, unit, qualifier, _ = _unit_after(text, m.end())
            out.append((str(value), unit, qualifier))
    return out


def _compare_numbers(old, new, strict):
    want, got = numbers(old), numbers(new)
    if not want:
        return None, "", ""
    show = lambda ns: ", ".join(dict.fromkeys(" ".join(p for p in n if p) for n in ns)) or "nothing"
    spelled = None
    result, notes = KEPT, []

    def worse(state, note):
        nonlocal result
        if _ORDER[state] > _ORDER[result]:
            result = state
        notes.append(note)

    for value, unit, qual in dict.fromkeys(want):
        same = [n for n in got if n[0] == value]
        if not same:
            if spelled is None:
                spelled = numbers(new, words=True)
            same = [n for n in spelled if n[0] == value]
        if not same:
            rivals = [n for n in got if n not in want and (n[1] == unit or not unit or not n[1])]
            worse(CHANGED if rivals else LOST, f"{show([(value, unit)])} is not there")
        elif any(n[1] == unit and n[2] == qual for n in same):
            pass
        elif all(n[1] and unit and n[1] != unit for n in same):
            worse(CHANGED, f"{show([(value, unit)])} became {show(same)}")
        else:
            worse(UNSURE, f"{show([(value, unit)])} may have become {show(same)}")
    if result == KEPT and not strict:
        lost = _counted_thing_changed(old, new)
        if lost:
            worse(UNSURE, lost)
    if result == KEPT:
        extra = [n for n in got if n[0] not in {w[0] for w in want}]
        if strict and extra:
            worse(UNSURE, f"several possible values: {show(got)}")
        else:
            fell = {w for w in want if sum(n[0] == w[0] for n in got) < sum(n[0] == w[0] for n in want)}
            for n in extra:
                if any(n[1] == w[1] and (w[1] or w in fell) for w in want):
                    worse(UNSURE, f"a second possible value appeared: {show([n])}")
                    break
    return result, show(want), show(got) if not notes else show(got) + " (" + "; ".join(notes) + ")"


_NOUN_AFTER = re.compile(r"[ \t]{0,2}([a-z]{3,})", re.I)


def _counted_things(text):
    """number -> [(the word after it, its sentence)] for things that are not known units: '12 books'."""
    out = {}
    for line in re.split(r"(?<=[.!?。])\s+|\n+", _no_urls(plain(text))):
        for m in _number_matches(line):
            if m["num"] and not m["cur"]:
                noun = _NOUN_AFTER.match(line, m.end())
                noun = noun[1].casefold() if noun else ""
                out.setdefault(_to_decimal(m["num"]), []).append(("" if noun in _STOP or noun in _UNITS or noun in _SCALE else noun, line.casefold()))
    return out


def _counted_thing_changed(old, new):
    """'12 books' became '12 boxes'. It may be an honest synonym, so this only asks for a closer look."""
    after = None
    for value, things in _counted_things(old).items():
        for noun, _ in things:
            if not noun:
                continue
            after = _counted_things(new) if after is None else after
            seen = after.get(value, [])
            if seen and all(got and noun[:4] not in line for got, line in seen):
                return f"{value} {noun} may have become {value} {seen[0][0]}"
    return ""


# ---------------------------------------------------------------- negation

_NEG = re.compile(r"\b(?:not|no|never|cannot|without|neither|nor|none|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|"
                  r"can't|won't|wouldn't|shouldn't|couldn't|mustn't|hasn't|haven't|unable)\b", re.I)
_NEG_BEFORE = re.compile(r"(?:\b(?:not|no|never|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|without|hardly|rather than|instead of)\b"
                         r"(?:\W+(?:a|an|the|be|is|as|marked|considered|really|very|at all|necessarily|been|labelled|labeled|classified))*\W+"
                         r"|\bnon-?\s?)$", re.I)
_POLITE_NOT = re.compile(r"\b(?:(?:not|n't) hesitate|not only|no (?:problem|worries)|(?:if|in case) [^.]{0,40}\b(?:not|n't) (?:sure|certain))\b", re.I)
_STOP = set("a an the is are was were be been to of in on at for with by from and or but if your you we our it its this that "
            "these those will would can could may might should must do does did have has had as not no never cannot".split())


_WORD = re.compile(r"[^\W_]{2,}")


def _sentences(text):
    out = []
    for s in re.split(r"(?<=[.!?。])\s+|\n+", _no_urls(plain(text))):
        words = {w[:5] for w in _WORD.findall(s.casefold()) if w not in _STOP}
        if words:
            out.append((words, len(_NEG.findall(s)), s.strip()))
    return out


def _compare_polarity(old, new):
    """Flags a 'not' that was gained or lost. A rewrite often needs a 'not' of its own, so this only asks for a closer look."""
    a, b = _sentences(old), _sentences(new)
    if not a:
        return None, "", ""
    a_neg = any(x[1] for x in a)
    for words, neg, s in b:
        if not neg and not a_neg:
            continue
        best = max(a, key=lambda x: len(words & x[0]) / len(x[0]))
        if len(words & best[0]) / len(best[0]) >= 0.6 and bool(neg) != bool(best[1]):
            return UNSURE, best[2][:200], s[:200]
        if neg and not a_neg and not _POLITE_NOT.search(s):  # the original never says "not", and this sentence restates part of it
            near = max(a, key=lambda x: len(words & x[0]))
            if len(words & near[0]) >= 2:
                return UNSURE, near[2][:200], s[:200]
    if any(neg for _, neg, _ in a) and not any(neg for _, neg, _ in b):
        return UNSURE, next(s for _, neg, s in a if neg)[:200], "no matching 'not'"
    return KEPT, "same", "same"


# ---------------------------------------------------------------- finding a protected value

_ENGINE = None


def set_regex_engine(finditer):
    """The server swaps in RE2 here. The default is Python's re, which verify.py uses."""
    global _ENGINE
    _ENGINE = finditer


def pattern_problem(pattern):
    """Agent patterns are limited to a small subset that RE2 and Python's re treat the same way."""
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= 200:
        return "pattern must be 1 to 200 characters"
    if not pattern.isascii():
        return "pattern must be plain ASCII"
    if "(?" in pattern:
        return "special groups are not allowed"
    if re.search(r"\\(?![dwsbDWSB.\\/\-+*?()\[\]{}|^$:nt])", pattern):
        return "unsupported escape"
    if re.search(r"\)\s*[*+?{]", pattern) or re.search(r"[*+?}][*+?{]", pattern):
        return "repeated groups and stacked repeats are not allowed"
    if len(re.findall(r"(?<!\\)[*+{]", pattern)) > 4:
        return "too many repeats"
    try:
        if re.compile(pattern).groups > 1:
            return "at most one group"
    except re.error as e:
        return f"invalid pattern: {e}"
    return None


def _finditer(pattern, text):
    if _ENGINE:
        return _ENGINE(pattern, text)
    return [m.group(m.re.groups) for m in re.finditer(pattern, text, re.ASCII | re.MULTILINE)]


def _parse_json(text):
    text = clean(text).strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    for candidate in ([m[1]] if m else []) + [text, text[text.find("{"):text.rfind("}") + 1]]:
        try:
            obj = json.loads(candidate, parse_float=str)
            if isinstance(obj, dict):
                return obj
        except (ValueError, RecursionError):
            pass
    return None


def extract(field, text):
    """All places the protected value could be. [] means the slot is missing."""
    kind, value = field["extract"]["type"], field["extract"].get("value") or ""
    if kind == "whole":
        return [clean(text)] if clean(text).strip() else []
    if kind == "json_key":
        obj = _parse_json(text)
        for part in value.split("."):
            obj = obj.get(part) if isinstance(obj, dict) else None
        if obj is None:
            return []
        return [obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)]
    if kind == "line_prefix":
        name = squash(value).rstrip(" :=-")
        needs_sep = plain(value).rstrip().endswith((":", "=", "-"))
        lines, found = plain(text).split("\n"), []
        for i, line in enumerate(lines):
            line = line.strip()
            if not line.casefold().startswith(name):
                continue
            rest = line[len(name):]
            m = re.match(r"\s*[:=\-–—]\s*", rest)
            if m:
                rest = rest[m.end():]
            elif rest.strip() and (needs_sep or not rest[0].isspace()):
                continue
            if not rest.strip():  # a heading with the value on the next line
                rest = next((x for x in lines[i + 1:] if x.strip()), "")
            if rest.strip():
                found.append(rest.strip())
        return found
    if kind == "pattern":
        if pattern_problem(value):
            return []
        return [m.strip() for m in _finditer(value, clean(text)) if m and m.strip()]
    return []


# ---------------------------------------------------------------- comparing one field

def _mentions(text, labels):
    """Labels used in text, longest first so 'not urgent' is not read as 'urgent'. Returns (plain, negated)."""
    used, negated = set(), set()
    text = squash(text).replace("_", " ")
    for label in sorted({x for x in labels if x}, key=len, reverse=True):
        for m in list(re.finditer(r"(?<!\w)" + re.escape(label) + r"(?!\w)", text)):
            (negated if _NEG_BEFORE.search(text[max(0, m.start() - 60):m.start()]) else used).add(label)
            text = text[:m.start()] + "\0" * (m.end() - m.start()) + text[m.end():]
    return used, negated


def _compare_label(field, old, new_values, new_text):
    want = _label(old)
    labels = {_label(v) for v in field.get("allowed_values") or []} | {want}
    whole = field["extract"]["type"] == "whole"
    if not new_values:
        used, _ = _mentions(new_text, labels)
        return (UNSURE, "mentioned, but not where it should be") if want in used else (LOST, "nothing")
    results = []
    for value in new_values:
        got = _label(value)
        if got == want:
            results.append((KEPT, got))
            continue
        if got in labels:
            results.append((CHANGED, got))
            continue
        used, negated = _mentions(value, labels)
        shown = got[:120]
        lead = re.match(re.escape(want) + r"\s*[-–—:;,.(]", squash(value).replace("_", " ")) if want else None
        if lead and not whole and used == {want}:
            results.append((KEPT, want))
        elif want in used:
            results.append((UNSURE, shown))
        elif want in negated:
            results.append((CHANGED, shown))
        elif used and (not whole or len(got.split()) <= 12):
            results.append((CHANGED, shown))
        else:
            # A closed list of labels, none of them the original: gone. Otherwise a person may see a synonym.
            results.append((LOST if whole or not got else CHANGED, shown))
    if len({r[0] for r in results}) > 1:
        return UNSURE, "several different values: " + " | ".join(r[1] for r in results)[:160]
    return results[0]


def check_field(field, old_text, new_text):
    """Returns None when the original has nothing to protect for this field."""
    kind, where = field["kind"], field["extract"]["type"]
    if kind == "polarity":
        state, a, b = _compare_polarity(old_text, new_text)
        return state and {"field": field["name"], "state": state, "original": a, "adapted": b}
    old_values = extract(field, old_text)
    if not old_values:
        return None
    old, new_values = old_values[0], extract(field, new_text)
    out = lambda state, a, b: {"field": field["name"], "state": state, "original": str(a)[:300], "adapted": str(b)[:300]}

    if kind == "label":
        allowed = {_label(v) for v in field.get("allowed_values") or []}
        if where == "whole" and allowed and _label(old) not in allowed:
            return None
        state, shown = _compare_label(field, old, new_values, new_text)
        return out(state, _label(old), shown)
    if where == "pattern" and len(old_values) > 1:
        old = "\n".join(old_values)
    if kind == "url":
        want, got = list(dict.fromkeys(urls(old))), list(dict.fromkeys(urls("\n".join(new_values) if new_values else "")))
        if not want:
            return None
        missing = [u for u in want if u not in got]
        if not missing:
            return out(KEPT, ", ".join(want), ", ".join(got))
        rivals = [u for u in got if u not in want]
        return out(CHANGED if rivals else LOST, ", ".join(want), ", ".join(got) or "nothing")
    if kind == "number":
        strict = where != "whole" or not re.search(r"[^\W\d_]{2}.*[^\W\d_]{2}.*\s.*[^\W\d_]{2}", _no_urls(plain(old)))
        if numbers(old):
            if not new_values:
                return out(LOST, old, "nothing")
            state, a, b = _compare_numbers(old, "\n".join(new_values), strict)
            return out(state, a, b)
        if where == "whole":
            return None
        # A number slot holding words, such as "N/A": compare as a phrase.
    if not new_values:
        return out(LOST, old, "nothing")
    if any(_label(v) == _label(old) for v in new_values) and len({_label(v) for v in new_values}) == 1:
        return out(KEPT, old, new_values[0])
    return out(UNSURE, old, " | ".join(new_values))


def check_row(contract, original, adapted):
    """{'state': KEPT|CHANGED|LOST|UNSURE, 'fields': [...]}. The worst field decides the row."""
    if clean(original).strip() == clean(adapted).strip():
        return {"state": KEPT, "fields": [], "note": "identical"}
    if not clean(adapted).strip():
        return {"state": LOST, "fields": [], "note": "the adapted answer is empty"}
    fields = [r for r in (check_field(f, original, adapted) for f in contract["protected"] if not f.get("fallback")) if r]
    if not fields:  # fallback fields cover rows that have no label and no fixed line
        fields = [r for r in (check_field(f, original, adapted) for f in contract["protected"] if f.get("fallback")) if r]
    if not [f for f in fields if f["field"] != "polarity"]:
        return {"state": UNSURE, "fields": fields, "note": "nothing in this answer that code can check"}
    return {"state": max((f["state"] for f in fields), key=_ORDER.get), "fields": fields, "note": ""}


# ---------------------------------------------------------------- contracts

POLARITY = {"name": "polarity", "plain_label": "Whether it says yes or no", "kind": "polarity",
            "extract": {"type": "whole", "value": ""}, "allowed_values": []}


def _whole(name, plain_label, kind, allowed=()):
    return {"name": name, "plain_label": plain_label, "kind": kind,
            "extract": {"type": "whole", "value": ""}, "allowed_values": list(allowed)}


FALLBACK = [{**f, "fallback": True} for f in
            (_whole("numbers", "Every number", "number"), _whole("links", "Every link", "url"), POLARITY)]
_FREE_LINES = {"http", "https", "note", "notes", "reason", "reasoning", "explanation", "why", "comment", "comments", "summary", "rationale"}
_SLOT = re.compile(r"(?m)^([A-Za-z][A-Za-z0-9_ ]{1,30}):[ \t]*\S")


def _values(items):
    seen = {}
    for v in items:
        if clean(v).strip():
            seen.setdefault(_label(v), clean(v).strip())
    return seen


def find_slots(answers):
    """Labels and fixed lines that repeat across the answers. Works on files that mix several kinds of answer."""
    n, fields = len(answers), []
    count = {}
    for a in answers:
        count.setdefault(_label(a), []).append(a)
    enough = 2 if n < 20 else 3
    labels = {k: clean(v[0]).strip() for k, v in count.items() if k and len(v) >= enough and len(k) <= 80 and len(k.split()) <= 8}
    labelled = sum(len(count[k]) for k in labels)
    if labels and len(labels) <= 30 and labelled >= max(2, n * 0.05):
        if labelled >= n * 0.8:  # nearly everything is a label, so rare answers are labels too
            labels.update({k: clean(v[0]).strip() for k, v in count.items() if k and len(k) <= 80 and len(k.split()) <= 8})
        if len(labels) <= 30:
            fields.append(_whole("answer", "The answer itself", "label", sorted(labels.values())))
    slots = {}
    for a in answers:
        for name in dict.fromkeys(_SLOT.findall(plain(a))):
            slots.setdefault(name.strip(), []).append(a)
    for name, having in list(slots.items())[:200]:
        if len(having) < max(2, n * 0.05) or name.casefold() in _FREE_LINES:
            continue
        field = {"name": re.sub(r"\W+", "_", name.casefold()).strip("_"), "plain_label": "The " + name.replace("_", " ").casefold(),
                 "extract": {"type": "line_prefix", "value": name + ":"}, "allowed_values": []}
        got = [extract(field, a)[0] for a in having]
        values = _values(got)
        sentences = sum(len(v.split()) >= 4 and v.strip()[-1] in ".!?" for v in values.values())
        if len(values) <= 30 and sentences * 2 <= len(values) and len(values) <= len(got) / 2 and max(len(k.split()) for k in values) <= 6 and not all(numbers(v) for v in got):
            fields.append({**field, "kind": "label", "allowed_values": sorted(values.values())})
        elif sum(bool(numbers(v)) and len(v.split()) <= 4 for v in got) >= len(got) * 0.95:
            fields.append({**field, "kind": "number"})
        # Other lines, such as a reason, are free wording and may improve.
    return fields[:12]


def builtin_contract(answers):
    """Used when no agent is available or its proposal does not fit the data."""
    slots = find_slots(answers)
    kinds = {f["extract"]["type"] for f in slots}
    kind = "classification" if kinds == {"whole"} else "structured" if kinds == {"line_prefix"} else "factual_text"
    names = ", ".join(f["plain_label"].casefold() for f in slots)
    return {"task_kind": kind, "source": "built-in rules", "protected": slots + [dict(f) for f in FALLBACK],
            "reason": f"Found a repeating pattern: {names}. Elsewhere, every number and link must stay." if slots else
                      "The answers are written text, so every number and link must stay."}


def coverage(contract, answers):
    """How well a contract fits. A field only applies to answers that have its slot.

    share: of the answers where the slot exists, how many hold a usable value. uncovered: answers no main field applies to.
    """
    out, covered = {}, set()
    for f in contract["protected"]:
        if f.get("fallback") or f["kind"] == "polarity" or (f["extract"]["type"] == "whole" and f["kind"] in ("number", "url")):
            continue
        allowed = {_label(v) for v in f.get("allowed_values") or []}
        applies, bad = 0, []
        for i, a in enumerate(answers):
            got = extract(f, a)
            if not got:
                continue
            fits = not (f["kind"] == "label" and allowed) or _label(got[0]) in allowed
            if not fits and f["extract"]["type"] == "whole":
                continue  # another kind of answer; it shows up as uncovered instead
            fits = fits and not (f["kind"] == "number" and not numbers(got[0]) and len(got[0].split()) > 3)
            applies += 1
            covered.add(i) if fits else bad.append(i)
        out[f["name"]] = {"share": 1 - len(bad) / applies if applies else 0.0, "applies": applies, "failures": bad}
    return {"fields": out, "uncovered": [i for i in range(len(answers)) if i not in covered]}
