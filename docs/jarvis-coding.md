# Jarvis: coding agents by voice (2026-12-07)

"Ask Codex to add tests for the focus timer in the Jarvis project" / "tell Claude Code to fix the README typo in Jarvis".

- **Your code is never touched.** Jarvis makes a git worktree on a new branch (`~/Projects/.jarvis-worktrees/<project>-<id>`,
  branch `jarvis/<words>-<id>`) from your last commit and runs the agent there. Your folder, uncommitted work and main
  branch stay as they are; merging is yours (`git merge jarvis/…`, or ask me in Claude Code).
- Codex: `codex exec --sandbox workspace-write` without your ~/.codex config (only its sign-in; your config asks for a model the
  ChatGPT plan rejects). Claude Code: `claude -p --permission-mode acceptEdits` (edits files, no shell commands).
- Only git projects in ~/Projects; one agent per project at a time. Blocked in privacy and local-only mode.
- When it ends: notification + voice ("Codex finished …: 2 files changed on branch …"). No polling: the same detached job
  runs `atticus.py --jarvis-coding-done ID`.
- Voice: "how's the coding agent doing", "what did Codex change", "open the coding changes in VS Code", "stop the coding agent".
- Always say the project ("… in the Jarvis project"); without a real project name, "tell Codex to …" stays with Atticus.

## Test steps
1. "Ask Codex to add a comment at the top of README in the Jarvis project". Jarvis says it's working on its own branch.
2. "How's the coding agent doing?"
3. Wait for the notification, then "what did Codex change" and "open the coding changes in VS Code".
4. Check `git status` in ~/Projects/Jarvis: unchanged. Delete the branch when done: `git worktree remove …` (or ask me).
