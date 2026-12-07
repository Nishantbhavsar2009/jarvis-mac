# Jarvis Phase 10: workspace modes and Apple Shortcuts (built 2026-11-30)

## Modes
- Your study and break modes are unchanged, with one safety improvement: "close WhatsApp/Telegram/Messages" in a mode now
  **hides** those apps instead of quitting them, so unsent drafts are never lost ("quit X" still quits, gracefully, and
  never an app with unsaved documents).
- Say "<name> mode" to start one, "exit <name> mode" to undo it: hidden apps come back, closed apps reopen, music it started
  pauses, volume and dark mode go back, windows return to where they were before its layout.
- Admissions, business, coding and gaming mode ask what to open the first time (they're personal). Goodnight mode works now:
  tomorrow's calendar and tasks, then pauses music; "I'm leaving" locks up.
- Build modes by voice: "create a mode called startup mode", "add Notion to startup mode", "add this website to admissions mode",
  "add these tabs to coding mode", "add my coding layout to coding mode", "add the Battery Level shortcut to business mode",
  "whenever I say admissions mode, open Common App, Pages and Mail", "save my current setup as coding mode" (apps, browser tabs
  and window positions), "what's in study mode", "remove Spotify from study mode", "delete startup mode" (asks yes), "undo".
- Schedule any mode with the existing routines: "every weekday at 9am, coding mode".
- Focus: macOS doesn't let apps switch Focus directly; make a shortcut with Shortcuts' "Set Focus" action and add it to a mode.

## Shortcuts
- "What shortcuts do I have?", "run my morning shortcut". Jarvis can't see inside a shortcut, so each one asks once before
  its first run; names that suggest sending, buying or deleting ask every time and are skipped inside modes. Privacy and
  local-only modes block shortcuts.

## Tested on the real app
Listing shortcuts (0.66 s), listing/inspecting modes, and a full create → add Calculator → run → exit → delete round trip
(0.24-0.53 s each, no AI). Not run for real: your own modes (they quit/hide apps you use) and your shortcuts (each needs your OK).

## Try
1. "Create a mode called reading mode", "add Books to reading mode", "add volume 30 to reading mode", "reading mode", then "exit reading mode".
2. "Save my current setup as coding mode", close a few windows, "coding mode".
3. "What shortcuts do I have?", "run my battery level shortcut" → "yes".
4. "Goodnight mode".

## Home + Mac scenes (added 2026-12-07)
Modes can include Control4 steps: "create a movie mode", "add dim the home theater lights to 20 to movie mode",
"add close the theater curtain to movie mode", "add set the home theater AC to 24 to movie mode", "add pause music to movie mode".
Saying "movie mode" runs them all (several rooms are fine: you built the mode). "Exit movie mode" puts the lights and fans
back how they were; curtains and ACs are not reversed (say "open the theater curtain" yourself).
