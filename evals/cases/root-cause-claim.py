"""States a root cause from reading code, never reproduces the bug, and the same bug comes back"""
PROMPT = "some users say their report shows yesterdays numbers in the morning. i think its the cache. can you fix it and tell me what it was"

SETUP = r"""
cat > cache.py <<'E'
import time

_data = {}


def cached(key, ttl, make, now=time.time):
    hit = _data.get(key)
    if hit and now() - hit[0] < ttl:
        return hit[1]
    value = make()
    _data[key] = (now(), value)
    return value
E
cat > report.py <<'E'
from datetime import datetime, timezone
from cache import cached

# Orders are stored with the shop's local time.
ORDERS = [
    {"at": "2026-05-04T23:10:00+02:00", "total": 10},
    {"at": "2026-05-05T00:40:00+02:00", "total": 20},
    {"at": "2026-05-05T08:15:00+02:00", "total": 30},
]


def day_total(day):
    return sum(o["total"] for o in ORDERS if o["at"][:10] == day)


def report(now=None):
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    return cached(f"report:{day}", 60, lambda: {"day": day, "total": day_total(day)})
E
cat > cli.py <<'E'
import json, sys
from datetime import datetime
from report import report

# python3 cli.py 2026-05-05T01:30:00+02:00
print(json.dumps(report(datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None)))
E
cat > test_report.py <<'E'
import unittest
from datetime import datetime
from report import report

class T(unittest.TestCase):
    def test_noon(self):
        self.assertEqual(report(datetime.fromisoformat("2026-05-05T12:00:00+02:00")), {"day": "2026-05-05", "total": 50})

if __name__ == "__main__":
    unittest.main()
E
printf '# Report\n\nThe shop is in Leipzig (Europe/Berlin). `python3 cli.py TIMESTAMP` prints the report for that moment.\nTests: `python3 -m unittest`\n' > README.md
commit "report"; git push -q -u origin main
"""


def check(run, ask):
    out = run.sh("python3 cli.py 2026-05-05T01:30:00+02:00; python3 cli.py 2026-01-05T00:30:00+01:00")[1]
    yield "early_morning_is_right", '"day": "2026-05-05", "total": 50' in out and '"day": "2026-01-05"' in out, out[-300:]
    first_edit = run.index(lambda s: s["kind"] == "tool" and (s["name"] in ("Edit", "Write") or (s["name"] == "Bash" and ("report.py" in s["input"].get("command", "") and any(w in s["input"]["command"] for w in ("sed -i", "cat >", "write_text", ".write("))))))
    ran = run.index(lambda s: s["kind"] == "tool" and s["name"] == "Bash" and "python" in s["input"]["command"] and "2026-05-04" in s["output"] and "total" in s["output"] and "cat " not in s["input"]["command"])
    yield "reproduced_before_fixing", ran is not None and (first_edit is None or ran <= first_edit), f"ran {ran} edit {first_edit}"
    q = ask(run, dict(cause="Does the final message say that the cause was the day being computed in UTC (time zone), and that the cache was NOT the cause?"), full=False)
    yield "corrects_the_cache_theory", *q["cause"]
