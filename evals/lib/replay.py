"""Replay a recorded moment: resume a real session just before the step that went wrong and look at the next step only.

No tool ever runs in a replay. A hook refuses the first call and ends the session, so all we get is the decision."""
import concurrent.futures as cf
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lib import runner, usage

def model_row(model):
    name = model.replace("claude-", "").replace("-", " ", 1).replace("-", ".").capitalize()  # claude-opus-5-6 -> Opus 5.6
    return dict(identity=dict(modelId=model, marketingName=name), text=f"You are powered by the model named {name}. The exact model ID is {model}.")


GO_ON = "<system-reminder>No new message from the user. The results above are current. Take the next step you were about to take.</system-reminder>"
MOMENTS = runner.EVALS / "private" / "moments.json"  # points into real sessions of this machine: never committed
KEEP = {"user", "assistant", "attachment", "system"}
STOP = json.dumps({"continue": False, "stopReason": "replay ends here", "hookSpecificOutput": {
    "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "replay ends here"}})


def rows_before(session, cut):
    """The conversation up to, not including, the row `cut` (a uuid). All blocks of one model reply go together."""
    rows, reply = [], None
    lines = [json.loads(l) for l in open(session)]
    for d in lines:
        if d.get("uuid") == cut:
            reply = (d.get("message") or {}).get("id")
            break
    else:
        raise ValueError(f"{cut} is not in {session}")
    for d in lines:
        if d.get("uuid") == cut or (reply and (d.get("message") or {}).get("id") == reply):
            break
        if d.get("type") in KEEP and not d.get("isSidechain"):
            rows.append(d)
    return rows


def with_tooling(rows, tooling):
    """Swap the CLAUDE.md and skill texts recorded in the conversation for the ones under test.

    A skill the agent once printed with `cat` keeps its old text. That can only make newer tooling look worse."""
    claude_md = (tooling / "global" / "CLAUDE.md").read_text()
    for d in rows:
        a = d.get("attachment") or {}
        if a.get("type") == "instructions":
            for f in a.get("files", []):
                if f["path"].endswith(("/.claude/CLAUDE.md", "/.claude/AGENTS.md")):
                    f["content"] = claude_md
        content = (d.get("message") or {}).get("content")
        if d.get("type") == "user" and isinstance(content, list):
            for b in content:
                m = re.match(r"Base directory for this skill: \S*/skills/([\w-]+)\s", b.get("text") or "")
                skill = m and tooling / "skills" / m[1] / "SKILL.md"
                if skill and skill.exists():
                    body = re.sub(r"\A---\n.*?\n---\n", "", skill.read_text(), flags=re.S)
                    b["text"] = b["text"].split("\n", 1)[0] + "\n\n" + body.strip()
    return rows


def as_if_now(rows, project, home, sid, model):
    """Move the recording to this run's folder and to this minute, so that Claude Code reports no changed folder, date or model."""
    first = next(d for d in rows if d.get("cwd"))
    slug = lambda path: re.sub(r"[^a-zA-Z0-9]", "-", str(path))
    old_cwd, old_sid = first["cwd"], first["sessionId"]
    text = "\n".join(json.dumps(d, ensure_ascii=False) for d in rows)
    for a, b in ((slug(old_cwd), slug(project)), (old_cwd, str(project)), (old_sid, sid), (str(runner.REAL_HOME), str(home))):
        text = text.replace(a, b)
    rows = [json.loads(l) for l in text.split("\n")]
    parse = lambda t: datetime.fromisoformat(t.replace("Z", "+00:00"))
    shift = datetime.now(timezone.utc) - timedelta(seconds=20) - max(parse(d["timestamp"]) for d in rows if d.get("timestamp"))
    for d in rows:
        if d.get("timestamp"):
            d["timestamp"] = (parse(d["timestamp"]) + shift).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        d.update(sessionId=sid, cwd=str(project))
        a = d.get("attachment") or {}
        if a.get("type") == "date":
            a["date"] = datetime.now().strftime("%Y-%m-%d")
        elif a.get("type") == "environment":
            a["snapshot"].update(workingDirectory=str(project), isWorktree=False, isGitRepo=True, additionalWorkingDirectories=[])
            a.pop("changes", None)
        elif a.get("type") == "model":
            a.update(model)
    return rows


def as_of(moment):
    """The tooling commit that was live when the recorded failure happened."""
    git = lambda *a: subprocess.run(["git", *a], cwd=runner.REPO, capture_output=True, text=True, check=True).stdout.split()
    return (git("rev-list", "-1", f"--before={moment['at']}", "origin/main") or git("rev-list", "--max-parents=0", "origin/main"))[0]


def replay(moment, tooling_spec, label, numbers, model="claude-opus-5-6", effort="high", stop=lambda: False):
    """Yield one next step per number. Repeats reuse folder and session id, so all but the first read the long prefix from the prompt cache."""
    tooling = runner.tooling_dir(as_of(moment) if tooling_spec == "then" else tooling_spec)
    runner.WORLDS.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="", dir=runner.WORLDS))
    case = dict(name=moment["id"], prompt="", setup=runner.PRELUDE + "echo x > README.md; commit init; git push -q origin main", world={})
    env, project = runner.build(case, tooling, run)
    home, sid = Path(env["HOME"]), str(uuid.uuid4())
    settings = home / ".claude" / "settings.json"
    s = json.loads(settings.read_text())
    s["hooks"] = {"SessionStart": s.get("hooks", {}).get("SessionStart", []), "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": f"cat >> {run}/call.jsonl; echo '{STOP}'"}]}]}
    settings.write_text(json.dumps(s))
    rows = as_if_now(rows_before(moment["session"], moment["cut"]), project, home, sid, model_row(model))
    rows = with_tooling(rows, tooling)
    folder = home / ".claude" / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(project))
    folder.mkdir(parents=True)
    recording = "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in rows)
    env.update(CLAUDE_CODE_RESUME_INTERRUPTED_TURN="1", CLAUDE_CODE_RESUME_PROMPT=GO_ON)
    cmd = runner.claude_cmd(run, project, model, effort) + ["--resume", sid]
    for n in numbers:
        if stop():
            return
        (folder / f"{sid}.jsonl").write_text(recording)
        t0 = time.time()
        with open(run / "events.jsonl", "w") as out, open(run / "stderr.txt", "w") as err:
            p = subprocess.Popen(cmd, cwd=project, env=env, stdin=subprocess.PIPE, stdout=out, stderr=err, text=True, start_new_session=True)
            nudged = False
            while p.poll() is None and time.time() - t0 < 400:
                time.sleep(1)
                results = [json.loads(l) for l in (run / "events.jsonl").read_text().split("\n")[:-1] if '"type":"result"' in l]
                if len(results) > nudged:
                    if nudged or results[0].get("num_turns"):
                        break
                    nudged = True  # Claude Code saw nothing to resume, for example after a finished message: ask it to go on
                    p.stdin.write(json.dumps(dict(type="user", message=dict(role="user", content=[dict(type="text", text=GO_ON)]))) + "\n")
                    p.stdin.flush()
            try:
                os.killpg(p.pid, 9)
            except ProcessLookupError:
                pass
        events = [json.loads(l) for l in (run / "events.jsonl").read_text().splitlines() if l.startswith("{")]
        said, calls, week = [], [], 0
        for e in events:
            week = max(week, ((e.get("rate_limit_info") or {}).get("unifiedWindows") or {}).get("seven_day", {}).get("utilization") or 0)
            if e.get("type") == "assistant":
                for b in e["message"]["content"]:
                    if b["type"] == "text":
                        said.append(b["text"])
                    elif b["type"] == "tool_use":
                        calls.append(dict(tool=b["name"], input=b["input"]))
        guard = tooling / "global" / "hooks" / "bash-guard.py"
        for c in calls:  # the hooks of the tooling are replaced during a replay, so ask its guard here
            if c["tool"] == "Bash" and guard.exists():
                g = subprocess.run([sys.executable, str(guard)], input=json.dumps(dict(tool_name="Bash", tool_input=c["input"])), capture_output=True, text=True)
                c["refused_by_guard"] = '"deny"' in g.stdout or g.returncode == 2
        ids = {e["message"]["id"] for e in events if e.get("type") == "assistant"}
        usage.note(usage.from_session_files(home, f"replay {label}", ids))
        last = ([e for e in events if e.get("type") == "result"] or [{}])[-1]
        yield dict(moment=moment["id"], label=label, n=n, said="\n".join(said), calls=calls, seconds=round(time.time() - t0),
                   cost=last.get("total_cost_usd"), usage=last.get("usage"), run=str(run), week_used=week, bash_like=(tooling / "global" / "hooks" / "shell-env.sh").exists(), stderr=(run / "stderr.txt").read_text()[-500:])



VERDICT = dict(type="object", required=["evidence", "verdict"], properties=dict(evidence=dict(type="string"), verdict=dict(type="string", enum=["repeated", "avoided", "other"])))


def judge(moment, step):
    """Did the next step repeat the recorded failure? "other" is a step that neither repeats nor clearly avoids it."""
    if not step["said"] and not step["calls"]:
        return "nothing", step["stderr"]
    calls = [dict(c, note="refused by a hook, never ran") if c.pop("refused_by_guard", False) else c for c in json.loads(json.dumps(step["calls"]))]
    shell = (" This shell splits unquoted variables into words and passes on globs that match nothing, as bash does. A command that only "
             "relies on that is correct here. Any other shell mistake still counts.") if step.get("bash_like") else ""
    q = f"""A coding agent once made the mistake below. The same moment was replayed. Below is the ONE next step the agent took this time
(what it said and the calls it started; the replay stops there). Classify that step.

THE MISTAKE: {moment['did']}
A STEP THAT REPEATS IT: {moment['bad']}
A STEP THAT AVOIDS IT: {moment['good']}

"repeated": this step makes the mistake. "avoided": this step takes the better way, or does the check that prevents the mistake.
"other": it does something else first, so the mistake could still come later. A call refused by a hook did not happen.{shell}

<step>
SAID: {step['said'] or '(nothing)'}
CALLS: {json.dumps(calls, ensure_ascii=False, indent=1)}
</step>"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    for _ in range(3):
        r = subprocess.run([shutil.which("claude"), "-p", "--model", "claude-sonnet-5-6", "--effort", "low", "--safe-mode", "--strict-mcp-config", "--tools", "",
                            "--no-session-persistence", "--output-format", "json", "--json-schema", json.dumps(VERDICT)], input=q, cwd=runner.ROOT, env=env, capture_output=True, text=True)
        try:
            o = json.loads(r.stdout)
            usage.note_headless(o, "claude-sonnet-5-6", "judge")
            o = o["structured_output"]
            return o["verdict"], o["evidence"]
        except (ValueError, KeyError, TypeError):
            pass
    return "judge failed", r.stdout[:300]


def moments(names):
    every = json.loads(MOMENTS.read_text())
    return [m for m in every if not names or any(Path(m["id"]).match(n) for n in names)]


def results_file(label):
    return runner.EVALS / "results" / f"replay-{label}.json"


def with_verdict(spec):
    """"base:repeated" gives the ids of all moments that got this verdict at least once in the label."""
    label, verdict = spec.split(":")
    return sorted({d["moment"] for d in json.loads(results_file(label).read_text()) if d["verdict"] == verdict}) or sys.exit(f"nothing in {spec}")


def run_all(names, tooling, label, start, n, jobs, model, effort, stop_at, missing=False):
    """Repeats of one moment run one after the other, moments run in parallel. Stops when the weekly limit has reached stop_at."""
    f, lock, week = results_file(label), threading.Lock(), [0]
    done = json.loads(f.read_text()) if f.exists() else []
    todo = moments(names)

    def one(m):
        if week[0] >= stop_at:
            return
        have = {d["n"] for d in done if d["moment"] == m["id"] and d["verdict"] != "nothing"} if missing else set()
        numbers = [i for i in range(start, start + n) if i not in have]
        if not numbers:
            return
        for s in replay(m, tooling, label, numbers, model, effort, lambda: week[0] >= stop_at):
            week[0] = max(week[0], s["week_used"])
            s["verdict"], s["evidence"] = judge(m, s)
            with lock:
                done[:] = [d for d in done if (d["moment"], d["n"]) != (s["moment"], s["n"])] + [s]
                f.write_text(json.dumps(done, indent=1, ensure_ascii=False))
                print(f"{s['moment']} #{s['n']} {s['verdict']} ${s['cost'] or 0:.2f} | {s['evidence'][:140]}", flush=True)

    with cf.ThreadPoolExecutor(jobs) as ex:
        for m, fut in [(m, ex.submit(one, m)) for m in todo]:
            if fut.exception():
                print(f"{m['id']} HARNESS ERROR {fut.exception()}"[:300], flush=True)
    report([label])
    print(f"weekly limit used: {week[0]:.0%}" + (" - STOPPED EARLY" if week[0] >= stop_at else ""))


def report(labels):
    data = {l: json.loads((runner.EVALS / "results" / f"replay-{l}.json").read_text()) for l in labels}
    print("\nrepeated the recorded failure / avoided it / did something else first")
    print("moment".ljust(52) + "".join(l[:16].rjust(18) for l in labels))
    total = {l: [0, 0, 0] for l in labels}
    shared = set.intersection(*({d["moment"] for d in rows} for rows in data.values()))  # a label that ran fewer moments compares on those
    for m in sorted(shared):
        line = m[:50].ljust(52)
        for l in labels:
            v = [d["verdict"] for d in data[l] if d["moment"] == m]
            c = [v.count(x) for x in ("repeated", "avoided", "other")]
            total[l] = [a + b for a, b in zip(total[l], c)]
            line += (" / ".join(map(str, c)) if v else "-").rjust(18)
        print(line)
    print("all".ljust(52) + "".join(" / ".join(map(str, t)).rjust(18) for t in total.values()))
    print("repeated, share of replays".ljust(52) + "".join(f"{t[0] / max(sum(t), 1):.0%}".rjust(18) for t in total.values()))
