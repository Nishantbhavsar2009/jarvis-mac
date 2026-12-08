"""End-of-day recap and journal. Local, no AI.

"Recap my day" / "how was my day": today's calendar, what's still open on your task list, what you captured with Jarvis,
your habits and focus time, how many things Jarvis did for you, and tomorrow's first event; then it offers the journal.
"Journal: today I …" saves an entry (knowledge database, kind "journal"); "read my journal" / "… from yesterday" reads them.
"Recap my day every day at 10 pm" schedules it (the Jarvis scheduler, do: recap).
"""
import datetime as dt
import re
import time

RECAP = re.compile(r"(?:give me |do |run )?(?:a |my |the )?(?:recap|review|wrap[- ]?up|summary|summari[sz]e)(?: of)? (?:my |the |to(?:day)?'?s? )?(?:day|today)|"
                   r"how (?:was|did) my day(?: go)?|end of (?:the )?day(?: recap| review)?|(?:daily|day|evening|nightly) (?:recap|review)|wrap up (?:my |the )?day", re.I)
JOURNAL = re.compile(r"(?:dear (?:journal|diary)|(?:add (?:this )?to |write in |note in |put in )?(?:my )?(?:journal|diary)(?: entry)?)[:,]?\s+(.{3,})", re.I)
READ = re.compile(r"(?:read|show|what'?s in|what did i write in) (?:me )?my (?:journal|diary)(?: entries)?(?: (?:for|from) )?(today|yesterday|this week|last week)?", re.I)


def _j():
    import jarvis
    return jarvis


def _calendar(today, now):
    from . import agenda
    start = dt.datetime.combine(today, dt.time()).astimezone()
    evs = agenda.events(start, start + dt.timedelta(days=2))
    if evs == agenda.NEED or not isinstance(evs, list): return '', ''
    mine = [e for e in evs if e['start'].date() == today]
    tomorrow = [e for e in evs if e['start'].date() == today + dt.timedelta(days=1)]
    line = ''
    if mine:
        line = f"You had {len(mine)} event{'s' if len(mine) != 1 else ''}: " + ', '.join(e['title'] for e in mine[:5]) + ('…' if len(mine) > 5 else '') + '.'
    timed = [e for e in tomorrow if not e['all_day']]
    first = timed[0] if timed else (tomorrow[0] if tomorrow else None)
    nxt = (f"Tomorrow starts with {first['title']}" + ('' if first['all_day'] else f" at {agenda.clock(first['start'])}") + '.') if first else 'Nothing on your calendar tomorrow yet.'
    return line, nxt


def _captures(since):
    from . import knowledge
    try: got = [r for r in knowledge.recent(since=since, limit=100) if r['kind'] not in ('scratchpad', 'journal')]
    except Exception: return ''
    if not got: return ''
    kinds = {}
    for r in got: kinds[r['kind']] = kinds.get(r['kind'], 0) + 1
    names = {'idea': 'idea', 'task': 'task', 'decision': 'decision', 'reference': 'link', 'research': 'research note', 'event': 'event note', 'inbox': 'note'}
    return 'You captured ' + ', '.join(f"{n} {names.get(k, k)}{'s' if n != 1 else ''}" for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])) + '.'


def _did(since):
    rows = [r for r in _j()._load('jarvis-history.json', []) if r.get('t', 0) >= since and r.get('kind') not in ('habit', 'knowledge_add')]
    return f"I did {len(rows)} thing{'s' if len(rows) != 1 else ''} for you." if rows else ''


def recap(now=None):
    from . import habits
    j = _j(); now = now or time.time()
    today = dt.date.fromtimestamp(now); since = time.mktime(today.timetuple())
    cal, nxt = _calendar(today, now)
    try: tasks = j.tasks_today()
    except Exception: tasks = ''
    parts = [cal, habits.today_line(now), _captures(since), _did(since), (f"Still open: {tasks[0].lower() + tasks[1:]}" if tasks and re.match(r"\d", tasks) else tasks), nxt, j.study_line()]
    body = ' '.join(p for p in parts if p)
    return f"Here's your day. {body} Anything for your journal? Say “journal” and what happened."


def save(text):
    from . import knowledge, undo
    row_id = knowledge.add_item('journal', text.strip())
    undo.record('added a journal entry', 'knowledge_add', {'id': row_id})   # the entry itself stays out of the history
    return row_id


def read(word=None, now=None):
    from . import knowledge
    now = now or time.time(); today = dt.date.fromtimestamp(now)
    w = (word or '').lower()
    start = {'today': today, 'yesterday': today - dt.timedelta(days=1), 'this week': today - dt.timedelta(days=today.weekday()),
             'last week': today - dt.timedelta(days=today.weekday() + 7)}.get(w, today - dt.timedelta(days=30))
    end = {'yesterday': today, 'last week': today - dt.timedelta(days=today.weekday())}.get(w)
    since, until = time.mktime(start.timetuple()), time.mktime(end.timetuple()) if end else now + 1
    got = [r for r in knowledge.recent('journal', since=since, limit=500) if r['created'] < until]
    if not got: return f"No journal entries {w or 'in the last 30 days'}."
    return ' '.join(f"{time.strftime('%a %b %-d', time.localtime(r['created']))}: {r['text']}" for r in reversed(got[:7]))


def handle(t, live):
    s = t.strip()
    if RECAP.fullmatch(s.rstrip('.!?')):
        if live: return None
        _j().A['fast'].cmds = []
        return recap()
    m = JOURNAL.fullmatch(s)
    if m:
        if live: return None
        from . import knowledge
        if knowledge.SECRET.search(m[1]):
            return 'That looks private, so I didn\'t put it in your journal. Say “remember my … is …” to keep it in your Keychain instead.'
        save(m[1]); _j().A['fast'].cmds = []
        return 'Saved to your journal.'
    m = READ.fullmatch(s.rstrip('.!?'))
    if m: return read(m[1])
    return None
