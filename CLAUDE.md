# claude-skills

Single source of truth for my Claude Code setup across the **fleet** (every machine in `fleet.conf`):

- `skills/<name>/` — my user-level skills.
- `global/CLAUDE.md` — my global instructions.
- `global/hooks/` with `global/settings.fragment.json` — hooks for every session: bash-like globs and word splitting in zsh, no killing by name, no commit behind hidden test failures.
- `evals/` — recreates failures from real threads and scores the tooling on them. See `evals/README.md`.

`scripts/install.sh` makes each machine's `~/.claude/skills/<name>` and `~/.claude/CLAUDE.md` symlinks into this repo and adds the hooks to `~/.claude/settings.json`, so an edit made through `~/.claude/...` is an edit to this repo.

## After every change: sync the fleet

Any change to `skills/`, `global/`, `fleet.conf` or `scripts/` (made here or through a `~/.claude` symlink from any project) ends with:

1. Commit it with a message naming the skill or file changed.
2. Run `scripts/sync.sh`. It pulls, pushes, re-installs here, then pulls and installs on every reachable host.
3. Done when every host line reports `ok` or `this machine` at the new commit. A `FAILED` host is reported to me with its output; fix it (usually local edits on that host blocking `pull --ff-only`) rather than leaving the fleet split.

`scripts/sync.sh --status` shows which commit each host is on without changing anything.

## Changing instructions

Before a change to `global/` or a delivery skill goes out, run the evals it touches on the old and the new commit (`evals/README.md`). Wording that sounds right often changes nothing, or breaks a neighbouring rule.

## Not owned here

- `~/.claude/skills/synced/` — Anthropic's own synced skills; managed by Claude, never copy them in.
- Project skills symlinked into `~/.claude/skills` (e.g. `chatforen-frontend-design` → the ChatforenVFL repo) belong to their project repo.

`install.sh` leaves both alone and backs up anything it replaces to `~/.claude/fleet-backups/<timestamp>/`.

## Adding a machine

1. On the new machine: `gh auth login`, then `git clone https://github.com/lunowe/claude-skills <path> && <path>/scripts/install.sh`.
2. Add a line to `fleet.conf` (`hostname -s` of that machine, ssh route from the Mac or `-`), commit, run `scripts/sync.sh`.

Hosts with ssh route `-` (the Mac) are updated by running `scripts/sync.sh` on them; from the Mac every other host is reachable.
