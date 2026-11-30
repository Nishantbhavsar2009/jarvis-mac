# Jarvis Phase 12: file search, clipboard history, monitoring (built 2026-11-30)

## File search (Spotlight's index and metadata, no AI, nothing uploaded)
"Find the PDF I downloaded three days ago", "find the presentation I edited yesterday", "where is that screenshot I took
this morning", "find all documents related to this project", "show me recently downloaded files", "find the document
containing the phrase …". Then "open 2" or "show 2 in Finder". Spotlight already skips folders you excluded in System
Settings → Spotlight; Jarvis also skips Library and hidden folders (and anything in `jarvisSearchExclude`). Only files
Spotlight has indexed can be found; text inside images or scanned PDFs usually isn't. Measured: 0.5-1.4 s.

## Clipboard history (off until you turn it on)
"Turn on clipboard history" (or Settings → General). Then: "what did I copy?", "search my clipboard for …", "find the code
snippet with …", "copy item 2 back", "summarize clipboard item 1" (asks before using AI), "delete clipboard item 3" and
"clear my clipboard history" (both ask yes), "pause clipboard history", "turn off clipboard history".
- Kept 7 days (`jarvisClipboardDays`), at most 500 items, in a private database on this Mac.
- Never saved: copies password managers mark as concealed, copies made in password apps (1Password, Bitwarden, Passwords,
  Keychain Access …, plus `jarvisClipboardExclude`), and text that looks like a one-time code, password, card number, API
  key/token or private key. Privacy mode pauses collection.
- Limitation: automatic detection can't recognize every secret (a password made of plain words looks like normal text).
  If you copy secrets from other apps, exclude them or pause history first.
- Cost: the app compares the clipboard's change counter once a second (macOS has no clipboard event); Python runs only
  when something new is copied and history is on.

## Monitoring (native events, no polling, no AI while waiting)
"Tell me when this download finishes", "tell me when this file changes" (the document in front), "tell me when a new file
appears in Downloads", "tell me when ffmpeg finishes" (any running process, via the kernel's exit event), "tell me if my
scheduled routine fails" (also in Settings), "what are you watching?", "stop watching". "Notify me when Codex is done" is
Atticus's own watcher (unchanged). Battery thresholds are from Phase 7. App freezes can't be detected reliably through
public macOS interfaces, so Jarvis says so. "Set quiet hours from 10 pm to 7 am": alerts become silent notifications;
privacy mode does the same; "stop everything" cancels all watches.

## Tested
94 Jarvis tests (fake Spotlight, scratch clipboard database, temporary Downloads, watch timers written to a scratch
folder). Real: recent downloads, last week's PDFs, screenshot/presentation searches, watch listing, clipboard status.
Not run for real: clipboard collection (it's your choice to turn it on) and real watches.

## Try
1. "Show me recently downloaded files", then "show 1 in Finder".
2. "Turn on clipboard history", copy a link, "what did I copy?", "copy item 1 back".
3. Start a large download, "tell me when this download finishes".
