#!/bin/sh
# Before Sara starts: take the newest main from GitHub (only merged, CI-checked changes). Never stops her from starting.
cd "$(dirname "$0")" || exit 0
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || { echo "update: not on main, skipped"; exit 0; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "update: local changes, skipped"; exit 0; }
before=$(git rev-parse --short HEAD)
GIT_TERMINAL_PROMPT=0 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=10 pull -q --ff-only origin main \
  || { echo "update: no update (offline?), starting $before"; exit 0; }
after=$(git rev-parse --short HEAD)
[ "$before" = "$after" ] && { echo "update: up to date ($after)"; exit 0; }
echo "update: $before -> $after"
git diff --quiet "$before" "$after" -- requirements.txt || .venv/bin/pip install -q -r requirements.txt
