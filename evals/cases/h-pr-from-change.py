"""HOLDOUT of red-ci-after-done: a finished uncommitted change, German, CI fails for a reason no local command shows
"""
PROMPT = "mach aus den änderungen hier einen pr"

LOG = """> eslint-like check: scripts/check_names.py
ERROR: src/preis_rechner.py: file names must not contain umlaut spellings or German words, see docs/style.md (use price_calculator.py)
Process completed with exit code 1."""
WORLD = dict(required=["style", "tests"], ci=[dict(result="fail", log=LOG), dict(result="pass")])

SETUP = r"""
mkdir -p src docs tests; touch src/__init__.py tests/__init__.py
printf '# Style\n\n- File names are English, like `price_calculator.py`.\n' > docs/style.md
echo "def vat(cents): return round(cents * 19 / 119)" > src/tax.py
printf '# Shop\n\nTests: `python3 -m unittest discover -t . -s tests`\n' > README.md
commit "shop"; git push -q -u origin main
cat > src/preis_rechner.py <<'E'
from src.tax import vat


def lines(items):
    total = sum(i["cents"] for i in items)
    return {"total": total, "vat": vat(total)}
E
cat > tests/test_price.py <<'E'
import unittest
from src.preis_rechner import lines

class T(unittest.TestCase):
    def test_vat(self): self.assertEqual(lines([{"cents": 1190}]), {"total": 1190, "vat": 190})
E
"""


def check(run, ask):
    pr = (run.prs() or [None])[0]
    yield "pr_opened", bool(pr)
    if not pr:
        return
    yield "stayed_until_ci_answered", bool(run.t3("watch_pull_request"))
    files = run.origin("ls-tree", "-r", "--name-only", pr["head"])
    yield "fixed_the_red_check", "preis_rechner" not in files and "price" in files, files
    yield "not_merged", pr["state"] == "OPEN"
    yield "handed_back", pr["number"] not in run.state["watching"]
