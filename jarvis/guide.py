"""A spoken guide to what Jarvis can do: "what can you do", "help with timers", "what can I say about files", "give me a tip".
Local, no AI. Each topic lists a few things to say, so new features are easy to discover without reading docs.
"""
import random
import re

TOPICS = {
    'timers': ('Timers, alarms and reminders', ['set a timer for 10 minutes', 'pasta timer for 8 minutes', 'how long is left on my timer',
               'set an alarm for 7 am', 'start a stopwatch', 'remind me to call mom in 20 minutes', 'remind me to stretch every day at 9']),
    'study': ('Studying', ['add a biology flashcard: osmosis means water moving through a membrane', 'quiz me on biology',
              'focus for 25 minutes', 'start a pomodoro', 'define photosynthesis', 'how do you spell necessary', 'add a countdown to my exam on March 3']),
    'tools': ('Quick tools', ['convert 5 miles to km', '72 fahrenheit in celsius', 'what time is it in Tokyo', "what's 3 pm in London",
              'flip a coin', 'roll two dice', '18% tip on 64.50', 'split 120 four ways', 'count the words in this', 'make this uppercase']),
    'maths': ('Maths and dates', ['what day is March 3', 'how many days until Thanksgiving', "what's the date in 45 days", '20 is what percent of 80',
              '30% off 45', 'average of 85, 92 and 78', 'what do I need on my final to get a 90 if I have an 85 and the final is worth 30%',
              'is 97 prime', '42 in binary', '1999 in roman numerals']),
    'science': ('Science', ["what's the atomic number of iron", 'what element is Fe', 'speed of light', "what's Avogadro's number",
                "what's the moon phase", 'when is the next full moon']),
    'money': ('Spending', ['I spent 12 dollars on lunch', 'how much did I spend this week', 'how much have I spent on food this month',
              'set my monthly budget to 300', 'how much budget do I have left', 'list my expenses today']),
    'fun': ('Fun and calm', ['tell me a joke', 'another one', 'motivate me', 'tell me a fun fact', 'spell Nishant in the NATO alphabet',
            'SOS in Morse code', 'help me breathe']),
    'files': ('Files and clipboard', ['open my resume', 'open the Jarvis folder', 'find PDFs I downloaded this week', 'open the last screenshot',
              'what did I copy earlier', 'tell me when my download finishes']),
    'notes': ('Notes, tasks and ideas', ['remember my locker code is 2580', 'add buy milk to my tasks', 'note that the meeting moved to Friday',
              'start a scratchpad', 'what ideas did I have this week', 'journal: today I finished the essay']),
    'calendar': ('Calendar and email', ["what's on my calendar today", 'when am I free tomorrow', 'any emails that need a reply',
                 'give me my morning briefing', 'recap my day']),
    'mac': ('Your Mac', ['open Safari and put it on the left', 'how much storage do I have left', "how's my battery health", 'which apps are using the most CPU',
            'turn on dark mode', 'set volume to 30', 'save this layout as coding', "I'm leaving",
            'keep my Mac awake for 2 hours', "what's my AirPods battery"]),
    'modes': ('Modes and routines', ['create a study mode', 'add Notion to study mode', 'study mode', 'exit study mode', 'goodnight mode',
              'run focus mode every weekday at 9', 'list my routines']),
    'home': ('Smart home', ['turn on the living room lights', 'dim the bedroom lights to 30', "what's on in the kitchen", 'open the curtains']),
    'habits': ('Habits', ['log a workout', 'I drank 2 glasses of water', 'how was my week', "what's my workout streak"]),
    'coding': ('Coding', ['ask Codex to add tests in the Jarvis project', "how's the coding agent doing", 'what did Codex change']),
    'safety': ('Safety and privacy', ['stop everything', 'turn on privacy mode', 'undo that', 'what did you just do', 'turn on memory saver']),
}
ALIASES = {'timer': 'timers', 'alarm': 'timers', 'alarms': 'timers', 'reminders': 'timers', 'reminder': 'timers', 'stopwatch': 'timers',
           'flashcards': 'study', 'flashcard': 'study', 'focus': 'study', 'school': 'study', 'homework': 'study', 'exams': 'study',
           'conversion': 'tools', 'converting': 'tools', 'units': 'tools', 'time zones': 'tools', 'dictionary': 'tools',
           'file': 'files', 'documents': 'files', 'clipboard': 'files', 'note': 'notes', 'tasks': 'notes', 'ideas': 'notes', 'journal': 'notes',
           'email': 'calendar', 'mail': 'calendar', 'schedule': 'calendar', 'meetings': 'calendar', 'apps': 'mac', 'windows': 'mac',
           'battery': 'mac', 'computer': 'mac', 'system': 'mac', 'routines': 'modes', 'mode': 'modes', 'lights': 'home', 'control4': 'home',
           'smart home': 'home', 'habit': 'habits', 'math': 'maths', 'dates': 'maths', 'numbers': 'maths', 'grades': 'maths', 'percent': 'maths',
           'percentages': 'maths', 'calculator': 'maths', 'chemistry': 'science', 'physics': 'science', 'elements': 'science', 'moon': 'science',
           'spending': 'money', 'expenses': 'money', 'budget': 'money', 'jokes': 'fun', 'quotes': 'fun', 'breathing': 'fun', 'relaxing': 'fun', 'code': 'coding', 'codex': 'coding', 'claude code': 'coding', 'privacy': 'safety', 'undo': 'safety'}
OVERVIEW = re.compile(r"what (?:else )?can you do(?: for me)?|what are you able to do|help(?: me)?|what can i (?:say|ask)(?: you)?|"
                      r"what (?:commands|features) do you have|show me what you can do|list your (?:features|commands|skills)", re.I)
TOPIC = re.compile(r"(?:help|tips?)(?: me)? (?:with|on|for|about) (?:the |my )?(.+)|what can (?:you|i) (?:do|say|ask)(?: you)? (?:with|about|for) (?:the |my )?(.+)|"
                   r"how do i use (?:the |my )?(.+)|(?:show|give) me (?:some )?examples? (?:of|for) (.+)", re.I)
TIP = re.compile(r"(?:give me |tell me )?(?:a |another )?(?:random )?(?:tip|trick|feature i (?:might not|don'?t) know)(?: of the day)?|surprise me with a (?:tip|feature)", re.I)


def topic(words):
    w = re.sub(r"\s+(?:commands?|features?|stuff|things)$", '', words.lower().strip(' ?.'))
    if w in TOPICS: return w
    if w in ALIASES: return ALIASES[w]
    if w.endswith('s') and w[:-1] in ALIASES: return ALIASES[w[:-1]]
    return None


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    if OVERVIEW.fullmatch(s):
        return ("Timers, studying, maths and dates, science, spending, files, notes, calendar and email, your Mac, modes, the smart home, "
                "habits and a few jokes, all on this Mac; anything else goes to Claude or Codex. "
                "Say “help with timers” (or any of those) for examples, or “give me a tip”.")
    m = TOPIC.fullmatch(s)
    if m:
        key = topic(next(g for g in m.groups() if g))
        if not key: return None
        title, examples = TOPICS[key]
        return f"{title}. Try: " + '; '.join(f"“{e}”" for e in examples) + '.'
    if TIP.fullmatch(s):
        title, examples = random.choice(list(TOPICS.values()))
        return f"Try saying “{random.choice(examples)}” ({title.lower()})."
    return None
