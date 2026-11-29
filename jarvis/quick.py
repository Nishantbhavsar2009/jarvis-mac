"""Phase 7.5: more instant answers with no AI, for questions that were going to a cloud brain (measured 6-7 s each).

Date and time: "what time is it", "what's the date", "what day is it tomorrow", "what's the date on Friday",
"how many days until Christmas / December 25".
"""
import datetime
import re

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


def handle(t, live, now=None):
    now = now or datetime.datetime.now()
    today = now.date()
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
