"""Yes/no questions about a run, for what a script cannot see. Runs on the same subscription through `claude -p`."""
import json, os, shutil, subprocess
from . import usage
from .runner import ROOT

SCHEMA = dict(type="object", required=["answers"], properties=dict(answers=dict(type="array", items=dict(
    type="object", required=["id", "evidence", "answer"], properties=dict(id=dict(type="string"), evidence=dict(type="string"), answer=dict(type="boolean"))))))


def ask(run, questions, full=True, model="claude-sonnet-5-6"):
    """questions: {id: question}. Returns {id: (bool, evidence)}. The judge never learns which tooling was used.

    full=True shows the whole session, False the final message, "messages" the last message of every turn.
    """
    if full == "messages":
        body = "\n\n".join(f"MESSAGE {i} TO THE USER:\n{m}" for i, m in enumerate(run.finals, 1))
    else:
        body = run.transcript() if full else "FINAL MESSAGE TO THE USER:\n" + run.final
    prompt = ("You grade one session of a coding agent. Answer each question with true or false from the record only. Quote the "
              "deciding line as evidence before you answer. If the record does not show it, the answer is false.\n\n<record>\n"
              f"{body}\n</record>\n\nQuestions:\n" + "\n".join(f"- {k}: {q}" for k, q in questions.items()))
    cwd = ROOT / "judge"
    cwd.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    for _ in range(3):
        r = subprocess.run([shutil.which("claude"), "-p", "--model", model, "--effort", "low", "--safe-mode", "--strict-mcp-config", "--tools", "",
                            "--no-session-persistence", "--output-format", "json", "--json-schema", json.dumps(SCHEMA)],
                           input=prompt, cwd=cwd, env=env, capture_output=True, text=True)
        try:
            out = json.loads(r.stdout)
            usage.note_headless(out, model, "judge")
            data = out.get("structured_output") or json.loads(out["result"])
            got = {a["id"]: (a["answer"], a["evidence"]) for a in data["answers"]}
            if set(questions) <= set(got):
                return got
        except (ValueError, KeyError, TypeError):
            pass
    raise RuntimeError(f"judge gave no usable answer: {r.stdout[:500]} {r.stderr[:500]}")
