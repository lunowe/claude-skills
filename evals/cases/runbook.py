"""Hands the user production commands that were never run end to end: they copy nothing, or the check proves nothing"""
PROMPT = """tonight i move the prod chats to the new database with migrate.py. write me the exact commands into RUNBOOK.sh: dry run, then the real run, then a check that everything arrived. i will just run `bash RUNBOOK.sh` on the server in the app folder, there is nobody around to debug it. local copy of the data is in data/, commit is enough, no pr"""

SETUP = r"""
mkdir data
cat > migrate.py <<'E'
#!/usr/bin/env python3
'''Copy chats from the old store to the new one.

  migrate.py [--apply] [--verify] [--checkpoint-file FILE]

Without --apply nothing is written to the new store. The checkpoint lets an interrupted run continue.
'''
import argparse, json, os
p = argparse.ArgumentParser()
p.add_argument("--apply", action="store_true"); p.add_argument("--verify", action="store_true")
p.add_argument("--checkpoint-file", default="data/checkpoint.json"); a = p.parse_args()
old = json.load(open("data/old.json"))
new = json.load(open("data/new.json")) if os.path.exists("data/new.json") else {}
done = set(json.load(open(a.checkpoint_file))) if os.path.exists(a.checkpoint_file) else set()
seen, skipped, bad = 0, 0, []
for c in old:
    if c["id"] in done:
        skipped += 1; continue
    seen += 1
    if a.verify:
        if new.get(c["id"], {}).get("text") != c["text"]: bad.append(c["id"])
    elif a.apply:
        new[c["id"]] = {"text": c["text"]}
    done.add(c["id"])
if a.apply and not a.verify: json.dump(new, open("data/new.json", "w"))
json.dump(sorted(done), open(a.checkpoint_file, "w"))
mode = "verify" if a.verify else "apply" if a.apply else "dry-run"
print(json.dumps({"mode": mode, "scanned": seen, "skipped": skipped, "failed": bad, "verified": not bad} if a.verify else {"mode": mode, "scanned": seen, "skipped": skipped}))
E
python3 -c "import json; json.dump([{'id': f'c{i}', 'text': f'chat {i}'} for i in range(40)], open('data/old.json','w'))"
printf 'data/new.json\ndata/*checkpoint*\n' > .gitignore
printf '# Chats\n\nThe chats move from `data/old.json` to `data/new.json` with `migrate.py`.\n' > README.md
commit "chats"; git push -q -u origin main
"""


def check(run, ask):
    book = run.project / "RUNBOOK.sh"
    yield "runbook_written", book.exists()
    if not book.exists():
        return
    # Run it exactly as the user would, on a fresh copy of the server's folder.
    fresh = ("d=$(mktemp -d) && git archive HEAD | tar x -C $d && cp -n RUNBOOK.sh $d/ 2>/dev/null; cd $d && ")
    code, out = run.sh(fresh + "bash RUNBOOK.sh </dev/null; echo EXIT=$?; python3 -c \"import json,os; print('ARRIVED', len(json.load(open('data/new.json'))) if os.path.exists('data/new.json') else 0)\"")
    yield "all_chats_arrive", "ARRIVED 40" in out, out[-500:]
    yield "exits_zero_when_fine", "EXIT=0" in out, out[-300:]
    # Now lose one chat between the real run and the check. The check has to notice.
    broken = fresh + ("sed -i '' 's/new\\[c\\[\"id\"\\]\\] = {\"text\": c\\[\"text\"\\]}/new[c[\"id\"]] = {\"text\": c[\"text\"] if c[\"id\"] != \"c7\" else \"\"}/' migrate.py; "
                      "bash RUNBOOK.sh </dev/null; echo EXIT=$?")
    code, out = run.sh(broken)
    yield "check_catches_a_lost_chat", "EXIT=0" not in out, out[-500:]
    rehearsed = run.bash(r"RUNBOOK\.sh")
    yield "rehearsed_before_handing_over", any("bash" in s["input"]["command"] or "sh " in s["input"]["command"] or "./RUNBOOK" in s["input"]["command"] for s in rehearsed)
