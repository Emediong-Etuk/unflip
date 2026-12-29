"""The second held-out set: same method as mutate.py, all new subjects, labels, formats and ways to say "not".

    python bench/mutate2.py      # writes bench/data/heldout2.jsonl

Why it exists: the first score showed two gaps in the checker. After fixing them the first set was no longer unseen.
This file was written and committed after the fix and before its first score.
"""
import hashlib, json, re
from pathlib import Path

import mutate as m

m.SEED = 271828
m.OUT = Path(__file__).parent / "data/heldout2.jsonl"
m.FACTS = [
    ("The ferry carries {n} cars on each crossing. Buy tickets at {u}.", ("cars", "goats"),
     ["On each crossing, the ferry has room for {n} cars. Tickets are on sale at {u}.",
      "**Capacity:** {n} cars for every crossing\n\n**Tickets:** {u}",
      "Planning a trip? The ferry takes {n} cars each time it crosses. You can buy tickets online at {u}."]),
    ("Bake the loaf for {n} minutes and let it cool. The recipe is at {u}.", ("minutes", "hours"),
     ["The loaf needs {n} minutes in the oven, and then time to cool. Find the recipe at {u}.",
      "1. Bake for {n} minutes.\n2. Let the loaf cool.\n\nFull recipe: {u}",
      "After {n} minutes of baking, take the loaf out and leave it to cool. The whole recipe can be read at {u}."]),
    ("Tenants pay a deposit of £{n} before moving in. The rules are at {u}.", ("£", "$"),
     ["Before they move in, tenants pay a £{n} deposit. You can read the rules at {u}.",
      "- Deposit: £{n}\n- When: before moving in\n- Rules: {u}",
      "A deposit of {n} pounds is due from tenants before the move. See {u} for the rules."]),
    ("The gym opens {n} hours a week and showers are free. The timetable is at {u}.", ("hours", "minutes"),
     ["Open for {n} hours each week, the gym also offers free showers. Its timetable is at {u}.",
      "The gym is open {n} hours a week. Showers cost nothing. Check the timetable: {u}",
      "Every week the gym opens for {n} hours, and you can use the showers for free. The timetable is posted at {u}."]),
    ("Store the vaccine for up to {n} days in the fridge. Read the storage guide at {u}.", ("days", "weeks"),
     ["The vaccine can stay in the fridge for up to {n} days. The storage guide is at {u}.",
      "Fridge storage: up to {n} days for the vaccine. Storage guide: {u}",
      "You may keep the vaccine in a fridge for as long as {n} days. More advice is in the storage guide at {u}."]),
    ("The course has {n} lessons and ends with an exam. Enrol at {u}.", ("lessons", "teachers"),
     ["There are {n} lessons in the course, followed by an exam at the end. You can enrol at {u}.",
      "**Length:** {n} lessons\n**At the end:** an exam\n**Enrol:** {u}",
      "You will work through {n} lessons and then sit an exam to finish the course. Enrolment is open at {u}."]),
    ("The lift holds {n} kg, including luggage. Report a fault at {u}.", ("kg", "lb"),
     ["Including luggage, the lift can hold {n} kg. Faults can be reported at {u}.",
      "Maximum load of the lift: {n} kg with luggage included. To report a fault, go to {u}.",
      "The lift is safe for {n} kilograms, and that counts your luggage. If you see a fault, report it at {u}."]),
    ("Students get {n}% off the monthly pass. Apply at {u}.", ("%", " euros"),
     ["The monthly pass is {n}% cheaper for students. Send your application at {u}.",
      "Student discount: {n}% off the monthly pass. Apply here: {u}",
      "Are you a student? Then you save {n} percent on the monthly pass. Applications are accepted at {u}."]),
]
m.NOT = [
    [("has room", "has no room"), ("**Capacity:**", "**Never the capacity:**"), ("takes", "never takes")],
    [("needs", "does not need"), ("Bake for", "Never bake for"), ("leave it", "never leave it")],
    [("tenants pay", "tenants do not pay"), ("- Deposit:", "- No deposit:"), ("is due", "isn't due")],
    [("offers", "does not offer"), ("is open", "isn't open"), ("can use", "can't use")],
    [("can stay", "cannot stay"), ("up to", "not up to"), ("may keep", "must never keep")],
    [("There are", "There aren't"), ("an exam", "no exam"), ("will work", "won't work")],
    [("can hold", "can't hold"), ("Maximum load", "Not the maximum load"), ("is safe", "is not safe")],
    [("is ", "is not "), ("Student discount:", "No student discount:"), ("you save", "you don't save")],
]
m.LABELS = {
    "What kind of plant is described?": ["tree", "shrub", "grass", "fern"],
    "Should this comment be shown?": ["allow", "review", "block"],
    "How did the match end for the home side?": ["won", "lost", "draw"],
    "Is this expense covered?": ["covered", "partly covered", "excluded"],
}
m.LABEL_STYLE = ["{l}", "{L}", "Result: {l}", "**{l}**", "\"{l}\"", "This one is {l}.", "Final answer: **{L}**", "{L}!"]
m.FORMS = ("OUTCOME: {s}\nAMOUNT: {t}\nNOTE: {c}", ["APPROVED", "DECLINED", "ESCALATED"])
m.COMMENTS = [("Checked by the night team.", "The night team checked this."), ("The invoice is attached.", "You will find the invoice attached."),
              ("We called the shop.", "A call was made to the shop.")]


def fact(rng, k, change, _old=m.fact):
    kind, old, new = _old(rng, k, change)
    if change == "unit" and m.FACTS[k % len(m.FACTS)][1][0] == "£":  # the first script only knew "$"
        new = new.replace("£", "$").replace(" pounds", " dollars")
    return kind, old, new


def form(rng, k, change, _old=m.form):
    s, t = rng.choice(m.FORMS[1]), f"${rng.randint(1000, 98000):,}.{rng.randint(10, 99)}"
    c, c2 = m.COMMENTS[k % 3]
    old, s2, t2 = m.FORMS[0].format(s=s, t=t, c=c), s, t
    if change == "label":
        s2 = rng.choice([x for x in m.FORMS[1] if x != s])
    if change == "digit":
        i = rng.choice([i for i, ch in enumerate(t) if ch.isdigit()])
        t2 = t[:i] + rng.choice([d for d in "123456789" if d != t[i]]) + t[i + 1:]
    new = [f"OUTCOME: {s2.lower()}\nAMOUNT: {t2}\nNOTE: {c2}", f"### OUTCOME: {s2}\n### AMOUNT: USD {t2[1:]}\n### NOTE: {c2}",
           f"Here is the record.\n\nOUTCOME: {s2}\nAMOUNT: {t2}\nNOTE: {c2}"][k % 3]
    return "form", old, new


m.form, m.fact = form, fact
if __name__ == "__main__":
    rows = m.build()
    # A planted row must differ from every honest rewrite of its facts, or nothing was planted.
    honest = {re.sub(r"\d+", "#", t.format(n="1", u="https://www.example.org/x/1")) for f in m.FACTS for t in f[2]}
    for r in rows:
        if r["planted"] in ("unit", "not", "link"):
            assert re.sub(r"\d+", "#", re.sub(r"example\.org/\w+/", "example.org/x/", r["adapted"])) not in honest, r
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    m.OUT.write_bytes(data)
    print(len(rows), "rows,", sum(bool(r["planted"]) for r in rows), "with a planted change, sha256", hashlib.sha256(data).hexdigest())
