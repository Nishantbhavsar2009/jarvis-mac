#!/bin/bash
# JARVIS: weekly upstream sync. Merges new Atticus changes (remote "upstream") into this fork's main,
# rebuilds, and pushes to "origin" (the fork), but only when the merge is clean and the build works.
# On a conflict or failed build it undoes the merge, leaves everything as it was, and sends a notification.
# Run by launchd (scripts/install-sync-job.sh). Log: ~/.config/atticus/jarvis-sync.log
# Testing: JARVIS_SYNC_DRY=1 skips the build and the push.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin"
export GIT_TERMINAL_PROMPT=0
REPO="${JARVIS_REPO:-$(cd "$(dirname "$0")/.." && pwd)}"
LOG="$HOME/.config/atticus/jarvis-sync.log"
mkdir -p "$(dirname "$LOG")"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') sync in $REPO"

notify() {   # notify "title" "message"
  echo "$1: $2"
  [ -n "$JARVIS_SYNC_DRY" ] || osascript -e "display notification \"$2\" with title \"$1\" sound name \"Glass\"" >/dev/null 2>&1 || true
}
stop() { notify "Jarvis update" "$1"; exit "${2:-1}"; }

cd "$REPO" || stop "Couldn't find the Jarvis folder ($REPO)."
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || stop "Skipped: the Jarvis folder isn't on the main branch."
[ -z "$(git status --porcelain --untracked-files=no)" ] || stop "Skipped: the Jarvis folder has unsaved code changes. Commit them first."
[ -f "$(git rev-parse --git-path MERGE_HEAD)" ] && stop "Skipped: a merge is already in progress in the Jarvis folder."

git fetch -q origin && git fetch -q upstream || stop "Skipped: offline or GitHub unreachable. Will try next week." 0
git merge -q --ff-only origin/main 2>/dev/null || stop "Skipped: main and the fork on GitHub have split apart. Ask Claude to look."

if git merge-base --is-ancestor upstream/main HEAD; then
  echo "Already up to date with upstream."; exit 0
fi
BEFORE=$(git rev-parse HEAD)
NEW=$(git log --oneline HEAD..upstream/main | wc -l | tr -d ' ')

if ! git merge --no-edit -q upstream/main; then
  FILES=$(git diff --name-only --diff-filter=U | paste -sd, - | sed 's/,/, /g')
  git merge --abort
  stop "Upstream has $NEW new changes, but they clash with yours in: $FILES. Nothing was changed. Ask Claude to fix the upstream merge."
fi

if [ -n "$JARVIS_SYNC_DRY" ]; then
  echo "Dry run: merge was clean; skipping build and push."; exit 0
fi

# The running app restarts into the new build next time it starts (ATTICUS_NO_RESTART avoids quitting it mid-use).
if ! ATTICUS_NO_RESTART=1 ./build.sh >"$HOME/.config/atticus/jarvis-sync-build.log" 2>&1; then
  git reset -q --hard "$BEFORE"   # undo only our own unpushed merge commit; the tree was clean before it
  stop "Upstream merged cleanly but the build failed, so the merge was undone. Ask Claude to fix the upstream merge."
fi

git push -q origin main || stop "Merged and built, but pushing to GitHub failed. Ask Claude to push."
notify "Jarvis updated" "Merged $NEW new changes from Atticus. Restart Jarvis to use them."
exit 0
