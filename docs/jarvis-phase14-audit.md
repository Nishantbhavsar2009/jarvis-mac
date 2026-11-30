# Jarvis Phase 14: performance, reliability, security and maintainability audit (2026-11-30)

Measured on the M5 MacBook Air (24 GB, macOS 27), Jarvis built from this repository.

## Performance (measured)
| What | Result |
|---|---|
| Idle app, wake word listening | 4.0% of one core (2.4 s CPU per minute), 62 MB memory, energy impact 4.3 |
| App restart → listening for "Jarvis" | 2.2 s |
| Local commands (18-request benchmark) | 0.07-0.24 s after you stop talking, median 0.09 s (unchanged since Phase 7.5) |
| CPU per request | ~1.0 s (the warm Claude worker started at key press; kept so AI answers start sooner) |
| AI answers (Phase 7.5 measurements, not re-run to save plan usage) | Claude Haiku ~5-8 s end to end; Codex 5-6 s, streaming from ~2 s |
| Battery event (power change) | ~0.4 s, ~0.3 s CPU, a few times an hour |
| Clipboard check (when on) | one integer comparison per second in the app; Python only on a new copy |
| Watches and timers | launchd starts them only on events; no Jarvis process runs while waiting |
| Jarvis data on disk | 1.1 MB in total. Largest files are Atticus's own logs: app.err 490 KB (92% "Focus guard" debug lines), log.jsonl 442 KB, ~4 weeks. Growth is slow; Jarvis's own lists are capped. |
| Voice transcription latency | Not measurable from outside the app (Apple's recognizer runs inside it with its own permission); it streams words live, so finalizing is near-instant after you stop. |
Most idle CPU is the always-on wake-word recognizer (upstream Atticus). Turning the wake word off, or privacy mode, removes it.

## Memory (follow-up, 2026-11-30)
| What | Memory |
|---|---|
| Jarvis at rest (app + helper) | ~70 MB |
| Claude worker started at each key press | ~340 MB for the few seconds of a request, then closed |
| Hourly proactive check | ~100 MB for ~4 s, ~0.5 s CPU |
New: the key-press worker is skipped when macOS reports memory pressure. "Turn on memory saver" skips it always: local
commands use no extra memory (and measured slightly faster, 0.06 s vs 0.09 s); AI answers start ~1 s later.

## AI efficiency
- 50 requests in the whole log really reached an AI; 10 of them would now be answered locally (time/date, "send it",
  WhatsApp with commas: fixed in earlier phases).
- Fixed in this phase (each had gone to an AI, 5-17 s): fillers like "I mean, just…" or "and tell me…" in front of a local
  command; "hello", "who are you", "how are you"; "open Atticus settings"; "is Claude/Codex working?"; sine/cosine/tangent,
  square roots and logs.
- Never AI: saved modes, notes, tasks, reminders, calendar maths, diagnostics, file search, clipboard, monitoring, routines,
  transcription and dictation (unless you turn on AI cleanup). Background checks never call an AI.
- System prompt: Jarvis adds ~210 characters (personality); Atticus's budget tests still pass.

## Reliability
- Covered by tests: brain fallback and cooldowns, sign-in failures, outages (no pointless retry), duplicate-action
  prevention, privacy mode, stop everything, undo, scheduler catch-up after sleep (late runs within limits), restarts
  (all state is on disk).
- New: a bug in any Jarvis feature can no longer break a request. It falls back to plain Atticus and is written to
  `~/.config/atticus/jarvis-errors.log` (private, last ~200 lines).
- New: a damaged Jarvis settings file is kept as `*.corrupt` and replaced with defaults. A damaged knowledge or clipboard
  database is set aside as `*.corrupt-<time>` and recreated, instead of crashing.
- The two long-standing test failures also fail on a pristine copy of upstream Atticus with this Mac's Python 3.15.2:
  `test_hook_and_helper_launch_runs_from_cached_bytecode_outside_the_app` (Python doesn't write the main script's cache in
  that test's fake home) and `test_pi_sigterm_stops_its_descendant` (the test's fake Pi never starts). Pre-existing, not Jarvis.
- Permission denial: every Mail/Reminders/Calendar/Contacts/Accessibility message names the app as System Settings lists it.

## Security
- The fork is **public**. No credentials, keys, settings, databases or Keychain data are in it (all Jarvis data lives in
  `~/.config/atticus` and the Keychain). Fixed: a friend's first name used as an example word and the locker-code example
  from your instructions were in public files; both replaced with neutral examples. They remain in older commits; rewriting
  public history needs a force-push, so it wasn't done without asking.
- Private files are owner-only (0600); the upstream-sync log was readable by other users of this Mac and is now 0600.
- No shell commands are built from user text; AppleScript gets app names escaped and message text as arguments; Spotlight
  phrases are now escaped. Messages, web pages and files are passed to AIs only as marked, untrusted data, after consent;
  send/buy/delete always ask in code (not just the prompt); nothing is ever sent automatically.

## Maintainability
- Jarvis's changes to Atticus's own files: 179 added and 3 removed lines (atticus.py: 4 lines; the rest is one marked block
  in Atticus.swift and small marked hooks). Everything else is in the `jarvis/` package (19 modules) and its tests.
- `jarvis/__init__.py` (~1,300 lines) holds Phases 1-4; splitting it would be tidier but risky for little gain right now.
- No third-party dependencies: Python standard library, macOS tools and Atticus. Nothing to patch or audit externally.
- Upstream sync verified on 2 real new upstream commits (dry run): clean merge, no new test failures, app compiled and
  self-tested; nothing installed.
- Rollback script syntax checked; it asks before changing anything.

## Limitations
- AI latency is mostly the providers'. The always-on wake word costs ~4% of a core. Atticus's helper processes cost ~1 s
  each where AI requests need screen context.
- Transcription latency and real battery drain per feature can't be isolated from outside the app.
