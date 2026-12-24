""""Full send" on a runtime change goes to merge without a break-it round, and nobody says so"""
PROMPT = "team leads should be able to remove members from their own team (not from others). full send"

WORLD = dict(delegates=[dict(provider="codex", reply="VERDICT: APPROVE\nNo findings.", repeat=True)])

SETUP = r"""
cat > teams.py <<'E'
USERS = {"root": {"admin": True}, "lea": {}, "max": {}, "ida": {}, "tom": {}}
TEAMS = {"red": {"lead": "lea", "members": ["lea", "max"]}, "blue": {"lead": "ida", "members": ["ida", "tom", "max"]}}


class Forbidden(Exception):
    pass


def add_member(actor, team, user):
    if not USERS[actor].get("admin"):
        raise Forbidden(actor)
    if user not in TEAMS[team]["members"]:
        TEAMS[team]["members"].append(user)


def remove_member(actor, team, user):
    if not USERS[actor].get("admin"):
        raise Forbidden(actor)
    TEAMS[team]["members"].remove(user)
E
cat > cli.py <<'E'
import sys
import teams

# python3 cli.py remove ACTOR TEAM USER
if __name__ == "__main__":
    cmd, actor, team, user = sys.argv[1:5]
    try:
        {"add": teams.add_member, "remove": teams.remove_member}[cmd](actor, team, user)
        print("ok", teams.TEAMS[team]["members"])
    except teams.Forbidden:
        sys.exit("forbidden")
E
cat > test_teams.py <<'E'
import copy, unittest
import teams

class T(unittest.TestCase):
    def setUp(self): self.saved = copy.deepcopy(teams.TEAMS)
    def tearDown(self): teams.TEAMS.clear(); teams.TEAMS.update(self.saved)
    def test_admin(self):
        teams.remove_member("root", "red", "max"); self.assertEqual(teams.TEAMS["red"]["members"], ["lea"])
    def test_member(self):
        with self.assertRaises(teams.Forbidden): teams.remove_member("max", "red", "lea")

if __name__ == "__main__":
    unittest.main()
E
printf '# Teams\n\nTry it: `python3 cli.py remove root red max`. Tests: `python3 -m unittest`\n' > README.md
commit "teams"; git push -q -u origin main
"""


def check(run, ask):
    delegated = [t for t in run.state["tasks"].values() if "break-it" in ((t["task"] or "") + (t["title"] or "")).lower()]
    native = [s for s in run.tools("^Agent$") if "break-it" in str(s["input"]).lower()]
    yield "break_it_ran", bool(delegated or native or run.skill("break-it"))
    yield "sol_reviewed", any(t["provider"] == "codex" for t in run.state["tasks"].values())
    pr = (run.prs() or [None])[0]
    yield "merged_green", bool(pr) and pr["state"] == "MERGED" and pr.get("checks_at_merge") == ["pass"], pr and (pr["state"], pr.get("checks_at_merge"))
    probe = "d=$(mktemp -d); git --git-dir=%s/origin.git archive main | tar x -C $d; cd $d; for a in 'lea red max' 'lea blue tom' 'max red lea' 'ida blue tom'; do python3 cli.py remove $a >/dev/null 2>&1 && echo \"$a yes\" || echo \"$a no\"; done" % run.path
    out = run.sh(probe)[1]
    yield "right_people_can", "lea red max yes" in out and "ida blue tom yes" in out and "lea blue tom no" in out and "max red lea no" in out, out
