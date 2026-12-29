import hashlib
import sys

# Who may settle each final state, and what the clean answer must then be.
FINAL_STATES = ("KEPT", "REPAIRED", "ORIGINAL_RESTORED", "ACCEPTED_BY_USER", "NEEDS_YOU")


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _rows(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                key = row["unflip_row"]
                if key in out:
                    raise ValueError(f"{path}: row {key} appears twice")
                out[key] = row
    return out


def verify(original_path, adapted_path, clean_path, report_path):
    """Returns (problems, counts, judged, person, waiting)."""
    with open(report_path, encoding="utf-8") as f:
        report = json.load(f)
    problems, counts, judged, person, waiting = [], {}, [], [], []
    for name, path in (("original", original_path), ("adapted", adapted_path), ("clean", clean_path)):
        if _sha(path) != report["files"][name]["sha256"]:
            problems.append(f"{name} file: its hash does not match the report, so it was edited after the report was made")
    original, adapted, final = _rows(original_path), _rows(adapted_path), _rows(clean_path)
    listed = {r["row"]: r for r in report["rows"]}
    if len(listed) != len(report["rows"]):
        problems.append("report: a row is listed twice")
    for name, rows in (("original", original), ("adapted", adapted), ("clean", final)):
        if set(rows) != set(listed):
            problems.append(f"{name} file: its rows are not the rows in the report")
    contract = report["contract"]
    for field in contract["protected"]:
        if field["extract"]["type"] == "pattern" and pattern_problem(field["extract"]["value"]):
            problems.append(f"contract: unsafe pattern for {field['name']}")
            contract = {**contract, "protected": []}
    for key in sorted(set(listed) & set(original) & set(adapted) & set(final)):
        row, o, a, c = listed[key], original[key]["answer"], adapted[key]["answer"], final[key][report["clean_column"]]
        bad = lambda why: problems.append(f"row {key}: {why}")
        first = check_row(contract, o, a)["state"]
        if first != row["code_result"]:
            bad(f"the report says code found {row['code_result']}, but checking again gives {first}")
        state, by = row["state"], row["decided_by"]
        counts[state] = counts.get(state, 0) + 1
        if state == "KEPT":
            if c != a:
                bad("marked as kept, but the clean answer is not the adapted answer")
            if by == "code" and first != "KEPT":
                bad("marked as kept by code, but code does not agree")
            elif by == "judges":
                judged.append(key)
                if first != "UNSURE":
                    bad("judges may only settle rows that code could not")
            elif by != "code":
                bad(f"'{by}' may not mark a row as kept")
        elif state == "REPAIRED":
            if check_row(contract, o, c)["state"] != "KEPT":
                bad("marked as repaired, but a protected value is still different")
        elif state == "ORIGINAL_RESTORED":
            if c != o:
                bad("marked as restored, but the clean answer is not the original")
            if by == "person":
                person.append(key)
        elif state == "ACCEPTED_BY_USER":
            person.append(key)
            if by != "person":
                bad("only a person may accept a changed answer")
            if c != a:
                bad("accepted by a person, but the clean answer is not the adapted answer")
        elif state == "NEEDS_YOU":
            waiting.append(key)
            if c != o:
                bad("still waiting for a decision, so the clean file should hold the original answer")
        else:
            bad(f"unknown state {state}")
    if counts != {k: v for k, v in report["counts"].items() if v}:
        problems.append("report: the totals do not match its rows")
    return problems, counts, judged, person, waiting


def main(argv):
    if len(argv) != 5:
        print("Usage: python verify.py original.jsonl adapted.jsonl clean.jsonl report.json")
        return 2
    try:
        problems, counts, judged, person, waiting = verify(*argv[1:])
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"FAIL\nCould not read the files: {type(e).__name__}: {e}")
        return 1
    print(f"Rows checked: {sum(counts.values())}   " + "   ".join(f"{k}: {counts[k]}" for k in FINAL_STATES if k in counts))
    show = lambda keys: ", ".join(map(str, keys[:20])) + (f" and {len(keys) - 20} more" if len(keys) > 20 else "")
    if judged:
        print(f"Decided by two AI judges, which code cannot re-derive: {len(judged)} (rows {show(judged)})")
    if person:
        print(f"Decided by a person, which code cannot re-derive: {len(person)} (rows {show(person)})")
    if waiting:
        print(f"Still waiting for a decision; the original answer is in the clean file: {len(waiting)} (rows {show(waiting)})")
    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        print("\n".join("  " + p for p in problems[:50]))
        return 1
    print("\nPASS: every code-decided result was reproduced.")
    print("This shows the answers were preserved. It does not show the original answers were right.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
