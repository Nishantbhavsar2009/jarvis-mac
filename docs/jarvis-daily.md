# Jarvis: focus timer, habit log, day recap and journal (2026-12-07)

All local, no AI, answers in under 0.05 s (the recap ~0.5 s: it reads Calendar and your task list).

## Focus timer (`jarvis/focus.py`)
- "focus for 45 minutes", "start a 25 minute focus session", "pomodoro" (25 min), "focus for an hour".
- Hides open chat and mail apps (Messages, WhatsApp, Slack, Discord, Mail…; drafts stay safe). If you make a
  **focus mode** ("create a focus mode", "add dim the desk light to 30 to focus mode", "add play lofi to focus mode"),
  that mode runs instead and is undone at the end.
- A one-off Jarvis timer (launchd) ends it: apps come back, a notification + voice says "Focus done… take a short break",
  and the minutes go into the habit log. "How long is left", "stop focusing" (ends early, still logs the minutes).

## Habit log (`jarvis/habits.py`, `jarvis-habits.json`)
- "log a workout", "log 2 glasses of water", "log 30 minutes of reading", "I drank a glass of water", "I meditated for
  10 minutes", "I went for a run", "I read 20 pages". A new habit name needs "log …" ("log flossing").
- "how was my week", "what did I log today", "how much water did I drink today", "what's my workout streak". "Undo" removes the last log.

## Day recap and journal (`jarvis/recap.py`)
- "recap my day" / "how was my day": today's events, habits and focus, what you captured, how many things Jarvis did,
  what's still open, and tomorrow's first event. Then: "Anything for your journal?"
- "journal: today I …" / "dear diary …" saves an entry (knowledge database, kind journal; undoable).
  "read my journal", "… for yesterday / this week".
- "recap my day every day at 10 pm" schedules it (notification + voice).

## Test steps
1. "Log a workout", "I drank 2 glasses of water", "how was my week".
2. "Focus for 2 minutes": Messages/WhatsApp hide. Wait: after ~2 minutes Jarvis says focus is done and they come back.
3. "Journal: tested the new features", then "read my journal".
4. "Recap my day".
5. "Recap my day every day at 10 pm", then "list my routines".
