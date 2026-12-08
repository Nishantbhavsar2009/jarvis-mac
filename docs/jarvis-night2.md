# Jarvis: night of 2026-12-08: tools, timers, flashcards and more

Everything below is local: no AI and no internet. Measured in the installed app, each answer takes 0.08–0.14 s.
Say “what can you do” or “help with timers / studying / tools / files …” to hear examples at any time.

## New things to say

| Feature | Try saying | Notes |
|---|---|---|
| Unit conversion | “convert 5 miles to km”, “72 fahrenheit in celsius”, “how many cups in a liter” | length, weight, volume, time, speed, data, area, energy, temperature (`jarvis/tools.py`) |
| World clock | “what time is it in Tokyo”, “what's 3 pm in London”, “9 am Tokyo time”, “time difference with New York” | about 150 cities, countries and zones |
| Dictionary | “define serendipity”, “what does ephemeral mean”, “how do you spell rhythm” | the Mac's own Dictionary data |
| Random | “flip a coin”, “roll two dice”, “roll a d20”, “pick a number between 1 and 50”, “pick one: pizza, tacos or sushi” | |
| Money maths | “18% tip on 64.50”, “tip on 80”, “split 120 four ways”, “split 80 between 3 with a 20% tip”, “percent change from 50 to 65” | |
| Countdowns | “add a countdown to my exam on March 3”, “my birthday is on June 14”, “how many days until my exam”, “list my countdowns”, “delete the exam countdown” | undoable; deleting asks for a yes first; “my birthday is on …” never replaces an existing countdown; the briefing mentions countdowns in the next 7 days |
| Text tools | select text, then “count the words in this”, “make this uppercase / title case / sentence case” | the result goes on the clipboard (⌘V) |
| Timers | “set a timer for 10 minutes”, “pasta timer for 8 minutes”, “how long is left on my timer”, “cancel the pasta timer” | one sleeping process per timer, no polling (`jarvis/timers.py`) |
| Alarms | “set an alarm for 7 am”, “wake me up at 6:30”, “list my alarms”, “cancel my alarm” | rings for about 20 seconds; the Mac must be awake with the sound on |
| Stopwatch | “start a stopwatch”, “lap”, “how long has the stopwatch been running”, “stop the stopwatch” | |
| Timed reminders | “remind me to call mom in 20 minutes”, “remind me at 5 pm to take my medicine”, “remind me tomorrow at 9 to email Sam” | a real Apple Reminder, so your iPhone gets it too; undoable |
| Repeating nudges | “remind me to drink water every hour”, “every 20 minutes remind me to look away from the screen”, “stop reminding me to drink water” | only within your day (8 AM–10 PM); never while paused, in quiet hours or in a focus session; stopping one asks for a yes first |
| Flashcards | “add a flashcard: mitochondria is the powerhouse of the cell”, “biology flashcard: osmosis means water moving through a membrane”, “quiz me on biology”, “list my decks” | spaced repetition; during a quiz, just say the answer, or say “show me”, “skip”, “I got it”, “stop the quiz”. Questions and commands still work mid-quiz; a missed card comes back once for practice; “delete the last flashcard” asks for a yes (`jarvis/study.py`) |
| Contacts | “what's Sam's phone number”, “what's mom's email”, “when is Priya's birthday” | read-only; macOS asks once to allow Contacts. “mom”/“dad” use the relations on your own card |
| Help guide | “what can you do”, “help with studying”, “give me a tip” | `jarvis/guide.py` |
| Pick up where you left off | “pick up where I left off” | after “I'm leaving”, reopens what you had in front |
| Menu bar countdown | (shows by itself) | time left on a timer or focus session (or the stopwatch's time) next to the icon. Settings → “Countdown in the menu bar”, or say “hide the menu bar countdown” |
| Briefing and day recap | (automatic) | now also mention flashcards due, countdowns in the next 7 days and tomorrow's alarm |
| Battery saver | (automatic) | no early Claude worker (~340 MB, ~1 s of CPU per key press) in privacy mode, in local-only mode, or on battery at 20% or less |

## Test steps (about 10 minutes)
1. “What can you do?”, then “help with timers”.
2. “Convert 10 kg to pounds”, “what time is it in London”, “define ubiquitous”, “flip a coin”.
3. “Set a timer for 1 minute”. Watch the countdown next to the menu bar icon, then wait for the chime.
4. “Remind me to stretch in 2 minutes”. Check that it shows up in Reminders (on your iPhone too).
5. “Add a flashcard: the capital of Peru is Lima”, then “quiz me”, then say “Lima”.
6. “Add a countdown to my exam on March 3”, then “how many days until my exam”.
7. Select a sentence in any app, say “make this uppercase”, then press ⌘V.
8. “Set an alarm for” a time 2 minutes from now; then “list my alarms”. Let it ring (say “stop everything” to silence it).
9. “Remind me to drink water every hour”, then “stop reminding me to drink water” and say “yes, remove it”.
10. “What's mom's number” (macOS asks once for Contacts).

## Honest limits
- Alarms and timers ring only while the Mac is awake. A sleeping Mac rings when it wakes: a timer says it was late, and
  an alarm more than an hour late is skipped. Waking the Mac from sleep needs admin rights, so Jarvis doesn't do it.
- Time zones use names Jarvis knows (cities, countries, EST/PST/IST…). An unknown place goes to the AI as before.
- The dictionary answers with the first meaning only.
- “EST”/“PST” mean the US Eastern/Pacific time of the day (daylight saving included), as people usually mean them.
- Flashcard answers: short answers and numbers must match exactly; “not X” or “unX” never counts as “X”.
