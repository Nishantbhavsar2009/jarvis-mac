"""Phase 9: intelligent reminders. Reuses Apple Reminders, Jarvis's scheduler (recurring) and event-driven triggers.

Triggers (`jarvis-triggers.json`): "when I open <app>", "when I get back to <project>" (front window title contains it),
"next time I use my Mac" (screen unlock). Atticus.app watches app activation and unlock events, and only starts Python
when `jarvis-triggers-index.json` says a trigger could match (no polling, no AI). A fired reminder is a notification
(spoken unless privacy mode or `jarvisReminderSpeak` off); it only brings a window forward when `jarvisReminderFocus` is on.
Recurring reminders are Jarvis scheduler jobs (`do: remind`). Location reminders can't be created through Reminders'
scripting interface, so Jarvis says so instead of pretending.
"""
import re
import time
import uuid

TRIGGERS = 'jarvis-triggers.json'
INDEX = 'jarvis-triggers-index.json'

WHEN_APP = re.compile(r"(?:remind me (?:to |about )?(.+?) when i (?:open|launch|start|switch to|go to) (.+)|when i (?:open|launch|start|switch to) (.+?),? remind me (?:to |about )?(.+))", re.I)
WHEN_PROJECT = re.compile(r"remind me (?:to |about )?(.+?) when i (?:get back to|return to|come back to|next work on|open my|open the) (?:my |the )?(.+?)(?: project)?", re.I)
WHEN_BACK = re.compile(r"remind me (?:to |about )?(.+?) (?:next time i (?:use|unlock|open) my (?:mac|computer|laptop)|when i(?:'m| am| get) back(?: to my (?:mac|computer|desk))?|when i unlock my (?:mac|computer))", re.I)
_EVERY = r"every (?:(\d{1,3}|two|three|four|five|ten|fifteen|twenty|thirty|forty five|ninety) (minutes?|mins?|hours?)|(hour|half an? hour|half hour|other hour))"
INTERVAL = re.compile(r"remind me (?:to )?(.+?) " + _EVERY + r"(?: (?:during the day|while i'?m (?:working|awake|on my mac)))?|" + _EVERY + r",? remind me (?:to )?(.+)", re.I)
NUMBER_WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'ten': 10, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty five': 45, 'ninety': 90}


def every_seconds(n, unit, word):
    if word: return {'hour': 3600, 'other hour': 7200}.get(word.lower(), 1800)
    value = int(n) if n.isdigit() else NUMBER_WORDS[n.lower()]
    return value * (3600 if unit.lower().startswith('h') else 60)


RECURRING = re.compile(r"remind me (?:to )?(.+?) (every (?:day|morning|evening|weekday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|daily|on weekdays)(?: at (.+))?|"
                       r"(every (?:day|morning|evening|weekday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|daily|on weekdays)(?: at (.+?))?,? remind me (?:to )?(.+)", re.I)
LOCATION = re.compile(r"remind me .+ when i (?:get|arrive|am|leave|reach)(?: home| to (?:school|work|the office|home)| at .+)", re.I)
LIST = re.compile(r"(?:what|which) (?:reminders|tasks|to-?dos) do i have(?: (today|for today|due today|this week|overdue))?(?: in (reminders|things))?|"
                  r"(?:list|show|read)(?: me)? my (?:reminders|tasks|to-?dos)(?: (today|for today|in reminders|in things))?|what(?:'s| is) on my (?:to-?do list|task list)(?: today)?", re.I)
FIND = re.compile(r"(?:find|search(?: for)?|do i have) (?:my |a )?(?:reminder|task|to-?do)s? (?:about|for|called|to) (.+)", re.I)
DONE = re.compile(r"(?:mark|check off|tick off|complete|finish) (?:the |my )?(?:reminder |task |to-?do )?(?:to )?(.+?)(?: as (?:done|complete|completed))?(?: in (reminders|things))?|i (?:finished|did|completed) (?:the |my )?(?:task |reminder )?(.+)", re.I)
TRIGGER_LIST = re.compile(r"(?:list|show|what are) (?:my )?(?:app |project |pending )?(?:triggered |smart )?reminders(?: for (?:apps|projects))?|what will you remind me (?:about|of)", re.I)
DEFAULT_DEST = re.compile(r"(?:use|send|put) (things|reminders)(?: 3)? (?:for|as the default for) (?:my )?tasks|(?:make|set) (things|reminders)(?: 3)? (?:my )?default(?: (?:for|task) (?:tasks|destination|app))?", re.I)


def _j():
    import jarvis
    return jarvis


def triggers():
    return [t for t in _j()._load(TRIGGERS, []) if isinstance(t, dict) and t.get('id')]


def save_triggers(rows):
    j = _j()
    j._save(TRIGGERS, rows)
    j._save(INDEX, {'apps': sorted({t['target'].lower() for t in rows if t['kind'] == 'app'}),
                    'projects': any(t['kind'] == 'project' for t in rows), 'unlock': any(t['kind'] == 'unlock' for t in rows) or proactive_unlock()})


def proactive_unlock():
    from . import proactive
    return proactive.enabled('resume')


def add_trigger(kind, target, text, snap=None):
    from . import undo
    row = {'id': uuid.uuid4().hex[:10], 'kind': kind, 'target': target.strip(), 'text': text.strip().rstrip('.'), 'snap': snap or {}, 'created': time.time()}
    save_triggers(triggers() + [row])
    undo.record(f"set a reminder for {'when you open ' + target if kind == 'app' else 'when you return to ' + target if kind == 'project' else 'next time you use your Mac'}",
                'trigger_add', {'id': row['id']})
    return row


def app_name(words):
    j = _j()
    found = j.A['app_named'](words) if 'app_named' in j.A else None
    return found or words.strip().strip('.').title()


def fire_event(kind, value=''):
    """Called by Atticus.app: kind 'app' (value = app name) or 'unlock'. Delivers matching reminders once."""
    j = _j()
    rows, fired = triggers(), []
    title = ''
    if kind == 'app' and any(t['kind'] == 'project' for t in rows):
        title = (j.A['front']()[1] or '').lower()
    for t in rows:
        hit = (t['kind'] == 'app' and kind == 'app' and t['target'].lower() == value.lower()) or \
              (t['kind'] == 'project' and kind == 'app' and t['target'].lower() in (title + ' ' + value.lower())) or \
              (t['kind'] == 'unlock' and kind == 'unlock')
        if hit: fired.append(t)
    if not fired: return
    save_triggers([t for t in rows if t not in fired])
    for t in fired:
        if t.get('snap') and j.A['pref']('jarvisReminderFocus', False): j.reopen(t['snap'])
        deliver('Reminder', t['text'][0].upper() + t['text'][1:] + '.')


def deliver(title, text):
    """A reminder: always a notification; spoken only when allowed (not in privacy mode, jarvisReminderSpeak on)."""
    from . import safety
    j = _j()
    if safety.privacy_on() or not j.A['pref']('jarvisReminderSpeak', True):
        j.A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"\nend run', 'Jarvis · ' + title, text[:240])
    else:
        j.deliver(title, text)


# --- Apple Reminders: list, search, complete ------------------------------------------------------------------
BULK = """tell application "Reminders"
set ns to name of (reminders whose completed is false)
set ds to due date of (reminders whose completed is false)
end tell
set out to ""
repeat with i from 1 to count of ns
set d to item i of ds
if d is missing value then
set d to ""
else
set d to (d as «class isot» as string)
end if
set out to out & item i of ns & tab & d & linefeed
end repeat
return out"""


def reminders_list(due_today=False, query=''):
    """[(name, due text)] of open reminders: two bulk requests to Reminders (~3 s), filtered here (was ~11 s item by item)."""
    import datetime
    out = _j().A['osa'](BULK, timeout=25)
    end = datetime.datetime.combine(datetime.date.today(), datetime.time.max)
    rows = []
    for line in out.splitlines():
        if not line.strip(): continue
        name, _, due = line.partition('\t')
        when = None
        try: when = datetime.datetime.fromisoformat(due.strip()) if due.strip() else None
        except ValueError: pass
        if due_today and (not when or when > end): continue
        if query and query.lower() not in name.lower(): continue
        rows.append((name.strip(), when.strftime('%a %b %-d, %-I:%M %p').replace(':00 ', ' ') if when else ''))
    return rows[:15]


def complete_reminder(words):
    j = _j()
    matches = [n for n, _ in reminders_list(query=words)]
    exact = [n for n in matches if n.lower() == words.lower()]
    chosen = exact or matches
    if not chosen: return None
    if len(chosen) > 1: return f"Which one? {'; '.join(chosen[:4])}."
    name = chosen[0]
    out = j.A['osa']('on run argv\ntell application "Reminders"\nset r to (first reminder whose name is item 1 of argv and completed is false)\n'
                     'set completed of r to true\nreturn id of r\nend tell\nend run', name, timeout=15)
    if not out: return f"I couldn't mark “{name}” done in Reminders."
    from . import undo
    undo.record(f'marked “{name}” done in Reminders', 'reminder_done', {'id': out, 'name': name})
    return f"Marked “{name}” done."


# --- voice ----------------------------------------------------------------------------------------------
def handle(t, live):
    from . import destinations
    j = _j()
    if LOCATION.fullmatch(t):
        return ('Location reminders can\'t be created by other apps through Reminders\' scripting, so I won\'t pretend. '
                'In the Reminders app, open a reminder, click ⓘ and turn on “When Arriving” with your place.')
    m = DEFAULT_DEST.fullmatch(t)
    if m:
        if live: return None
        dest = (m[1] or m[2]).lower()
        name = 'things' if dest.startswith('things') else 'reminders'
        print(f'⚙ jarvisTaskDestination {name}', flush=True); j.A['save_pref']('jarvisTaskDestination', name); j.A['fast'].cmds = []
        return f"Very well. New tasks go to {destinations.get(name).label} unless you name the other one."
    m = WHEN_BACK.fullmatch(t)
    if m:
        if live: return None
        add_trigger('unlock', 'mac', m[1]); j.A['fast'].cmds = []
        return f"I'll remind you to {m[1].rstrip('.')} next time you unlock your Mac."
    m = WHEN_PROJECT.fullmatch(t)
    if m and not re.search(r"\b(?:app|safari|chrome|arc|mail|notes|messages|whatsapp|finder)\b", m[2], re.I):
        if live: return None
        add_trigger('project', m[2], m[1]); j.A['fast'].cmds = []
        return f"I'll remind you to {m[1].rstrip('.')} when you're back on {m[2]} (a window with that name)."
    m = WHEN_APP.fullmatch(t)
    if m:
        if live: return None
        text, app = (m[1], m[2]) if m[1] else (m[4], m[3])
        snap = j.capture() if re.fullmatch(r"(?:about )?(?:this|that|it)", text.strip(), re.I) else None
        if snap: text = f"come back to {snap.get('title') or snap.get('app')}"
        name = app_name(app)
        add_trigger('app', name, text, snap); j.A['fast'].cmds = []
        return f"I'll remind you to {text.rstrip('.')} when you open {name}."
    m = INTERVAL.fullmatch(t.rstrip('.!'))
    if m:
        text, sec = (m[1], every_seconds(m[2], m[3], m[4])) if m[1] else (m[8], every_seconds(m[5], m[6], m[7]))
        if not 600 <= sec <= 12 * 3600: return 'I can repeat reminders every 10 minutes up to every 12 hours.'
        if live: return None
        row = j.add_job({'do': 'remind', 'kind': 'interval', 'every': sec, 'text': text.strip().rstrip('.')})
        from . import undo
        undo.record(f'scheduled “{j.job_label(row)}”', 'job_add', {'id': row['id']})
        j.A['fast'].cmds = []
        start, end = j.day_window()
        return (f"Done. {j.job_label(row)}, between {j.fmt_clock(start, 0)} and {j.fmt_clock(end % 24, 0)}, not in quiet hours or focus sessions. "
                f"Say “stop the {text.strip().split()[-1]} reminder” to end it.")
    m = RECURRING.fullmatch(t)
    if m:
        if live: return None
        text, when, at = (m[1], m[2], m[3]) if m[1] else (m[6], m[4], m[5])
        when = when.lower()
        clock = None
        if at:
            cm = re.fullmatch(j.CLOCK, at.strip(), re.I)
            clock = j.clock_of(cm.groups()) if cm else None
        h, mi = clock or ((8, 0) if 'morning' in when else (19, 0) if 'evening' in when else (9, 0))
        weekday = next((d for d in j.WEEKDAYS_FULL if d in when), None)
        row = j.add_job({'do': 'remind', 'text': text.rstrip('.'), 'h': h, 'm': mi,
                         **({'kind': 'weekly', 'wd': j.WEEKDAYS_FULL.index(weekday)} if weekday else {'kind': 'weekdays' if 'weekday' in when else 'daily'})})
        from . import undo
        undo.record(f'scheduled “{j.job_label(row)}”', 'job_add', {'id': row['id']})
        j.A['fast'].cmds = []
        return f"Done. {j.job_label(row)}."
    if TRIGGER_LIST.fullmatch(t):
        rows = triggers()
        if not rows: return 'No app, project or next-time reminders are waiting.'
        return 'Waiting: ' + '; '.join(f"{r['text']} (when you open {r['target']})" if r['kind'] == 'app' else f"{r['text']} (back on {r['target']})"
                                     if r['kind'] == 'project' else f"{r['text']} (next unlock)" for r in rows) + '.'
    m = LIST.fullmatch(t)
    if m:
        which = (m[2] or (m[3] or '').replace('in ', '') or '').lower()
        dest = destinations.get('things') if which == 'things' else destinations.get('reminders') if which == 'reminders' else destinations.default_task()
        today = bool(re.search(r'today|due', t, re.I))
        j.A['fast'].cmds = []
        if dest.name == 'things':
            ok, items = dest.today()
            if not ok: return items
            return ('Things today: ' + '; '.join(items[:12]) + '.') if items else 'Nothing in Things\' Today list.'
        rows = reminders_list(due_today=today)
        if not rows: return 'No reminders due today.' if today else 'You have no open reminders.'
        return ('Due today: ' if today else 'Open reminders: ') + '; '.join(n + (f' ({d})' if d and not today else '') for n, d in rows[:12]) + '.'
    m = FIND.fullmatch(t)
    if m:
        rows = reminders_list(query=m[1].strip(' ?.'))
        j.A['fast'].cmds = []
        return ('Found: ' + '; '.join(n for n, _ in rows[:8]) + '.') if rows else f"No open reminder mentions {m[1].strip(' ?.')}."
    m = DONE.fullmatch(t)
    if m and not live:
        words = (m[1] or m[3] or '').strip(' .')
        if (m[2] or '').lower().startswith('things') or (destinations.default_task().name == 'things' and (m[2] or '').lower() != 'reminders'):
            reply = destinations.get('things').complete(words)
        else:
            reply = complete_reminder(words)
        if reply: j.A['fast'].cmds = []
        return reply
    return None
