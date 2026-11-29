#!/bin/bash
# JARVIS: undo the last weekly upstream sync, the safe way: a new commit that reverts that merge
# (history is kept, the fork's app updater picks it up), then rebuild, restart and push.
# Usage: scripts/jarvis-rollback.sh            (asks before doing anything)
set -e
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin"
cd "$(dirname "$0")/.."
SYNC=$(cat "$(git rev-parse --git-path jarvis-last-sync)" 2>/dev/null || true)
[ -n "$SYNC" ] || { echo "No synced update is recorded, so there is nothing to roll back."; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Commit or set aside your code changes first."; exit 1; }
git merge-base --is-ancestor "$SYNC" HEAD || { echo "That update isn't part of main anymore."; exit 1; }
echo "This reverts the upstream update $(git log -1 --format='%h (%cd)' --date=short "$SYNC"),"
echo "rebuilds Jarvis and pushes the revert to your fork."
read -r -p "Go ahead? [y/N] " ok
[ "$ok" = y ] || [ "$ok" = Y ] || { echo "Nothing changed."; exit 0; }
git revert --no-edit -m 1 "$SYNC" || { git revert --abort; echo "The revert clashes with later changes. Nothing changed; ask Claude to help."; exit 1; }
./build.sh
git push -q origin main
rm -f "$(git rev-parse --git-path jarvis-last-sync)"
echo "Rolled back. Jarvis is running the previous version."
