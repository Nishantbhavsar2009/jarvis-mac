# Jarvis — project notes for Claude

Jarvis is Nishant's personal fork of **Atticus**, a macOS voice assistant
(upstream: https://github.com/SaarthurR/atticus-mac, MIT).
Fork: https://github.com/Nishantbhavsar2009/jarvis-mac · local clone: this folder.

## Working with Nishant
- Nishant is new to coding: explain things simply, in plain words, and keep updates short.
- **Ask before anything risky.** Never send messages, delete things or buy things without showing him first.
- Work **one phase at a time**. He tests each phase before the next starts.
- **Commit after each working feature and push to `origin` (the fork).** Never push to `upstream`.

## Golden rule: stay mergeable with upstream
Upstream keeps shipping updates, and a weekly job merges them into the fork automatically.
That only works if our changes rarely touch the same lines as upstream's.
- Put new logic in **new files or new functions** (e.g. a `jarvis_*.py` module next to `atticus.py`,
  a new Swift file or a clearly marked block). Edit upstream code only with small "hooks" that call into ours.
- Mark every edit inside an upstream file with a `# JARVIS:` / `// JARVIS:` comment so conflicts are easy to spot.
- Don't reformat, rename or reorder upstream code. Keep the internal names (`com.atticus.app`, `~/.config/atticus`,
  `ATTICUS_*` env vars, `Atticus.swift`, `atticus.py`). "Jarvis" is what the user sees, not the internal name.
- Respect upstream's budget (docs/GUIDE.md → Budget): system prompt under 10,000 characters, instant commands need no AI,
  anything that waits costs $0 while waiting.

## Codebase map
- `Atticus.swift` (~10k lines): the native app: hotkey, speech, wake word, overlay box, Settings window, updater.
- `atticus.py` (~10k lines): the brain: fast commands, system prompt (`SYSTEM`, `system_prompt()`), AI clients
  (`client()` picks `claude` / `pi` / `devin`; `run_pi()`), agents, routines.
- `ui/`: HTML pages (box `ui.html`, `settings.html`, `onboarding.html`, `agents.html`, `meeting.html`), `i18n.js` strings.
- `tests/`: unittest suite + browser mock pages. `build.sh`: builds and installs `~/Applications/Atticus.app`.
- **Both main files are huge: search with grep, read only the lines you need.**

## Build, test, run
- Build + install + restart: `./build.sh`. Crash/log output: `~/.config/atticus/app.err`.
- Tests: `python3 atticus.py --selftest` and `python3 -m unittest discover -s tests -v` (use a scratch `ATTICUS_DIR`).
- Settings live in `~/.config/atticus/settings.json` (keys like `client`, `wakeWord`, `wakeWordName`, `model`, `routing`).
  Defaults are in `Atticus.swift` (search `"wakeWordName": "Atticus"`).

## Updates
- **App updater** (built in, `enum Updater` in Atticus.swift): every 6 hours runs `git fetch` + fast-forward merge
  of `origin/main` in the folder it was built from (this folder), then rebuilds. It skips if tracked files have
  uncommitted changes. So: building from this folder = updates come from the fork.
- **Weekly upstream sync** (`scripts/jarvis-sync-upstream.sh`, launchd job `com.jarvis.sync-upstream`, Sundays 10:00):
  merges `upstream/main` into `main`, rebuilds, and pushes to the fork **only if the merge is clean and the build works**.
  On a conflict it aborts, leaves everything as it was, and sends a macOS notification. Log: `~/.config/atticus/jarvis-sync.log`.
  When Nishant says "fix the upstream merge": run `git fetch upstream && git merge upstream/main`, resolve conflicts
  keeping both upstream's change and our `JARVIS:` edits, build, test, commit, push.

## Feature plan (status)
- [x] **Setup**: clone, upstream remote, CLAUDE.md, build, weekly upstream sync.
- [ ] **Phase 1**
  - Name it Jarvis (what the user sees). Wake word "Hey Jarvis" (`wakeWordName` setting already exists).
  - Jarvis personality: calm, witty, a bit formal.
  - Two brains: Claude Code (Claude plan) and Codex (ChatGPT plan, through Pi) available together.
    - Switch by voice ("Jarvis, use Codex" / "use Claude") and a toggle in Settings.
    - Automatic fallback: if one fails or hits its usage limit, retry the request on the other.
    - Optional routing setting: quick asks on one brain, heavy jobs/agents/drawing on the other.
    - Show which brain answered.
- [ ] **Phase 2**: personal notes ("remember my locker code is 4412" / "what's my locker code?"), stored locally;
  "add X to my tasks" → Apple Reminders; ready-made shortcuts (e.g. "study mode": close distractions, open apps, start music).
- [ ] **Phase 3**: morning briefing at a chosen time (weather, calendar, reminders); "Jarvis, I'm leaving"
  (save work, mute, lock screen); follow-ups ("remind me about this in 2 hours" brings back what I was looking at);
  "what was I doing?" after a break; easier routines.
- [ ] **Phase 4**: saved window layouts ("save this layout as coding" / "coding layout");
  WhatsApp messages ("WhatsApp Mom I'll be late"), **always showing the message before sending**.
