#!/usr/bin/env bash
# Publish this repo and roll it out to every machine in fleet.conf.
#   scripts/sync.sh           pull --rebase, push, install here, then pull + install on every reachable host
#   scripts/sync.sh --status  only show which commit each host is on
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$REPO"
STATUS_ONLY=0
[ "${1:-}" = "--status" ] && STATUS_ONLY=1

if [ "$STATUS_ONLY" = 0 ]; then
  if [ -n "$(git status --porcelain)" ]; then
    echo "Uncommitted changes. Commit them, then rerun:" >&2
    git status --short >&2
    exit 1
  fi
  git pull --rebase --quiet
  git push --quiet
  "$REPO/scripts/install.sh"
fi

ORIGIN_URL="$(git remote get-url origin)"
HEAD_SHA="$(git rev-parse --short HEAD)"
ME="$(hostname -s)"
echo "fleet target: $HEAD_SHA"

failed=0
while read -r name host target port identity path <&3; do
  case "$name" in ''|\#*) continue ;; esac
  if [ "$host" = "$ME" ]; then
    echo "[$name] this machine: $(git rev-parse --short HEAD)"
    continue
  fi
  if [ "$target" = "-" ]; then
    echo "[$name] no ssh route from here; it picks up $HEAD_SHA on its next scripts/sync.sh"
    continue
  fi

  ssh_args=(-o BatchMode=yes -o ConnectTimeout=10)
  [ "$port" != "-" ] && ssh_args+=(-p "$port")
  [ "$identity" != "-" ] && ssh_args+=(-i "${identity/#\~/$HOME}")

  if result="$(ssh "${ssh_args[@]}" "$target" bash -s -- "$path" "$ORIGIN_URL" "$STATUS_ONLY" <<'REMOTE' 2>&1
set -euo pipefail
repo="${1/#\~/$HOME}"; origin="$2"; status_only="$3"
if [ "$status_only" = 1 ]; then
  [ -d "$repo/.git" ] && git -C "$repo" rev-parse --short HEAD || echo "not cloned"
  exit 0
fi
if [ -d "$repo/.git" ]; then
  git -C "$repo" pull --ff-only --quiet
else
  git clone --quiet "$origin" "$repo"
fi
"$repo/scripts/install.sh"
REMOTE
)"; then
    echo "[$name] ok: $(echo "$result" | tail -n 1)"
  else
    failed=1
    echo "[$name] FAILED:"
    echo "$result" | sed 's/^/    /'
  fi
done 3< "$REPO/fleet.conf"

exit "$failed"
