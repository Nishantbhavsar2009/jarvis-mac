# Jarvis Phase 7.5: speed (measured 2026-11-29 on an M5 MacBook Air, 24 GB)

Benchmark: `scripts/jarvis-bench.py` replays what Atticus.app does for a spoken ask (process starts at key-down, words sent
after 1.5 s of "speech", the app's own environment), and times the first line, the first visible answer, the first
speakable sentence and the end, plus CPU and memory. `--ai` adds 6 small AI asks (left out by default to save plan usage).

## Causes found (by measurement, not guesswork)
1. **Claude Code indexed the whole temp folder on every key press.** Atticus starts the warm Claude worker in the system
   temp folder; Claude Code runs ripgrep over its working folder at start. On this Mac that folder had ~97,000 entries
   (28 GB): 7-15 s of CPU per request (even for local commands) and a slower Mac while it ran.
2. **Instant answers waited for the screen read.** Atticus reads the front window at key-down in case an AI needs it
   (it launches the Atticus binary as a helper, ~1 s, 3 s under load), and the instant path joined that thread before
   answering.
3. **Date/time questions went to Claude** (6-7 s). "WhatsApp, Name, message" with commas also missed the local path
   (one went to Opus for 88 s).
4. **Model choice**: earlier "Most capable" with Opus gave 41 s median AI answers in the logs. Now Cheapest (Haiku).
5. **Codex showed nothing until the full answer** (Pi streams from ~2 s; Atticus waited ~5-6 s for the end).

## Fixes
- `jarvis/perf.py`: Claude workers (main asks, meeting copilot) start in an empty private folder; local answers abandon
  the speculative screen read (a placeholder prevents a screenshot); Codex words stream to the box and to read-aloud
  through a one-line hook in Atticus's `run_pi` loop.
- `jarvis/quick.py`: time, date, tomorrow/yesterday, weekday dates, days until a date: instant.
- RAM question uses `ps` (0.1 s) instead of `top` (1-1.5 s).
- Speed controls without new settings: "answer quickly" (Haiku for that ask), "think deeply about this" (Opus);
  "fast / balanced / deep thinking mode" set Atticus's Intelligence setting; "local only mode" (`jarvisLocalOnly`,
  also a Settings switch) blocks cloud AI but keeps listening.

## Results (same 18 local requests, before → after)
| | before | after |
|---|---|---|
| local commands, answer after words | 1.32-2.15 s | **0.06-0.07 s** |
| diagnostics | 1.43-3.74 s | **0.07-0.30 s** |
| date/time | 6.5-7.5 s (Claude) | **0.06 s** (local) |
| CPU per request | 14.6-23.3 s | **~1.0 s** |
AI asks (6 small): before 6.6-7.9 s to the first visible answer on Claude Haiku. After the fixes Claude hit the Pro
plan's limit (the night's testing added to normal use), so they ran on Codex: 5.3-6.3 s, then streaming was added
(Pi's own first words arrive at ~1.9 s). AI benchmarks were then stopped to save plan usage.

## Investigated, not adopted
- `claude --bare` (faster start): never reads the subscription sign-in (needs a paid API key) and skips hooks
  (Atticus's safety gate). Rejected.
- Lighter Codex models (gpt-5.4-mini/nano): rejected by the ChatGPT subscription (HTTP 400). Only the default works.
- Skipping the warm Claude worker for local commands: it still costs ~1 s CPU and ~0.4 GB briefly per key press, but
  saves 1-2 s on every AI ask; kept. Words are not known at key-down, so it can't be skipped reliably.
- Replacing Atticus's per-request helper launches (~1 s each, app binary) with IPC to the running app: large upstream
  change; the instant path no longer waits on them, AI asks still do (~1 s).
- A local LLM: not needed for routing (local rules) and would cost memory/battery continuously.

## Remaining bottlenecks
- AI answers: provider latency (Claude Haiku ~3 s for a fresh short call; Codex default model ~2-3 s), plus ~1-2 s of
  Atticus context gathering (window target, screen summary) before the request is sent.
- Atticus launches its app binary for helper calls (~1 s each).
- Speech: Atticus already streams sentence by sentence; first audio comes with the first complete sentence.
