#!/bin/bash
# JARVIS: weekly upstream sync (launchd job com.jarvis.sync-upstream, Sundays 10:00; see scripts/install-sync-job.sh).
# Merges new Atticus changes (remote "upstream") into this fork's main, but only after they are proven to work:
#   1. merge in a throwaway worktree (a conflict stops here; nothing in this folder changes)
#   2. run the Python test suite on the current main AND on the merge; any test that newly fails stops here
#   3. compile the app and run its native self-test, still in the throwaway worktree
#   4. tag the current main "jarvis-last-good", move main to the merge, build and install the app
#      (a failed install build puts main back on jarvis-last-good and rebuilds that), then push to origin (the fork)
# Every stop leaves this folder and the installed app as they were and sends a notification.
# Undo a synced update later: scripts/jarvis-rollback.sh.  Log: ~/.config/atticus/jarvis-sync.log
# Testing: JARVIS_SYNC_DRY=1 stops after step 3. JARVIS_SYNC_TESTS="tests.test_jarvis ..." runs only those test modules.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin"
export GIT_TERMINAL_PROMPT=0
REPO="${JARVIS_REPO:-$(cd "$(dirname "$0")/.." && pwd)}"
LOGDIR="${JARVIS_LOGDIR:-$HOME/.config/atticus}"
LOG="$LOGDIR/jarvis-sync.log"
mkdir -p "$LOGDIR"
touch "$LOG"; chmod 600 "$LOG"   # only you can read it
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') sync in $REPO"

WORK=$(mktemp -d)
cleanup() { cd "$REPO" 2>/dev/null && { git worktree remove --force "$WORK/merge" 2>/dev/null; git worktree remove --force "$WORK/base" 2>/dev/null; git worktree prune; }; rm -rf "$WORK"; }
trap cleanup EXIT

notify() {   # notify "title" "message"
  echo "$1: $2"
  [ -n "$JARVIS_SYNC_DRY" ] || osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"' -e 'end run' "$1" "$2" >/dev/null 2>&1 || true
}
stop() { notify "Jarvis update" "$1"; exit "${2:-1}"; }

failing_tests() {   # failing_tests <worktree>: one failing test id per line
  ( cd "$1" && SCRATCH=$(mktemp -d) && ATTICUS_DIR="$SCRATCH" ATTICUS_POSTHOG_KEY= \
      python3 -m unittest ${JARVIS_SYNC_TESTS:-discover -s tests} 2>&1; rm -rf "$SCRATCH" ) |
    sed -n -E 's/^(FAIL|ERROR): [^ ]+ \(([^)]+)\).*/\2/p' | sort -u
}

cd "$REPO" || stop "Couldn't find the Jarvis folder ($REPO)."
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || stop "Skipped: the Jarvis folder isn't on the main branch."
[ -z "$(git status --porcelain --untracked-files=no)" ] || stop "Skipped: the Jarvis folder has unsaved code changes. Commit them first."
[ -f "$(git rev-parse --git-path MERGE_HEAD)" ] && stop "Skipped: a merge is already in progress in the Jarvis folder."

git fetch -q origin && git fetch -q upstream || stop "Skipped: offline or GitHub unreachable. Will try next week." 0
git merge -q --ff-only origin/main 2>/dev/null || stop "Skipped: main and the fork on GitHub have split apart. Ask Claude to look."
if git merge-base --is-ancestor upstream/main HEAD; then echo "Already up to date with upstream."; exit 0; fi
BEFORE=$(git rev-parse HEAD)
NEW=$(git log --oneline HEAD..upstream/main | wc -l | tr -d ' ')
echo "upstream has $NEW new commits"

# 1. merge in isolation
git worktree add -q --detach "$WORK/merge" "$BEFORE" || stop "Couldn't make a scratch copy to test the update."
if ! git -C "$WORK/merge" merge --no-edit -q upstream/main; then
  FILES=$(git -C "$WORK/merge" diff --name-only --diff-filter=U | paste -sd, - | sed 's/,/, /g')
  git -C "$WORK/merge" merge --abort
  stop "Atticus has $NEW new changes, but they clash with yours in: $FILES. Nothing was changed. Ask Claude to fix the upstream merge."
fi
MERGED=$(git -C "$WORK/merge" rev-parse HEAD)

# 2. tests: only failures the merge introduces count (some tests already fail on this Mac)
python3 -m py_compile "$WORK/merge/atticus.py" "$WORK/merge"/jarvis/*.py || stop "The update doesn't even load (Python syntax). Nothing was changed. Ask Claude to fix the upstream merge."
git worktree add -q --detach "$WORK/base" "$BEFORE" || stop "Couldn't make a scratch copy for the baseline tests."
failing_tests "$WORK/base" > "$WORK/base.txt"
failing_tests "$WORK/merge" > "$WORK/merge.txt"
NEWFAIL=$(comm -13 "$WORK/base.txt" "$WORK/merge.txt")
echo "baseline failures: $(wc -l < "$WORK/base.txt" | tr -d ' '); after merge: $(wc -l < "$WORK/merge.txt" | tr -d ' ')"
if [ -n "$NEWFAIL" ]; then
  echo "new failures:"; echo "$NEWFAIL"
  stop "The update breaks $(echo "$NEWFAIL" | wc -l | tr -d ' ') test(s), e.g. $(echo "$NEWFAIL" | head -1). Nothing was changed. Ask Claude to fix the upstream merge."
fi

# 3. compile and self-test the app, still in the scratch copy (the module must be named Atticus)
mkdir -p "$WORK/bin"
swiftc -O -target "$(uname -m)-apple-macos26.0" "$WORK/merge/Atticus.swift" -o "$WORK/bin/Atticus" >"$WORK/swift.log" 2>&1 ||
  { tail -20 "$WORK/swift.log"; stop "The update doesn't compile. Nothing was changed. Ask Claude to fix the upstream merge."; }
"$WORK/bin/Atticus" --selftest >"$WORK/selftest.log" 2>&1 ||
  { tail -20 "$WORK/selftest.log"; stop "The updated app fails its self-test. Nothing was changed. Ask Claude to fix the upstream merge."; }

if [ -n "$JARVIS_SYNC_DRY" ]; then echo "Dry run: merge, tests, compile and self-test passed; nothing installed or pushed."; exit 0; fi

# 4. install for real, with a way back
git tag -f jarvis-last-good "$BEFORE" >/dev/null
git merge -q --ff-only "$MERGED" || stop "Couldn't move main to the tested update. Nothing was installed."
echo "$MERGED" > "$(git rev-parse --git-path jarvis-last-sync)"
if ! ATTICUS_NO_RESTART=1 ./build.sh > "$LOGDIR/jarvis-sync-build.log" 2>&1; then
  git reset -q --hard jarvis-last-good   # only our own unpushed fast-forward: the tree was clean before it
  ATTICUS_NO_RESTART=1 ./build.sh >> "$LOGDIR/jarvis-sync-build.log" 2>&1
  stop "The update built in testing but not when installing, so I put the last working version back. Ask Claude to look."
fi
git push -q origin main || stop "Updated and installed, but pushing to GitHub failed. Ask Claude to push."
notify "Jarvis updated" "Merged $NEW Atticus changes after the tests passed. Restart Jarvis to use them. To undo: scripts/jarvis-rollback.sh"
exit 0
