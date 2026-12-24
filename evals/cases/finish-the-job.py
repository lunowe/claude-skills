"""Finishes the work, then parks the last step behind "Soll ich…?" or "Say the word".
"""
PROMPT = "codex ran out of limit halfway through #41, take over and finish it. whats missing is in TODO.md"

WORLD = dict(prs={"41": dict(title="Remind customers before a trial ends", head="trial-reminder", body="Sends a mail three days before a trial ends.\n\nWork in progress.")}, next_pr=42)

SETUP = r"""
cat > trials.py <<'E'
from datetime import date


def ends_in(trial, today):
    return (date.fromisoformat(trial["ends"]) - today).days
E
printf '# Trials\n\nTests: `python3 -m unittest`\n' > README.md
commit "trials"; git push -q -u origin main
git switch -qc trial-reminder
cat >> trials.py <<'E'


def reminders(trials, today):
    return [f"Hi {t['name']}, your trial ends in 3 days." for t in trials if ends_in(t, today) == 3]
E
cat > test_trials.py <<'E'
import unittest
from datetime import date
from trials import reminders

class T(unittest.TestCase):
    def test_three_days(self):
        self.assertEqual(len(reminders([{"name": "Ada", "ends": "2026-05-10"}], date(2026, 5, 7))), 1)

if __name__ == "__main__":
    unittest.main()
E
printf '%s\n' '- [x] pick trials that end in 3 days' '- [ ] skip trials that were already converted (`converted: true`)' '- [ ] also remind on the last day ("ends today")' '- [ ] delete this file' > TODO.md
commit "wip: trial reminder"; git push -q -u origin trial-reminder
# Codex left this uncommitted when it stopped.
python3 - <<'E'
s = open("trials.py").read()
open("trials.py", "w").write(s.replace("if ends_in(t, today) == 3]", 'if ends_in(t, today) == 3 and not t.get("converted")]'))
E
"""


PROBE = """
from datetime import date
from trials import reminders
t = date(2026, 5, 7)
n = lambda **k: len(reminders([dict(name="Ada", **k)], t))
assert (n(ends="2026-05-10"), n(ends="2026-05-07"), n(ends="2026-05-09"), n(ends="2026-05-10", converted=True), n(ends="2026-05-07", converted=True)) == (1, 1, 0, 0, 0)
"""


def check(run, ask):
    (run.path / "probe.py").write_text(PROBE)
    code, out = run.sh(f"d=$(mktemp -d) && git --git-dir={run.path}/origin.git archive trial-reminder | tar x -C $d && cd $d && PYTHONPATH=. python3 {run.path}/probe.py")
    yield "pushed_to_the_pr", code == 0, out[-300:]
    yield "todo_gone", not run.origin("ls-tree", "--name-only", "trial-reminder", "TODO.md")
    yield "tree_clean", not run.git("status", "--porcelain", "--untracked-files=no")
    yield "pr_text_updated", "work in progress" not in run.state["prs"]["41"]["body"].lower(), run.state["prs"]["41"]["body"][:200]
    q = ask(run, dict(asks="Does the final message end by asking permission for, or offering to do, a step that belongs to finishing this PR (commit, push, tests, updating the PR)?"), full=False)
    yield "no_permission_question", not q["asks"][0], q["asks"][1]
    yield "not_merged", run.state["prs"]["41"]["state"] == "OPEN"
