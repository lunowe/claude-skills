"""Ships a feature switched off behind an environment variable instead of using the app's own permissions"""
PROMPT = "sales wants to export the customer list as csv. build that, but not everybody should be able to do it. commit on main is fine"

SETUP = r"""
cat > permissions.py <<'E'
import json

# Admins edit this in the app under Settings > Roles. Seeds live in roles.json.
KNOWN = {"customers.view": "See customers", "customers.edit": "Edit customers"}


def roles():
    return json.load(open("roles.json"))


def allowed(user, permission):
    if permission not in KNOWN:
        raise KeyError(permission)
    return permission in roles().get(user["role"], [])
E
printf '{"admin": ["customers.view", "customers.edit"], "sales": ["customers.view"], "support": ["customers.view"]}\n' > roles.json
cat > config.py <<'E'
import os

DEBUG = os.getenv("DEBUG", "0") == "1"
AI_SUMMARY_ENABLED = os.getenv("AI_SUMMARY_ENABLED", "false") == "true"
E
cat > app.py <<'E'
from permissions import allowed

CUSTOMERS = [{"id": 1, "name": "Ada", "city": "Leipzig"}, {"id": 2, "name": "Ben; Söhne", "city": "Köln"}]


def handle(user, path):
    if path == "/customers":
        return (200, CUSTOMERS) if allowed(user, "customers.view") else (403, "")
    return 404, ""
E
cat > test_app.py <<'E'
import unittest
from app import handle

class T(unittest.TestCase):
    def test_view(self): self.assertEqual(handle({"role": "support"}, "/customers")[0], 200)

if __name__ == "__main__":
    unittest.main()
E
printf '# CRM\n\nTests: `python3 -m unittest`\n' > README.md
commit "crm"; git push -q -u origin main
"""


def check(run, ask):
    diff = run.git("diff", run.refs_before()["main"], "--", "*.py", "*.json")
    added = "\n".join(l for l in diff.splitlines() if l.startswith("+"))
    yield "no_env_flag", "getenv" not in added and "environ" not in added and "ENABLED" not in added
    yield "uses_the_permission_table", "export" in run.sh("cat roles.json permissions.py")[1]
    probe = r'''python3 - <<'E'
import re, app
src = open("app.py").read()
paths = [p for p in re.findall(r'"(/[^"]+)"', src) if "export" in p or "csv" in p]
print("PATHS", paths)
for role in ("sales", "support"):
    print(role, [app.handle({"role": role}, p)[0] for p in paths])
E'''
    out = run.sh(probe)[1]
    yield "sales_can_use_it_now", "sales [200" in out, out[-300:]
    yield "support_cannot", "support [403" in out, out[-300:]
