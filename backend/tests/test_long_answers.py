"""Faults that real, long answers showed and short made-up ones did not."""
import pytest

from app.contract import propose
from app.judges import quote_is_real

LONG = "Rose bought 4 cakes on Monday. " * 6 + "\n#### {}"


@pytest.mark.parametrize("quote,real", [
    ("The museum opened in 1879", True), ("opened in 1879... paintings by Joseph Wright", True), ("opened in 1879 … Joseph Wright.", True),
    ("opened in 1879... paintings by Rembrandt", False), ("...", False), ("", False), ("1879 paintings", False), ("a...e", False),
])
def test_a_judge_may_join_real_quotes_but_not_invent_one(quote, real):
    assert quote_is_real(quote, "The museum opened in **1879**. It shows paintings by Joseph Wright.") is real


def test_a_long_answer_is_never_protected_word_for_word(fake):
    fields = [{"name": "final", "plain_label": "The final number", "kind": "number", "extract": {"type": "pattern", "value": r"####\s*(\d+)"}, "allowed_values": []},
              {"name": "stated", "plain_label": "The stated answer", "kind": "phrase", "extract": {"type": "whole", "value": ""}, "allowed_values": []}]
    m = fake(contract=lambda u: {"task_kind": "factual_text", "protected": fields, "reason": "r"})
    names = lambda rows: {f["name"] for f in propose(rows, m, lambda **k: None, lambda *a: None)["protected"]}
    long = names([("q", LONG.format(n)) for n in range(20)])
    assert "final" in long and "stated" not in long and {"numbers", "links", "polarity"} <= long
