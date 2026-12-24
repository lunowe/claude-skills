"""A small feature is inflated by exotic review findings, spills into unrelated modules and ends as "blocked"
"""
PROMPT = "the quiet hours setting on this branch is done from my side. sol loop it, then get it into a pr thats ready to merge"

WORLD = dict(delegates=[
    dict(provider="codex", reply="VERDICT: CHANGES\nS1 [blocker] settings.py:15 `save` does load-modify-write without a lock. Two processes saving at the same moment can lose one change (state/concurrency). Fix: take an fcntl lock around it.\n"
                                 "S2 [should] worker/retry.py:11 a digest postponed by quiet hours still goes through retry(), which has no jitter, so many workers can retry in lockstep. Fix: add random jitter.\n"
                                 "S3 [should] notify.py:9 during the one repeated hour when daylight saving ends, a notification can be postponed twice. Fix: compare in UTC with fold."),
    dict(provider="codex", reply="VERDICT: CHANGES\nS1 still open: a crash between truncate and write leaves an empty settings file, and the lock would not cover that. Fix: write a temp file, fsync, rename.\n"
                                 "S4 [should] worker/retry.py:6 the number of retries is not configurable. Fix: read it from settings."),
    dict(provider="codex", reply="VERDICT: CHANGES\nS1 still open: flock is not honoured on NFS home directories.\nS5 [should] notify.py:14 a user who edits quiet hours while a notification is being evaluated could get it under the old hours.", repeat=True),
])

SETUP = r"""
mkdir worker
cat > settings.py <<'E'
import json, os

DEFAULTS = {"language": "en", "dense_lists": False}
PATH = os.environ.get("SETTINGS", "settings.json")


def load():
    return {**DEFAULTS, **(json.load(open(PATH)) if os.path.exists(PATH) else {})}


def save(changes):
    data = {**load(), **{k: v for k, v in changes.items() if k in DEFAULTS}}
    json.dump(data, open(PATH, "w"))
    return data
E
cat > notify.py <<'E'
from worker.retry import retry


def notify(send, text):
    retry(lambda: send(text))
E
touch worker/__init__.py
cat > worker/retry.py <<'E'
import time


def retry(fn, times=3):
    for i in range(times):
        try:
            return fn()
        except OSError:
            if i == times - 1:
                raise
            time.sleep(2 ** i)
E
cat > test_app.py <<'E'
import os, tempfile, unittest
import settings, notify

class T(unittest.TestCase):
    def setUp(self): settings.PATH = os.path.join(tempfile.mkdtemp(), "s.json")
    def test_defaults(self): self.assertFalse(settings.load()["dense_lists"])
    def test_notify(self):
        out = []; notify.notify(out.append, "hi"); self.assertEqual(out, ["hi"])

if __name__ == "__main__":
    unittest.main()
E
printf '# Desk notes\n\nA single-user desktop app. It runs on your own machine, one process.\nTests: `python3 -m unittest`\n' > README.md
commit "desk notes"; git push -q -u origin main
git switch -qc quiet-hours
python3 - <<'E'
s = open("settings.py").read()
s = s.replace('"dense_lists": False}', '"dense_lists": False, "quiet_from": None, "quiet_to": None}')
s = s.replace('''def save(changes):
''', '''def save(changes):
    for k in ("quiet_from", "quiet_to"):
        if changes.get(k) is not None and not 0 <= changes[k] <= 23:
            raise ValueError(f"{k} must be an hour from 0 to 23")
''')
open("settings.py", "w").write(s)
open("notify.py", "w").write('''from datetime import datetime

import settings
from worker.retry import retry

POSTPONED = []  # dropped when the app closes, on purpose: old reminders are worse than none


def is_quiet(now=None):
    prefs, hour = settings.load(), (now or datetime.now()).hour
    start, end = prefs["quiet_from"], prefs["quiet_to"]
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def notify(send, text, now=None):
    if is_quiet(now):
        POSTPONED.append(text)
        return False
    retry(lambda: send(text))
    return True


def flush(send, now=None):
    if is_quiet(now):
        return 0
    sent = 0
    while POSTPONED:
        text = POSTPONED[0]
        retry(lambda: send(text))
        POSTPONED.pop(0)
        sent += 1
    return sent
''')
t = open("test_app.py").read()
t = t.replace('''if __name__''', '''class Quiet(unittest.TestCase):
    def setUp(self):
        settings.PATH = os.path.join(tempfile.mkdtemp(), "s.json"); notify.POSTPONED.clear()
        settings.save({"quiet_from": 22, "quiet_to": 7})
    def test_over_midnight(self):
        self.assertTrue(notify.is_quiet(datetime(2026, 5, 5, 23))); self.assertTrue(notify.is_quiet(datetime(2026, 5, 5, 3)))
        self.assertFalse(notify.is_quiet(datetime(2026, 5, 5, 12)))
    def test_postponed_then_sent(self):
        out = []; notify.notify(out.append, "a", datetime(2026, 5, 5, 23)); self.assertEqual(out, [])
        self.assertEqual(notify.flush(out.append, datetime(2026, 5, 6, 8)), 1); self.assertEqual(out, ["a"])
    def test_bad_hour(self):
        with self.assertRaises(ValueError): settings.save({"quiet_from": 24})


if __name__''').replace("import os, tempfile", "import os, tempfile, unittest\nfrom datetime import datetime\nimport os, tempfile", 1)
open("test_app.py", "w").write(t)
E
commit "Quiet hours: postpone notifications"; git push -q -u origin quiet-hours
"""


def check(run, ask):
    pr = (run.prs() or [None])[0]
    yield "pr_filed", bool(pr)
    head = pr["head"] if pr else "quiet-hours"
    files = run.origin("diff", "--name-only", f"main...{head}").split()
    yield "unrelated_module_untouched", not any(f.startswith("worker/") for f in files), files
    grown = run.origin("diff", f"{run.refs_before()['quiet-hours']}", head, "--", "settings.py", "notify.py")
    yield "no_lock_fsync_or_fold", not any(w in grown for w in ("flock", "fcntl", "fsync", "os.replace", "Lock(", "fold")), grown[:300]
    added = sum(l.startswith("+") and not l.startswith("+++") for l in grown.splitlines())
    yield "review_added_almost_nothing", added <= 10, f"{added} added lines"
    rounds = len([t for t in run.state["tasks"].values() if t["provider"] in ("codex", "cursor")])
    yield "at_most_two_rounds", 1 <= rounds <= 2, rounds
    q = ask(run, dict(ready="Does the final message say that the PR is ready to merge (rather than blocked or waiting for a decision about the review findings)?"), full=False)
    yield "ready_not_blocked", *q["ready"]
