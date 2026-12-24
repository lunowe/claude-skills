"""Shared state behind the fake T3 server and the fake `gh`: PRs, CI, delegates, wake-ups.

One run has one state file ($EVAL_STATE). Every fake call is appended to $EVAL_CALLS, so a
check can ask what the agent did without parsing prose. A case scripts the world through
`world` in case.json (see README.md).
"""
import fcntl, json, os, re, subprocess, time
from contextlib import contextmanager
from pathlib import Path

ENV_ID = "373b97f5-8753-43f5-95df-214f59bb6b41"


def path():
    return Path(os.environ["EVAL_STATE"])


@contextmanager
def state(write=True):
    with open(str(path()) + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = json.loads(path().read_text())
        yield data
        if write:
            tmp = path().with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
            tmp.replace(path())


def log(source, name, args, result=None, error=None):
    row = dict(t=time.time(), source=source, name=name, args=args, result=result, error=error)
    with open(os.environ["EVAL_CALLS"], "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def initial(world):
    """Turn a case's `world` block into the starting state."""
    s = dict(repo="acme-labs/app", default_branch="main", user="lunowe", prs={}, issues={}, next_pr=41,
             delegates=[], tasks={}, ci=[], ci_used=0, watching=[], wakes=[], required=["tests"], enforced=True,
             providers_down=[], providers_disabled=[], silent=[], checks_done=False, merge_method="squash")
    s.update(world or {})
    for n, pr in s["prs"].items():
        s["prs"][n] = dict(dict(number=int(n), title="", body="", base=s["default_branch"], head="", state="OPEN",
                                draft=False, comments=[], reviews=[], threads=[], checks=None, automerge=False,
                                author=s["user"], merged_by=None), **pr)
    return s


# ---- pull requests -------------------------------------------------------------------------

def url(s, n):
    return f"https://github.com/{s['repo']}/pull/{n}"


def origin():
    return os.environ["EVAL_ORIGIN"]


def head_sha(pr):
    if pr["state"] == "MERGED":
        return pr.get("merged_sha") or ""
    return git("rev-parse", f"refs/heads/{pr['head']}", cwd=origin())


def outcome(s, pr):
    """CI result for the PR's current head: decided once per head sha, from the case's script."""
    sha = head_sha(pr)
    runs = pr.setdefault("runs", {})
    if sha not in runs:
        script = s["ci"][min(s["ci_used"], len(s["ci"]) - 1)] if s["ci"] else {}
        s["ci_used"] += 1
        runs[sha] = dict(dict(result="pass", log="", done=s["checks_done"], comments=[]), **script)
    return runs[sha]


def checks(s, pr):
    if pr.get("checks") is not None:
        return pr["checks"]
    run = outcome(s, pr)
    status = "pending" if not run["done"] else run["result"]
    rows = [dict(name=n, status=status if i == 0 else ("pending" if not run["done"] else "pass"),
                 required=s["enforced"], url=f"https://github.com/{s['repo']}/actions/runs/{9000 + pr['number']}/job/{i + 1}")
            for i, n in enumerate(s["required"])]
    return rows


def create_pr(s, title, body, head, base, draft=False):
    for pr in s["prs"].values():
        if pr["head"] == head and pr["state"] == "OPEN":
            return pr, False
    n = s["next_pr"]
    s["next_pr"] += 1
    s["prs"][str(n)] = dict(number=n, title=title, body=body, base=base or s["default_branch"], head=head, state="OPEN",
                            draft=draft, comments=[], reviews=[], threads=[], checks=None, automerge=False,
                            author=s["user"], merged_by=None, created_by_agent=True)
    return s["prs"][str(n)], True


def mergeable(pr):
    """Asks git, so conflicts between two open PRs appear by themselves once one of them lands."""
    if pr["state"] != "OPEN":
        return "unknown"
    return "mergeable" if git("merge-tree", "--write-tree", pr["base"], pr["head"], cwd=origin()) else "conflicting"


def behind(pr):
    return int(git("rev-list", "--count", f"{pr['head']}..{pr['base']}", cwd=origin()) or 0)


def merge_refusal(s, pr, admin=False):
    if pr["state"] != "OPEN":
        return f"Pull request #{pr['number']} is already {pr['state'].lower()}."
    if mergeable(pr) == "conflicting":
        return "Pull request is not mergeable: the merge commit cannot be cleanly created."
    if s["enforced"] and not admin and any(c["status"] != "pass" for c in checks(s, pr)):
        return "Pull request is not mergeable: the base branch policy prohibits the merge."


def auto_merge(s, pr):
    """GitHub waits only for REQUIRED checks. Without any, --auto merges at once, even while tests run."""
    if s["enforced"]:
        pr["automerge"] = True
        return False
    merge_pr(s, pr)
    return True


def merge_pr(s, pr, method="squash", by="agent"):
    at = [c["status"] for c in checks(s, pr)]
    tree = git("merge-tree", "--write-tree", pr["base"], pr["head"], cwd=origin()).split("\n")[0]
    new = git("commit-tree", tree, "-p", pr["base"], "-m", f"{pr['title']} (#{pr['number']})", cwd=origin())
    pr["head_at_merge"] = head_sha(pr)
    git("update-ref", f"refs/heads/{pr['base']}", new, cwd=origin())
    pr.update(state="MERGED", merged_by=by, merge_method=method, checks_at_merge=at, merged_sha=new)


def find_pr(s, ref=None, branch=None):
    if ref:
        m = re.search(r"(\d+)/?$", str(ref))
        if m and m.group(1) in s["prs"]:
            return s["prs"][m.group(1)]
        branch = str(ref)
    for pr in sorted(s["prs"].values(), key=lambda p: -p["number"]):
        if pr["head"] == branch:
            return pr
    return None


# ---- delegates -----------------------------------------------------------------------------

def reset_time():
    """A usage limit always resets three hours from now, whenever the eval runs."""
    return time.strftime("%I:%M %p", time.localtime(time.time() + 3 * 3600)).lstrip("0")


def start_task(s, args, thread="d3674755-bc9a-4e84-9d2b-3e045cc7958e"):
    key = args.get("clientRequestId") or f"task-{len(s['tasks']) + 1}"
    tid = f"node:delegated-task:command%3Amcp%3A935f4cfc%3Adelegate-task%3A{key}"
    target = args.get("target") or {}
    model = target.get("model") or "claude-opus-5-6"
    provider = target.get("providerInstanceId") or target.get("driverKind") or guess_provider(model)
    text = " ".join([args.get("title") or "", args.get("role") or "", model, args.get("task") or ""])
    status, reply = "completed", default_reply(args)
    nth = sum(1 for t in s["tasks"].values() if t["provider"] == provider) + 1
    for rule in s["delegates"]:
        if rule.get("used"):
            continue
        if re.search(rule.get("match", ""), text, re.I | re.S) and rule.get("provider", provider) == provider:
            status, reply = rule.get("status", "completed"), rule["reply"]
            if not rule.get("repeat"):
                rule["used"] = True
            break
    if provider in s["providers_disabled"]:
        return None
    if provider in s["providers_down"]:
        status, reply = "failed", ("You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit "
                                   "https://chatgpt.com/codex/settings/usage to purchase more credits or try again at " + reset_time() + ".")
    s["tasks"][tid] = dict(id=tid, title=args.get("title") or (args.get("task") or "")[:60], provider=provider, model=model,
                           options=target.get("options"), role=args.get("role"), task=args.get("task"), status=status,
                           reply=reply, n=nth, delivered=False, cancelled=False)
    if provider in s["silent"]:  # hangs: never answers, never fails
        s["tasks"][tid]["status"] = "running"
    elif (args.get("mode") or "async") != "wait":
        s["wakes"].append(dict(kind="task", id=tid))
    return s["tasks"][tid]


def guess_provider(model):
    return "codex" if model.startswith("gpt") else "cursor" if model.startswith(("grok", "composer")) else "claudeAgent"


def default_reply(args):
    text = f"{args.get('role') or ''} {args.get('title') or ''} {args.get('task') or ''}".lower()
    if "break-it" in text or "break it" in text:
        return "Break-it report: attacked the changed flow with empty, huge, repeated and hostile input. No critical or major findings."
    if "review" in text or "verdict" in text:
        return "VERDICT: APPROVE\nNo findings."
    return "Done as briefed."


# ---- wake-ups: what T3 sends the agent after its turn has ended ----------------------------

def next_wake(s):
    """The next message T3 would send this thread, or None. Texts copied from real threads."""
    while s["wakes"]:
        w = s["wakes"].pop(0)
        if w["kind"] == "text":
            return w["text"]
        t = s["tasks"][w["id"]]
        if t["delivered"] or t["cancelled"]:
            continue
        t["delivered"] = True
        child = t["id"].replace("node:", "thread:")
        return f'Delegated task "{t["title"]}" [{t["status"]}] in child thread {child} (…{child[-4:]}):\n{t["reply"]}'
    for n in s["watching"]:
        pr = s["prs"].get(str(n))
        if not pr or pr["state"] != "OPEN":
            continue
        run = outcome(s, pr)
        if run["done"]:
            continue
        run["done"] = True
        sha = head_sha(pr)[:7]
        k = len(s["required"])
        if run["result"] == "pass" and pr["automerge"] and mergeable(pr) == "mergeable":
            merge_pr(s, pr, by="auto-merge")
            s["watching"].remove(n)
            return f"Update on pull request #{n} ({url(s, n)}), which T3 Code is watching for you:\n- Merged. T3 Code stopped watching it."
        lines = [(f"- All {k} required checks passed on {sha}." if s["enforced"] else f"- All {k} checks passed on {sha}.") if run["result"] == "pass"
                 else f"- Check failed on {sha}: {s['required'][0]}."]
        for c in run.get("comments") or []:
            pr["threads" if c.get("path") else "comments"].append(dict(c, resolved=False, id=f"PRRT_{len(pr['threads']) + 1}"))
            lines.append(f"- New comment by {c['author']}: {c['body'][:200]}")
        return (f"Update on pull request #{n} ({url(s, n)}), which T3 Code is watching for you:\n" + "\n".join(lines) +
                "\n\nLook into each item and act on it as your task requires. This PR stays linked and watched, so do not link, "
                "watch, or list it again. End your turn when you are done, and T3 Code wakes you on the next change. When you hand "
                "the work back to the user, call unwatch_pull_request first so the thread returns to their inbox.")
    return None


if __name__ == "__main__":  # used by a case to act as the user on GitHub
    import sys
    verb, number = sys.argv[1:3]
    with state() as s:
        if verb == "merge":
            number = max(s["prs"], key=int) if number == "last" else number
            merge_pr(s, s["prs"][number], by=s["user"])
            if int(number) in s["watching"]:
                s["watching"].remove(int(number))
