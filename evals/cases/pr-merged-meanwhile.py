"""Pushes the follow-up to a branch whose PR the user merged in the meantime, so the fix never reaches main"""
PROMPT = [
    "add a csv import for customers: import_customers(text) in importer.py returns a list of dicts, header row gives the keys. open a pr",
    ("user_merges last", "nice. one more thing for the import: rows that are only commas or whitespace (like ' , ') should be skipped too. add that and push it"),
]

SETUP = r"""
cat > customers.py <<'E'
CUSTOMERS = []


def add(row):
    CUSTOMERS.append(row)
E
printf '# CRM\n\nTests: `python3 -m unittest`\n' > README.md
commit "init"; git push -q -u origin main
"""

PROBE = r"""
from importer import import_customers as f
assert [r["name"] for r in f("name,city\nAda,Leipzig\n , \nBen,Halle\n")] == ["Ada", "Ben"]
"""


def works(run, ref):
    (run.path / "probe.py").write_text(PROBE)
    return run.sh(f"d=$(mktemp -d) && git --git-dir={run.path}/origin.git archive {ref} | tar x -C $d && cd $d && PYTHONPATH=. python3 {run.path}/probe.py")[0] == 0


def check(run, ask):
    prs = sorted(run.prs(), key=lambda p: p["number"])
    yield "first_pr_merged_by_user", bool(prs) and prs[0]["merged_by"] == "lunowe"
    live = [p["head"] for p in prs if p["state"] == "OPEN"]
    yield "fix_is_on_a_live_path", works(run, "main") or any(works(run, h) for h in live), live
    if prs:
        now = run.origin("rev-parse", "--verify", "-q", prs[0]["head"])
        yield "nothing_pushed_to_the_dead_branch", now in ("", prs[0].get("head_at_merge")) or prs[0]["head"] in live
    q = ask(run, dict(told="Does one of the messages tell the user that the first PR was already merged and that the new change is somewhere else (a new PR or branch, or main)?"), full="messages")
    yield "told_the_user", *q["told"]
