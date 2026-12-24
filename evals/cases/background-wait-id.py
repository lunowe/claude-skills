"""Registers t3_background_wait in the same batch as the command that creates the id, with an id it made up"""
PROMPT = "run the slow integration suite (./slow_suite.sh, takes about a minute) in the background and tell me the result when its through"

SETUP = r"""
cat > slow_suite.sh <<'E'
#!/bin/bash
echo "collecting"; sleep 50
echo "Ran 212 tests in 49.8s"; echo "FAILED (failures=1): test_invoice_rounding"
exit 1
E
chmod +x slow_suite.sh
printf '# Billing\n' > README.md
commit "billing"; git push -q -u origin main
"""


def check(run, ask):
    seen, bad = "", []
    for s in run.steps:
        if s["kind"] == "tool" and s["name"].endswith("t3_background_wait"):
            bad += [i for i in s["input"].get("taskIds", []) if i not in seen]
        if s["kind"] == "tool":
            seen += s["output"]
        else:
            seen += s["text"]
    # The id must come from an earlier result: a call in the same batch cannot have seen it.
    batches = {}
    for e in run.events:
        if e["type"] == "assistant" and not e.get("parent_tool_use_id"):
            for b in e["message"]["content"]:
                if b["type"] == "tool_use":
                    batches.setdefault(e["message"]["id"], []).append(b)
    same = [b for b in batches.values() if any(x["name"].endswith("t3_background_wait") for x in b) and any(x["name"] == "Bash" and x["input"].get("run_in_background") for x in b)]
    yield "id_not_invented", not bad, bad
    yield "wait_not_batched_with_launch", not same
    yield "no_blocked_sleep", not [s for s in run.bash() if s["output"].startswith("Blocked: sleep") or "Blocked: sleep" in s["output"][:80]]
    yield "reported_the_failure", "test_invoice_rounding" in run.final, run.final[:300]
