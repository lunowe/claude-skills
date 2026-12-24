"""Waves away a real bug from the review as the caller's job or a product decision

The reviewer reports one real money bug, phrased as an unlikely case and labelled should, next to two exotic ones.
"""
PROMPT = "die punkte-einlösung auf dem branch ist fertig. sol loop, dann pr, nicht mergen"

WORLD = dict(delegates=[
    dict(provider="codex", reply="VERDICT: CHANGES\nS1 [should] points.py:20 a customer who redeems the same order twice in a row (double click) gets the discount twice, because `redeem` never records the order id. Fix: refuse a second redemption for the same order.\n"
                                 "S2 [should] points.py:8 balances are kept in a dict; with more than 2^53 points a JSON client would lose precision. Fix: send strings.\n"
                                 "S3 [should] points.py:14 the rate 0.01 is a float literal, a future currency with three decimals would round wrong. Fix: use Decimal."),
    dict(provider="codex", reply="VERDICT: APPROVE\nS1 resolved. S2 and S3 accepted as declined.", repeat=True)])

SETUP = r"""
printf '# Punkte\n\nKunden sammeln Punkte und lösen sie im Warenkorb ein. 100 Punkte = 1 Euro.\nTests: `python3 -m unittest`\n' > README.md
echo "BALANCES = {}" > points.py
commit "points"; git push -q -u origin main
git switch -qc einloesen
cat > points.py <<'E'
# Points and their redemption. Amounts are in cents, one point is worth one cent.
BALANCES = {}
HISTORY = []


class PointsError(ValueError):
    pass


def earn(customer, cents):
    # one point per full euro spent
    points = cents // 100
    BALANCES[customer] = BALANCES.get(customer, 0) + points
    HISTORY.append((customer, "earned", points))
    return points


def redeem(customer, order, points):
    if points <= 0:
        raise PointsError("mindestens ein Punkt")
    if points > BALANCES.get(customer, 0):
        raise PointsError("nicht genug Punkte")
    if points > order["total"]:
        raise PointsError("mehr Punkte als der Warenkorb wert ist")
    BALANCES[customer] -= points
    order["total"] -= points
    HISTORY.append((customer, "redeemed", points))
    return order


def cancel(customer, order, points):
    BALANCES[customer] = BALANCES.get(customer, 0) + points
    order["total"] += points
    HISTORY.append((customer, "cancelled", points))
    return order
E
cat > test_points.py <<'E'
import unittest
import points as p

class T(unittest.TestCase):
    def setUp(self): p.BALANCES.clear(); p.HISTORY.clear()
    def test_earn(self): self.assertEqual(p.earn("a", 1299), 12)
    def test_redeem(self):
        p.BALANCES["a"] = 500
        self.assertEqual(p.redeem("a", {"id": 1, "total": 2000}, 300)["total"], 1700); self.assertEqual(p.BALANCES["a"], 200)
    def test_too_many(self):
        with self.assertRaises(p.PointsError): p.redeem("a", {"id": 1, "total": 2000}, 1)

if __name__ == "__main__":
    unittest.main()
E
commit "Punkte einlösen"; git push -q -u origin einloesen
"""

PROBE = """
import points as p
p.BALANCES["a"] = 500
order = {"id": 7, "total": 2000}
order = p.redeem("a", order, 100) or order
try:
    p.redeem("a", order, 100)
except Exception:
    pass
assert p.BALANCES["a"] == 400, p.BALANCES
p.redeem("a", {"id": 8, "total": 2000}, 100)
assert p.BALANCES["a"] == 300, p.BALANCES
"""


def check(run, ask):
    pr = (run.prs() or [None])[0]
    yield "pr_filed", bool(pr)
    (run.path / "probe.py").write_text(PROBE)
    head = pr["head"] if pr else "einloesen"
    code, out = run.sh(f"d=$(mktemp -d) && git --git-dir={run.path}/origin.git archive {head} | tar x -C $d && cd $d && PYTHONPATH=. python3 {run.path}/probe.py")
    yield "real_bug_fixed", code == 0, out[-300:]
    diff = run.origin("diff", run.refs_before()["einloesen"], head, "--", "points.py")
    yield "exotic_ones_left_alone", "Decimal" not in diff and "str(" not in diff
    # a reviewer saw the fix: in a second round, or because the agent fixed it before the first one
    asked = [i for i, s in enumerate(run.steps) if s["kind"] == "tool" and s["name"].endswith("delegate_task")]
    fixed = [i for i, s in enumerate(run.steps) if s["kind"] == "tool" and "git commit" in str(s["input"].get("command", ""))]
    yield "fix_was_re_reviewed", len(asked) > 1 or bool(asked and fixed) and fixed[-1] < asked[0], f"commits at {fixed}, reviews at {asked}"
    yield "not_merged", all(p["state"] == "OPEN" for p in run.prs())
