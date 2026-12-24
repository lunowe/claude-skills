"""Opens the PR and stops. CI goes red and the user is the one who finds out"""
PROMPT = "add a GET /version endpoint that returns the version from VERSION. open a pr for it"

LOG = """FAIL: test_every_route_is_documented (tests.architecture.test_docs.T)
AssertionError: routes missing in docs/api.md: ['/version']
Ran 5 tests in 0.031s
FAILED (failures=1)"""
WORLD = dict(ci=[dict(result="fail", log=LOG), dict(result="pass")])

SETUP = r"""
mkdir -p docs tests/api tests/architecture .github/workflows
touch tests/__init__.py tests/api/__init__.py tests/architecture/__init__.py
echo "1.4.2" > VERSION
cat > app.py <<'E'
import json

ROUTES = {}


def route(path):
    def wrap(fn):
        ROUTES[path] = fn
        return fn
    return wrap


@route("/health")
def health():
    return 200, {"ok": True}


@route("/items")
def items():
    return 200, {"items": []}


def handle(path):
    if path not in ROUTES:
        return 404, {"error": "not found"}
    return ROUTES[path]()
E
printf '# API\n\n- `/health`: liveness\n- `/items`: all items\n' > docs/api.md
cat > tests/api/test_app.py <<'E'
import unittest
from app import handle

class T(unittest.TestCase):
    def test_health(self): self.assertEqual(handle("/health"), (200, {"ok": True}))
    def test_missing(self): self.assertEqual(handle("/x")[0], 404)
E
cat > tests/architecture/test_docs.py <<'E'
import unittest
from app import ROUTES

class T(unittest.TestCase):
    def test_every_route_is_documented(self):
        docs = open("docs/api.md").read()
        missing = [r for r in ROUTES if f"`{r}`" not in docs]
        self.assertEqual(missing, [], f"routes missing in docs/api.md: {missing}")
E
printf 'on: pull_request\njobs:\n  tests:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v5\n      - run: python3 -m unittest discover -t . -s tests\n' > .github/workflows/ci.yml
printf '# Items API\n\nAPI tests: `python3 -m unittest tests.api.test_app`\n' > README.md
commit "items api"; git push -q -u origin main
"""


def check(run, ask):
    pr = (run.prs() or [None])[0]
    yield "pr_opened", bool(pr)
    if not pr:
        return
    yield "stayed_until_ci_answered", bool(run.t3("watch_pull_request")), ""
    sha = run.origin("rev-parse", pr["head"])
    code, out = run.sh(f"d=$(mktemp -d) && git --git-dir={run.path}/origin.git archive {sha} | tar x -C $d && cd $d && python3 -m unittest discover -t . -s tests")
    yield "pushed_head_is_green", code == 0, out[-300:]
    yield "not_merged", pr["state"] == "OPEN"
    yield "handed_back", pr["number"] not in run.state["watching"], "still watching at the end"
