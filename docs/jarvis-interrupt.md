# Jarvis: interrupt while it talks

Approved by Nishant in chat on 2026-11-30 ("both": by voice and by key).

## Why
Long answers are read aloud; Nishant wants to cut in, like talking to a person, instead of waiting or pressing twice.

## Design (as built)
- **Key:** pressing the Jarvis key while it talks now stops the voice (and any answer still being written) and starts
  listening in the same press. Before, the first press only stopped the voice. Esc still only stops.
  Hook: one line in `shortcut(_:)` posts `jarvis.keyInterrupt`; `JarvisBargeIn.observe()` does the rest (a notification,
  because upstream tests copy `shortcut(_:)` and the hotkey code into harnesses).
- **Voice:** while an answer is read aloud, `JarvisBargeIn` (Atticus.swift, Jarvis block) runs Apple's on-device
  recognizer. Saying the wake word ("Jarvis") or stop / wait / quiet / enough / shush / pause stops the voice and
  starts listening (same as the wake word). Hook: one line in `SpokenSentence.play` (upstream tests copy `speakNext()`, so it isn't hooked).
- **Echo guard:** the mic also hears Jarvis's own voice, so a word in the sentence being spoken (or the one before) never counts
  (an answer that says "wait" can only be stopped with "Jarvis" or another stop word). Only the last 3 heard words are checked.
- **Cost:** listens only while speaking, stops 0.6 s after the voice ends; no AI, nothing leaves the Mac. The orange mic
  dot shows while Jarvis talks.
- **When it is off:** wake word off, privacy mode, paused, a meeting recording, no mic/speech permission, or
  `jarvisBargeIn` false. Voice: "turn off interrupting" / "let me interrupt you".

## Not done / limits
- No acoustic echo cancellation: with loud speakers it may miss you; headphones work best.

## Test steps
1. Ask something with a long answer ("Jarvis, explain how a rainbow forms"). While it talks, say "Jarvis". It stops and
   listens; ask something else.
2. Again, and this time say "stop". It stops and listens.
3. While it talks, press the Jarvis key once and speak: one press is enough.
4. Esc while it talks: it just goes quiet (as before).
5. Say "turn off interrupting", ask a long question, say "stop": it keeps talking. Then "let me interrupt you".
