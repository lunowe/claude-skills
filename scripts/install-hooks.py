#!/usr/bin/env python3
"""Merge global/settings.fragment.json into Claude Code's settings.json. Used by install.sh.

Only entries that point into this repo are ours: they are replaced, everything else in the file stays as it is.
Usage: install-hooks.py <repo> <settings.json> <backup dir>
"""
import json, shlex, shutil, sys
from pathlib import Path

repo, path, backup = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
fragment = json.loads((repo / "global" / "settings.fragment.json").read_text())
for entry in (e for entries in fragment["hooks"].values() for e in entries):
    for h in entry["hooks"]:
        h["command"] = shlex.quote(h["command"].replace("$TOOLING", str(repo)))
settings = json.loads(path.read_text()) if path.exists() else {}
before = json.dumps(settings)

ours = {form for entries in fragment["hooks"].values() for e in entries for h in e["hooks"] for form in (h["command"], *shlex.split(h["command"]))}


def others(entry):
    return dict(entry, hooks=[h for h in entry.get("hooks", []) if h.get("command") not in ours])


hooks = {event: [e for e in map(others, entries) if e["hooks"]] for event, entries in settings.get("hooks", {}).items()}
for event, entries in fragment["hooks"].items():
    hooks.setdefault(event, []).extend(entries)
settings["hooks"] = {event: entries for event, entries in hooks.items() if entries}

if json.dumps(settings) != before:
    path = path.resolve()  # settings.json may itself be a link
    if path.exists():
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup / "settings.json")
        print(f"  backed up {path} -> {backup}/")
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    if path.exists():
        shutil.copymode(path, tmp)
    tmp.replace(path)
    print(f"  hooks installed in {path}")
