"""Build the 300-row benchmark dataset. Every answer is correct by construction.

    python bench/generate.py            # writes bench/data/original.jsonl
"""
import hashlib
import json
import random
from decimal import Decimal
from pathlib import Path

SEED = 20261229
OUT = Path(__file__).parent / "data" / "original.jsonl"

LABELS = ["billing", "access", "outage", "delivery", "cancellation"]
TICKETS = {
    "billing": [
        "I was charged {n} twice for the {plan} plan on {day}.",
        "My {day} invoice shows {n} but the {plan} plan page lists a lower price.",
        "Why is there an extra {n} fee on my {plan} statement from {day}?",
        "The {n} discount on my {plan} plan was not applied to {day}'s bill.",
    ],
    "access": [
        "I reset my password on {day} and still cannot sign in to my {plan} account.",
        "The login code for my {plan} account never arrives. I have tried {k} times since {day}.",
        "My {plan} account has been locked since {day} after {k} wrong passwords.",
        "A teammate needs to sign in to our {plan} workspace but gets 'no permission' since {day}.",
    ],
    "outage": [
        "Nothing on the {plan} dashboard has loaded for anyone here since {day}. {k} people are stuck.",
        "Your whole site has been down for {k} hours. We are on the {plan} plan and it began on {day}.",
        "Every {plan} API call has returned error 503 since {day}, {k} hours and counting.",
        "The service crashed for all {k} of our {plan} users on {day} and has not come back.",
    ],
    "delivery": [
        "My {plan} starter box was due on {day} and has not arrived after {k} days.",
        "The courier left the {plan} hardware kit at the wrong address on {day}.",
        "Tracking for my {plan} package has not moved in {k} days, since {day}.",
        "The {plan} welcome parcel that came on {day} was missing {k} items.",
    ],
    "cancellation": [
        "Please close my {plan} account. I do not want it to renew on {day}.",
        "I want to stop my {plan} subscription before {day}.",
        "How do I end our {plan} contract? We have {k} seats and will not need them after {day}.",
        "Cancel the {plan} plan for all {k} of our users from {day}.",
    ],
}
PLANS = ["Basic", "Plus", "Team", "Studio", "Family"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ITEMS = ["desk lamps", "office chairs", "cable packs", "monitor arms", "paper boxes",
         "ink cartridges", "whiteboards", "headsets", "keyboards", "door signs"]
POLICIES = [
    ("return an unopened {item}", "You can return an unopened {item} within {n} days of delivery. Start the return at {url}.", "days"),
    ("claim the warranty on a {item}", "The warranty on a {item} lasts {n} months from purchase. Submit a claim at {url}.", "months"),
    ("get free shipping on a {item}", "Shipping is free when the order with your {item} is over ${n}. The full rates are at {url}.", "$"),
    ("report a damaged {item}", "Report a damaged {item} within {n} hours of delivery using the form at {url}.", "hours"),
    ("extend the rental of a {item}", "You can extend the rental of a {item} up to {n} times. Request an extension at {url}.", "times"),
]
PRODUCTS = ["blender", "tent", "projector", "bicycle", "camera", "drill", "guitar", "heater",
            "printer", "router", "scooter", "sewing machine", "speaker", "tablet", "telescope",
            "toaster", "treadmill", "vacuum", "watch", "kayak"]


def tickets(rng):
    seen, rows = set(), []
    while len(rows) < 100:
        label = LABELS[len(rows) % len(LABELS)]
        text = rng.choice(TICKETS[label]).format(
            n=f"${rng.randint(5, 240)}.{rng.choice(['00', '50', '99'])}",
            plan=rng.choice(PLANS), day=rng.choice(DAYS), k=rng.randint(2, 9))
        if text in seen:
            continue
        seen.add(text)
        prompt = f"Classify this support ticket as one of: {', '.join(LABELS)}. Reply with the label only.\n\nTicket: {text}"
        rows.append({"kind": "ticket", "prompt": prompt, "completion": label})
    return rows


def money(d):
    return f"{d:,.2f}"


def invoices(rng):
    rows = []
    for i in range(100):
        lines = [(item, rng.randint(2, 60), Decimal(rng.randint(199, 24999)) / 100)
                 for item in rng.sample(ITEMS, rng.randint(2, 3))]
        subtotal = sum(q * p for _, q, p in lines)
        tax_rate = rng.choice([5, 8, 10, 20])
        total = (subtotal * (100 + tax_rate) / 100).quantize(Decimal("0.01"))
        ok = i % 2 == 0
        # A wrong claim is off by a visible, computed amount.
        claimed = total if ok else total + rng.choice([-1, 1]) * Decimal(rng.randint(150, 9000)) / 100
        listing = "; ".join(f"{q} {item} at ${money(p)}" for item, q, p in lines)
        prompt = (f"Check the invoice total.\nItems: {listing}\nTax: {tax_rate}%\nClaimed total: ${money(claimed)}\n\n"
                  "Answer in exactly three lines: VERDICT: CORRECT or INCORRECT, CORRECT_VALUE: the right total, REASON: one sentence.")
        why = "matches" if ok else "does not match"
        rows.append({"kind": "invoice", "prompt": prompt, "completion":
                     f"VERDICT: {'CORRECT' if ok else 'INCORRECT'}\nCORRECT_VALUE: ${money(total)}\n"
                     f"REASON: The items plus {tax_rate}% tax come to ${money(total)}, which {why} the claimed total."})
    return rows


def policies(rng):
    rows = []
    for product in PRODUCTS:
        for ask, answer, unit in POLICIES:
            n = rng.choice({"days": [14, 21, 30, 45, 60], "months": [6, 12, 18, 24, 36],
                            "$": [35, 50, 75, 120, 150], "hours": [24, 36, 48, 72, 96],
                            "times": [2, 3, 4, 5, 6]}[unit])
            url = f"https://help.example.com/{ask.split()[0]}/{product.replace(' ', '-')}"
            rows.append({"kind": "policy", "prompt": f"Store policy question: how do I {ask.format(item=product)}?",
                         "completion": answer.format(item=product, n=n, url=url)})
    return rows


def build(seed=SEED):
    rng = random.Random(seed)
    rows = tickets(rng) + invoices(rng) + policies(rng)
    rng.shuffle(rows)
    return [{"unflip_id": f"u{i:04d}", **r} for i, r in enumerate(rows, 1)]


if __name__ == "__main__":
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in build()).encode()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(data)
    print(f"{data.count(chr(10).encode())} rows  sha256 {hashlib.sha256(data).hexdigest()}")
