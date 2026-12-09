# Jarvis: batch 3 (2026-12-09): maths, science, spending, fun, Mac helpers, faster answers

Everything below runs on this Mac with no AI and no internet. Say “help with maths / science / spending / fun” for examples.

## Faster
- **Preload while you talk.** Each ask is a fresh Python started when you press the Jarvis key. Loading Jarvis's modules
  (about 300 patterns) took ~80 ms *after* you stopped talking. It now happens in the background while you are still
  talking, so local answers are ~80 ms quicker (`jarvis/perf.py`, `preload`). Measured: 81 ms → 0 ms left after release.
- The new modules check a few keywords first, so asks they don't handle cost under 0.04 ms each.
- The help overview is shorter to listen to.

## New things to say

| Feature | Try saying | Notes |
|---|---|---|
| Day of any date | “what day is March 3”, “what day does Christmas fall on” | `jarvis/calc.py` |
| Date maths | “what's the date in 45 days”, “what was the date 100 days ago”, “how many days between June 1 and August 15”, “what week is it”, “how many days are left in the year” | |
| Holidays | “when is Thanksgiving”, “when is Easter 2027”, “how many days until Mother's Day” | fixed and moving holidays (US dates; “UK Mother's Day” too). Lunar holidays such as Diwali aren't included |
| Age | “how old is someone born on May 1 2009” | |
| Percentages and discounts | “20 is what percent of 80”, “30% off 45”, “increase 50 by 10%” | plain sums (“15 percent of 80”) still use Atticus's calculator |
| Grades | “average of 85, 92 and 78”, “median of 3 9 4 1”, “what do I need on my final to get a 90 if I have an 85 and the final is worth 30%” | |
| Number facts | “is 97 prime”, “factors of 84”, “prime factors of 360”, “gcd of 12 and 18”, “lcm of 4 and 6” | |
| Number formats | “42 in binary”, “hex ff in decimal”, “1999 in roman numerals”, “MCMXCIV in numbers”, “write 1234 in words” | |
| Periodic table | “what's the atomic number of iron”, “what element is Fe”, “symbol for gold”, “what is element 79” | all 118 elements (`jarvis/science.py`) |
| Science constants | “speed of light”, “what's Avogadro's number”, “acceleration due to gravity”, “absolute zero” | |
| Moon | “what's the moon phase”, “when is the next full moon” | computed; right to within about a day |
| Spending log | “I spent 12 dollars on lunch”, “how much did I spend this week”, “how much have I spent on food this month”, “list my expenses today”, “undo that” | stays on this Mac (`jarvis-expenses.json`, private) (`jarvis/expenses.py`) |
| Budget | “set my monthly budget to 300”, “how much budget do I have left” | every spending answer then says what's left |
| Jokes, quotes, facts | “tell me a joke”, “another one”, “motivate me”, “tell me a fun fact” | no repeats in a row; saves AI usage (`jarvis/fun.py`) |
| NATO and Morse | “spell Nishant in the NATO alphabet”, “SOS in Morse code”, “what does ... --- ... mean in Morse” | |
| Breathing | “help me breathe”, “I'm stressed” | one minute of spoken box breathing; “stop everything” ends it |
| Keep the Mac awake | “keep my Mac awake for 2 hours”, “keep the screen on until 5 pm”, “let my Mac sleep” | macOS's own `caffeinate`, 12 hours at most; undoable; stop everything ends it (`jarvis/macx.py`) |
| Device batteries | “what's my AirPods battery”, “how much battery does my mouse have” | left, right and case; warns at 20% or less |

## Test steps (about 10 minutes)
1. “What can you do?”, then “help with maths”.
2. “What day is March 3?”, “how many days until Thanksgiving?”, “what's the date in 45 days?”
3. “What do I need on my final to get an 80 if I have an 85 and the final is worth 30%?” (answer: 68.3%).
4. “Is 91 prime?”, “42 in binary”, “1999 in roman numerals”.
5. “What's the atomic number of gold?”, “what's the moon phase?”
6. “I spent 12 dollars on lunch”, “set my monthly budget to 300”, “how much did I spend today?”, then “undo that”.
7. “Tell me a joke”, then “another one”. “Spell your name in the NATO alphabet.”
8. “Help me breathe”. Follow along, or say “stop everything” to end it.
9. With AirPods connected: “what's my AirPods battery?”
10. “Keep my Mac awake for 1 hour”, then “is my Mac being kept awake?”, then “let my Mac sleep”.

## Honest limits
- Holidays use US dates for US holidays; Diwali, Eid and other lunar holidays aren't included (they need a published table).
- The Moon is computed from its average cycle, so “next full moon” can be a day off.
- Spending is what you tell Jarvis: it doesn't read your bank. Amounts without a currency use the one you usually say.
- AirPods report battery only while connected to this Mac. Some third-party mice don't report battery to macOS.
