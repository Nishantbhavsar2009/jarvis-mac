# Jarvis Phase 6: routing and voice (results, 2026-11-29)

## How a request is handled now
1. **Native commands first, no AI**: Jarvis's own commands (notes, tasks, modes, routines, layouts, volume, privacy, undo…)
   and Atticus's instant commands (open/close apps, maths, music, window moves). Measured overhead of Jarvis's checks
   before an AI ask: about 0.02 ms.
2. **One AI brain, chosen locally** (`jarvis/routing.py`, setting "Choosing a brain" = Automatic, the new default):
   - Claude-only needs (teach-me, drawing, pointing, background agents for long multi-step jobs) → Claude.
   - A follow-up within 10 minutes stays with the brain that has the conversation.
   - Quick asks go to the other brain only if it has been clearly faster (30%+, from recent real response times).
   - Otherwise your preferred brain ("Main brain", or "use Claude" / "use Codex").
   - A brain that hit a usage limit rests 30 min (then 1 h, 2 h, max 4 h if it keeps happening); a sign-in problem
     15 min; rate limiting 2 min; three failures in a row 10 min. One success clears it. These are Jarvis's own retry
     times. Jarvis never guesses quota percentages or reset times.
3. **The other brain as a fallback**, only if nothing was done yet, nobody said "stop everything", and that brain isn't resting.
   The fallback gets the same prompt, including the earlier conversation, so context carries over.
- "Always use Codex/Claude" switches to a fixed brain; "decide for yourself" goes back to automatic. "Which brain are you
  using?" explains the mode and any resting brain. The box label shows the brain and, when relevant, why ("needs Claude").

## Sign-in check (read-only, nothing changed)
- Claude Code: signed in through claude.ai, Pro plan (`claude auth status`).
- Codex through Pi: OAuth sign-in with the ChatGPT account, status "ready" (`pi auth check --provider openai`). A real
  request still returns "Subscription Sharing usage limit" today: the ChatGPT plan's limit, which the cooldown handles.
- No API keys, no paid APIs, no global settings changed.

## Voice
- **Zero AI for listening**: wake word and transcription were already on-device (Apple SpeechAnalyzer, or whisper.cpp
  if chosen). One leak was found and closed: Atticus's dictation "Clean up" sent dictated text to Claude. Jarvis now
  cleans dictation locally (removes fillers) unless Settings → Jarvis brains → "AI dictation cleanup" is turned on.
- **Your words**: `jarvis/voice.py` writes `jarvis-vocabulary.json` (Jarvis, Claude, Codex, your modes, layouts, note
  names (never their values), people you WhatsApp, your ~/Projects folder names, words you teach with "learn the word …").
  Atticus.app adds them to the hints both speech engines already take (Apple's contextual strings, Whisper's prompt).
- **Jarvis's voice**: the app now picks the best installed calm British male voice (Daniel today) and upgrades by itself if
  a better one appears, without ever replacing a voice you picked. Synthesis measured at 0.7–0.9 s per full sentence
  for the installed standard voices; Atticus already speaks sentence by sentence and prepares the next one ahead.
- **Interrupting**: one press of the talk shortcut or Esc stops speech mid-sentence; ⌃⌥⌘. / "stop everything" also stops
  Jarvis's scheduled speech. Hands-free follow-up listening after each answer is Atticus's own and unchanged.

## Other engines: evaluated, not added
Nothing new was installed or downloaded (that needs your OK). `scripts/jarvis-speech-bench.py` is ready to compare
accuracy (word error rate), speed and memory on the same clips (your recordings plus synthetic ones) once an engine is present.
| Option | What it is | Why not yet |
|---|---|---|
| Apple Enhanced/Premium voices (e.g. Daniel Enhanced, Jamie Premium) | Free, Apple, fully local, much more natural | A download in System Settings → Accessibility → Spoken Content → System Voice → Manage Voices. Jarvis switches to it automatically. **Best next step.** |
| whisper.cpp (`brew install whisper-cpp` + Small 190 MB / Turbo 574 MB model) | Already supported by Atticus (Settings → Speech model) | Download needed; Apple's recognizer streams words live and needs nothing extra; worth measuring with the bench for names and accents |
| Parakeet (NVIDIA, MLX port) | Fast, accurate English-only recognition on Apple Silicon | New Python dependency and ~600 MB model; Atticus has no hook for it; only worth it if the bench shows Apple and Whisper miss your words |
| Kokoro-82M / Piper (local neural voices) | Natural free voices | New runtime and model (~80–300 MB), more memory and battery per answer than `say`; Apple's Premium voices are close without any dependency |
| ChatGPT / Claude voice modes | Consumer app features | Not offered to third-party apps through these subscriptions; not used |

## Not changed on purpose
- Wake-word listening still pauses while you are talking; a voice "stop" during Jarvis's own speech would need echo
  cancellation in Atticus's audio engine (upstream code); the shortcut, Esc and ⌃⌥⌘. already interrupt instantly.
