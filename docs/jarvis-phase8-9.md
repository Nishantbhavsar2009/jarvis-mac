# Jarvis Phases 8 and 9 (built 2026-11-30, overnight; not yet tested by Nishant)

## Phase 8: quick capture, scratchpad, personal knowledge
- Say "remember this startup idea: …", "capture this thought: …", "save this website for later", "remember what we decided
  about this project: …", "save this as something I should research", "jot down …", "add this to my tasks", "save … to Future You".
- Classified by fixed rules into task / idea / decision / link / research / event / inbox; stored in a local SQLite database
  with full-text search (`~/.config/atticus/jarvis-knowledge.db`). "This" means your selected text, else the page or document
  in front. Tasks go to your task app (Reminders by default). Duplicates are reported. Passwords and codes are refused
  (they belong in Keychain notes: "remember my … is …").
- Scratchpad: "start a scratchpad" → everything you say is written down (never acted on) → "pause / resume / finish
  scratchpad" → "save it", "discard it", or ask for an AI "summarize / organize / extract tasks from it" (only then is AI used,
  with only the transcript; extracted tasks are listed, never created automatically).
- Search: "what ideas have I saved recently?", "what did I decide about this project?", "find my notes about …" (also lists
  matching Keychain note names and Spotlight documents), "what was that website I saved last week?". Manage: "list my
  ideas", "delete idea 2" (asks yes), "change idea 1 to …", "undo", "export my knowledge" (Markdown in Documents).
- Measured on the real app: 0.14-0.68 s per command, no AI.

## Phase 9: calendar, reminders, Things
- Calendar (Apple Calendar via Atticus's EventKit helper; plain interval maths): "what's on my calendar today/tomorrow",
  "when am I free tomorrow", "find me two free hours this weekend", "do I have any conflicting events", "what's my next
  event", "how busy am I", "suggest a focus session", "add a two-hour study session tomorrow morning" (previewed; added only
  after "yes"), "search my calendar for …". **Needs Calendars permission** (not granted yet): System Settings → Privacy &
  Security → Calendars → turn on Atticus. Jarvis explains this instead of failing.
- Reminders: "remind me to … when I open Safari", "… when I get back to <project>" (a window with that name), "… next time I
  use my Mac" (unlock), "remind me to … every day / every Monday at 9" (Jarvis scheduler), "what reminders do I have
  (today)", "find my reminder about …", "mark … as done" (undoable). App/unlock triggers are event-driven (Atticus.app
  listens; Python starts only if a waiting reminder could match). Reminders speak unless privacy mode or "Speak reminders"
  is off; they never bring windows forward unless "Reminders can bring windows forward" is on (Settings → Jarvis tasks
  and reminders). Listing reminders takes ~3-4 s (Reminders' scripting is slow; was 11 s before batching).
- Things 3: "add … to Things", "add … to my admissions project in Things for tomorrow" (official `things:///add` URL scheme:
  no permission prompt, Things stays in the background), "what tasks do I have today" and "mark … as done" use Things'
  AppleScript (macOS will ask once to allow it). "Use Things for my tasks" makes Things the default (also in Settings).
  The morning briefing lists tasks from the default app.
- Unsupported, said honestly: location-based reminders (Reminders' scripting can't create them: set "When Arriving" in the
  Reminders app); Future You (no import interface yet: items wait in the Jarvis inbox, Phase 13); deleting calendar events
  (Jarvis never deletes them); Things deadlines/tags/checklists by voice (possible via the URL scheme later).
- Not verified on the real apps overnight, to avoid creating real items or triggering permission prompts you couldn't
  answer: adding to Things, reading Things' Today list, calendar answers (no permission yet). All are covered by tests with
  fake data.

## How to test (5 minutes)
1. Allow Calendars for Atticus (System Settings → Privacy & Security → Calendars), then: "when am I free tomorrow?",
   "what's my next event?", "add a one-hour focus block tomorrow morning" → "yes".
2. "Add test from Jarvis to Things" → check Things' Inbox. "What tasks do I have today in Things?" → allow the prompt once.
3. "Remind me to stretch when I open Safari" → open Safari.
4. "Remember this idea: …", then "what ideas have I saved recently?".
5. "Start a scratchpad", say two thoughts, "finish scratchpad", "save it".
