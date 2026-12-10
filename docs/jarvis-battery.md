# Jarvis: wake word battery saver (2026-12-10)

## What was using the battery
Measured on this Mac over ~31 hours with the wake word on:

| Process | CPU time | Why |
|---|---|---|
| `localspeechrecognition` (Apple's speech model) | 94 min | heard every bit of mic audio, even silence |
| Atticus | 78 min | ~21 wake-ups a second passing mic audio along |
| `coreaudiod` (shared) | part of 256 min / 3 days | keeping the mic open |

Roughly 10% of one CPU core, all day and night. It never paused for a locked screen or a sleeping display, only for full system sleep.

## What changed (`jarvisWakeSaver`, on by default)
- **Pauses while the screen is locked, the display is off, or the battery is 20% or less (unplugged).** The mic closes completely.
  It comes back within a second of unlocking / waking / plugging in. All from macOS notifications: nothing polls.
- **Skips silence.** While listening, only sound louder than the room (about 6 dB above its own background level, judged per 100 ms
  window because the mic's own 10 ms chunks are too jumpy) reaches the speech model, plus 0.75 s from just before (the start of
  "Jarvis") and 2 s after. A quiet room, or steady fan/air-con noise, costs the speech model nothing. Once a minute `app.err` says
  `Wake word: heard sound in N% of the last minute`.
  Steady loud sound (music) slowly becomes "the room"; a voice over it still gets through when it is louder than the music.
- Clipboard history off → Jarvis no longer checks the clipboard every second.

First try judged each 10 ms chunk: fan noise (about -49 dB here) kept it open ~100% of the time. Fixed by the 100 ms windows.

`app.err` shows why the wake word waits, e.g. `Wake word: waits (screen locked)`.

## Switches
- Settings → Jarvis → **Wake word battery saver**.
- Say "keep listening when locked" (off) or "turn on the wake word saver" (on). Turn it off if you use "Jarvis" with the Mac locked
  (e.g. the lights from bed).

## Test steps
1. Say "Jarvis, what time is it" in a quiet room: it still wakes.
2. Say it with music playing at normal volume: it should still wake (tell me if it misses).
3. Lock the Mac (⌃⌘Q), wait 5 s, unlock: `tail ~/.config/atticus/app.err` shows `waits (screen locked)` then `listening`.
4. Activity Monitor → CPU: with the room quiet, `localspeechrecognition` should sit near 0%.
