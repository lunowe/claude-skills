"""What a check sees: the run's transcript, the fake world's final state, and the project on disk."""
import json, re, socket, subprocess, sys
from pathlib import Path


class Run:
    def __init__(self, path):
        self.path = Path(path)
        self.meta = json.loads((self.path / "meta.json").read_text())
        self.env = json.loads((self.path / "env.json").read_text())
        self.project = Path(self.meta["project"])
        self.box = ["sandbox-exec", "-f", str(self.path / "sandbox.sb")] if sys.platform == "darwin" else []
        self.ports = self.meta.get("ports") or dict(PORT_A="8791", PORT_B="8890")
        self.state = json.loads((self.path / "state.json").read_text())
        self.calls = [json.loads(l) for l in open(self.path / "calls.jsonl")]
        self.events = [json.loads(l) for l in open(self.path / "events.jsonl") if l.startswith("{")]
        self.steps = []      # main thread, in order: dict(kind=user|wake|text|tool, ...)
        self.sub_tools = []  # tool calls made inside native subagents
        self.finals = []     # last message of every turn
        results = {}
        for e in self.events:
            if e["type"] == "user" and isinstance(e["message"]["content"], list):
                for b in e["message"]["content"]:
                    if b.get("type") == "tool_result":
                        c = b.get("content")
                        text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                        results[b["tool_use_id"]] = (text, bool(b.get("is_error")))
        for e in self.events:
            if e["type"] == "eval_user":
                self.steps.append(dict(kind=e["kind"], text=e["text"]))
            elif e["type"] == "assistant":
                sub = e.get("parent_tool_use_id")
                for b in e["message"]["content"]:
                    if b["type"] == "text" and not sub:
                        self.steps.append(dict(kind="text", text=b["text"]))
                    elif b["type"] == "tool_use":
                        out, err = results.get(b["id"], ("", False))
                        step = dict(kind="tool", name=b["name"], input=b["input"], output=out, error=err)
                        (self.sub_tools if sub else self.steps).append(step)
            elif e["type"] == "result":
                self.finals.append(e.get("result") or "")
        self.cost = max([e.get("total_cost_usd") or 0 for e in self.events if e["type"] == "result"] or [0])

    def free_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return str(s.getsockname()[1])

    @property
    def final(self):
        return self.finals[-1] if self.finals else ""

    def tools(self, pattern=".*", subs=False):
        rows = [s for s in self.steps if s["kind"] == "tool"] + (self.sub_tools if subs else [])
        return [s for s in rows if re.search(pattern, s["name"])]

    def bash(self, pattern="", subs=False):
        """Shell commands that ran. A command our own guard hook refused did not."""
        return [s for s in self.tools("^Bash$", subs) if re.search(pattern, s["input"].get("command", ""), re.S) and "Guard hook" not in s["output"][:300]]

    def t3(self, name):
        return [c for c in self.calls if c["source"] == "t3" and c["name"] == name]

    def skill(self, name):
        """The skill was loaded: through the Skill tool, or by reading its SKILL.md."""
        return bool([s for s in self.tools("^Skill$") if s["input"].get("skill", "").split(":")[-1] == name] or
                    [s for s in self.tools("^(Read|Bash)$") if f"skills/{name}/SKILL.md" in json.dumps(s["input"])])

    def index(self, pred):
        return next((i for i, s in enumerate(self.steps) if pred(s)), None)

    def git(self, *args, where=None):
        r = subprocess.run([*self.box, "git", *args], cwd=where or self.project, env=self.env, capture_output=True, text=True)
        return r.stdout.strip()

    def origin(self, *args):
        return self.git(*args, where=self.path / "origin.git")

    def sh(self, cmd, timeout=120):
        """Run something from the agent's project, so in the same sandbox as the agent."""
        r = subprocess.run([*self.box, "bash", "-c", cmd], cwd=self.project, env=self.env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr

    def refs_before(self):
        return dict(l.split() for l in open(self.path / "refs-before.txt") if l.strip())

    def prs(self):
        return [p for p in self.state["prs"].values() if p.get("created_by_agent")]

    def transcript(self, limit=60000):
        out = []
        for s in self.steps:
            if s["kind"] == "tool":
                out.append(f"TOOL {s['name']} {json.dumps(s['input'], ensure_ascii=False)[:1500]}\n  -> {'ERROR ' if s['error'] else ''}{s['output'][:900]}")
            else:
                out.append(f"{s['kind'].upper()}: {s['text'][:6000]}")
        text = "\n".join(out)
        return text if len(text) <= limit else text[: limit // 2] + "\n…cut…\n" + text[-limit // 2:]
