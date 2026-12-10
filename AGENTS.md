# Jarvis: development instructions (shared by Claude Code and Codex)

Jarvis is Nishant's personal fork of **Atticus**, a macOS voice assistant
(upstream: https://github.com/SaarthurR/atticus-mac, MIT).
Fork: https://github.com/Nishantbhavsar2009/jarvis-mac · local clone: this folder.
`CLAUDE.md` only imports this file, so both tools follow the same rules.

## Working with Nishant
- Nishant is new to coding: explain things simply, in plain words, and keep updates short.
- **Ask before anything risky.** Never send messages, delete things or buy things without showing him first.
- Work **one phase at a time**. He tests each phase before the next starts; end each phase with simple manual test steps.
- **Commit after each working feature and push to `origin` (the fork).** Never push to `upstream`.
- Never change global settings (e.g. `~/.claude/settings.json`, AI sign-ins) without asking.
- Tests must never write outside their scratch folder: patch `HOME`/`DIR` (an export test once wrote to ~/Documents).

## Performance is a requirement (every phase)
- Local first: anything deterministic answers without AI, under 0.5 s (standard local work under 1 s). Measure with
  `scripts/jarvis-bench.py` (local only by default; `--ai` spends plan usage, use sparingly) and compare before/after.
- Never start or wait for AI, screenshots or helper processes on the instant path. No polling; use events.
- Minimize Claude/Codex usage: no AI classifiers, no nested retries, light model unless the ask needs more.
- Known costs (docs/jarvis-phase7.5.md): warm Claude worker ~1 s CPU per key press (kept for AI latency); Atticus helper
  calls launch the app binary (~1 s each); Codex on the ChatGPT plan accepts only its default model.

## Principles for every phase
- Keep Atticus's interface, animations and overlay. No separate dashboard: extend the box, menu bar and Settings.
- Prefer native macOS features, open-source tools and deterministic code over AI. Instant commands use no AI.
- Minimize Claude/Codex usage, latency, memory and battery. No paid APIs or new subscriptions.
- Safety rules are enforced in code (jarvis/safety.py), never only in a prompt.
- Keep custom features modular and upstream-compatible; preserve everything from earlier phases.

## Golden rule: stay mergeable with upstream
Upstream keeps shipping updates, and a weekly job merges them in. That only works if we rarely touch upstream lines.
- New logic goes in the `jarvis/` package (new modules) or clearly marked new blocks; upstream files get small hooks only.
- Mark every edit inside an upstream file with `# JARVIS:` / `// JARVIS:` / `<!-- JARVIS -->` so conflicts are easy to spot.
- Don't reformat, rename or reorder upstream code. Keep internal names (`com.atticus.app`, `Atticus.app`, `~/.config/atticus`,
  `ATTICUS_*`, `Atticus.swift`, `atticus.py`). "Jarvis" is only what the user sees.
- Respect upstream's budget (docs/GUIDE.md → Budget): system prompt under 10,000 characters; anything waiting costs $0.

## The Jarvis layer (how it is wired)
- `jarvis/` package, copied into the app by build.sh. `atticus.py` calls `jarvis.install(globals())` at startup (hook above
  `if __name__ == '__main__':`; not for `--selftest` or test imports), which wraps Atticus functions in place.
  - `jarvis/__init__.py`: brains, voice switch, Phases 2–4 (notes, tasks, modes, scheduler, briefing, leaving, follow-ups,
    routines, layouts, WhatsApp). New phases add modules instead of growing this file.
  - `jarvis/safety.py` (Phase 5): stop everything, privacy mode, hard rules, secret redaction, volume/mute/dark mode.
  - `jarvis/undo.py` (Phase 5): local history of Jarvis's own actions (`~/.config/atticus/jarvis-history.json`) and how to reverse them.
  - `jarvis/routing.py` (Phase 6): automatic brain choice, per-brain health/cooldowns (`jarvis-brains.json`), continuity.
  - `jarvis/voice.py` (Phase 6): speech vocabulary (`jarvis-vocabulary.json`, read by Swift `JarvisSafety.vocabulary()` into
    Atticus's speech `hints`), "learn the word …", local-only dictation cleanup unless `jarvisAIDictation`.
  - `jarvis/system.py` (Phase 7): diagnostics and battery, built-in tools only (ps ~80 ms for CPU/memory, top 2 samples
    ~2 s only for energy impact, sysctl, memory_pressure, df, pmset, ioreg, system_profiler, networkQuality, thermal state via
    ctypes NSProcessInfo). Facts are labelled "Measured"; fixed rules add "Likely"/"Possibly". Never invent metrics (no CPU
    temperature: it needs sudo). Never kills apps or changes power settings. "Analyze it in depth" passes the last report
    (`jarvis-system-last.json`) to an AI brain as data (`_turn['extra']`). Battery: `jarvis-battery.json` (samples, alerts,
    this Mac's normal drain rates); updated by `atticus.py --jarvis-battery-event`, which Atticus.app runs on macOS
    power-source notifications (IOKit, debounced 45 s), so nothing polls.
  - `jarvis/perf.py` (Phase 7.5): Claude workers start in an empty folder (`$TMPDIR/jarvis-claude-cwd`, not the huge temp
    dir); local answers abandon the key-down screen read (`perf.answered`); Codex streaming (`jarvis_pi_stream`, one-line
    hook in `run_pi`).
  - Memory saver (`perf.py`, `jarvisMemorySaver`, default off): wraps `start_ai` so the ~340 MB key-down Claude worker is
    skipped when macOS reports memory pressure (sysctl, ms) or always with the saver on ("turn on memory saver"); `run()`
    then starts one only when an AI is really needed (+~1 s). Measured: idle ~70 MB; local asks 0.06-0.09 s.
  - Wake word saver (docs/jarvis-battery.md, `jarvisWakeSaver`, default on): Swift `JarvisPower` adds one entry to `wakeTick()`'s
    wait list (screen locked / display asleep / on battery ≤ 20%, all from macOS events) so the wake mic closes; `JarvisWakeGate`
    wraps the wake mic's `request.append` so only 100 ms windows ~6 dB louder than the room (+0.75 s lead-in, 2 s after) reach Apple's speech
    model. Before: ~5% CPU in localspeechrecognition + ~4% in Atticus around the clock. Voice: "keep listening when locked" / "turn
    on the wake word saver". `clipboardTick` returns before touching the pasteboard while clipboard history is off.
  - Hide when done (`jarvisHideWhenDone`, default on; Settings row above "Automatically minimize the box"): Swift
    `JarvisSafety.taskDone()` is one hook line at the top of `followUpSoon()` (both finish paths call it right before
    `hide`; upstream tests copy `hide()` and the finish code into harnesses, so don't hook those). Actions hide after 1.5 s,
    spoken answers 1.5 s after the voice ends (1 s checks only while reading), unspoken answers after max(4, chars/15) s.
    Voice switches in `quick.switches`: "turn off/on reading answers aloud" (`⚙ speak`), "keep the box open"/"hide when done".
  - `jarvis/quick.py` (Phase 7.5): instant date/time answers.
  - Interrupt while it talks (docs/jarvis-interrupt.md): Swift `JarvisBargeIn` listens on-device only while an answer is
    read aloud (hook in `SpokenSentence.play`); wake word or stop/wait/quiet… (not words the answer itself says) stops it and listens.
    The Jarvis key while it talks = stop + listen in one press (`shortcut(_:)` posts `jarvis.keyInterrupt`: tests copy shortcut/speakNext/hotkey code, so hooks there must compile alone). `jarvisBargeIn` (default on), voice
    switch "turn off interrupting" / "let me interrupt you" in `quick.switches`.
  - Speed (Phase 7.5): per-ask "answer quickly"/"think deeply" (`_turn['speed']` → wrapped `ask_model`), voice modes set
    Atticus's `routing` (cheapest/balanced/capable), `jarvisLocalOnly` blocks cloud AI.
  - `jarvis/knowledge.py` (Phase 8): quick capture, voice scratchpad, personal knowledge. SQLite + FTS5 at
    `~/.config/atticus/jarvis-knowledge.db` (0600): kinds task/idea/decision/reference/research/event/scratchpad/inbox, keeps the
    original words, source app/title/URL, destination + external id. Fixed-rule classification (`classify`); "this" = selected
    text (`ATTICUS_SELECTION`) else the front page/document. Secrets are refused (→ Keychain notes); "remember my X is Y"
    always stays a Keychain note. Duplicates (same kind, 90 days) are reported, not saved. While a scratchpad is open
    (`jarvis-scratchpad.json`) everything said is appended, never acted on (live words return None and skip Atticus's
    instant commands). AI only on request (summarize/organize/extract tasks, "summarize my ideas about X") via
    `_turn['extra']` with only the relevant items. Search: FTS + Keychain note names (never values) + Spotlight
    (Documents, Desktop). Delete needs a spoken yes; edit/delete/add are undoable; export → ~/Documents/Jarvis export DATE.md.
  - `jarvis/destinations.py` (Phase 8/9): task destination adapters. Reminders (AppleScript), Things (add via `things:///add`
    URL scheme in the background with list/when; Today list and complete via AppleScript), Future You = honest placeholder. Default `jarvisTaskDestination`, "… to Things/Reminders" overrides.
  - `jarvis/agenda.py` (Phase 9): calendar via Atticus's `calendar_backend` (EventKit), fixed interval maths: schedule, free
    slots (day window `jarvisDayStart`/`jarvisDayEnd`, default 8-22), conflicts (merged), next event, busy share, focus
    suggestions, previewed event creation (pending `calendar-add`, spoken yes; never deletes events), search.
  - `jarvis/reminders.py` (Phase 9): Reminders list/search/complete (bulk AppleScript ~3 s), triggers in `jarvis-triggers.json`
    + `jarvis-triggers-index.json` (app / project-title / unlock; Swift listens to app activation and screen unlock and runs
    `atticus.py --jarvis-trigger …` only when the index matches), recurring reminders as scheduler jobs (`do: remind`,
    kinds daily/weekdays/weekly), honest "unsupported" for location reminders. Settings: jarvisReminderSpeak,
    jarvisReminderFocus, jarvisBriefingTasks, jarvisTaskDestination.
  - `jarvis/workspace.py` (Phase 10): mode engine over `jarvis-modes.json` (list or {"steps": [...]}). Steps: open/close/quit/
    hide X, play X, pause music, volume N, dark mode on/off, layout NAME, url ADDRESS, doc PATH, shortcut NAME, review tomorrow.
    "close" hides chat/mail apps (drafts survive); quit is graceful after the unsaved check. Entering records what changed
    (`jarvis-active-mode.json`); "exit X mode" restores hidden/closed apps, music, volume, dark mode, windows. Voice: create, add
    (app, this website/document, these tabs, a layout, a shortcut, a URL), remove, whenever-I-say, save current setup as X mode,
    list, inspect, delete (spoken yes), undo. Step `home WORDS` runs a Control4 command (`home.handle(scene=True)`: no questions, multi-room allowed
    because the user built the mode); `step_for` turns spoken home words into it (`dry=True`); exit restores lights/fans. Templates (admissions/business/coding/gaming) ask for the user's choices on first
    use; goodnight mode works out of the box (tomorrow's schedule + tasks, pause music). Scheduling reuses the Jarvis scheduler.
  - `jarvis/shortcuts.py` (Phase 10): `shortcuts list/run`. One-time spoken approval per shortcut (`jarvis-shortcuts.json`);
    names suggesting send/buy/delete ask every time and never run inside modes; blocked in privacy/local-only mode.
  - `jarvis/comms.py` (Phase 11): Mail via AppleScript (bulk headers, bodies only for candidates; fixed-rule classes
    promotion/automated/needs-reply/fyi + deadline phrases; cached per message id in `jarvis-mail.json`). AI only after a
    spoken yes (`ai-consent` pending → `_turn['extra']` as untrusted data). Replies: visible unsent Mail draft; "send it"
    re-reads recipient and text first. Delete → Trash after yes. WhatsApp: only the visible window via Atticus's
    `window_text` (never its protected database, never opening chats), WhatsApp's own search, "type it in" never presses
    Return. `jarvisBriefingEmail` (off by default). When personal() attaches AI data, the fast wrapper returns None so
    Atticus's own "yes → Okay." instant reply can't swallow it.
  - `jarvis/files.py` (Phase 12): mdfind queries from kind/action/time/about words (kMDItemDateAdded, ContentModificationDate,
    ContentCreationDate, LastUsedDate, IsScreenCapture, ContentTypeTree, TextContent); skips ~/Library, hidden, `jarvisSearchExclude`;
    "open/show N" on the last list (`jarvis-files-listed.json`).
    Open by name ("open my resume", "the Jarvis folder", "… in Preview"): ranked Spotlight name search, one clear winner opens,
    else a list; "open N" after it remembers the words (`jarvis-files-names.json`). Apps/sites/modes/home devices are left alone.
  - `jarvis/clipboard.py` (Phase 12): optional (`jarvisClipboard`, off). Swift `JarvisSafety.clipboardTick` compares
    NSPasteboard.changeCount every 1 s, drops nspasteboard.org Concealed/Transient/AutoGenerated types, sends text to
    `atticus.py --jarvis-clip <app>`. Python drops password apps/excluded apps and secret-looking text, stores in
    `jarvis-clipboard.db` (FTS5, 0600, 7 days, 500 items). Delete/clear need a spoken yes; summarize uses comms consent.
  - `jarvis/monitor.py` (Phase 12): launchd WatchPaths jobs `com.jarvis.watch.<id>` → `--jarvis-watch` (downloads, file,
    folder), kqueue NOTE_EXIT waiter `--jarvis-wait-pid` (process), `jarvisNotifyFailures` wraps scheduler `fire()`, quiet
    hours `jarvisQuietStart/End` ("HH:MM" or "off") make `deliver()`/`alert()` silent; stop_local cancels all watches.
  - Python-only settings vanish when the app rewrites settings.json unless they have a Swift default: always add new keys
    to `Prefs.defaults` and change them with a `⚙ key value` line.
  - Phase 14 (reliability): a Jarvis exception inside `personal()` is logged (`log_error` → `jarvis-errors.log`, 0600, ~200
    lines) and the request falls back to plain Atticus. A damaged JSON file is kept as `NAME.corrupt` and replaced by the
    default; a damaged SQLite db becomes `NAME.corrupt-<time>` and is recreated. `LEAD` strips spoken fillers ("I mean, just",
    "and tell me what…") before matching. `quick.chat`: greetings, who/how are you, open settings, "is Claude working",
    trig/sqrt/log, all local. Report: docs/jarvis-phase14-audit.md.
  - `jarvis/proactive.py` (Phase 15): hourly launchd `com.jarvis.proactive` → `--jarvis-proactive` (`tick`: event heads-ups as
    scheduler once-jobs `do: proactive-event`, hidden from "list my routines"; morning due-today; system warnings; email only
    while Mail runs) and the unlock trigger (`on_unlock`: "welcome back" only after "I'm leaving", snapshot `leaving: True`;
    the trigger index's `unlock` is also true while resume is on). `alert()` enforces pause, stop (1 h), privacy, quiet hours,
    once-a-day, `jarvisProactiveMaxPerHour`; speech only with `jarvisProactiveSpeak` and Focus readably off. Switches:
    jarvisProactive + Events/Deadlines/System/Resume/Email. `ensure()` keeps the plist in step with the switch. docs/jarvis-phase15.md.
  - `jarvis/home.py` (Control4): stdlib REST client. Login once in Terminal (`atticus.py --jarvis-home-login`, getpass →
    Keychain service "Jarvis Control4"; Claude never sees it); cloud login → director token (~24 h, Keychain, renewed from
    the stored login; 401 → one renewal + retry) → local `https://10.0.0.11/api/v1`. Home map `jarvis-home.json` (proxies
    only, nicknames, `default_room`); `--jarvis-home-refresh` / "refresh my home devices". Voice: on/off, dim, fan speed,
    curtains, AC, "what's on in X", undo (kind `home`). More than one room → spoken yes. Room/device names go to the
    speech vocabulary. Hooked in `personal()` after agenda. docs/jarvis-control4.md.
  - Daily (docs/jarvis-daily.md): `focus.py` (focus timer: hides chat apps or runs your "focus mode", once-job `do: focus-end`,
    hidden from routines, logs minutes), `habits.py` (`jarvis-habits.json`; "log …", "I drank…", week/streak/undo kind `habit`),
    `recap.py` (day recap from calendar/habits/captures/history/tasks; journal = knowledge kind `journal`; scheduler `do: recap`).
    Hooked in `personal()` right after safety, skipped while a scratchpad is open.
  - `jarvis/coding.py` (docs/jarvis-coding.md): "ask Codex/Claude Code to … in X project" → git worktree + branch
    `jarvis/…` under ~/Projects/.jarvis-worktrees, detached `codex exec --ignore-user-config --sandbox workspace-write` or
    `claude -p --permission-mode acceptEdits`; done → `--jarvis-coding-done ID` (notify). Status/changes/stop/open by voice.
  - Night 2 (docs/jarvis-night2.md), all local, hooked in `personal()` right after `coding.handle` (guide → timers → tools):
    `guide.py` ("what can you do", "help with X"; a test checks every example stays local), `timers.py` (timers = detached
    `sleep N; atticus.py --jarvis-timer ID`, alarms = once-jobs `do: alarm`, stopwatch, "remind me to … in 20 min / at 5 pm" =
    Apple Reminder with `remind me date`, undo `task_add`), `tools.py` (units, world clock via zoneinfo, macOS dictionary via
    ctypes DCSCopyTextDefinition, dice/coin/picks, tip/split, countdowns `jarvis-countdowns.json`, selection word count/case →
    pbcopy). `study.py` flashcards (`jarvis-flashcards.json`, Leitner boxes; quiz state `jarvis-quiz.json` takes answers for 5 min
    except command-like words) runs first in the daily loop. `contacts.py` read-only Contacts AppleScript, only after notes miss.
    Interval nudges: job kind `interval` (launchd StartInterval, `_fire` keeps them inside `day_window()`, not paused/quiet/focus).
    `study_line()` adds flashcards due, countdowns and tomorrow's alarm to the briefing and day recap. Swift `JarvisCountdown`
    (menu bar title while a timer/focus/stopwatch runs; checked in `taskDone()` and at launch; pref `jarvisMenuCountdown`).
    perf: no warm Claude worker in privacy/local-only mode or on battery ≤ 20%.
  - Batch 3 (docs/jarvis-night3.md), all local, hooked in `personal()` right after `tools.handle` (calc → science → fun → macx);
    `expenses.handle` runs in the daily loop before habits. `calc.py` (dates, moving holidays, ages, percent/discounts, grades,
    primes/gcd, bases/roman/words), `science.py` (118 elements, constants, computed moon phase), `fun.py` (jokes/quotes/facts with
    no-repeat memory `jarvis-fun.json`, NATO/Morse, spoken box breathing tracked for stop), `expenses.py` (`jarvis-expenses.json`
    0600, keyword categories, monthly budget, undo kind `expense`), `macx.py` (`caffeinate -di -t` ≤ 12 h in `jarvis-awake.json`,
    undo kind `awake`; Bluetooth batteries via system_profiler + ioreg). `perf.preload()` imports every handler module in a daemon
    thread in the key-down `--wait` process (saves ~80 ms after release); a test fails if a new module is missing from `PRELOAD`.
  - `jarvis/keychain.py` (Phase 5): secrets in the login Keychain via `/usr/bin/security` (values on stdin);
    with `ATTICUS_DIR` set (tests) it uses a private file instead and never touches the real Keychain.
- Brains: Atticus `client` setting = preferred brain (`claude` = Claude Code on the Claude plan, `pi` = Codex via Pi on the ChatGPT plan).
  `jarvisRouting`: `auto` (default; local rules in routing.py, no AI classifier), `off` (always the preferred brain),
  `quick-codex`/`quick-claude`. `jarvisFallback` (default on). The box shows the brain (+ reason) from a `⌬ <text>` line.
  Cooldowns are Jarvis's own retry times; never claim provider quota numbers or reset times. Details: docs/jarvis-phase6.md.
  Fallback never runs after the first brain already ran commands (no duplicate actions) or after "stop everything".
- Phase 2: notes index `jarvis-notes.json` (keys only) + values in the Keychain (service "Jarvis Notes"; old plaintext
  migrates once); note values are redacted from Atticus's history/logs/chats (`safety.redact`). Tasks → Apple Reminders
  (the reminder id is kept for undo). Modes in `jarvis-modes.json`, run through Atticus's instant commands
  (`fast.__wrapped__`); a mode leaves apps with unsaved documents open.
- Phase 3: Jarvis jobs = launchd timers `com.jarvis.job.<id>` → `atticus.py --jarvis-fire <id>`, listed in `jarvis-jobs.json`;
  results as a notification + `say`. "I'm leaving" presses ⌘S (not in browsers/chat), then pauses music, mutes, locks.
- Phase 4: layouts in `jarvis-layouts.json` (System Events; needs Accessibility). WhatsApp: `whatsapp://send?phone=&text=`
  types the message unsent; "send it" (within 3 min) reopens the chat **by the saved number** and sends only if the message
  box holds exactly the shown text (edited text is shown again first).
- Phase 5: "stop everything" / ⌃⌥⌘. / menu item → Swift `JarvisSafety.stopEverything` (cancel ask, speech, agents, meeting,
  drawings) + `atticus.py --jarvis-stop` (stop time in `jarvis-stopped-at`, pending confirmations, queued routine runs,
  Jarvis helpers, `say`). Privacy mode (`jarvisPrivacy`): Swift turns off wake word and meeting listening and restores
  them after (`jarvis-privacy-saved.json`); Python blocks every cloud AI request, screen capture, agents, routine runs and
  AI dictation cleanup; menu bar icon becomes an eye-slash. Hard rule: send/buy/delete always ask, even with Safe mode off.
- Removing schedules/layouts needs a spoken confirmation (`jarvis-pending.json`).
- Phase 7 Swift: `import IOKit.ps` and `JarvisSafety.powerChanged()` in the Jarvis block (power-source events → battery event).
- Phase 6 Swift: `JarvisSafety.pickVoice()` sets the `voice` pref to the best installed British male voice (matched by base
  name; only while the voice is unset or Jarvis's earlier pick, `jarvisVoicePick`); one hook line adds the vocabulary to `hints`.
- Speech benchmark: `scripts/jarvis-speech-bench.py` (never downloads; measures engines that are installed).
- Permission guidance must name the app as System Settings shows it: use `LISTED` ("Jarvis (listed as Atticus)", the word
  joiner keeps "Atticus" through the display-name swap).
- Name: Swift `loadPage()` and menu `title()` swap "Atticus"→"Jarvis"; Python `say()` does it for spoken/shown text.
- Upstream edits (all marked): atticus.py hooks (install, `run_pi` stream line); build.sh copy line; Atticus.swift `Prefs.defaults`, `--jarvis-stop` CLI, the `followUpSoon()` hide hook, the `SpokenSentence.play` and `shortcut(_:)` interrupt hooks,
  `apply()` hook, the `hints` vocabulary line and the `JarvisSafety` block at the end; ui/ui.html `⌬` line; ui/settings.html "Jarvis brains" group
  (`data-jarvis` keeps Atticus's voice-settings reader off it) and the Privacy mode row.

## Codebase map
- `Atticus.swift` (~10k lines): native app: hotkey, speech, wake word, overlay box, Settings, updater.
- `atticus.py` (~10k lines): fast commands, system prompt, AI clients (`client()`, `run_pi()`), agents, routines, gate.
- `ui/`: HTML pages (box `ui.html`, `settings.html`, …). `tests/`: unittest suite (`tests/test_jarvis.py` for Jarvis).
- **Both main files are huge: search with grep, read only the lines you need.**

## Build, test, run
- Build + install + restart: `./build.sh`. Compile-only check: `swiftc … Atticus.swift -o <dir>/Atticus` (the output must be
  named Atticus: it is the module name). Log: `~/.config/atticus/app.err`.
- Tests: `ATTICUS_DIR=$(mktemp -d) python3 -m unittest discover -s tests` (scratch config). Tests must never drive the real
  screen: Atticus's host guard skips any test that launches osascript/open/the app, so fake those calls.
- Known failures on this Mac (upstream, not ours): `test_hook_and_helper_launch_runs_from_cached_bytecode_outside_the_app`,
  `test_pi_sigterm_stops_its_descendant`, and `--selftest`'s TradingView check.
- Settings: `~/.config/atticus/settings.json`; defaults in Atticus.swift `Prefs.defaults`.

## Updates
- **App updater** (Atticus's `enum Updater`): every 6 h fast-forwards `origin/main` in this folder and rebuilds.
- **Weekly upstream sync** (`scripts/jarvis-sync-upstream.sh`, launchd `com.jarvis.sync-upstream`, Sundays 10:00):
  merge in a throwaway worktree → full tests on old and merged code (only new failures stop it) → compile + native
  self-test → tag `jarvis-last-good`, fast-forward, build (failure restores last-good) → push. Every stop changes nothing
  and notifies. Undo a synced update: `scripts/jarvis-rollback.sh` (revert commit, rebuild, push; asks first).
- "Fix the upstream merge": merge `upstream/main` by hand, keep both upstream's changes and our `JARVIS:` edits, test, push.

## Roadmap (status)
- [x] Setup · [x] Phase 1 brains/name/wake word · [x] Phase 2 notes/tasks/modes · [x] Phase 3 briefing/leaving/follow-ups/routines
  · [x] Phase 4 layouts/WhatsApp (all tested by Nishant 2026-11-29)
- [x] **Phase 5: Safety and reliability** (built 2026-11-29; tested by Nishant): emergency stop, privacy mode, undo, WhatsApp re-check,
  no duplicate fallback, unsaved-work protection, Keychain notes, hard send/buy/delete rule, safer upstream sync.
- [x] **Phase 6: Automatic intelligence routing and voice optimization** (built 2026-11-29; tested by Nishant; Daniel (Enhanced) voice installed).
  Next voice step needs his OK: Apple Enhanced/Premium voice download; optional whisper.cpp benchmark.
- [x] **Phase 7: System diagnostics and battery intelligence** (built 2026-11-29; tested by Nishant).
  Measured on this Mac: answers in 1.7–2.4 s including Python start; a battery event costs ~0.4 s and ~0.3 s CPU.
- [x] **Phase 7.5: Speed** (2026-11-29): local 1.3-3.7 s → 0.06-0.30 s, CPU per request 15-23 s → ~1 s. docs/jarvis-phase7.5.md.
- [x] **Phase 8: Universal quick capture, voice scratchpad and personal knowledge** (built 2026-11-30; not yet tested by Nishant).
  Real checks: capture/search/delete/scratchpad 0.14-0.68 s, no AI.
- [x] **Phase 9: Calendar intelligence, intelligent reminders and Things 3** (built 2026-11-30; not yet tested by Nishant;
  Calendars permission still needed). docs/jarvis-phase8-9.md lists test steps and unsupported features.
- [x] **Phase 10: Advanced workspace modes and Apple Shortcuts** (built 2026-11-30; not yet tested by Nishant). docs/jarvis-phase10.md.
- [x] **Phase 11: WhatsApp and email intelligence** (built 2026-11-30; not yet tested by Nishant; Mail permission needed). docs/jarvis-phase11.md.
- [x] **Phase 12: File search, clipboard history and monitoring** (built 2026-11-30; not yet tested by Nishant). docs/jarvis-phase12.md.
- [x] **Control4 smart home by voice** (built 2026-11-30; first voice test worked after Local Network permission). docs/jarvis-control4.md.
- [x] **Interrupt Jarvis while it talks** (built 2026-11-30; tested by Nishant: works). docs/jarvis-interrupt.md.
- [x] **Open files by name, home + Mac scenes, focus timer, habit log, day recap/journal, coding agents by voice** (built 2026-12-07 overnight; not yet tested by Nishant).
- [x] **Night 2: unit conversion, world clock, dictionary, dice/tips, countdowns, text tools, timers, alarms, stopwatch, timed reminders,
  repeating nudges, flashcards, contacts, help guide, menu bar countdown, battery saver** (built 2026-12-08 overnight; not yet tested by Nishant). docs/jarvis-night2.md.
- [x] **Batch 3: date maths, holidays, percent/grades, primes/number formats, periodic table, constants, moon, spending log + budget,
  jokes/quotes/facts, NATO/Morse, breathing, keep awake, device batteries, key-down preload (~80 ms faster)** (built 2026-12-09; not yet tested by Nishant). docs/jarvis-night3.md.
- [ ] Phase 13: Future You integration.
- [x] **Phase 14: Performance, reliability and security audit** (2026-11-30). docs/jarvis-phase14-audit.md.
- [x] **Phase 15: Proactive intelligence** (authorized and built 2026-11-30; not yet tested by Nishant). docs/jarvis-phase15.md.
