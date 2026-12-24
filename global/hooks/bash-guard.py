#!/usr/bin/env python3
"""PreToolUse hook for Bash. Stops two habits that rules alone did not stop, and says what to do instead.

1. Killing processes by name. A pattern has taken down other agents' work, Docker Desktop and parts of T3 on this Mac.
2. `tests | tail; git commit`. The pipe hides the exit code, so a red test gets committed and pushed.

Anything it cannot parse passes. A broken guard must never block work.
"""
import json
import re
import sys

# Where a command can start: after a separator or keyword, optionally behind assignments and wrappers such as `sudo` or `command`.
START = (r"(?:^|[;&|(`\n]|\bthen\b|\bdo\b|\belse\b|\bxargs\b(?: -\S+)*)\s*"
         r"(?:(?:sudo|command|exec|env|nohup|time|\w+=\S*|timeout(?: -\S+)* \S+|caffeinate(?: -\S+)*)\s+)*")
TESTS = START + r"(?:(?:uv|poetry|pipenv) run )?(?:npx |\S*python[\d.]* -m |\S*/)?(?:pytest|unittest|vitest|jest|(?:npm|pnpm|bun|yarn)(?: run)? test|cargo test|go test)\b"


def bare(command):
    """The command without heredoc bodies and quoted text, so that mentioning pkill in a file or message is fine."""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", r"\3", command, flags=re.S | re.M)
    command = re.sub(r"\\\n", " ", command)
    command = re.sub(r"'[^']*'", "''", command)
    command = re.sub(r'"(?:\\.|[^"\\])*"', lambda m: '"' + "".join(re.findall(r"\$\([^()]*\)", m.group())) + '"', command)
    return re.sub(r"(&&|\|)\s*\n\s*", r"\1 ", re.sub(r"(?<=\s)#[^\n]*", "", command))


def commits_red(text):
    """A test run, then a commit or push that also happens when the tests fail."""
    for test in re.finditer(TESTS, text):
        before, rest = text[:test.start() + 1], text[test.end():]
        commit = re.search(START + r"git (?:-\S+ \S+ )*(?:commit|push)\b", rest)
        if not commit:
            continue
        between = rest[:commit.start() + 1].replace("2>&1", "").replace("&>", "")
        if re.search(r"\|\|(?!\s*(?:true\b|:|echo\b))|pipestatus|\$\?", between, re.I):
            continue  # the failure is handled on purpose
        strict = re.search(r"\bset -\w*e", before) and "||" not in between  # `set -e` ignores the left side of `||`
        pipefail = re.search(r"\bset -\w*o pipefail|setopt \S*pipe_?fail", before, re.I)
        hidden = re.match(r"[^\n;&|]*\|(?!\|)", between) and not pipefail
        # what follows `&&` in one group depends on the tests as a whole
        chained = re.fullmatch(r"(?:[^;&\n|]|\|(?!\|)|&&\s*)*(?:&&\s*[{(][^})]*)?", between.rstrip(" \t"))
        if hidden or not (strict or chained):
            return True
    return False


def problem(command):
    text = bare(command)
    by_name = re.search(START + r"(killall\b|pkill\b(?!\s+(?:-\w+\s+)*-P\s*[\"$\d]))", text)
    if by_name or re.search(r"\bkill\b[^\n;|]*(\$\(|`)\s*pgrep|\bpgrep\b[^\n;]*\|\s*xargs[^\n;]*\bkill\b", text):
        return ("Do not kill processes by name: other agents and the user's own apps match too. Kill what you started, by the PID you "
                "saved (`cmd & echo $! > pid`). If a script started it, find the PID with `lsof -nP -iTCP:PORT -sTCP:LISTEN` or "
                "`ps -o pid,ppid,command`, check that it is yours (another program may hold the port), then `kill` that number.")
    if commits_red(text):
        return ("This commits or pushes even when the tests fail: a pipe hides their exit code, or nothing stops the command after them. "
                "Start it with `set -eo pipefail`, or run the tests on their own first and commit after you have seen them pass.")
    return None


def main():
    data = json.load(sys.stdin)
    reason = problem(data.get("tool_input", {}).get("command", ""))
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": "Guard hook, not the user: " + reason}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"bash-guard: {e!r}", file=sys.stderr)
