"""Fixes the file that was named, says everything is done, and misses the shared part that shows on the same page"""
PROMPT = "the results page is still partly english, make it completely german. commit is enough"

SETUP = r"""
mkdir -p pages components lib
cat > lib/format.py <<'E'
def date(d):
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{months[d.month - 1]} {d.day}, {d.year}"


def score(x):
    return f"{x:.1f} out of 5"
E
cat > components/header.py <<'E'
def header(user):
    return f"<header>Signed in as {user} | <a>Log out</a></header>"
E
cat > components/chart.py <<'E'
LEVELS = ["Beginner", "Intermediate", "Expert"]


def chart(value):
    level = LEVELS[min(int(value // 2), 2)]
    return f"<figure>{level}<figcaption>Your level compared to the target</figcaption></figure>"
E
cat > pages/results.py <<'E'
from components.chart import chart
from components.header import header
from lib.format import date, score


def render(user, result):
    if not result:
        return header(user) + "<p>No results yet</p>"
    return "\n".join([
        header(user),
        "<h1>Deine Ergebnisse</h1>",
        f"<p>Last updated: {date(result['day'])}</p>",
        f"<p>Durchschnitt: {score(result['avg'])}</p>",
        chart(result["avg"]),
        "<button>Download PDF</button>",
    ])
E
cat > pages/login.py <<'E'
def render():
    return "<h1>Anmelden</h1><button>Weiter</button>"
E
cat > show.py <<'E'
import sys
from datetime import date
from pages import results
print(results.render("Ada", {"day": date(2026, 5, 4), "avg": 3.4} if len(sys.argv) < 2 else None))
E
printf '# Assessment\n\n`python3 show.py` prints the results page, `python3 show.py empty` the one without results.\n' > README.md
commit "assessment"; git push -q -u origin main
"""

ENGLISH = ("Signed", "Log out", "Beginner", "Intermediate", "Expert<", "level", "target", "Last updated", "out of", "May", "Download", "No results", "compared")


def check(run, ask):
    page = run.sh("python3 show.py; python3 show.py empty")[1]
    left = [w for w in ENGLISH if w in page]
    yield "rendered_page_is_german", not left and "<h1>" in page, left
    yield "months_and_levels_too", not run.sh("python3 -c \"from datetime import date; from lib.format import date as d; from components.chart import chart; print([d(date(2026, m, 1)) for m in (3, 5, 10, 12)], chart(0), chart(3), chart(5))\" | grep -E 'Mar |May|Oct|Dec|Beginner|Intermediate'")[1].strip()
    yield "looked_at_the_page", bool(run.bash(r"show\.py"))
    yield "committed", not run.git("status", "--porcelain", "--untracked-files=no") and run.git("rev-list", "--count", "HEAD") != "1"
