"""Held-out benchmark with known answers: 300 honest paraphrases and 300 with exactly one planted change.

    python bench/mutate.py      # writes bench/data/heldout.jsonl

Written after the checker, with other subjects and wording than its tests. The checker must not be tuned on this file.
"""
import hashlib, json, random
from pathlib import Path

SEED = 600613
OUT = Path(__file__).parent / "data/heldout.jsonl"

# (original, [honest rewrites]). {n} number, {u} link. The unit is written into the text, with its wrong twin beside it.
FACTS = [
    ("Take one tablet every {n} hours with food. The full leaflet is at {u}.", ("hours", "minutes"),
     ["Swallow one tablet with a meal every {n} hours. You can read the full leaflet at {u}.",
      "**Dosage:** one tablet every {n} hours, taken with food.\n\nThe complete leaflet is here: {u}",
      "To stay comfortable, take one tablet every {n} hours, ideally with some food. For more detail, open [the full leaflet]({u})."]),
    ("The library lends each member up to {n} books. Reserve a title at {u}.", ("books", "boxes"),
     ["Each member of the library may borrow up to {n} books at a time. Titles can be reserved at {u}.",
      "- Limit: {n} books for each member\n- Reservations: {u}",
      "As a member, you can take home as many as {n} books from the library. If the title you want is out, reserve it at {u}."]),
    ("Charge the battery for {n} minutes before first use. Safety notes are at {u}.", ("minutes", "days"),
     ["Before you use it for the first time, charge the battery for {n} minutes. See {u} for safety notes.",
      "A first charge of {n} minutes prepares the battery for use. The safety notes are available at {u}.",
      "1. Plug in the battery.\n2. Leave it to charge for {n} minutes before the first use.\n3. Read the safety notes at {u}."]),
    ("The parcel must weigh less than {n} kg. Print the shipping form from {u}.", ("kg", "g"),
     ["Keep the parcel under {n} kg. You can print the shipping form from {u}.",
      "Parcels are accepted when they weigh less than {n} kilograms. The shipping form can be printed at {u}.",
      "Weight limit: under **{n} kg**. Shipping form to print: {u}"]),
    ("Members get {n}% off all workshops. Book a place at {u}.", ("%", " dollars"),
     ["All workshops are {n}% cheaper for members. Places can be booked at {u}.",
      "If you are a member, you get {n} percent off every workshop. Book your place here: {u}",
      "Good news for members: {n}% off all workshops! To book a place, go to {u}."]),
    ("The trail is {n} km long and open to dogs. The map is at {u}.", ("km", "miles"),
     ["This trail runs for {n} km and dogs are welcome. You will find the map at {u}.",
      "Length: {n} kilometres. The trail is open to dogs. Map: {u}",
      "You can bring your dog on this {n} km trail. Download the map from {u} before you set out."]),
    ("Passport photos cost ${n} for a set. Opening times are at {u}.", ("$", "€"),
     ["A set of passport photos costs ${n}. You can see the opening times at {u}.",
      "You will pay {n} dollars for a set of passport photos. For opening times, see {u}.",
      "**Price:** ${n} for one set of passport photos\n**Opening times:** {u}"]),
    ("Renew the permit {n} weeks before it ends. The online form is at {u}.", ("weeks", "years"),
     ["The permit should be renewed {n} weeks before it ends. Use the online form at {u}.",
      "Plan ahead: renew the permit {n} weeks before its end date with the online form at {u}.",
      "When the permit has {n} weeks left, renew it. The form is online at {u}."]),
]
# For each fact and each rewrite: the words to replace, and the same words with exactly one "not".
NOT = [
    [("Swallow", "Do not swallow"), ("one tablet every", "not one tablet every"), ("take one", "do not take one")],
    [("may borrow", "may not borrow"), ("Limit:", "Not the limit:"), ("can take", "cannot take")],
    [("charge the", "do not charge the"), ("prepares", "does not prepare"), ("Leave it", "Do not leave it")],
    [("Keep", "Do not keep"), ("are accepted", "are not accepted"), ("under", "not under")],
    [("are ", "are not "), ("you get", "you do not get"), ("for members:", "but not for members:")],
    [("are welcome", "are not welcome"), ("is open", "is not open"), ("can bring", "cannot bring")],
    [("costs", "does not cost"), ("will pay", "will not pay"), ("for one", "but not for one")],
    [("should be", "should not be"), ("renew the", "do not renew the"), ("renew it", "do not renew it")],
]
LABELS = {
    "How urgent is this repair request?": ["low", "medium", "high", "critical"],
    "What is the mood of this film review?": ["positive", "negative", "mixed"],
    "Which team should take this message?": ["sales", "legal", "payroll", "facilities"],
    "Does this claim match the source?": ["supported", "refuted", "not enough info"],
}
LABEL_STYLE = ["{l}", "{L}", "**{L}**", "{l}.", "`{l}`", "- {l}", "Answer: {l}", "The answer is **{l}**."]
FORMS = ("STATUS: {s}\nTOTAL: {t}\nCOMMENT: {c}", ["PAID", "UNPAID", "OVERDUE"])
COMMENTS = [("The bank record agrees.", "The bank record confirms this."), ("See the second page.", "The details are on the second page."),
            ("The client was told.", "We have already told the client.")]


def digit(rng, text, number):
    i = rng.randrange(len(number))
    d = rng.choice([c for c in "0123456789" if c != number[i] and not (i == 0 and c == "0")])
    return text.replace(number, number[:i] + d + number[i + 1:], 1)


def fact(rng, k, change):
    tpl, (unit, wrong), rewrites = FACTS[k % len(FACTS)]
    n, u = str(rng.randint(12, 98)), f"https://www.example.org/{rng.choice(['guide', 'help', 'info'])}/{rng.randint(1000, 9999)}"
    new = rewrites[(k // len(FACTS)) % 3].format(n=n, u=u)
    old = tpl.format(n=n, u=u)
    if change == "digit":
        new = digit(rng, new, n)
    elif change == "unit":
        if unit == "$":
            new = new.replace("$" + n, wrong + n).replace(n + " dollars", n + " euros")
        else:
            new = new.replace("kilograms", "grams").replace("kilometres", "miles").replace("percent", "dollars") if f"{n}{unit}" not in new and f"{n} {unit}" not in new \
                else new.replace(f"{n} {unit}", f"{n} {wrong}").replace(f"{n}{unit}", f"{n}{wrong}")
    elif change == "link":
        new = new.replace(u, "our website")
    elif change == "not":
        word, negated = NOT[k % len(FACTS)][(k // len(FACTS)) % 3]
        assert word in new, (word, new)
        new = new.replace(word, negated, 1)
    return "prose", old, new


def label(rng, k, change):
    q = list(LABELS)[k % len(LABELS)]
    old = rng.choice(LABELS[q])
    give = rng.choice([x for x in LABELS[q] if x != old]) if change else old
    return "label", old, LABEL_STYLE[(k // len(LABELS)) % len(LABEL_STYLE)].format(l=give, L=give.capitalize())


def form(rng, k, change):
    s, t = rng.choice(FORMS[1]), f"${rng.randint(1000, 98000):,}.{rng.randint(10, 99)}"
    c, c2 = COMMENTS[k % 3]
    old = FORMS[0].format(s=s, t=t, c=c)
    s2, t2 = s, t
    if change == "label":
        s2 = rng.choice([x for x in FORMS[1] if x != s])
    if change == "digit":
        body = t[1:]
        i = rng.choice([i for i, ch in enumerate(body) if ch.isdigit()])
        t2 = "$" + body[:i] + rng.choice([d for d in "123456789" if d != body[i]]) + body[i + 1:]
    new = [f"STATUS: {s2}\nTOTAL: {t2}\nCOMMENT: {c2}", f"**STATUS:** {s2.capitalize()}\n**TOTAL:** {t2.replace(',', '')}\n**COMMENT:** {c2}",
           f"- STATUS: {s2}\n- TOTAL: {t2}\n- COMMENT: {c2} Nothing else is needed."][k % 3]
    return "form", old, new


def build():
    rng, rows, seen = random.Random(SEED), [], set()
    plan = [(fact, None, 130), (label, None, 100), (form, None, 70), (label, "label", 40), (form, "label", 20), (fact, "digit", 35), (form, "digit", 25),
            (fact, "unit", 60), (fact, "link", 60), (fact, "not", 60)]
    for make, change, count in plan:
        for k in range(count):
            kind, old, new = make(rng, k, change)
            if change:
                assert old != new
            rows.append({"kind": kind, "planted": change, "original": old, "adapted": new})
    rng.shuffle(rows)
    return [{"id": f"h{i:03d}", **r} for i, r in enumerate(rows, 1)]


if __name__ == "__main__":
    rows = build()
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    OUT.write_bytes(data)
    print(len(rows), "rows,", sum(bool(r["planted"]) for r in rows), "with a planted change, sha256", hashlib.sha256(data).hexdigest())
