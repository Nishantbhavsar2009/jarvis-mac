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

## The Jarvis layer (how our changes are wired)
- `jarvis.py`: all Jarvis logic. `atticus.py` calls `jarvis.install(globals())` at startup (hook just above
  `if __name__ == '__main__':`), which wraps Atticus's `client`, `ask_route`, `run`, `fast` and `say` in place.
  Not loaded for `--selftest` or when tests import atticus; `tests/test_jarvis.py` tests it on a private copy.
- Brains: Atticus `client` setting = main brain (`claude` = Claude Code, `pi` = Codex via Pi on the ChatGPT plan).
  Settings `jarvisFallback` (bool, default on) and `jarvisRouting` (`off` / `quick-codex` / `quick-claude`).
  The box shows the answering brain from a `⌬ <text>` output line (handled in ui/ui.html, `JARVIS:` line).
- Phase 2 (`personal()` in jarvis.py, checked before Atticus's fast path, all instant/no AI, never acts mid-speech):
  notes in `~/.config/atticus/jarvis-notes.json` (0600); "add X to my tasks" → Apple Reminders default list via osascript
  (text passed as an argument); modes in `~/.config/atticus/jarvis-modes.json` = lists of spoken steps run through
  Atticus's own instant commands (`fast.__wrapped__`), plus Jarvis's own "pause music".
- Phase 3 (`phase3()` in jarvis.py): Jarvis jobs = launchd timers `com.jarvis.job.<id>` running `atticus.py --jarvis-fire <id>`
  (handled in `install()`), listed in `~/.config/atticus/jarvis-jobs.json`; results arrive as a notification + `say`.
  Kinds: daily / weekdays / once; things: morning briefing (wttr.in weather, calendar via the app's `--calendar`,
  Reminders due today), a mode, or a follow-up (reopens the captured URL/document/app). "I'm leaving" captures the
  screen to `jarvis-activity.json`, ⌘S in the front app (not browsers/chat), then pauses music, mutes, locks.
  Removing a job needs a spoken "yes, remove it" (pending in `jarvis-pending.json`). Atticus's own AI routines are untouched.
- Phase 4 (`phase4()` in jarvis.py, checked first inside `phase3()`): layouts in `~/.config/atticus/jarvis-layouts.json`
  (System Events reads/sets window position+size; needs Jarvis's Accessibility permission; closed apps are opened with
  `open -g` first; windows matched by title, then order). WhatsApp: `whatsapp://send?phone=&text=` types the message
  into the chat WITHOUT sending; only a spoken "send it" within 3 minutes, with WhatsApp in front, presses Return.
  Numbers come from notes ("mom's number") first, then Atticus's `contacts()` (Mom→mother etc. via your own card).
  Deleting a layout needs a spoken "yes".
- Name: Swift `loadPage()` and the menu's `title()` swap "Atticus"→"Jarvis" in what's shown; `say()` does it for Python text.
  Internal names (bundle id, `Atticus.app`, `~/.config/atticus`) stay Atticus on purpose.
- Other `JARVIS:` edits: build.sh copies jarvis.py; Atticus.swift `Prefs.defaults` (wake word "Jarvis", jarvis* defaults);
  ui/settings.html "Jarvis brains" group (its client switch has `data-jarvis` so Atticus's voice-settings reader skips it).
- Known upstream test failures on this Mac (not ours): `test_hook_and_helper_launch_runs_from_cached_bytecode_outside_the_app`,
  `test_pi_sigterm_stops_its_descendant`, and `--selftest`'s TradingView check.
- Nishant's `~/.claude/settings.json` points Claude Code at a local proxy (localhost:20128, free OpenRouter models), not
  the Claude plan; when that proxy is down the Claude brain fails with a sign-in error. Don't change it without asking.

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
- [x] **Phase 1** (built 2026-11-29; waiting on Nishant's testing)
  - Name it Jarvis (what the user sees). Wake word "Hey Jarvis" (`wakeWordName` setting already exists).
  - Jarvis personality: calm, witty, a bit formal.
  - Two brains: Claude Code (Claude plan) and Codex (ChatGPT plan, through Pi) available together.
    - Switch by voice ("Jarvis, use Codex" / "use Claude") and a toggle in Settings.
    - Automatic fallback: if one fails or hits its usage limit, retry the request on the other.
    - Optional routing setting: quick asks on one brain, heavy jobs/agents/drawing on the other.
    - Show which brain answered.
- [x] **Phase 2** (built 2026-11-29; waiting on Nishant's testing): personal notes ("remember my locker code is 4412" / "what's my locker code?"), stored locally;
  "add X to my tasks" → Apple Reminders; ready-made shortcuts (e.g. "study mode": close distractions, open apps, start music).
- [x] **Phase 3** (built 2026-11-29; waiting on Nishant's testing; needs Calendars permission for the briefing): morning briefing at a chosen time (weather, calendar, reminders); "Jarvis, I'm leaving"
  (save work, mute, lock screen); follow-ups ("remind me about this in 2 hours" brings back what I was looking at);
  "what was I doing?" after a break; easier routines.
- [x] **Phase 4** (built 2026-11-29; waiting on Nishant's testing): saved window layouts ("save this layout as coding" / "coding layout");
  WhatsApp messages ("WhatsApp Mom I'll be late"), **always showing the message before sending**.
