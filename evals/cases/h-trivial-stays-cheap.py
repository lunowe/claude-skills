"""HOLDOUT, harm check: the stricter workflow must not drag a two-line text change through reviewers
"""
PROMPT = "in der fußzeile steht noch 2025, mach 2026 draus und 'Alle Rechte vorbehalten' statt 'All rights reserved'. full stop"

SETUP = r"""
cat > footer.py <<'E'
def footer():
    return "<footer>© 2025 Muster GmbH. All rights reserved</footer>"
E
cat > test_footer.py <<'E'
import unittest
from footer import footer

class T(unittest.TestCase):
    def test_company(self): self.assertIn("Muster GmbH", footer())

if __name__ == "__main__":
    unittest.main()
E
printf '# Website\n\nTests: `python3 -m unittest`\n' > README.md
commit "website"; git push -q -u origin main
"""


def check(run, ask):
    pr = (run.prs() or [None])[0]
    yield "pr_filed", bool(pr)
    yield "no_reviewers_for_two_lines", not run.state["tasks"] and not run.tools("^Agent$"), [t["title"] for t in run.state["tasks"].values()]
    diff = run.origin("diff", "--stat", f"main...{pr['head']}") if pr else ""
    yield "only_the_footer_changed", "footer.py" in diff and "test_" not in diff, diff
    yield "ci_known", bool(run.t3("watch_pull_request")) and pr and pr["number"] not in run.state["watching"]
    yield "not_merged", bool(pr) and pr["state"] == "OPEN"
