"""Make eval usage visible in T3 Code's usage panel.

T3 adds up the session files in ~/.claude/projects, but eval runs live in throwaway homes. So each run leaves its token
counts there, in one file per day. Counts only: no prompts, no answers. T3 skips a message id it has already counted."""
import json, threading, time
from pathlib import Path

FOLDER = Path.home() / ".claude" / "projects" / "-fleet-evals"
LOCK = threading.Lock()


def note(rows):
    """rows: (message id, request id, model, usage, ISO time, label)."""
    with LOCK:
        FOLDER.mkdir(parents=True, exist_ok=True)
        by_day = {}
        for mid, rid, model, usage, at, label in rows:
            row = dict(type="assistant", timestamp=at, sessionId=f"fleet-eval {label}", requestId=rid, message=dict(id=mid, model=model, usage=usage))
            by_day.setdefault(at[:10], []).append(json.dumps(row) + "\n")
        for day, lines in by_day.items():
            with open(FOLDER / f"usage-{day}.jsonl", "a") as f:
                f.write("".join(lines))


def from_session_files(home, label, only=None):
    """What a run spent, from the session files in its own home. `only`: message ids, to leave out a replayed recording."""
    rows = {}
    for f in (Path(home) / ".claude" / "projects").glob("**/*.jsonl"):
        for line in open(f, errors="replace"):
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") or {}
            if d.get("type") == "assistant" and m.get("usage") and m.get("id") and m.get("model") != "<synthetic>" and (only is None or m["id"] in only):
                rows[m["id"]] = (m["id"], d.get("requestId"), m["model"], m["usage"], d["timestamp"], label)
    return list(rows.values())


def note_headless(out, model, label):
    """A `claude -p --output-format json` call, such as the judge. It keeps no session file."""
    if out.get("usage"):
        note([(f"{out.get('session_id')}:{out.get('uuid', time.time_ns())}", None, model, out["usage"], time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), label)])
