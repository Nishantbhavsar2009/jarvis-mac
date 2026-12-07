"""Habit log by voice: "log a workout", "I drank 2 glasses of water", "how was my week", "what's my workout streak".
Local, no AI. Rows in jarvis-habits.json: {id, t, habit, n, unit}. Focus sessions add "focus" minutes here too.
"""
import datetime as dt
import re
import time
import uuid

FILE = 'jarvis-habits.json'
KEEP_DAYS = 400
WORDS = {'one': 1, 'a': 1, 'an': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
         'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'forty five': 45, 'sixty': 60, 'half an': .5, 'half a': .5}
_N = r"(\d+(?:\.\d+)?|an?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty(?: five)?|sixty|half an?)"
_U = r"(glass(?:es)?|cups?|bottles?|liters?|litres?|minutes?|mins?|hours?|hrs?|pages?|chapters?|km|kilomet(?:er|re)s?|miles?|steps|reps|times?)"
SYNONYMS = {'workout': 'workout', 'work out': 'workout', 'worked out': 'workout', 'exercise': 'workout', 'exercised': 'workout', 'gym': 'workout',
            'water': 'water', 'meditation': 'meditation', 'meditate': 'meditation', 'meditated': 'meditation', 'run': 'run', 'ran': 'run',
            'running': 'run', 'reading': 'reading', 'read': 'reading', 'study': 'study', 'studied': 'study', 'studying': 'study',
            'walk': 'walk', 'walked': 'walk', 'sleep': 'sleep', 'slept': 'sleep', 'focus': 'focus', 'yoga': 'yoga', 'stretching': 'stretching'}
UNITS = {'water': 'glasses', 'study': 'minutes', 'focus': 'minutes', 'meditation': 'minutes', 'sleep': 'hours'}
PLURAL = {'workout': 'workouts', 'run': 'runs', 'walk': 'walks', 'meditation': 'meditations'}

LOG = re.compile(rf"(?:log|track|record)(?: that)?(?: i (?:did|had|drank|went for|went to))? (?:a |an |my |one )?(?:{_N} )?(?:{_U} (?:of )?)?(.+?)(?: today| just now| now)?", re.I)
SAID = re.compile(rf"i (?:just )?(?:(?:drank|had) (?:{_N} )?(?:{_U} (?:of )?)?(water)|"
                  rf"(worked out|exercised|meditated|went to the gym|did (?:a |my )?workout|hit the gym|went for a (?:run|walk)|ran|walked|studied|did yoga)"
                  rf"(?: for {_N} ?{_U}| {_N} ?{_U})?|read {_N} ?{_U}|read for {_N} ?{_U})(?: today| just now)?", re.I)
WEEK = re.compile(r"how (?:was|is|did) my week(?: go)?(?: with (?:my )?habits)?|(?:show |what are |read )?my habits(?: summary| this week)?|habit (?:summary|report)|"
                  r"how am i doing (?:on|with) my habits", re.I)
TODAY = re.compile(r"what (?:have i|did i) log(?:ged)? today|(?:my )?habits today|what did i log today", re.I)
HOW_MUCH = re.compile(r"how (?:much|many) (.+?) (?:have i|did i)(?: \w+)?(?: (today|this week))?|how many times did i (\w+(?: out)?)(?: (today|this week))?", re.I)
STREAK = re.compile(r"(?:what'?s|what is|how long is) my (.+?) streak|how many days in a row (?:have i|did i) (.+?)", re.I)


def _j():
    import jarvis
    return jarvis


def num(word):
    if not word: return None
    w = word.lower()
    return WORDS.get(w) if w in WORDS else float(w) if '.' in w else int(w)


def habit_name(words):
    w = re.sub(r"^(?:a |an |my |the |some )", '', words.lower().strip())
    w = re.sub(r"^(?:did |went for a |went to the |hit the )", '', w)
    for k in sorted(SYNONYMS, key=len, reverse=True):
        if re.fullmatch(rf"{k}s?", w) or re.fullmatch(rf"(?:\w+ )?{k}s?", w) and k in ('workout', 'run', 'walk'): return SYNONYMS[k]
    return w


def unit_of(u, habit):
    if not u: return UNITS.get(habit, 'times')
    u = u.lower()
    for full, short in (('glass', 'glasses'), ('cup', 'cups'), ('bottle', 'bottles'), ('lit', 'liters'), ('min', 'minutes'), ('hour', 'hours'),
                        ('hr', 'hours'), ('page', 'pages'), ('chapter', 'chapters'), ('km', 'km'), ('kilomet', 'km'), ('mile', 'miles'),
                        ('step', 'steps'), ('rep', 'reps'), ('time', 'times')):
        if u.startswith(full): return short
    return u


def rows():
    return [r for r in _j()._load(FILE, []) if isinstance(r, dict) and r.get('habit')]


def add(habit, n=1, unit=None, now=None):
    from . import undo
    j = _j(); now = now or time.time()
    unit = unit or UNITS.get(habit, 'times')
    row = {'id': uuid.uuid4().hex[:12], 't': now, 'habit': habit, 'n': n, 'unit': unit}
    keep = [r for r in rows() if r['t'] > now - KEEP_DAYS * 86400]
    j._save(FILE, keep + [row])
    undo.record(f'logged {amount(habit, n, unit)}', 'habit', {'id': row['id']})
    return row


def remove(row_id):
    j = _j(); before = rows()
    j._save(FILE, [r for r in before if r.get('id') != row_id])
    return len(before) != len(rows())


def amount(habit, n, unit):
    """"a workout", "3 runs", "1 glass of water", "45 minutes of focus"."""
    n = int(n) if float(n).is_integer() else n
    if unit == 'times': return f"a {habit}" if n == 1 else f"{n} {PLURAL.get(habit, habit + 's')}"
    u = {'glasses': 'glass', 'minutes': 'minute', 'hours': 'hour', 'pages': 'page', 'cups': 'cup', 'bottles': 'bottle', 'liters': 'liter',
         'chapters': 'chapter', 'miles': 'mile', 'steps': 'step', 'reps': 'rep'}.get(unit, unit) if n == 1 else unit
    return f"{n} {u} of {habit}"


def day_start(d):
    return time.mktime(d.timetuple())


def totals(since, until=None):
    """{(habit, unit): total} for rows in [since, until)."""
    out = {}
    for r in rows():
        if r['t'] >= since and (until is None or r['t'] < until):
            out[(r['habit'], r['unit'])] = out.get((r['habit'], r['unit']), 0) + r['n']
    return out


def days_with(habit, since):
    return len({dt.date.fromtimestamp(r['t']) for r in rows() if r['habit'] == habit and r['t'] >= since})


def streak(habit, today=None):
    today = today or dt.date.today()
    days = {dt.date.fromtimestamp(r['t']) for r in rows() if r['habit'] == habit}
    d = today if today in days else today - dt.timedelta(days=1)   # today not logged yet: count up to yesterday
    n = 0
    while d in days: n += 1; d -= dt.timedelta(days=1)
    return n


def listing(found):
    return ', '.join(amount(h, n, u) for (h, u), n in sorted(found.items(), key=lambda kv: -kv[1]))


def today_line(now=None):
    """For the day recap: '' when nothing was logged."""
    today = dt.date.fromtimestamp(now or time.time())
    found = totals(day_start(today))
    return f"You logged {listing(found)}." if found else ''


def week(now=None):
    today = dt.date.fromtimestamp(now or time.time())
    since = day_start(today - dt.timedelta(days=6))
    found = totals(since)
    if not found: return "Nothing logged in the last 7 days. Say “log a workout” or “I drank 2 glasses of water”."
    parts = []
    for (h, u), n in sorted(found.items(), key=lambda kv: -days_with(kv[0][0], since)):
        d = days_with(h, since)
        parts.append(f"{amount(h, n, u)} on {d} of 7 days" + (f" ({streak(h, today)}-day streak)" if streak(h, today) >= 3 else ''))
    return 'This week: ' + '; '.join(parts) + '.'


def handle(t, live):
    s = t.strip().rstrip('.!?')
    j = _j()
    m = SAID.fullmatch(s)
    if m:
        if live: return None
        if m[3]: habit, n, unit = 'water', num(m[1]) or 1, unit_of(m[2], 'water')
        elif m[4]:
            habit = habit_name(m[4]); n, u = (num(m[5]), m[6]) if m[5] else (num(m[7]), m[8]) if m[7] else (1, None)
            unit = unit_of(u, habit) if u else 'times'
            if habit in ('study',) and not u: unit = 'times'
        else: habit, n, unit = 'reading', num(m[9] or m[11]), unit_of(m[10] or m[12], 'reading')
        row = add(habit, n, unit); j.A['fast'].cmds = []
        return f"Logged {amount(habit, n, row['unit'])}." + _today_total(habit, row['unit'])
    m = LOG.fullmatch(s)
    if m and not re.search(r"\b(?:out|in|off)$|\b(?:error|bug|issue|call|time|package|order|location|phone)s?\b", m[3], re.I):
        if live: return None
        habit = habit_name(m[3]); n = num(m[1]) or 1
        if not habit or len(habit) > 30: return None
        if habit not in SYNONYMS.values() and (not s.lower().startswith('log ') or re.match(r"(?:in|into|out|on|off|to|onto|me|this|that|it)\b", habit)
                                                or re.search(r"\b(?:screen|audio|video|meeting|call|voice|file|message)s?\b", habit)):
            return None   # "log in to github", "record my screen": not habits (a new habit needs "log …")
        row = add(habit, n, unit_of(m[2], habit)); j.A['fast'].cmds = []
        return f"Logged {amount(habit, n, row['unit'])}." + _today_total(habit, row['unit'])
    if WEEK.fullmatch(s): return week()
    if TODAY.fullmatch(s): return today_line() or 'Nothing logged today yet.'
    m = STREAK.fullmatch(s)
    if m:
        habit = habit_name(m[1] or m[2]); n = streak(habit)
        return f"Your {habit} streak is {n} day{'s' if n != 1 else ''}." if n else f"No {habit} streak right now: nothing logged yesterday or today."
    m = HOW_MUCH.fullmatch(s)
    if m:
        habit = habit_name(m[1] or m[3]); when = (m[2] or m[4] or 'today').lower()
        if habit not in {r['habit'] for r in rows()} and habit not in SYNONYMS.values(): return None
        today = dt.date.today()
        since = day_start(today if when == 'today' else today - dt.timedelta(days=6))
        found = {k: v for k, v in totals(since).items() if k[0] == habit}
        return (f"{when.capitalize()}: {listing(found)}." if found else f"No {habit} logged {when}.")
    return None


def _today_total(habit, unit):
    """" That's 3 glasses of water today." once there is more than one entry of the same kind today."""
    since = day_start(dt.date.today())
    same = [r for r in rows() if r['habit'] == habit and r['unit'] == unit and r['t'] >= since]
    return f" That's {amount(habit, sum(r['n'] for r in same), unit)} today." if len(same) > 1 and unit != 'times' else ''
