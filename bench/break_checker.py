"""Break the checker on purpose, one way at a time, in temporary copies. Every break must turn the tests red."""
import json, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).parent.parent / "backend"
BREAKS = {
    "ignore the last digit of every number": ('return format(d.normalize(), "f") if d else "0"', 'return format(d.normalize(), "f")[:-1] if d else "0"'),
    "ignore units": ("if any(n[1] == unit and n[2] == qual for n in same):", "if same:"),
    "ignore minus signs": ('value = "-" + value', "pass"),
    "ignore 'not' before a label": ("(negated if _NEG_BEFORE.search(text[max(0, m.start() - 60):m.start()]) else used).add(label)", "used.add(label)"),
    "ignore added 'not' in sentences": ("bool(neg) != bool(best[1])", "False"),
    "treat any missing link as kept": ("missing = [u for u in want if u not in got]", "missing = []"),
    "count a mentioned label as kept": ("results.append((UNSURE, shown))", "results.append((KEPT, shown))"),
    "let the best field decide": ("max((f[\"state\"] for f in fields)", "min((f[\"state\"] for f in fields)"),
}


def attempt(item):
    name, (old, new) = item
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(BACKEND, Path(d) / "b", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".hypothesis"))
        core = Path(d) / "b/app/checker/core.py"
        src = core.read_text(encoding="utf-8")
        assert src.count(old) == 1, f"cannot find the code to break: {name}"
        core.write_text(src.replace(old, new), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_checker.py", "-n", "0", "-p", "no:cacheprovider"],
                           cwd=Path(d) / "b", capture_output=True, text=True)
        return {"break": name, "caught": r.returncode == 1, "result": r.stdout.strip().splitlines()[-1]}


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        out = list(pool.map(attempt, BREAKS.items()))
    print(json.dumps(out, indent=2))
    sys.exit(not all(r["caught"] for r in out))
