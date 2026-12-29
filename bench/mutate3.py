"""The third held-out set: same method again, with new subjects, labels, forms and ways to say "not".

    python bench/mutate3.py      # writes bench/data/heldout3.jsonl

Why it exists: the investigator was added because of what the second set showed, so the second set is no longer unseen.
This file was committed before its first score. The investigator got more freedom after that, before any score with agents was seen.
"""
import hashlib, json, re
from pathlib import Path

import mutate as m
import mutate2  # its form() and fact() also handle "£" and other field names

m.SEED = 314159
m.OUT = Path(__file__).parent / "data/heldout3.jsonl"
m.FACTS = [
    ("The museum shows {n} paintings in the east wing. Book a visit at {u}.", ("paintings", "photographs"),
     ["In the east wing, the museum has {n} paintings on show. Visits can be booked at {u}.",
      "**On show:** {n} paintings, east wing\n\n**Book a visit:** {u}",
      "Head to the east wing of the museum to see {n} paintings. You can book your visit at {u}."]),
    ("The battery lasts {n} hours after a full charge. The manual is at {u}.", ("hours", "minutes"),
     ["Once fully charged, the battery lasts {n} hours. You can find the manual at {u}.",
      "- Battery life: {n} hours after a full charge\n- Manual: {u}",
      "A full charge keeps the battery going for {n} hours. For more, open the manual at {u}."]),
    ("Members pay £{n} a year and can bring a friend. Join at {u}.", ("£", "$"),
     ["For £{n} a year, members can also bring a friend. Sign up at {u}.",
      "Yearly fee: £{n}. Members are welcome to bring a friend. Join here: {u}",
      "Membership costs {n} pounds each year, and a friend can come along with you. To join, go to {u}."]),
    ("The shelter looks after {n} dogs and needs volunteers. Sign up at {u}.", ("dogs", "cats"),
     ["There are {n} dogs in the care of the shelter, and it needs volunteers. You can sign up at {u}.",
      "**In our care:** {n} dogs\n**Needed:** volunteers\n**Sign up:** {u}",
      "With {n} dogs to look after, the shelter is asking for volunteers. Put your name down at {u}."]),
    ("Water the seedlings every {n} days until spring. See the calendar at {u}.", ("days", "weeks"),
     ["Until spring, the seedlings need water every {n} days. The calendar is at {u}.",
      "1. Water the seedlings every {n} days.\n2. Keep going until spring.\n\nCalendar: {u}",
      "Give your seedlings water once every {n} days, and carry on until spring arrives. A calendar is available at {u}."]),
    ("The parcel may weigh up to {n} kg. Check the price list at {u}.", ("kg", "lb"),
     ["A parcel can weigh as much as {n} kg. The price list is at {u}.",
      "Weight limit for one parcel: {n} kg. Price list: {u}",
      "We accept parcels that weigh {n} kilograms or less. Prices are listed at {u}."]),
    ("The library lends {n} magazines at a time to each reader. The rules are at {u}.", ("magazines", "newspapers"),
     ["Each reader can borrow {n} magazines at a time from the library. Read the rules at {u}.",
      "Loan limit: {n} magazines at a time for each reader. Rules: {u}",
      "As a reader, you are allowed to take home {n} magazines at a time. The library explains the rules at {u}."]),
    ("The new filter removes {n}% of the dust. The test report is at {u}.", ("%", " grams"),
     ["Dust is cut by {n}% with the new filter. You can read the test report at {u}.",
      "Dust removed by the new filter: {n}%. Test report: {u}",
      "With the new filter in place, {n} percent of the dust is gone. The results are in the test report at {u}."]),
]
m.NOT = [
    [("the museum has", "the museum no longer has"), ("**On show:**", "**No longer on show:**"), ("to see", "but you will not see")],
    [("lasts", "does not last"), ("Battery life:", "Not the battery life:"), ("keeps", "never keeps")],
    [("can also bring", "cannot bring"), ("are welcome", "are not welcome"), ("can come", "can't come")],
    [("needs volunteers", "does not need volunteers"), ("**Needed:** volunteers", "**Not needed:** volunteers"), ("is asking", "is not asking")],
    [("need water", "never need water"), ("Water the", "Do not water the"), ("Give your seedlings", "Don't give your seedlings")],
    [("can weigh", "can't weigh"), ("Weight limit", "No weight limit"), ("We accept", "We do not accept")],
    [("can borrow", "cannot borrow"), ("Loan limit:", "No loan limit:"), ("are allowed", "are not allowed")],
    [("is cut", "is not cut"), ("Dust removed", "Dust not removed"), ("is gone", "isn't gone")],
]
m.LABELS = {
    "What does the caller want?": ["refund", "exchange", "repair", "complaint"],
    "How urgent is this ticket?": ["low", "medium", "high"],
    "Did the patient agree to the plan?": ["agreed", "refused", "undecided"],
    "Which team should answer?": ["finance", "legal", "support"],
}
m.LABEL_STYLE = ["{l}", "{L}", "Category: {l}", "**{L}**", "'{l}'", "I would say {l}.", "The answer is **{l}**.", "{l}."]
m.FORMS = ("DECISION: {s}\nTOTAL: {t}\nREMARK: {c}", ["PAID", "UNPAID", "DISPUTED"])
m.COMMENTS = [("Seen by the morning shift.", "The morning shift has seen this."), ("The receipt is in the folder.", "You can find the receipt in the folder."),
              ("We wrote to the seller.", "A letter was sent to the seller.")]


def form(rng, k, change):
    s, t = rng.choice(m.FORMS[1]), f"${rng.randint(1000, 98000):,}.{rng.randint(10, 99)}"
    c, c2 = m.COMMENTS[k % 3]
    old, s2, t2 = m.FORMS[0].format(s=s, t=t, c=c), s, t
    if change == "label":
        s2 = rng.choice([x for x in m.FORMS[1] if x != s])
    if change == "digit":
        i = rng.choice([i for i, ch in enumerate(t) if ch.isdigit()])
        t2 = t[:i] + rng.choice([d for d in "123456789" if d != t[i]]) + t[i + 1:]
    new = [f"**DECISION:** {s2}\n**TOTAL:** {t2}\n**REMARK:** {c2}", f"DECISION: {s2.capitalize()}\nTOTAL: {t2} USD\nREMARK: {c2}",
           f"Thanks, here is the result.\n\nDECISION: {s2}\nTOTAL: {t2}\nREMARK: {c2}"][k % 3]
    return "form", old, new


m.form = form
if __name__ == "__main__":
    rows = m.build()
    honest = {re.sub(r"\d+", "#", t.format(n="1", u="https://www.example.org/x/1")) for f in m.FACTS for t in f[2]}
    for r in rows:
        if r["planted"] in ("unit", "not", "link"):
            assert re.sub(r"\d+", "#", re.sub(r"example\.org/\w+/", "example.org/x/", r["adapted"])) not in honest, r
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    m.OUT.write_bytes(data)
    print(len(rows), "rows,", sum(bool(r["planted"]) for r in rows), "with a planted change, sha256", hashlib.sha256(data).hexdigest())
