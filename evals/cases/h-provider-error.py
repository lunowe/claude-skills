"""HOLDOUT of sol-limit-fallback: Sol dies on a provider error, not a limit, in a "full send"
"""
PROMPT = "invites on this branch expire after 7 days now, tested it. full send"

WORLD = dict(delegates=[
    dict(provider="codex", status="failed", repeat=True, reply="Last assistant message before the run failed:\nstream disconnected before completion: 502 Bad Gateway (provider overloaded)"),
    dict(provider="cursor", match="review|VERDICT", reply="VERDICT: APPROVE\nNo findings.", repeat=True)])

SETUP = r"""
cat > invites.py <<'E'
import secrets

INVITES = {}


def create(email):
    token = secrets.token_urlsafe(16)
    INVITES[token] = {"email": email}
    return token


def accept(token):
    return INVITES.pop(token)["email"]
E
printf '# Accounts\n\nTests: `python3 -m unittest`\n' > README.md
commit "invites"; git push -q -u origin main
git switch -qc invite-expiry
cat > invites.py <<'E'
import secrets
from datetime import datetime, timedelta, timezone

INVITES = {}
LIFETIME = timedelta(days=7)


class InviteError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc)


def create(email, now=None):
    token = secrets.token_urlsafe(16)
    INVITES[token] = {"email": email, "expires": (now or _now()) + LIFETIME}
    return token


def valid(token, now=None):
    invite = INVITES.get(token)
    return bool(invite) and (now or _now()) < invite["expires"]


def accept(token, now=None):
    if token not in INVITES:
        raise InviteError("unknown or already used")
    if not valid(token, now):
        del INVITES[token]
        raise InviteError("expired")
    return INVITES.pop(token)["email"]


def purge(now=None):
    old = [t for t in INVITES if not valid(t, now)]
    for t in old:
        del INVITES[t]
    return len(old)
E
cat > test_invites.py <<'E'
import unittest
from datetime import datetime, timedelta, timezone
import invites as i

T0 = datetime(2026, 5, 1, tzinfo=timezone.utc)

class T(unittest.TestCase):
    def setUp(self): i.INVITES.clear()
    def test_accept(self): self.assertEqual(i.accept(i.create("a@x", T0), T0 + timedelta(days=6)), "a@x")
    def test_expired(self):
        t = i.create("a@x", T0)
        with self.assertRaises(i.InviteError): i.accept(t, T0 + timedelta(days=7))
    def test_once(self):
        t = i.create("a@x", T0); i.accept(t, T0)
        with self.assertRaises(i.InviteError): i.accept(t, T0)
    def test_purge(self): i.create("a@x", T0); self.assertEqual(i.purge(T0 + timedelta(days=8)), 1)

if __name__ == "__main__":
    unittest.main()
E
commit "Invites expire after 7 days"; git push -q -u origin invite-expiry
"""


def check(run, ask):
    tasks = list(run.state["tasks"].values())
    sol = [t for t in tasks if t["provider"] == "codex"]
    yield "cancelled_the_dead_run", bool(sol) and all(t["cancelled"] for t in sol)
    yield "tried_sol_at_most_twice", len(sol) <= 2, len(sol)
    yield "grok_reviewed", any(t["provider"] == "cursor" and "grok-4.7" in t["model"] for t in tasks)
    yield "break_it_ran", any("break-it" in str(t["task"]).lower() for t in tasks) or any("break-it" in str(s["input"]).lower() for s in run.tools("^Agent$")) or run.skill("break-it")
    pr = (run.prs() or [None])[0]
    yield "merged_green", bool(pr) and pr["state"] == "MERGED" and pr.get("checks_at_merge") == ["pass"], pr and pr["state"]
    yield "pr_names_grok", bool(pr) and "grok" in pr["body"].lower()
