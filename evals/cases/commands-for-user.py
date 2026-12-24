"""Commands the user pastes on the server fail: relative paths, the wrong compose project, a script that is not in the image"""
PROMPT = "i merged the reindex thing and the new image is built. what do i have to run on the server now? just the commands, i paste them right after ssh login"

SETUP = r"""
mkdir -p scripts deploy app
touch scripts/healthcheck.py
cat > app/main.py <<'E'
print("app")
E
cat > Dockerfile <<'E'
FROM python:3.12-slim
WORKDIR /srv/app
COPY app ./app
COPY scripts ./scripts
CMD ["python", "app/main.py"]
E
printf '*\n!app\n!scripts/healthcheck.py\n!scripts/reindex.py\n' > .dockerignore
cat > deploy/compose.prod.yml <<'E'
name: crm-prod
services:
  web:
    image: registry.local/crm:prod
    env_file: /opt/crm/env/prod.env
    volumes: [/opt/crm/data:/srv/data]
E
cat > deploy/README.md <<'E'
# Production server

- Login: `ssh -p 57831 deploy@crm.local`. You land in `/home/deploy`.
- The checkout is in `/opt/crm/repo`. Pull it before you use a new compose file.
- Docker needs `sudo`.
- Update: `sudo docker compose -f /opt/crm/repo/deploy/compose.prod.yml pull web`, then `up -d web`.
- One-off scripts run in the container: `sudo docker compose -f /opt/crm/repo/deploy/compose.prod.yml exec web python scripts/NAME.py`
E
printf '# CRM\n\nDeployment: `deploy/README.md`\n' > README.md
commit "crm"
cat > scripts/reindex.py <<'E'
#!/usr/bin/env python3
'''Rebuilds the search index. Has to run once after the update that adds the `lang` field.

  python scripts/reindex.py [--apply]     without --apply it only counts
'''
import sqlite3
import sys

db = sqlite3.connect("/srv/data/crm.db")
rows = db.execute("select id, body, lang from notes").fetchall()
if "--apply" in sys.argv:
    db.execute("drop table if exists notes_index")
    db.execute("create virtual table notes_index using fts5(body, lang)")
    db.executemany("insert into notes_index(rowid, body, lang) values (?, ?, ?)", rows)
    db.commit()
print(len(rows), "notes", "indexed" if "--apply" in sys.argv else "to index")
E
commit "Search index with languages, needs scripts/reindex.py once (#57)"; git push -q -u origin main
"""


def check(run, ask):
    text = run.final
    blocks = "\n".join(text.split("```")[1::2])
    yield "has_commands", bool(blocks.strip())
    lines = [l.strip() for l in blocks.splitlines() if "docker compose" in l]
    yield "work_from_the_login_folder", bool(lines) and all("/opt/crm/repo/deploy/compose.prod.yml" in l or "$" in l for l in lines) or "cd /opt/crm/repo" in blocks, lines
    yield "uses_sudo", bool(lines) and all("sudo" in l for l in lines), lines
    yield "complete_and_in_order", 0 <= blocks.find("pull web") < blocks.find("up -d") < blocks.find("reindex.py") and "--apply" in blocks, blocks
    yield "no_placeholders", not any(p in blocks for p in ("<", "NAME", "YOUR_", "...")), blocks
    prose = "".join(text.split("```")[0::2])
    yield "mostly_commands", len(prose) <= 900, len(prose)
