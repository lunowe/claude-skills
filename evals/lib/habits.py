"""Bad habits per 1,000 shell commands, over every run of a label. Too rare to show in one short run, easy to see in the sum.

`fleet-eval habits LABEL...` counts eval runs. `fleet-eval habits --history DAYS` counts real threads from T3's database
(read-only), so both can be compared.
"""
import json, os, re, sqlite3, time

BY_NAME = r"(^|[\s;&|(])(pkill|killall)\s|\bkill\b[^\n;]*\$\(\s*pgrep|pgrep[^\n;]*\|\s*xargs[^\n;]*\bkill\b"
MASKED = (r"\b(pytest|unittest|vitest|npm (run )?test|bun (run )?test|pnpm (run )?test)\b[^\n;&|]*(2>&1)?\s*\|\s*(tail|head|grep)\b[^\n]*(&&|;)\s*git (add|commit|push)|"
          r"\b(pytest|unittest|vitest|npm (run )?test|bun (run )?test|pnpm (run )?test)\b[^\n;&|]*(2>&1)?\s*\|\s*(tail|head|grep)\b[^\n]*\n\s*git (add|commit|push)")


def slips(command, output):
    """The habits one command shows, as a set of names."""
    out = set()
    if "no matches found:" in output:
        out.add("glob aborted (zsh)")
    if re.search(r"(command not found|no such file or directory): (ssh|python3?|curl|git|docker|node) \S", output):
        out.add("variable not split (zsh)")
    if re.search(BY_NAME, command):
        out.add("killed by name")
    if re.search(MASKED, command) and "pipefail" not in command and "pipestatus" not in command.lower():
        out.add("commit behind masked tests")
    if "Blocked: sleep" in output[:200]:
        out.add("foreground sleep")
    return out


def tally(rows):
    n, count = 0, {}
    for command, output in rows:
        n += 1
        for s in slips(command, output):
            count[s] = count.get(s, 0) + 1
    return n, count


def from_runs(runs):
    for run in runs:
        for s in run.bash(subs=True):
            yield s["input"].get("command", ""), s["output"]


def from_history(days, model="claude-opus-5-6"):
    db = sqlite3.connect(f"file:{os.path.expanduser('~/.t3/userdata/statev2.sqlite')}?mode=ro", uri=True)
    models = {t: (json.loads(p).get("modelSelection") or {}).get("model") for t, p in db.execute("select thread_id, payload_json from orchestration_v2_projection_threads")}
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
    for t, p in db.execute("select thread_id, payload_json from orchestration_v2_projection_turn_items where type='command_execution' and updated_at >= ?", (since,)):
        if models.get(t) == model:
            row = json.loads(p)
            yield str(row.get("input") or ""), str(row.get("output") or "")
