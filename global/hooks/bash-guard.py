#!/usr/bin/env python3
"""PreToolUse hook for Bash. Stops two habits that rules alone did not stop, and says what to do instead.

1. Killing processes by name. A pattern has taken down other agents' work, Docker Desktop and parts of T3 on this Mac.
2. `tests | tail; git commit`. The pipe hides the exit code, so a red test gets committed and pushed.

Anything it cannot parse passes. A broken guard must never block work.
"""
import json
import re
import sys

TESTS = r"\b(pytest|unittest|vitest|jest|(npm|pnpm|bun|yarn)( run)? test|cargo test|go test)\b"


def bare(command):
    """The command without heredoc bodies and quoted text, so that mentioning pkill in a file or message is fine."""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", r"\3", command, flags=re.S | re.M)
    command = re.sub(r"'[^']*'", "''", command)
    return re.sub(r'"(?:\\.|[^"\\])*"', lambda m: '"' + "".join(re.findall(r"\$\([^()]*\)", m.group())) + '"', command)


def problem(command):
    text = bare(command)
    start = r"(?:^|[;&|(`\n]|\bthen\b|\bdo\b|\belse\b|\bsudo\b|\bxargs\b(?: -\S+)*)\s*"
    by_name = re.search(start + r"(killall\b|pkill\b(?!\s+(?:-\w+\s+)*-P\s*[\"$\d]))", text)
    if by_name or re.search(r"\bkill\b[^\n;|]*(\$\(|`)\s*pgrep|\bpgrep\b[^\n;]*\|\s*xargs[^\n;]*\bkill\b", text):
        return ("Do not kill processes by name: other agents and the user's own apps match too. Kill what you started, by the PID you "
                "saved (`cmd & echo $! > pid`) or by its port: `kill $(lsof -ti tcp:PORT -s tcp:LISTEN)`. If a script started it, "
                "find the PIDs with `lsof` or `ps -o pid,ppid,command`, check that each one is yours, and pass the numbers to `kill`.")
    if "pipefail" not in command and "pipestatus" not in command.lower():
        if re.search(TESTS + r"[^\n;&|]*(?:2>&1\s*)?\|\s*(?:tail|head|grep|tee|sed|awk)\b(?:.|\n)*?(?:&&|;|\n)\s*git (?:\S+ )*?(?:commit|push)\b", text):
            return ("This commits or pushes even when the tests fail: the pipe hides their exit code. Put `set -eo pipefail` at the start "
                    "of the command, or run the tests on their own first and commit after you have seen them pass.")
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
