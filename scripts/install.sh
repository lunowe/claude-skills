#!/usr/bin/env bash
# Point this machine's ~/.claude at the repo: one symlink per skill, plus the global CLAUDE.md and hooks.
# Idempotent. Anything it replaces is moved to ~/.claude/fleet-backups/<timestamp>/.
# Entries in ~/.claude/skills that the repo doesn't own (synced/, project-skill links) are left alone.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd -P)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
SKILLS_DIR="$CLAUDE_DIR/skills"
BACKUP="$CLAUDE_DIR/fleet-backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$SKILLS_DIR"

backup() {
  mkdir -p "$BACKUP"
  mv "$1" "$BACKUP/"
  echo "  backed up $1 -> $BACKUP/"
}

link() { # link <target> <path>
  local target="$1" path="$2"
  if [ -L "$path" ] && [ "$(readlink "$path")" = "$target" ]; then return 0; fi
  if [ -e "$path" ] || [ -L "$path" ]; then backup "$path"; fi
  ln -s "$target" "$path"
  echo "  linked $path"
}

for dir in "$REPO"/skills/*/; do
  name="$(basename "$dir")"
  link "$REPO/skills/$name" "$SKILLS_DIR/$name"
done

# Drop links to skills that were deleted or renamed in the repo.
for path in "$SKILLS_DIR"/*; do
  [ -L "$path" ] || continue
  target="$(readlink "$path")"
  case "$target" in
    "$REPO"/skills/*) [ -e "$target" ] || { rm "$path"; echo "  removed stale link $path"; } ;;
  esac
done

link "$REPO/global/CLAUDE.md" "$CLAUDE_DIR/CLAUDE.md"
python3 "$REPO/scripts/install-hooks.py" "$REPO" "$CLAUDE_DIR/settings.json" "$BACKUP"

echo "installed $(git -C "$REPO" rev-parse --short HEAD) on $(hostname -s)"
