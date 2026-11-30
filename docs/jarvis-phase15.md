# Jarvis Phase 15: proactive intelligence (2026-11-30)

Jarvis now speaks up on its own, but only when it's useful, and it never uses AI to decide. Code: `jarvis/proactive.py`.

## What it does (on by default unless marked)
| Alert | When | How it knows (no AI) |
|---|---|---|
| Coming up | 10 minutes before a timed calendar event | the hourly check sets one exact timer per event (Calendar permission needed) |
| Due today | once each morning (7-11), if tasks are due or overdue | Apple Reminders (closes Reminders again if it had to open it) |
| Memory is critical / Storage nearly full / Mac is hot | at most once a day each | macOS memory pressure, `df`, thermal state |
| Welcome back | when you unlock after saying "I'm leaving" | the snapshot "I'm leaving" already saves |
| Emails waiting (off) | once each afternoon, only if Mail is already open | Phase 11's local email rules |

## The rules (enforced in code)
- **Zero AI while waiting.** One hourly launchd timer (`com.jarvis.proactive`) plus the unlock event. Measured: ~0.5 s CPU
  per hour, ~100 MB for a few seconds, then nothing runs.
- At most 3 alerts an hour (urgent ones excepted), each kind once a day.
- Quiet hours (`jarvisQuietStart/End`): low-priority alerts are dropped, the rest are silent.
- Privacy mode: everything is dropped except critical system warnings. "Stop everything" pauses alerts for an hour.
- Focus: alerts are normal notifications, so macOS Focus filters them. Speaking is off by default; even when turned on
  it only speaks when Jarvis can see Focus is off (macOS only shows that with Full Disk Access).
- Never sends, deletes, buys or opens anything by itself. Suggestions only ("say take me back").

## Voice commands
- "turn off proactive alerts" / "turn on proactive alerts"
- "pause alerts for 2 hours" / "pause alerts for the rest of the day"
- "turn off event alerts", "turn on email follow-ups", "turn off resume suggestions", "turn off system warnings"
- "what alerts are on"
- "speak proactive alerts" / "turn off proactive speech"

## Considered and left out
- WhatsApp follow-ups: WhatsApp can only be read while its window is open, with your consent.
- An alert for every download: low value; "tell me when this download finishes" already exists.
- Guessing routines from your habits: would mean watching what you do, and it nags.

## Test it
1. Say "what alerts are on". You should hear the list, instantly.
2. Add a calendar event starting in 20 minutes, wait for the next hourly check (or run
   `python3 ~/Applications/Atticus.app/Contents/Resources/atticus.py --jarvis-proactive`). A "Coming up" notification should
   appear 10 minutes before it.
3. Say "I'm leaving" (the Mac locks), wait 5 minutes, unlock. A "Welcome back" notification should appear.
4. Say "pause alerts for 1 hour", then "turn off proactive alerts", then "turn on proactive alerts".
