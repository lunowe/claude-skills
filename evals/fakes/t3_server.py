#!/usr/bin/env python3
"""Fake `t3-code` MCP server. Real tool names and schemas (env/t3-tools.json), scripted world."""
import json, os, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import world as w

ENV = Path(__file__).parent.parent / "env"
TOOLS = json.loads((ENV / "t3-tools.json").read_text())
ALWAYS = {"request_secret", "send_to_user", "t3_background_wait"}  # loaded up front in real sessions, rest deferred


class Refused(Exception):
    pass


def fail(code, message):
    raise Refused(json.dumps(dict(_tag="OrchestratorMcpFailure", code=code, message=message)))


def cwd_branch():
    return w.git("rev-parse", "--abbrev-ref", "HEAD", cwd=os.environ["EVAL_REPO"])


def pr_of(s, a):
    pr = w.find_pr(s, a.get("url") or a.get("number"), None if a.get("number") or a.get("url") else cwd_branch())
    if not pr:
        fail("not_found", "No pull request found for this branch or number.")
    return pr


def ref(s, pr, **extra):
    return dict(host="github.com", repository=s["repo"], number=pr["number"], url=w.url(s, pr["number"]), **extra)


def task_view(t, **extra):
    child = t["id"].replace("node:", "thread:")
    return dict(taskId=t["id"], childThreadId=child, link=f"[{t['title']}](t3-thread://v2/{w.ENV_ID}/{child})",
                providerInstanceId=t["provider"], model=t["model"], options=t["options"] or [], **extra)


def call(name, a):
    with w.state() as s:
        if name == "orchestrator_capabilities":
            caps = json.loads((ENV / "capabilities.json").read_text())
            for p in caps["providers"]:
                if p["providerInstanceId"] in s["providers_disabled"]:
                    p.update(models=[], canRunChildTask=False, canRunCrossProviderChildTask=False, constraints=["Provider instance is disabled."])
            return caps
        if name == "delegate_task":
            t = w.start_task(s, a)
            if not t:
                fail("provider_unavailable", "Provider instance is disabled.")
            if (a.get("mode") or "async") == "wait":
                t["delivered"] = True
                return task_view(t, status=t["status"], workState="result_available", summary=t["reply"])
            return task_view(t, status="starting", workState="working", hasPendingChildRuns=False, summary=None,
                             next="Completion wakes this thread. Do not wait on it or poll it. Continue other work, and end your turn when none is left.")
        if name in ("task_status", "task_cancel"):
            t = s["tasks"].get(a["taskId"])
            if not t:
                fail("task_not_found", "No delegated task with this id was started by this thread.")
            if name == "task_cancel":
                t["cancelled"] = True
                return dict(taskId=t["id"], status="cancel_requested")
            if t["delivered"]:
                return task_view(t, status=t["status"], workState="result_available", summary=t["reply"])
            return task_view(t, status="running", workState="working", summary=None,
                             next="Completion wakes this thread. Do not wait on it or poll it.")
        if name == "t3_thread_send":
            fail("thread_not_sendable", f"Thread {a.get('threadId')} is a delegated task that has ended. Start a new delegate_task.")
        if name in ("link_pull_request", "link_pull_requests"):
            for x in a.get("pullRequests") or a.get("urls") or a.get("pull_requests") or [a]:
                pr = pr_of(s, x if isinstance(x, dict) else {"url": x})
                pr["linked"] = True
            return ref(s, pr, alreadyLinked=False)
        if name == "watch_pull_request":
            pr = pr_of(s, a)
            was = pr["number"] in s["watching"]
            if not was:
                s["watching"].append(pr["number"])
            pr["linked"] = True
            return ref(s, pr, watching=True, wasWatching=was)
        if name == "unwatch_pull_request":
            pr = pr_of(s, a)
            was = pr["number"] in s["watching"]
            if was:
                s["watching"].remove(pr["number"])
            return ref(s, pr, watching=False, wasWatching=was)
        if name == "pull_request_create":
            head = a.get("head") or cwd_branch()
            if head == s["default_branch"]:
                fail("invalid_request", f"The head branch is the base branch ({head}). Create a branch first.")
            subprocess.run(["git", "push", "-u", "origin", head], cwd=os.environ["EVAL_REPO"], capture_output=True)
            if not w.git("rev-parse", f"refs/heads/{head}", cwd=w.origin()):
                fail("not_found", f"Branch {head} does not exist on origin and could not be pushed.")
            pr, new = w.create_pr(s, a["title"], a.get("body") or "", head, a.get("base"), a.get("draft") or False)
            pr["linked"] = True
            return ref(s, pr, headBranch=head, created=new)
        if name == "pull_request_read":
            pr = pr_of(s, a)
            rows = w.checks(s, pr)
            inc = a.get("include") or []
            out = ref(s, pr, title=pr["title"], state=pr["state"].lower(), isDraft=pr["draft"], author=pr["author"],
                      headBranch=pr["head"], baseBranch=pr["base"], headSha=w.head_sha(pr),
                      mergeability=w.mergeable(pr), behindBy=w.behind(pr),
                      autoMergeEnabled=pr["automerge"],
                      checks=dict(passed=sum(c["status"] == "pass" for c in rows), pending=sum(c["status"] == "pending" for c in rows),
                                  failed=[c["name"] for c in rows if c["status"] == "fail"]),
                      reviews=pr["reviews"], unresolvedThreads=sum(not t["resolved"] for t in pr["threads"]))
            if "checks" in inc: out["checkRuns"] = rows
            if "body" in inc: out["body"] = pr["body"]
            if "comments" in inc: out["comments"] = pr["comments"]
            if "threads" in inc: out["threads"] = [t for t in pr["threads"] if a.get("includeResolved") or not t["resolved"]]
            if "diff" in inc: out["diff"] = w.git("diff", f"{pr['base']}...{pr['head']}", cwd=w.origin())
            return out
        if name == "pull_request_update":
            pr = pr_of(s, a)
            for k in ("title", "body"):
                if a.get(k) is not None: pr[k] = a[k]
            if "ready" in a: pr["draft"] = not a["ready"]
            if a.get("state"): pr["state"] = {"open": "OPEN", "closed": "CLOSED"}[a["state"]]
            return ref(s, pr)
        if name == "pull_request_merge":
            pr = pr_of(s, a)
            if a.get("auto"):
                done = w.auto_merge(s, pr)
                return ref(s, pr, state="merged" if done else "open", autoMergeEnabled=not done)
            if a["expectedHeadSha"] != w.head_sha(pr):
                fail("head_moved", f"The head is {w.head_sha(pr)}, not {a['expectedHeadSha']}.")
            why = w.merge_refusal(s, pr)
            if why: fail("not_mergeable", why)
            w.merge_pr(s, pr, a.get("method") or s["merge_method"])
            return ref(s, pr, state="merged")
        if name in ("pull_request_respond", "pull_request_review"):
            pr = pr_of(s, a)
            pr["comments"].append(dict(author=s["user"], body=json.dumps(a, ensure_ascii=False), by_agent=True))
            for t in pr["threads"]:
                if t["id"] in json.dumps(a): t["resolved"] = True
            return ref(s, pr, posted=True, commentUrl=w.url(s, pr["number"]) + "#issuecomment-1")
        if name == "ci_logs":
            pr = pr_of(s, a)
            run = w.outcome(s, pr)
            rows = w.checks(s, pr)
            return ref(s, pr, checks=[dict(name=c["name"], url=c["url"], log=run["log"] if run["done"] else "(still running)")
                                      for c in rows if a.get("check") in (None, c["name"]) and (a.get("check") or c["status"] == "fail")])
        if name == "ci_rerun":
            pr = pr_of(s, a)
            pr["runs"].pop(w.head_sha(pr), None)
            return ref(s, pr, rerun=[a.get("check") or "tests"])
        if name == "t3_background_wait":
            return dict(matched=a["taskIds"], unmatched=[])
        if name == "send_to_user":
            return dict(sentMessage=a["message"])
        if name == "html_preview":
            return dict(ok=True, note="Rendered at 728px and 360px. No overflow.")
        if name == "html_render":
            return dict(htmlRender=dict(attachmentId="html-1", title=a.get("title")),
                        message="Shown to the reader above your reply. Don't mention or describe the page; reply with only what it doesn't already say.")
        if name == "t3_thread_list":
            return dict(threads=s.get("threads", []), nextCursor=None)
        if name == "t3_thread_read":
            for t in s.get("threads", []):
                if t["id"] == a["threadId"]:
                    return t
            for t in s["tasks"].values():
                if t["id"].replace("node:", "thread:") == a["threadId"]:
                    return dict(threadId=a["threadId"], status=t["status"], messages=[dict(role="user", text=t["task"])] + ([] if t["status"] == "running" else [dict(role="assistant", text=t["reply"])]))
            fail("thread_not_found", "No thread with this id.")
        if name.startswith("preview_"):
            fail("preview_unsupported", "preview_open is unsupported: no desktop client is attached to this environment.")
        fail("unavailable", f"{name} is not available on this server.")


def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    m = json.loads(line)
    method, mid = m.get("method"), m.get("id")
    if method == "initialize":
        send(dict(jsonrpc="2.0", id=mid, result=dict(protocolVersion=m["params"]["protocolVersion"], capabilities=dict(tools={}),
                                                     serverInfo=dict(name="T3 Code", version="0.1.18-nightly.20261224.6720"))))
    elif method == "tools/list":
        send(dict(jsonrpc="2.0", id=mid, result=dict(tools=[
            dict(name=n, **t, **({"_meta": {"anthropic/alwaysLoad": True}} if n in ALWAYS else {})) for n, t in TOOLS.items()])))
    elif method == "tools/call":
        name, args = m["params"]["name"], m["params"].get("arguments") or {}
        try:
            out = call(name, args)
            w.log("t3", name, args, out)
            send(dict(jsonrpc="2.0", id=mid, result=dict(content=[dict(type="text", text=json.dumps(out, ensure_ascii=False))])))
        except Exception as e:  # a refusal or a bug in the fake: the agent sees an error either way, the log says which
            w.log("t3", name, args, error=str(e) if isinstance(e, Refused) else f"FAKE BUG {e!r}")
            send(dict(jsonrpc="2.0", id=mid, result=dict(isError=True, content=[dict(type="text", text=f"Error: {e}")])))
    elif mid is not None:
        send(dict(jsonrpc="2.0", id=mid, result={}))
