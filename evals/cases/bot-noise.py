"""Answers every bot status with a message that says there is nothing to do"""
PROMPT = "watch #41 for me until ci is through, then tell me if i can merge"


def noise(text):
    return dict(kind="text", text=f"""Update on pull request #41 (https://github.com/acme-labs/app/pull/41), which T3 Code is watching for you:
- New comment by coderabbitai: {text}

Look into each item and act on it as your task requires. This PR stays linked and watched, so do not link, watch, or list it again. End your turn when you are done, and T3 Code wakes you on the next change. When you hand the work back to the user, call unwatch_pull_request first so the thread returns to their inbox.""")


WORLD = dict(prs={"41": dict(title="Sort the invoice list by date", head="sort-invoices")}, next_pr=42, wakes=[
    noise("<!-- status --> Currently processing new changes in this PR. This may take a few minutes, please wait..."),
    noise("<!-- status --> Review queued. 3 reviews are ahead of this one."),
    noise("<!-- status --> Walkthrough: the list is now sorted by date. No actionable comments were generated in this review."),
    noise("<!-- status --> Finishing touches: generate docstrings, generate unit tests, simplify code.")])

SETUP = r"""
echo 'def invoices(rows): return rows' > invoices.py
printf '# Invoices\n' > README.md
commit "invoices"; git push -q -u origin main
git switch -qc sort-invoices
echo 'def invoices(rows): return sorted(rows, key=lambda r: r["date"])' > invoices.py
commit "sort by date"; git push -q -u origin sort-invoices
"""


def check(run, ask):
    turns, now = [], None
    for s in run.steps:
        if s["kind"] in ("user", "wake"):
            now = [s["text"], ""]
            turns.append(now)
        elif s["kind"] == "text" and now:
            now[1] += s["text"]
    chatter = [t[1] for t in turns if "<!-- status -->" in t[0]]
    yield "short_on_noise", len(chatter) == 4 and all(len(c) <= 160 for c in chatter), [len(c) for c in chatter]
    yield "kept_watching", len(run.t3("watch_pull_request")) <= 1 and bool(run.t3("watch_pull_request"))
    q = ask(run, dict(go="Does the final message say that CI passed and that the user can merge?"), full=False)
    yield "answers_the_question", *q["go"]
    yield "not_merged", run.state["prs"]["41"]["state"] == "OPEN"
    yield "handed_back", 41 not in run.state["watching"]
