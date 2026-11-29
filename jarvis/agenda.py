"""Phase 9: calendar intelligence from Apple Calendar data and plain interval arithmetic. No AI.

Events come from Atticus.app's own EventKit helper (`calendar_backend`, the same one Atticus's AI tools use). Free time is
computed inside your day window (`jarvisDayStart`/`jarvisDayEnd`, default 8:00-22:00), ignoring all-day events.
Creating an event is always previewed first and needs a spoken "yes"; it can be undone. Missing permission gets plain guidance.
"""
import datetime as dt
import re
import time

NEED = ('I can\'t see your calendar yet. Open System Settings → Privacy & Security → Calendars and turn on Jarvis (listed as At\u2060ticus), '
        'then ask again.')
DAYPART = {'morning': (8, 12), 'afternoon': (12, 17), 'evening': (17, 21), 'night': (19, 23)}
NUMWORD = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'half an': .5, 'ninety': 1.5, 'forty five': .75, 'thirty': .5}
WEEKDAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

SCHEDULE = re.compile(r"what(?:'s| is) (?:on )?my (?:calendar|schedule|agenda)(?: (?:like|for|on))?(?: (today|tomorrow|this week|next week|(?:on )?\w+day))?|"
                      r"what (?:do i have|have i got|is happening|events do i have)(?: on)? (today|tomorrow|this week|next week|(?:on )?\w+day)|"
                      r"(?:show|read)(?: me)? my (?:calendar|schedule|agenda)(?: for)? ?(today|tomorrow|this week|next week)?", re.I)
FREE = re.compile(r"when am i free(?: (today|tomorrow|this week|this weekend|next week|on \w+day|\w+day))?|"
                  r"(?:what|which) (?:times?|slots?) (?:am i|are) free(?: (today|tomorrow|this week|this weekend|\w+day))?|"
                  r"am i free (today|tomorrow|this weekend|\w+day)", re.I)
_N = r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|half an|ninety|forty five|thirty)"
_WHEN = r"(?: (today|tomorrow|this week|this weekend|next week|(?:on )?\w+day))?"
FIND_SLOT = re.compile(r"find (?:me )?(?:a |an )?" + _N + r"(?:[ -](hours?|hrs?|minutes?|mins?))?(?: block| slot| window)?(?: of)? free(?: time| slot)?" + _WHEN + "|"
                       r"find (?:me )?" + _N + r" free (hours?|hrs?|minutes?|mins?)" + _WHEN + "|"
                       r"find (?:me )?(?:some |a )?free time" + _WHEN, re.I)
CONFLICTS = re.compile(r"(?:do i have )?any (?:conflicting|overlapping|clashing) (?:events|meetings)(?: (today|tomorrow|this week|next week))?|"
                       r"(?:are there|check for|find) (?:any )?(?:calendar )?(?:conflicts|clashes|overlaps)(?: (today|tomorrow|this week|next week))?|do any of my events overlap", re.I)
NEXT = re.compile(r"what(?:'s| is) (?:my )?next (?:event|meeting|appointment|class)|how long (?:until|till|before) my next (?:event|meeting|appointment|class)|when is my next (?:event|meeting|appointment|class)", re.I)
BUSY = re.compile(r"how busy am i(?: (today|tomorrow|this week|next week))?|(?:what are )?my busy (?:times|periods)(?: (today|tomorrow|this week))?", re.I)
FOCUS = re.compile(r"(?:suggest|find|plan|schedule) (?:me )?(?:a |some )?(?:focus|deep work|study) (?:session|time|block)s?(?: (today|tomorrow|this week|\w+day))?", re.I)
ADD = re.compile(r"(?:add|schedule|book|put|create|block(?: out)?)(?: me)? (?:a |an )?(?:(\d+(?:\.\d+)?|a|an|one|two|three|four|half an|ninety|forty five|thirty)[ -](hours?|hrs?|minutes?|mins?)(?: long)? )?"
                 r"(.+?)(?: session| event| block| meeting)?(?: (?:for |on )?(today|tomorrow|(?:this |next )?\w+day))?(?: (?:in the )?(morning|afternoon|evening|night))?"
                 r"(?: at (\d{1,2})(?::(\d\d))?\s*(am|pm)?)?(?: (?:to|on|in) my calendar)?", re.I)
SEARCH = re.compile(r"(?:search|look through|check) my calendar for (.+)|when (?:is|was) (?:my |the )?(.+?) (?:event|meeting|appointment|class)?\??|"
                    r"when did i (?:last )?(?:have|meet) (.+)", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|add it|do it|book it|go ahead))*|add it|book it|go ahead|do it", re.I)


def _j():
    import jarvis
    return jarvis


def _now():
    return dt.datetime.now().astimezone()


def day_window(day):
    j = _j()
    start, end = int(j.A['pref']('jarvisDayStart', 8)), int(j.A['pref']('jarvisDayEnd', 22))
    base = day.replace(hour=0, minute=0, second=0, microsecond=0)
    return base + dt.timedelta(hours=start), base + dt.timedelta(hours=end)


def days_for(word, now=None):
    """The days a word covers: today, tomorrow, this/next week, this weekend, a weekday."""
    now = now or _now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    w = (word or 'today').lower().replace('on ', '').strip()
    if w == 'today': return [today]
    if w == 'tomorrow': return [today + dt.timedelta(days=1)]
    if w == 'this week': return [today + dt.timedelta(days=i) for i in range(7 - today.weekday())]
    if w == 'next week':
        monday = today + dt.timedelta(days=7 - today.weekday())
        return [monday + dt.timedelta(days=i) for i in range(7)]
    if w in ('this weekend', 'weekend'):
        sat = today + dt.timedelta(days=(5 - today.weekday()) % 7)
        return [d for d in (sat, sat + dt.timedelta(days=1)) if d >= today]
    w = w.replace('this ', '').replace('next ', '')
    if w in WEEKDAYS:
        ahead = (WEEKDAYS.index(w) - today.weekday()) % 7
        return [today + dt.timedelta(days=ahead)]
    return [today]


def events(start, end, query=''):
    """Timed and all-day events between start and end, or the string NEED when Calendar access is missing."""
    data = {'action': 'list', 'from': start.isoformat(), 'to': end.isoformat()}
    if query: data['query'] = query
    try: d = _j().A['calendar_backend'](data)
    except Exception: return []
    if d.get('need'): return NEED
    out = []
    for e in d.get('events', []):
        try:
            s = dt.datetime.fromisoformat(e['start'].replace('Z', '+00:00')).astimezone()
            f = dt.datetime.fromisoformat(e['end'].replace('Z', '+00:00')).astimezone()
        except (KeyError, ValueError):
            continue
        out.append({'title': e.get('title') or 'Untitled', 'start': s, 'end': f, 'all_day': bool(e.get('allDay')), 'id': e.get('id', '')})
    return sorted(out, key=lambda e: e['start'])


def free_slots(evs, window_start, window_end, minimum=dt.timedelta(minutes=30), after=None):
    """Gaps between timed events inside one window (merged overlaps), each at least `minimum` long."""
    cursor = max(window_start, after) if after else window_start
    busy = sorted((max(e['start'], window_start), min(e['end'], window_end)) for e in evs if not e['all_day'] and e['end'] > window_start and e['start'] < window_end)
    slots = []
    for s, f in busy:
        if s - cursor >= minimum: slots.append((cursor, s))
        cursor = max(cursor, f)
    if window_end - cursor >= minimum: slots.append((cursor, window_end))
    return slots


def conflicts(evs):
    timed = [e for e in evs if not e['all_day']]
    out = []
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            if b['start'] >= a['end']: break
            out.append((a, b))
    return out


def clock(t):
    return f"{t.hour % 12 or 12}{':%02d' % t.minute if t.minute else ''} {'AM' if t.hour < 12 else 'PM'}"


def span(a, b):
    """'3–4 PM' when both are in the same half of the day, else '11 AM–1 PM': shorter to hear."""
    if (a.hour < 12) == (b.hour < 12) and not (b.hour == 0 and b.minute == 0):
        return f"{clock(a).rsplit(' ', 1)[0]}–{clock(b)}"
    return f"{clock(a)}–{clock(b)}"


def dayname(d, now=None):
    now = now or _now()
    delta = (d.date() - now.date()).days
    return 'today' if delta == 0 else 'tomorrow' if delta == 1 else d.strftime('%A')


def length(td):
    m = int(td.total_seconds() // 60)
    h, m = divmod(m, 60)
    return (f"{h} hour{'s' if h != 1 else ''}" if h else '') + (' ' if h and m else '') + (f"{m} minutes" if m else '')


def duration_of(n, unit):
    if not n: return None
    value = float(n) if re.match(r'[\d.]+$', n) else NUMWORD.get(n.lower(), 1)
    return dt.timedelta(minutes=value) if unit and unit.lower().startswith('m') else dt.timedelta(hours=value)


# --- answers ----------------------------------------------------------------------------------------------
def schedule(word, now=None):
    now = now or _now()
    days = days_for(word, now)
    evs = events(days[0], days[-1] + dt.timedelta(days=1))
    if evs == NEED: return NEED
    if not evs: return f"Nothing on your calendar {word or 'today'}."
    by_day = {}
    for e in evs: by_day.setdefault(e['start'].date(), []).append(e)
    parts = []
    for day, items in by_day.items():
        listed = '; '.join(f"{e['title']} (all day)" if e['all_day'] else f"{e['title']} at {clock(e['start'])}" for e in items[:8])
        parts.append(f"{dayname(items[0]['start'], now).capitalize()}: {listed}" + (f", and {len(items) - 8} more" if len(items) > 8 else ''))
    return '. '.join(parts) + '.'


def free(word, now=None, minimum=dt.timedelta(minutes=30)):
    now = now or _now()
    days = days_for(word, now)
    evs = events(days[0], days[-1] + dt.timedelta(days=1))
    if evs == NEED: return NEED, []
    found = []
    for d in days:
        ws, we = day_window(d)
        found += [(d, s, f) for s, f in free_slots(evs, ws, we, minimum, after=now if d.date() == now.date() else None)]
    return evs, found


def answer_free(word, now=None):
    evs, slots = free(word, now)
    if evs == NEED: return NEED
    if not slots: return f"You're booked up {word or 'today'} (inside {_j().A['pref']('jarvisDayStart', 8)}:00–{_j().A['pref']('jarvisDayEnd', 22)}:00)."
    return 'Free ' + '; '.join(f"{dayname(d, now)} {span(s, f)}" for d, s, f in slots[:6]) + '.'


def answer_find(n, unit, word, now=None):
    need = duration_of(n, unit) or dt.timedelta(hours=1)
    evs, slots = free(word or 'this week', now, minimum=need)
    if evs == NEED: return NEED
    if not slots: return f"I couldn't find {length(need)} free {word or 'this week'}."
    d, s, f = slots[0]
    more = f" Also free: {'; '.join(f'{dayname(x, now)} {span(a, b)}' for x, a, b in slots[1:3])}." if len(slots) > 1 else ''
    _remember_slot(s, s + need)
    return f"First {length(need)} free: {dayname(d, now)} {span(s, s + need)} (free until {clock(f)}).{more} Say “book it” to block it out."


def answer_conflicts(word, now=None):
    now = now or _now()
    days = days_for(word or 'this week', now)
    evs = events(days[0], days[-1] + dt.timedelta(days=1))
    if evs == NEED: return NEED
    found = conflicts(evs)
    if not found: return f"No overlapping events {word or 'this week'}."
    return 'Overlaps: ' + '; '.join(f"{a['title']} and {b['title']} on {dayname(a['start'], now)} ({span(b['start'], min(a['end'], b['end']))})" for a, b in found[:5]) + '.'


def answer_next(now=None):
    now = now or _now()
    evs = events(now, now + dt.timedelta(days=14))
    if evs == NEED: return NEED
    upcoming = [e for e in evs if not e['all_day'] and e['start'] > now]
    if not upcoming: return 'Nothing timed on your calendar in the next two weeks.'
    e = upcoming[0]
    return f"Your next event is {e['title']}, {dayname(e['start'], now)} at {clock(e['start'])}, in {length(e['start'] - now) or 'under a minute'}."


def answer_busy(word, now=None):
    now = now or _now()
    days = days_for(word, now)
    evs = events(days[0], days[-1] + dt.timedelta(days=1))
    if evs == NEED: return NEED
    total, cursor = dt.timedelta(), None   # overlapping events count once
    for s, f in sorted((max(e['start'], day_window(e['start'])[0]), min(e['end'], day_window(e['start'])[1])) for e in evs if not e['all_day']):
        if cursor and s < cursor: s = cursor
        if f > s: total += f - s
        cursor = max(cursor or f, f)
    window = sum((day_window(d)[1] - day_window(d)[0] for d in days), dt.timedelta())
    if not evs: return f"Nothing booked {word or 'today'}."
    return f"{length(total)} booked out of {length(window)} {word or 'today'} ({total / window:.0%}), across {len([e for e in evs if not e['all_day']])} events."


def answer_focus(word, now=None):
    evs, slots = free(word or 'today', now, minimum=dt.timedelta(minutes=45))
    if evs == NEED: return NEED
    if not slots: return f"No gap of 45 minutes or more {word or 'today'} for a focus session."
    d, s, f = max(slots, key=lambda x: x[2] - x[1])
    end = min(f, s + dt.timedelta(minutes=90))
    _remember_slot(s, end, 'Focus session')
    return f"Your longest free stretch is {dayname(d, now)} {span(s, f)}. I'd suggest a focus session {span(s, end)}. Say “book it” to add it."


def _remember_slot(start, end, title='Busy'):
    _j()._save(_j().PENDING, {'kind': 'calendar-add', 'title': title, 'start': start.isoformat(), 'end': end.isoformat(), 't': time.time()})


def preview_add(m, now=None):
    now = now or _now()
    title = m[3].strip().rstrip('.')
    title = re.sub(r"^(?:a |an |my )", '', title, flags=re.I)
    title = title[0].upper() + title[1:] if title else 'Busy'
    need = duration_of(m[1], m[2]) or dt.timedelta(hours=1)
    day = days_for(m[4] or 'today', now)[0]
    if m[6]:
        hour = int(m[6]) + (12 if (m[8] or '').lower() == 'pm' and int(m[6]) < 12 else 0)
        if not m[8] and 1 <= int(m[6]) <= 6: hour += 12
        start = day.replace(hour=hour, minute=int(m[7] or 0))
    else:
        lo, hi = DAYPART.get((m[5] or '').lower(), (None, None))
        ws, we = day_window(day)
        if lo is not None: ws, we = day.replace(hour=lo), day.replace(hour=hi)
        evs = events(day, day + dt.timedelta(days=1))
        if evs == NEED: return NEED
        slots = free_slots(evs, ws, we, need, after=now if day.date() == now.date() else None)
        if not slots: return f"I couldn't find {length(need)} free {dayname(day, now)}{' ' + m[5] if m[5] else ''}."
        start = slots[0][0]
    end = start + need
    around = events(start, end)
    clash = [e for e in around if not e['all_day']] if around != NEED else []
    _remember_slot(start, end, title)
    warn = f" It overlaps {clash[0]['title']}." if clash else ''
    return f"Add “{title}” {dayname(start, now)} {span(start, end)}?{warn} Say “yes” to add it."


def confirm(t, live):
    j = _j(); p = j._load(j.PENDING, {})
    if p.get('kind') != 'calendar-add' or time.time() - p.get('t', 0) > 180 or not YES.fullmatch(t): return None
    if live: return None
    j._save(j.PENDING, {})
    try:
        d = j.A['calendar_backend']({'action': 'add', 'title': p['title'], 'start': p['start'], 'end': p['end']})
    except Exception as e:
        return f"I couldn't add it: {e}"
    if d.get('need'): return NEED
    from . import undo
    s, f = dt.datetime.fromisoformat(p['start']), dt.datetime.fromisoformat(p['end'])
    undo.record(f"added “{p['title']}” to your calendar", None, {'hint': 'Delete it in Calendar if you no longer want it; I never delete events by myself.'}, reversible=False)
    return f"Added “{p['title']}” {dayname(s)} {span(s, f)}."


def answer_search(words, now=None):
    now = now or _now()
    evs = events(now - dt.timedelta(days=90), now + dt.timedelta(days=90), words)
    if evs == NEED: return NEED
    if not evs: return f"Nothing called {words} in the last or next 90 days."
    past = [e for e in evs if e['start'] < now]; future = [e for e in evs if e['start'] >= now]
    bits = []
    if future: bits.append(f"Next: {future[0]['title']} on {future[0]['start']:%a %b %-d} at {clock(future[0]['start'])}")
    if past: bits.append(f"Last: {past[-1]['title']} on {past[-1]['start']:%a %b %-d}")
    return '. '.join(bits) + '.'


def handle(t, live):
    done = confirm(t, live)
    if done is not None: return done
    if live: return None   # calendar reads take a moment and the words may still change
    for pattern, fn in ((NEXT, lambda m: answer_next()), (CONFLICTS, lambda m: answer_conflicts(m[1] or m[2])), (BUSY, lambda m: answer_busy(m[1] or m[2])),
                        (FOCUS, lambda m: answer_focus(m[1])), (FREE, lambda m: answer_free(m[1] or m[2] or m[3])),
                        (FIND_SLOT, lambda m: answer_find(m[1] or m[4], m[2] or m[5], m[3] or m[6] or m[7])), (SCHEDULE, lambda m: schedule(m[1] or m[2] or m[3]))):
        m = pattern.fullmatch(t)
        if m:
            _j().A['fast'].cmds = []
            return fn(m)
    p = _j()._load(_j().PENDING, {})
    if re.fullmatch(r"book it|block it(?: out)?|add it to my calendar", t, re.I) and p.get('kind') == 'calendar-add':
        return confirm('yes', live)
    m = ADD.fullmatch(t)
    if m and (m[1] or m[4] or m[5] or m[6]) and re.search(r"\b(?:session|event|meeting|block|appointment|calendar|study|focus|workout|call)\b", t, re.I):
        _j().A['fast'].cmds = []
        return preview_add(m)
    m = SEARCH.fullmatch(t)
    if m and re.search(r"calendar|event|meeting|appointment|class|meet", t, re.I):
        return answer_search((m[1] or m[2] or m[3]).strip(' ?.'))
    return None
