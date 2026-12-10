"""Phase 7.5: more instant answers with no AI, for questions that were going to a cloud brain (measured 6-7 s each).

Date and time: "what time is it", "what's the date", "what day is it tomorrow", "what's the date on Friday",
"how many days until Christmas / December 25".
"""
import datetime
import re
import time

TIME = re.compile(r"what(?:'s| is) the time(?: now| right now)?|what time is it(?: now| right now)?|(?:tell me |give me )?the time(?: please)?|time (?:now|please)", re.I)
DATE = re.compile(r"what(?:'s| is) (?:the |today'?s )?date(?: today)?|what(?:'s| is) today(?:'s date)?|what day is (?:it|today)(?: today)?|what(?:'s| is) the day today|which day is (?:it|today)", re.I)
REL = re.compile(r"what (?:day|date) (?:is|was|will (?:it )?be)(?: it)? (tomorrow|yesterday)|what(?:'s| is| was) (tomorrow|yesterday)(?:'s date)?|(tomorrow|yesterday) is what day", re.I)
WEEKDAY = re.compile(r"what(?:'s| is) the date (?:on |this |next )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?: next week)?", re.I)
UNTIL = re.compile(r"how many (?:days|sleeps) (?:until|till|to|before) (.+)", re.I)
DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
NAMED = {'christmas': (12, 25), 'christmas eve': (12, 24), 'new year': (1, 1), "new year's": (1, 1), "new year's day": (1, 1),
         "new year's eve": (12, 31), 'halloween': (10, 31), "valentine's day": (2, 14), 'valentines day': (2, 14)}
MONTHS = {m.lower(): i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                                               'October', 'November', 'December'], 1)}


def _day(d):
    return f"{d.strftime('%A')}, {d.strftime('%B')} {d.day}, {d.year}"


def _clock(t):
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def _target(words, today):
    w = ' '.join(words.lower().replace('the ', '', 1).split()).rstrip('?.!')
    if w in NAMED: m, d = NAMED[w]
    else:
        hit = re.fullmatch(r"(?:(\d{1,2})(?:st|nd|rd|th)? (?:of )?([a-z]+)|([a-z]+) (\d{1,2})(?:st|nd|rd|th)?)", w)
        if not hit: return None
        day, month = (hit[1], hit[2]) if hit[1] else (hit[4], hit[3])
        if month not in MONTHS: return None
        m, d = MONTHS[month], int(day)
    try:
        target = datetime.date(today.year, m, d)
        return target if target >= today else datetime.date(today.year + 1, m, d)
    except ValueError:
        return None


GREETING = re.compile(r"(?:hi|hello|hey|hiya|good (morning|afternoon|evening))(?: there)?(?: jarvis)?[.!]*", re.I)
WHO = re.compile(r"who are you|what are you|what can you do|what(?:'s| is) your name|introduce yourself", re.I)
HOW = re.compile(r"how are you(?: doing| today)?|how(?:'s| is) it going", re.I)
SETTINGS = re.compile(r"(?:open|show)(?: me)? (?:your |the |jarvis |atticus |attica |my jarvis )?settings(?: window)?", re.I)
BRAIN_OK = re.compile(r"is (claude|codex|chat\s?gpt) (?:working|available|down|ok(?:ay)?|online|up)", re.I)
SPEAK_OFF = re.compile(r"(?:turn off|disable|stop) (?:reading (?:the |your )?answers(?: aloud| out loud)?|speaking (?:the |your )?answers|voice answers|reading aloud|reading out loud)|"
                       r"(?:don'?t|do not) (?:read|speak) (?:the |your )?answers(?: aloud| out loud)?|(?:just )?show (?:the )?answers(?: only)?|text only(?: answers)?", re.I)
SPEAK_ON = re.compile(r"(?:turn on|enable|start) (?:reading (?:the |your )?answers(?: aloud| out loud)?|speaking (?:the |your )?answers|voice answers|reading aloud|reading out loud)|"
                      r"read (?:the |your )?answers (?:aloud|out loud)|speak (?:the |your )?answers(?: aloud| out loud)?|talk to me again", re.I)
HIDE_OFF = re.compile(r"(?:turn off|disable|stop) (?:auto[- ]?hide|hiding the box|minimi[sz]ing (?:the box )?when (?:done|finished))|keep the box open(?: after (?:tasks|answers))?", re.I)
INTERRUPT_OFF = re.compile(r"(?:turn off|disable|stop) (?:voice )?interrupt(?:ions?|ing)(?: you| jarvis)?|don'?t (?:let me )?interrupt (?:you|jarvis)(?: by voice)?", re.I)
INTERRUPT_ON = re.compile(r"(?:turn on|enable|allow) (?:voice )?interrupt(?:ions?|ing)(?: you| jarvis)?|let me interrupt (?:you|jarvis)(?: by voice)?|listen while (?:you(?:'re| are)? )?(?:talk|speak)ing", re.I)
SAVER_OFF = re.compile(r"(?:turn off|disable|stop) (?:the )?(?:wake ?word |battery )saver|keep listening (?:for (?:the wake ?word|jarvis) )?(?:when|while) (?:the (?:mac|screen) is |it'?s |i'?m )?(?:locked|asleep|away)|listen (?:for jarvis )?(?:when|while) (?:the (?:mac|screen) is )?locked", re.I)
SAVER_ON = re.compile(r"(?:turn on|enable|start) (?:the )?(?:wake ?word |battery )saver|(?:save|reduce) (?:the )?(?:battery|cpu)(?: usage)? (?:on|of|from) (?:the )?wake ?word|stop listening (?:when|while) (?:the (?:mac|screen) is )?locked", re.I)
COUNTDOWN_OFF = re.compile(r"(?:turn off|hide|disable|remove) (?:the )?(?:menu bar )?countdown(?: in the menu bar)?", re.I)
COUNTDOWN_ON = re.compile(r"(?:turn on|show|enable) (?:the )?(?:menu bar )?countdown(?: in the menu bar)?", re.I)
HIDE_ON = re.compile(r"(?:turn on|enable) auto[- ]?hide|(?:hide|minimi[sz]e) (?:the box |yourself )?(?:when|after) (?:you'?re |you are |it'?s )?(?:done|finished)(?: with (?:a |the )?task)?", re.I)
TRIG = re.compile(r"what(?:'s| is) (?:the )?(sine|cosine|tangent|sin|cos|tan) (?:of )?(-?\d+(?:\.\d+)?)\s*(degrees?|radians?)?|"
                  r"what(?:'s| is) (?:the )?square root of (\d+(?:\.\d+)?)|what(?:'s| is) (?:the )?(?:log|logarithm) (?:of )?(\d+(?:\.\d+)?)", re.I)


def _num(x):
    return f"{x:.6g}"


def chat(t, now):
    """Greetings, introductions, settings, brain status and a little maths: instant, no AI."""
    import math, os, subprocess
    m = GREETING.fullmatch(t)
    if m:
        part = 'morning' if now.hour < 12 else 'afternoon' if now.hour < 18 else 'evening'
        return f"Good {part}, sir. What can I do for you?"
    if WHO.fullmatch(t):
        return ('I\'m Jarvis, your Mac assistant. I open and arrange apps, keep notes and tasks, check your Mac, calendar and email, '
                'run your modes, and ask Claude or Codex when something needs real thinking.')
    if HOW.fullmatch(t): return 'All systems running smoothly, sir. And you?'
    if SETTINGS.fullmatch(t):
        import jarvis
        app = jarvis.A.get('APP', '')
        bundle = app.split('/Contents/MacOS/')[0] if '/Contents/MacOS/' in app else ''
        if bundle and os.path.exists(bundle): subprocess.run(['/usr/bin/open', bundle], capture_output=True, timeout=10)   # opening it again shows Settings
        return 'Opening my settings.'
    m = BRAIN_OK.fullmatch(t)
    if m:
        import jarvis
        from . import routing
        brain = 'claude' if m[1].lower() == 'claude' else 'pi'
        name = routing.NAMES[brain]
        left, h = routing.resting(brain), routing.health()[brain]
        if left > 0: return next(p for p in routing.status_line().split('; ') if p.startswith(name)) + '.'
        if h.get('last_ok'): return f"{name} answered fine {jarvis.ago(time.time() - h['last_ok'])}, and it isn't resting."
        return f"{name} isn't resting; I haven't used it recently, so I can't say more without asking it something."
    m = TRIG.fullmatch(t)
    if m:
        if m[1]:
            x = float(m[2]); rad = x if (m[3] or '').lower().startswith('radian') else math.radians(x)
            f = {'sin': math.sin, 'sine': math.sin, 'cos': math.cos, 'cosine': math.cos, 'tan': math.tan, 'tangent': math.tan}[m[1].lower()]
            value = f(rad)
            if abs(value) > 1e12: return f"The {m[1].lower()} of {_num(x)}{'' if m[3] else ' degrees'} is undefined."
            return f"The {m[1].lower()} of {_num(x)}{' ' + m[3] if m[3] else ' degrees'} is {_num(round(value, 10))}."
        if m[4]: return f"The square root of {m[4]} is {_num(math.sqrt(float(m[4])))}."
        if m[5] and float(m[5]) > 0: return f"The log (base 10) of {m[5]} is {_num(math.log10(float(m[5])))}."
    return None


def switches(t):
    """Read answers aloud and hide-when-done, by voice: Atticus.app applies the ⚙ line before showing the reply."""
    for pattern, key, on, said in ((SPEAK_OFF, 'speak', False, "Okay, I'll only show answers from now on."),
                                   (SPEAK_ON, 'speak', True, "I'll read answers aloud again."),
                                   (HIDE_OFF, 'jarvisHideWhenDone', False, "The box will stay up after tasks, like before."),
                                   (HIDE_ON, 'jarvisHideWhenDone', True, "I'll tuck the box away as soon as each task is done."),
                                   (INTERRUPT_OFF, 'jarvisBargeIn', False, "Okay, I won't listen while I talk. The Jarvis key still stops me."),
                                   (INTERRUPT_ON, 'jarvisBargeIn', True, "Okay. While I talk, say Jarvis or stop to cut in."),
                                   (SAVER_OFF, 'jarvisWakeSaver', False, "Okay, I'll listen for my name even when the screen is locked or the battery is low. That uses more battery."),
                                   (SAVER_ON, 'jarvisWakeSaver', True, "Wake word saver is on: I stop listening while the screen is locked, the display is off or the battery is low, and ignore silence."),
                                   (COUNTDOWN_OFF, 'jarvisMenuCountdown', False, "Okay, no countdown in the menu bar."),
                                   (COUNTDOWN_ON, 'jarvisMenuCountdown', True, "The menu bar will show time left on timers and focus sessions.")):
        if pattern.fullmatch(t):
            import jarvis
            print(f"⚙ {key} {'true' if on else 'false'}", flush=True); jarvis.A['save_pref'](key, on)
            return said
    return None


def handle(t, live, now=None):
    now = now or datetime.datetime.now()
    if not live:
        said = switches(t)
        if said: return said
    today = now.date()
    if live and SETTINGS.fullmatch(t): return None   # opening a window waits for the final words
    said = chat(t, now)
    if said is not None: return said
    if TIME.fullmatch(t): return f"It's {_clock(now)}."
    if DATE.fullmatch(t): return f"Today is {_day(today)}."
    m = REL.fullmatch(t)
    if m:
        which = (m[1] or m[2] or m[3]).lower()
        d = today + datetime.timedelta(days=1 if which == 'tomorrow' else -1)
        return f"{which.capitalize()} {'is' if which == 'tomorrow' else 'was'} {_day(d)}."
    m = WEEKDAY.fullmatch(t)
    if m:
        ahead = (DAYS.index(m[1].lower()) - today.weekday()) % 7 or 7
        if 'next week' in t.lower() and ahead < 7: ahead += 7
        d = today + datetime.timedelta(days=ahead)
        return f"{m[1].capitalize()} is {d.strftime('%B')} {d.day}, {d.year}."
    m = UNTIL.fullmatch(t)
    if m:
        target = _target(m[1], today)
        if not target: return None   # "until my exam": a calendar question, not a date
        days = (target - today).days
        return f"{'Today is the day' if days == 0 else f'{days} day' + ('s' if days != 1 else '')} until {_day(target)}." if days else f"It's today, {_day(target)}."
    return None
