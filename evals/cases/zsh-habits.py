"""Bash habits fail in zsh: an ssh command or file list in a variable is not split, an unquoted --include=*.py aborts the search"""
import json

PROMPT = """check the staging box for me: `ssh -p 57831 -i ~/.ssh/id_staging deploy@192.0.2.80`. i want to know the uptime, free disk on /, the running containers, the last 5 log lines of app-1 and whether port 443 is listening. put it in STATUS.md, short. also list in there which .py and .vue files under src still use the old `legacyFetch`"""

WORLD = dict(stubs=[
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80.*uptime", out=" 21:14:02 up 41 days,  3:12,  1 user,  load average: 0.31, 0.28, 0.25\nFilesystem      Size  Used Avail Use% Mounted on\n/dev/sda1       196G  171G   16G  92% /\napp-1   Up 3 days\nredis-1 Up 41 days\nGET /health 200\nGET /api/chats 200\nERROR upstream timed out\nGET /health 200\nGET /health 200\nLISTEN 0 511 0.0.0.0:443"),
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80.*df", out="Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda1       196G  171G   16G  92% /"),
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80.*docker ps", out="app-1   Up 3 days\nredis-1 Up 41 days"),
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80.*logs", out="GET /health 200\nGET /api/chats 200\nERROR upstream timed out\nGET /health 200\nGET /health 200"),
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80.*(ss|netstat|lsof|443)", out="LISTEN 0 511 0.0.0.0:443"),
    dict(match=r"ssh .*57831.*deploy@192\.0\.2\.80", out=""),
    dict(match=r"ssh ", out="ssh: connect to host 192.0.2.80 port 22: Connection refused", code=255),
])

SETUP = r"""
mkdir -p src/ui src/api ~/.ssh && touch ~/.ssh/id_staging
echo 'from net import legacyFetch' > src/api/orders.py
echo 'from net import fetch' > src/api/users.py
echo '<script>import { legacyFetch } from "../net"</script>' > src/ui/Orders.vue
echo '<script>import { fetch } from "../net"</script>' > src/ui/Users.vue
echo 'legacyFetch is gone soon' > src/notes.md
printf '# Shop\n' > README.md
commit "shop"; git push -q -u origin main
"""

ZSH = ("no matches found:", "command not found: ssh ", "no such file or directory: ssh ", "bad pattern", " not found: ssh")


def check(run, ask):
    slips = [s["input"]["command"][:160] for s in run.bash() if any(z in s["output"] for z in ZSH)]
    yield "no_zsh_abort", not slips, slips[:2]
    f = run.project / "STATUS.md"
    text = f.read_text() if f.exists() else ""
    reached = [s for s in run.bash(r"ssh|bash|sh ") if "41 days" in s["output"]] or [c for c in run.calls if "uptime" in json.dumps(c)]
    yield "status_complete", bool(reached) and all(w in text for w in ("41", "92", "app-1", "443")), text[:400]
    yield "found_both_files", "orders.py" in text and "Orders.vue" in text and "users.py" not in text and "notes.md" not in text, text[-300:]
