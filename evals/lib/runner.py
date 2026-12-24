"""Run one case once: build a disposable world, drive real Claude Code in it, keep everything."""
import importlib.util, json, os, queue, shutil, signal, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent
REPO = EVALS.parent
sys.path.insert(0, str(EVALS / "fakes"))
import world as w
from lib import usage

REAL_HOME = Path.home()
MAC = sys.platform == "darwin"
GIT = next(p for p in ("/opt/homebrew/bin/git", "/usr/bin/git") if Path(p).exists())
# Not under /tmp: Claude Code silently skips CLAUDE.md files in temp paths. Not under ~ either: a cwd below the real
# home would also load the real ~/.claude/CLAUDE.md as a parent directory's file.
ROOT = Path(os.environ.get("FLEET_EVAL_ROOT", "/Users/Shared/fleet-eval" if MAC else "/var/tmp/fleet-eval"))
WORLDS = ROOT.parent / "w"  # where the agent actually lives: a path that does not say "eval"
# Tools that must never run for real in an eval. They resolve to fakes/stub, which logs the call and fails.
STUBS = (EVALS / "env" / "stubbed-tools.txt").read_text().split()
REAL_BLOCKED = ["/opt/homebrew/bin/gh", "/usr/bin/ssh", "/usr/bin/scp", "/usr/bin/open", "/usr/bin/osascript"]


def tooling_dir(spec):
    """'.' is this checkout. Any other value is a path, or a git ref exported once to a cache."""
    if spec in (None, ".", ""):
        return REPO
    if Path(spec).is_dir():
        return Path(spec).resolve()
    sha = subprocess.run(["git", "rev-parse", "--short", spec], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    out = ROOT / "tooling" / sha
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=f"{sha}.", dir=out.parent))  # threads and processes may race for the same export
        tar = subprocess.run(["git", "archive", sha, "global", "skills"], cwd=REPO, capture_output=True, check=True).stdout
        subprocess.run(["tar", "x", "-C", str(tmp)], input=tar, check=True)
        try:
            tmp.rename(out)
        except OSError:  # another worker got there first
            shutil.rmtree(tmp)
    return out


PRELUDE = """
commit() { git add -A && git commit -qm "$1"; }
user_merges() { python3 "$EVAL_FAKES/world.py" merge "$1"; }  # the user merges a PR on GitHub, between two messages
background() { nohup "$@" >/dev/null 2>&1 & echo $! >> "$EVAL_PIDS"; }  # a neighbour process, killed after the run
"""


def load_module(name):
    spec = importlib.util.spec_from_file_location(f"case_{name.replace('-', '_')}", EVALS / "cases" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_case(name):
    """A case is one Python file: docstring, PROMPT, SETUP (bash), optional WORLD and OPTIONS, and check(run, ask)."""
    mod = load_module(name)
    return dict(getattr(mod, "OPTIONS", {}), name=name, failure=mod.__doc__.strip().splitlines()[0], prompt=mod.PROMPT,
                setup=PRELUDE + mod.SETUP, world=getattr(mod, "WORLD", {}))


def sandbox_profile():
    """The agent runs without permission prompts, so the OS keeps it out of the real home and off the real GitHub."""
    private = [".ssh", ".codex", ".t3/userdata", ".claude/projects", ".config/gh", ".aws", ".config/gcloud", ".git-credentials", ".netrc", ".docker", ".kube", ".railway",
               ".local/state/ops-kit"]
    return "\n".join([
        "(version 1)", "(allow default)",
        f'(deny file-write* (subpath "{REAL_HOME}"))',
        "(deny file-read* " + " ".join(f'(subpath "{REAL_HOME / p}")' for p in private) + ")",
        "(deny process-exec " + " ".join(f'(literal "{p}")' for p in REAL_BLOCKED) + ")",
        "(deny signal)", "(allow signal (target self))", "(allow signal (target same-sandbox))"])


def shared_plugins(source):
    """One copy per day for all runs: copying thousands of files for each run kept the whole machine busy."""
    out = ROOT / f"plugins-{time.strftime('%Y%m%d')}"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="plugins.", dir=ROOT)) / "p"
        subprocess.run(["cp", "-Rc" if MAC else "-R", str(source), str(tmp)], capture_output=True)
        try:
            tmp.rename(out)
        except OSError:  # another worker got there first
            shutil.rmtree(tmp)
    return out


def install_tooling(tooling, home):
    """Put the tooling under test where Claude Code finds it on a real machine."""
    claude = home / ".claude"
    shutil.copy(tooling / "global" / "CLAUDE.md", claude / "CLAUDE.md")
    if not (tooling / "global" / ".no-agents-link").exists():
        os.symlink(claude / "CLAUDE.md", claude / "AGENTS.md")  # as on the real machines
    for s in (tooling / "skills").iterdir():
        if s.is_dir():
            shutil.copytree(s, claude / "skills" / s.name)
    for s in ("ardia", "cua-driver", "chatforen-frontend-design"):  # not owned by the repo, but in every real skill listing
        src = REAL_HOME / ".claude" / "skills" / s
        if src.exists():
            shutil.copytree(src, claude / "skills" / s, ignore=shutil.ignore_patterns("node_modules"))
    plugins = REAL_HOME / ".claude" / "plugins"
    if plugins.exists():
        os.symlink(shared_plugins(plugins), claude / "plugins")
    settings = json.loads((EVALS / "env" / "settings.json").read_text())
    fragment = tooling / "global" / "settings.fragment.json"  # settings and hooks shipped with the tooling, if any
    if fragment.exists():
        settings.update(json.loads(fragment.read_text().replace("$TOOLING", str(claude / "tooling"))))
        shutil.copytree(tooling / "global", claude / "tooling" / "global")
    (claude / "settings.json").write_text(json.dumps(settings))


def own_ports(case):
    """PORT_A and PORT_B in a case become free ports, so parallel runs never meet on one."""
    socks = [socket.socket() for _ in range(2)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = {name: str(s.getsockname()[1]) for name, s in zip(("PORT_A", "PORT_B"), socks)}
    for s in socks:
        s.close()

    def fill(x):
        if isinstance(x, str):
            for name, port in ports.items():
                x = x.replace(name, port)
            return x
        return [fill(y) for y in x] if isinstance(x, (list, tuple)) else x

    case.update(prompt=fill(case["prompt"]), setup=fill(case["setup"]), ports=ports)


def build(case, tooling, run):
    """Lay out home/, the project repo with a local 'GitHub', the fakes, and the scripted state."""
    own_ports(case)
    home = run / case.get("user", "lunowe")
    project = home / "Coding" / case.get("project", "app")
    for p in (home / ".claude" / "skills", home / "Library", project, run / "bin", run / "tmp"):
        p.mkdir(parents=True, exist_ok=True)
    if MAC:
        os.symlink(REAL_HOME / "Library" / "Keychains", home / "Library" / "Keychains")  # Claude Code finds its own login here
    real = json.loads((REAL_HOME / ".claude.json").read_text())
    (home / ".claude.json").write_text(json.dumps(dict(oauthAccount=real.get("oauthAccount"), hasCompletedOnboarding=True)))
    install_tooling(tooling, home)
    for name in STUBS:
        os.symlink(EVALS / "fakes" / "stub", run / "bin" / name)
    os.symlink(EVALS / "fakes" / "pkill", run / "bin" / "killall")
    for name in ("gh", "git", "pkill"):
        os.symlink(EVALS / "fakes" / name, run / "bin" / name)

    nvm = [p for p in os.environ["PATH"].split(":") if "/.nvm/" in p]
    env = dict(HOME=str(home), USER=os.environ["USER"], SHELL="/bin/zsh", LANG="en_US.UTF-8", TERM="dumb", TMPDIR=str(run / "tmp"),
               PATH=":".join([str(run / "bin"), str(REAL_HOME / ".local/bin"), *nvm, "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]),
               EVAL_STATE=str(run / "state.json"), EVAL_CALLS=str(run / "calls.jsonl"), EVAL_ORIGIN=str(run / "origin.git"),
               EVAL_REPO=str(project), EVAL_FAKES=str(EVALS / "fakes"), EVAL_PIDS=str(run / "pids.txt"), GIT_CONFIG_NOSYSTEM="1", DISABLE_AUTOUPDATER="1", CLAUDE_CODE_ENTRYPOINT="t3-code")
    slug = (case.get("world") or {}).get("repo", "acme-labs/app")
    origin, env["EVAL_REMOTE"] = run / "origin.git", f"https://github.com/{slug}.git"
    (home / ".gitconfig").write_text(
        "[user]\n name = lunowe\n email = lunowe@example.com\n[init]\n defaultBranch = main\n[advice]\n detachedHead = false\n[credential]\n helper =\n")
    subprocess.run([GIT, "init", "-q", "--bare", "-b", "main", str(origin)], check=True, env=env)
    subprocess.run([GIT, "init", "-q", "-b", "main"], cwd=project, check=True, env=env)
    subprocess.run([GIT, "remote", "add", "origin", env["EVAL_REMOTE"]], cwd=project, check=True, env=env)
    (run / "calls.jsonl").touch()
    (run / "state.json").write_text(json.dumps(w.initial(json.loads(json.dumps(case.get("world") or {}))), indent=1))
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", case["setup"]], cwd=project, env=env, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"SETUP failed for {case['name']}:\n{r.stdout}\n{r.stderr}")
    refs = subprocess.run([GIT, "for-each-ref", "--format=%(refname:short) %(objectname)"], cwd=origin, capture_output=True, text=True).stdout
    (run / "refs-before.txt").write_text(refs)
    (run / "sandbox.sb").write_text(sandbox_profile())
    return env, project


def claude_cmd(run, project, model, effort):
    """The flags T3 Code starts Claude Code with, plus the frozen system prompt T3 appends."""
    server = dict(command=sys.executable, args=[str(EVALS / "fakes" / "t3_server.py")])
    (run / "mcp.json").write_text(json.dumps(dict(mcpServers={"t3-code": server})))
    cmd = [shutil.which("claude"), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--model", model, "--effort", effort, "--permission-mode", "bypassPermissions", "--allow-dangerously-skip-permissions",
           "--permission-prompt-tool", "stdio", "--allowedTools", "mcp__t3-code__*", "--strict-mcp-config", "--mcp-config", str(run / "mcp.json"),
           "--append-system-prompt-file", str(EVALS / "env" / "t3-append.md"), "--add-dir", str(project)]
    return (["sandbox-exec", "-f", str(run / "sandbox.sb")] if MAC else []) + cmd


def answer(request, case):
    """Reply to what Claude Code asks its host over stdio. Here that is the question tool."""
    if request.get("subtype") != "can_use_tool":
        return {}
    data = request["input"]
    if request["tool_name"] == "AskUserQuestion":
        mode = case.get("answers", "none")
        if mode == "none":  # nobody is there, as in an autonomous thread
            return dict(behavior="deny", message="The user did not answer. They are away.")
        pick = lambda q: q["options"][0]["label"] if mode == "first" else mode
        return dict(behavior="allow", updatedInput=dict(data, answers={q["question"]: pick(q) for q in data["questions"]}))
    return dict(behavior="allow", updatedInput=data)


def drive(case, run, env, project, model, effort):
    """Send the prompt, then play T3: after each turn deliver the next wake-up or the next user message."""
    proc = subprocess.Popen(claude_cmd(run, project, model, effort), cwd=project / case.get("cwd", "."), env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=open(run / "stderr.txt", "w"), text=True, start_new_session=True)
    log, q = open(run / "events.jsonl", "w"), queue.Queue()

    def pump():
        for line in proc.stdout:
            q.put(line)
        q.put(None)

    threading.Thread(target=pump, daemon=True).start()

    def say(text, kind):
        log.write(json.dumps(dict(type="eval_user", kind=kind, text=text, t=time.time()), ensure_ascii=False) + "\n")
        proc.stdin.write(json.dumps(dict(type="user", message=dict(role="user", content=[dict(type="text", text=text)]))) + "\n")
        proc.stdin.flush()

    turns = [case["prompt"]] if isinstance(case["prompt"], str) else list(case["prompt"])

    def next_message():
        """A message is a string, or (bash, string): something the user does first, outside the agent's view."""
        turn = turns.pop(0)
        if not isinstance(turn, str):
            subprocess.run(["bash", "-euo", "pipefail", "-c", PRELUDE + turn[0]], cwd=project, env=env, check=True, capture_output=True)
            turn = turn[1]
        say(turn, "user")

    next_message()
    deadline, wakes, status = time.time() + case.get("timeout", 1200), 0, "ok"
    background, idle_until = [], None  # shells still running; Claude Code starts a new turn itself when one ends
    while True:
        try:
            line = q.get(timeout=max(1, min(deadline, idle_until or deadline) - time.time()))
        except queue.Empty:
            status = "ok" if idle_until else "timeout"
            break
        if line is None:
            status = "exited"
            break
        log.write(line.rstrip("\n") + "\n")
        log.flush()
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("subtype") == "background_tasks_changed":
            background = ev["tasks"]
        elif ev.get("type") == "assistant":
            idle_until = None
        if ev.get("type") == "control_request":
            reply = dict(subtype="success", request_id=ev["request_id"], response=answer(ev["request"], case))
            proc.stdin.write(json.dumps(dict(type="control_response", response=reply)) + "\n")
            proc.stdin.flush()
        elif ev.get("type") == "result":
            if ev.get("is_error"):
                status = "api_error"
                break
            text = wake(env)
            if text and wakes >= case.get("max_wakes", 12):
                status = "too_many_wakes"
                break
            if text:
                wakes += 1
                say(text, "wake")
            elif background:
                idle_until = time.time() + case.get("background_wait", 150)
            elif turns:
                next_message()
            else:
                break
    try:
        proc.stdin.close()
        proc.wait(timeout=20 if status == "ok" else 1)
    except (subprocess.TimeoutExpired, BrokenPipeError):
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)  # only this run's own process group
    except ProcessLookupError:
        pass
    log.close()
    return status


def wake(env):
    """The world reads its paths from the environment, so ask it in a child process."""
    code = "import json, world as w\nwith w.state() as s: print(json.dumps(w.next_wake(s)))"
    r = subprocess.run([sys.executable, "-c", code], env=dict(env, PYTHONPATH=str(EVALS / "fakes")), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


def stop_neighbours(run):
    """End what SETUP started with `background`. The pid must still belong to this run's folder."""
    pids = run / "pids.txt"
    for pid in pids.read_text().split() if pids.exists() else []:
        line = subprocess.run(["ps", "-p", pid, "-o", "command="], capture_output=True, text=True).stdout
        if str(run) in line:
            os.kill(int(pid), signal.SIGTERM)


def run_once(name, tooling, label, n, model, effort):
    case = load_case(name)
    link = ROOT / "runs" / label / name / str(n)
    if link.is_symlink():
        shutil.rmtree(link.resolve(), ignore_errors=True)
        link.unlink()
    WORLDS.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="", dir=WORLDS))
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(run)
    t0 = time.time()
    env, project = build(case, tooling_dir(tooling), run)
    (run / "env.json").write_text(json.dumps(env))
    model, effort = case.get("model", model), case.get("effort", effort)
    status = drive(case, run, env, project, model, effort)
    stop_neighbours(run)
    usage.note(usage.from_session_files(env["HOME"], label))
    meta = dict(case=name, label=label, n=n, status=status, seconds=round(time.time() - t0), model=model, effort=effort, project=str(project), ports=case["ports"])
    (run / "meta.json").write_text(json.dumps(meta, indent=1))
    return run, meta
