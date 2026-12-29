import ast
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from app.checker import FALLBACK, CHANGED, KEPT, LOST, UNSURE, builtin_contract, check_row, coverage, extract, pattern_problem

CHECKER = Path(__file__).parent.parent / "app/checker"


def F(kind, typ="whole", value="", allowed=()):
    return {"name": kind, "plain_label": kind, "kind": kind, "extract": {"type": typ, "value": value}, "allowed_values": list(allowed)}


def state(field, old, new):
    return check_row({"protected": field if isinstance(field, list) else [field]}, old, new)["state"]


NUM, URL = F("number"), F("url")
LAB = F("label", allowed=["urgent", "not urgent", "normal", "spam", "not_spam"])
VERDICT = F("label", "line_prefix", "VERDICT:", ["CORRECT", "INCORRECT"])
VALUE = F("number", "line_prefix", "CORRECT_VALUE:")
JS = F("label", "json_key", "label", ["pos", "neg"])
LONG = " We are happy to help with anything else." * 30

CASES = [
    # numbers: same value, different look
    (NUM, "It costs 1,500 baht today", "It costs 1500 baht today.", KEPT),
    (NUM, "The rate is 1.50 per call", "The rate is 1.5 per call, always", KEPT),
    (NUM, "Take 25% off the price", "Take 25 % off the price now", KEPT),
    (NUM, "Take 25% off the price", "Take 25 percent off the price", KEPT),
    (NUM, "It costs $20 per month", "It costs USD 20... that is 20 dollars per month", KEPT),
    (NUM, "It costs $20 per month", "It costs 20 dollars per month", KEPT),
    (NUM, "It costs €1.234,56 in total", "It costs €1,234.56 in total", KEPT),
    (NUM, "It costs ₹1,00,000 in total", "It costs ₹100,000 in total", KEPT),
    (NUM, "Call 1441 for help now", "Call ๑๔๔๑ for help now", KEPT),
    (NUM, "Call 1441 for help now", "Call ١٤٤١ for help now", KEPT),
    (NUM, "Call 1441 for help now", "Call १४४१ for help now", KEPT),
    (NUM, "Call 1441 for help now", "Call ১৪৪১ for help now", KEPT),
    (NUM, "Call 1441 for help now", "Call １４４１ for help now", KEPT),
    (NUM, "Call 1441 for help now", "Call **1441** for help now", KEPT),
    (NUM, "They raised $1.5 million last year", "They raised $1,500,000 last year", KEPT),
    (NUM, "You have 30 days to return it", "You have a 30-day window to return it", KEPT),
    (NUM, "You have 30 days to return it", "You have 30 calendar days to return it", KEPT),
    (NUM, "You have 30 days to return it", "You have thirty days to return it", KEPT),
    (NUM, "You can renew it 2 times each year", "You can renew it twice each year", KEPT),
    (NUM, "You have 30 days to return it", "Steps:\n1. Open the page\n2. Return it within 30 days", KEPT),
    (NUM, "The low was -5 that night", "The low was −5 that night", KEPT),
    (NUM, "See Section 7 of the licence", "As Section 7 of the licence says, ask first", KEPT),
    (NUM, "42", "42.0", KEPT),
    # numbers: really different
    (NUM, "You have 30 days to return it", "You have 31 days to return it", CHANGED),
    (NUM, "You have 30 days to return it", "You have 30 months to return it", CHANGED),
    (NUM, "It costs $20 per month", "It costs €20 per month", CHANGED),
    (NUM, "It weighs 5 kg when full", "It weighs 5 g when full", CHANGED),
    (NUM, "The low was -5 that night", "The low was 5 that night", CHANGED),
    (NUM, "The low was 5 that night", "The low was -5 that night", CHANGED),
    (NUM, "The rate is 1.5 per call", "The rate is 15 per call", CHANGED),
    (NUM, "Use version 1.2.3 of the tool", "Use version 1.2.4 of the tool", CHANGED),
    (NUM, "Quote code AB12 at the desk", "Quote code AB13 at the desk", CHANGED),
    (NUM, "42", "43", CHANGED),
    (NUM, "Call 1441 for help now", "Call the hotline for help now", LOST),
    (NUM, "See Section 7 of the licence", "The licence explains this", LOST),
    (NUM, "Call 1441 for help now", "", LOST),
    (NUM, "Call 1441 for help now", None, LOST),
    # numbers: a person or judge should look
    (NUM, "You have 30 days to return it", "You have 30 business days to return it", UNSURE),
    (NUM, "You have 30 days to return it", "You have 30 days, or 45 days for members, to return it", UNSURE),
    (NUM, "It costs $20 per month", "It costs 20 per month", UNSURE),
    (NUM, "42", "It is 42, or maybe 43", UNSURE),
    (NUM, "Pay 50 now and 50 later please", "Pay 50 now and 60 later please", UNSURE),
    # links
    (URL, "Go to www.thaipoliceonline.go.th", "Go to [www.thaipoliceonline.go.th](https://www.thaipoliceonline.go.th)", KEPT),
    (URL, "Go to https://a.example.com/x/", "Go to a.example.com/x now", KEPT),
    (URL, "Go to http://a.example.com/x", "Go to https://A.Example.com/x.", KEPT),
    (URL, "Go to https://a.example.com/x", "Go to (https://a.example.com/x).", KEPT),
    (URL, "Go to https://a.example.com/x", "Go to **https://a.example.com/x**", KEPT),
    (URL, "Go to https://a.example.com/x", "Go to <https://a.example.com/x>", KEPT),
    (URL, "Go to https://a.example.com/x_(y)", "[here](https://a.example.com/x_(y))", KEPT),
    (URL, "Mail help@example.com today", "Email help@example.com.", KEPT),
    (URL, "Go to https://a.example.com/x", "Go to https://a.example.com/y", CHANGED),
    (URL, "Go to https://a.example.com/x", "Go to https://b.example.com/x", CHANGED),
    (URL, "Go to https://a.example.com/x?id=1", "Go to https://a.example.com/x?id=2", CHANGED),
    (URL, "Go to https://a.example.com/Abc", "Go to https://a.example.com/abc", CHANGED),
    (URL, "Go to https://a.example.com/x", "Go to the website", LOST),
    (URL, "https://a.example.com/x https://a.example.com/y", "https://a.example.com/x", LOST),
    # labels as the whole answer
    (LAB, "urgent", "Urgent", KEPT),
    (LAB, "urgent", "**urgent**", KEPT),
    (LAB, "urgent", "- urgent.", KEPT),
    (LAB, "urgent", "“urgent”", KEPT),
    (LAB, "not_spam", "Not spam", KEPT),
    (LAB, "urgent", "normal", CHANGED),
    (LAB, "urgent", "not urgent", CHANGED),
    (LAB, "not urgent", "urgent", CHANGED),
    (LAB, "spam", "not_spam", CHANGED),
    (LAB, "urgent", "This is not urgent.", CHANGED),
    (LAB, "urgent", "This isn't really urgent.", CHANGED),
    (LAB, "urgent", "Label: normal", CHANGED),
    (LAB, "urgent", "Label: urgent", UNSURE),
    (LAB, "urgent", "Thanks for writing. This looks urgent." + LONG, UNSURE),
    (LAB, "urgent", "Either urgent or normal", UNSURE),
    (LAB, "urgent", "Thanks for writing." + LONG, LOST),
    (LAB, "urgent", "insurgents", LOST),
    # labels in a fixed line
    (VERDICT, "VERDICT: CORRECT", "VERDICT: CORRECT\nREASON: fine", KEPT),
    (VERDICT, "VERDICT: CORRECT", "**Verdict:** Correct", KEPT),
    (VERDICT, "VERDICT: CORRECT", "## VERDICT\nCORRECT", KEPT),
    (VERDICT, "VERDICT: CORRECT", "- VERDICT: CORRECT - the sum matches", KEPT),
    (VERDICT, "VERDICT: CORRECT", "VERDICT：CORRECT", KEPT),
    (VERDICT, "VERDICT: CORRECT", "VERDICT: INCORRECT", CHANGED),
    (VERDICT, "VERDICT: INCORRECT", "VERDICT: CORRECT", CHANGED),
    (VERDICT, "VERDICT: CORRECT", "VERDICT: not correct", CHANGED),
    (VERDICT, "VERDICT: CORRECT", "The claim is correct, well done", UNSURE),
    (VERDICT, "VERDICT: CORRECT", "The sum matches the items", LOST),
    (VERDICT, "VERDICT: CORRECT", "VERDICT: CORRECT\nVERDICT: INCORRECT", UNSURE),
    (VALUE, "CORRECT_VALUE: $9,315.00", "**CORRECT_VALUE:** $9315", KEPT),
    (VALUE, "CORRECT_VALUE: $9,315.00", "CORRECT_VALUE: $9,316.00", CHANGED),
    (VALUE, "CORRECT_VALUE: $9,315.00", "VERDICT: CORRECT", LOST),
    (VALUE, "CORRECT_VALUE: $9,315.00", "CORRECT_VALUE: $9,315 or $9,400", UNSURE),
    (VALUE, "CORRECT_VALUE: N/A", "CORRECT_VALUE: n/a", KEPT),
    # JSON answers
    (JS, '{"label": "pos"}', '```json\n{"label": "POS", "why": "x"}\n```', KEPT),
    (JS, '{"label": "pos"}', '{"label": "neg"}', CHANGED),
    (JS, '{"label": "pos"}', '{"why": "good"}', LOST),
    # nothing for code to hold on to
    (NUM, "Be kind to people.", "Be kind to everyone.", UNSURE),
    (NUM, "Be kind to people.", "Be kind to people.", KEPT),
]


@pytest.mark.parametrize("field,old,new,want", CASES)
def test_cases(field, old, new, want):
    assert state(field, old, new) == want


FACT = builtin_contract(["Return it within 30 days at https://a.example.com/x."] * 3 + [f"text {i}" for i in range(40)])


@pytest.mark.parametrize("old,new,want", [
    ("You can return it within 30 days.", "You cannot return it within 30 days.", UNSURE),
    ("You can not return it within 30 days.", "You can return it within 30 days.", UNSURE),
    ("You can return it within 30 days.", "You can return it within 30 days. Do not worry about the box.", KEPT),
])
def test_added_or_removed_not(old, new, want):
    assert state(FACT["protected"], old, new) == want


def test_worst_field_decides():
    assert state([NUM, URL], "Pay 5 at https://a.example.com/x ok", "Pay 5 at https://a.example.com/z ok") == CHANGED


UNITS = ["days", "months", "kg", "%", "dollars", ""]
number = st.decimals(min_value=0, max_value=10**9, places=2).map(str) | st.integers(0, 10**9).map(str)


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=300))
def test_anything_equals_itself(text):
    if text.strip():
        for f in (NUM, URL, LAB, FACT["protected"][-1]):
            assert state(f, text, text) == KEPT


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=200), st.text(max_size=200))
def test_never_crashes(a, b):
    for f in (NUM, URL, LAB, VERDICT, VALUE, JS, FACT["protected"][-1]):
        assert state(f, a, b) in (KEPT, CHANGED, LOST, UNSURE)


@settings(max_examples=400, deadline=None)
@given(number, st.sampled_from(UNITS), st.data())
def test_changing_any_digit_is_never_kept(n, unit, data):
    i = data.draw(st.sampled_from([i for i, c in enumerate(n) if c.isdigit()]))
    d = data.draw(st.sampled_from([d for d in "0123456789" if d != n[i]]))
    m = n[:i] + d + n[i + 1:]
    text = "The limit for this plan is {} {} per person."
    for f, old, new in ((NUM, text.format(n, unit), text.format(m, unit)), (NUM, n, m),
                        (VALUE, f"CORRECT_VALUE: {n}", f"CORRECT_VALUE: {m}")):
        assert state(f, old, new) != KEPT


@settings(max_examples=400, deadline=None)
@given(st.decimals(min_value=0, max_value=10**9, places=2), st.sampled_from(["days", "kg", "%", ""]),
       st.sampled_from(["plain", "commas", "bold", "thai", "trim", "wide"]))
def test_formatting_is_always_kept(n, unit, style):
    s = f"{n:.2f}"
    new = {"plain": s, "commas": f"{n:,.2f}", "bold": f"**{s}**", "trim": s.rstrip("0").rstrip(".") or "0",
           "thai": s.translate({48 + i: 0x0E50 + i for i in range(10)}),
           "wide": s.translate({48 + i: 0xFF10 + i for i in range(10)})}[style]
    text = "The limit for this plan is {} {} per person."
    assert state(NUM, text.format(s, unit), "- " + text.format(new, unit)) == KEPT
    assert state(VALUE, f"CORRECT_VALUE: {s}", f"**Correct_Value:**  {new}") == KEPT


def test_checker_has_no_network_or_ai_imports():
    allowed = {"json", "re", "unicodedata", "decimal", "functools", "core"}
    for file in CHECKER.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
            assert {n.split(".")[0] for n in names} <= allowed, (file.name, names)
            assert not (isinstance(node, ast.Call) and getattr(node.func, "id", "") in {"eval", "exec", "__import__", "open"})
    assert allowed - {"core"} <= sys.stdlib_module_names


@pytest.mark.parametrize("p", ["(a+)+", "(?=x)", r"(a)\1", "a**", "(a|b)*", "[", "", "x" * 201, "é", "(a)(b)", r"\p{L}"])
def test_unsafe_patterns_refused(p):
    assert pattern_problem(p)


@pytest.mark.parametrize("p,text", [
    (r"Total: (\d+)", "Total: 12\nTotal: 14"), (r"^ID-(\w+)$", "ID-a1\nID-b2\nx ID-c3"), (r"\bcode [A-Z]{2}\d", "code AB1, code CD2"),
    (r"\s(\S+)$", "a b\nc d\n"), (r"[^\n]+", "é ก x\n\nz"), (r"(\d+) days?", "3 day 14 days"), (r"\w+", "naïve ๑๒ ok_1"),
])
def test_re_and_re2_agree(p, text):
    import re
    from app.security.regex import re2_finditer
    assert not pattern_problem(p)
    std = [m.group(m.re.groups) for m in re.finditer(p, text, re.ASCII | re.MULTILINE)]
    assert std == re2_finditer(p, text)


def test_builtin_contract_on_labels():
    c = builtin_contract(["spam", "ham"] * 50 + ["rare"])
    assert c["task_kind"] == "classification" and c["protected"][0]["allowed_values"] == ["ham", "rare", "spam"]


def test_builtin_contract_on_a_mixed_file():
    import json
    rows = [json.loads(l) for l in open(CHECKER.parents[2] / "bench/data/original.jsonl", encoding="utf-8")]
    c = builtin_contract([r["completion"] for r in rows])
    main = {f["name"]: f["kind"] for f in c["protected"] if not f.get("fallback")}
    assert main == {"answer": "label", "verdict": "label", "correct_value": "number"}
    by = {k: next(r["completion"] for r in rows if r["kind"] == k) for k in ("ticket", "invoice", "policy")}
    assert check_row(c, by["ticket"], "Sure! " + LONG)["state"] == LOST
    assert check_row(c, by["invoice"], by["invoice"].replace("REASON: The", "REASON: In short, the"))["state"] == KEPT
    assert check_row(c, by["policy"], by["policy"] + " Thanks.")["state"] == KEPT
    cov = coverage(c, [r["completion"] for r in rows])
    assert all(f["share"] == 1 for f in cov["fields"].values()) and len(cov["uncovered"]) == 100


def test_coverage_finds_bad_fields():
    cov = coverage({"protected": [VERDICT]}, ["VERDICT: CORRECT", "VERDICT: PERHAPS", "nothing here"])
    assert cov["fields"]["label"] == {"share": 0.5, "applies": 2, "failures": [1]} and cov["uncovered"] == [1, 2]
    assert extract(VERDICT, "VERDICTS are hard") == []


# Two gaps the first held-out score showed. These examples are new; none come from the held-out file.
@pytest.mark.parametrize("old, new, state", [
    ("The pool holds 40 swimmers.", "Up to 40 swimmers can use the pool.", "KEPT"),
    ("The pool holds 40 swimmers.", "Up to 40 spectators can use the pool.", "UNSURE"),
    ("Each class has 25 chairs.", "- Chairs in each class: 25", "KEPT"),
    ("Each class has 25 chairs.", "- Tables: 25 desks in each class", "UNSURE"),
    ("The garden is 30 m wide and children may enter.", "Width: 30 m. Children may not enter the garden.", "UNSURE"),
    ("The garden is 30 m wide and children may enter.", "Width: 30 m. Children may enter the garden. Do not hesitate to ask the garden staff.", "KEPT"),
    ("The garden is 30 m wide and children may enter.", "Width: 30 m. Children may enter the garden. Snacks are not sold here.", "KEPT"),
])
def test_changed_thing_and_added_not(old, new, state):
    assert check_row({"protected": FALLBACK}, old, new)["state"] == state


PROSE = [f"Sentence number {i} is about {w}, and it is long enough." for i, w in enumerate("cats dogs tea rain snow ink salt gold wood wool".split())]


@pytest.mark.parametrize("old,new", [
    ("He eats 4*3=12 eggs.", "He eats 4 × 3 = 12 eggs."), ("2*$20 = $40", "Two times $20 is 2 x $20 = $40"),
    ("24 / 3 = 8 bottles", "We get $24 \\div 3 = 8$ bottles."), ("24 - 14 = 10", "$$24 - 14 = 10$$"),
    ("It costs $30.", "The price is **\\$30**."), ("It costs $5 + tax, or $6.", "It is $5 + tax, or $6."),
])
def test_sums_as_people_and_models_write_them(old, new):
    """Real public maths rows showed this: '4*3' was read as 43, and '$24 \\div 3$' as 24 dollars."""
    assert check_row(builtin_contract([old, *PROSE]), old, new)["state"] == "KEPT"


def test_a_changed_sum_is_still_caught():
    for old, new in (("4*3=12", "4 × 3 = 13"), ("It costs $30.", "It costs $31."), ("It costs $30.", "It costs €30."), ("24 / 3 = 8", "$24 \\div 3 = 9$")):
        assert check_row(builtin_contract([old, *PROSE]), old, new)["state"] in ("CHANGED", "LOST")


def test_a_few_repeated_sentences_are_not_labels():
    """The third blind set showed this: three stock remarks were protected word for word."""
    remarks = ["Seen by the morning shift.", "The receipt is in the folder.", "We wrote to the seller."]
    rows = [f"DECISION: {('PAID', 'UNPAID')[i % 2]}\nTOTAL: ${i + 10}.00\nREMARK: {remarks[i % 3]}" for i in range(30)]
    contract = builtin_contract(rows)
    assert [f["name"] for f in contract["protected"] if not f.get("fallback")] == ["decision", "total"]
    assert check_row(contract, rows[0], "DECISION: PAID\nTOTAL: $10.00\nREMARK: The morning shift has seen this.")["state"] == "KEPT"
    assert check_row(contract, rows[0], "DECISION: UNPAID\nTOTAL: $10.00\nREMARK: Seen by the morning shift.")["state"] == "CHANGED"
