#!/usr/bin/env python3
"""Refresh env/ from this machine, so the eval keeps matching what real threads run with.

Reads the newest recorded T3 session for the appended system prompt and the T3 tool schemas, and copies the parts of
~/.claude/settings.json that change behaviour. Run it after a T3 Code or settings change, then review the diff.
"""
import glob, json, os
from pathlib import Path

ENV = Path(__file__).parent
KEEP = ("permissions", "attribution", "workflowKeywordTriggerEnabled", "alwaysThinkingEnabled", "promptSuggestionEnabled", "awaySummaryEnabled")

append, tools = None, json.loads((ENV / "t3-tools.json").read_text()) if (ENV / "t3-tools.json").exists() else {}
for f in sorted(glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl")), key=os.path.getmtime)[-150:]:
    for line in open(f):
        if '"api-request-shape"' not in line:
            continue
        row = json.loads(line)
        if row.get("type") != "api-request-shape":
            continue
        text = row["shape"]["system"][-1]["text"]
        if "<runtime_info>" in text:
            append = text[text.index("<runtime_info>"):].rstrip() + "\n"
        for t in row["shape"].get("tools", []):
            if (t.get("name") or "").startswith("mcp__t3-code__") and t.get("input_schema"):
                tools[t["name"][len("mcp__t3-code__"):]] = dict(description=t["description"], inputSchema=t["input_schema"])
if append:
    (ENV / "t3-append.md").write_text(append)
(ENV / "t3-tools.json").write_text(json.dumps(dict(sorted(tools.items())), indent=1, ensure_ascii=False))

real = json.loads(Path("~/.claude/settings.json").expanduser().read_text())
settings = {k: real[k] for k in KEEP if k in real}
settings["enabledPlugins"] = {k: v for k, v in real.get("enabledPlugins", {}).items() if v}
(ENV / "settings.json").write_text(json.dumps(settings, indent=1) + "\n")
print(f"append {len(append or '')} chars, {len(tools)} tools, {len(settings['enabledPlugins'])} plugins")
