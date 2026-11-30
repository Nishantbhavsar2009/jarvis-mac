"""Phase 15: proactive help that stays quiet unless it's useful. Never uses AI while waiting.

One launchd timer (`com.jarvis.proactive`, hourly) and existing events (unlock, power changes) drive everything:
  - events: an exact one-off alert 10 minutes before the next timed calendar event (Jarvis scheduler once-jobs, no polling)
  - deadlines: one morning notice of reminders due today or overdue
  - system: critical memory pressure, nearly full disk, serious overheating (once a day each)
  - resume: on unlock after "I'm leaving": "pick up where you left off?" (what was in front when you left)
  - email (opt-in): once each afternoon, emails that may need your reply (only while Mail is open; local rules)
Each has its own switch (jarvisProactiveEvents/Deadlines/System/Resume/Email) under one master switch (jarvisProactive).
Priorities: high (an event in 10 minutes, a critical system state) is spoken only with jarvisProactiveSpeak on and Focus
readably off (Focus can only be read with Full Disk Access); everything else is a notification, which macOS Focus filters. Quiet
hours make everything silent and drop low; privacy mode drops everything except high system warnings; "stop everything"
pauses proactive alerts for an hour; at most `jarvisProactiveMaxPerHour` (3) alerts an hour. Nothing is ever sent,
deleted or bought; suggestions only.
Considered and left out: WhatsApp follow-ups (WhatsApp can only be read while its window is open, with consent), alerts
for every download (low value; "tell me when this download finishes" exists), guessing routines from habits (nagging).
"""
import datetime as dt
import os
import plistlib
import re
import subprocess
import sys
import time

STATE = 'jarvis-proactive.json'   # {"sent": [[t, key]], "once": {key: day}, "paused_until": t, "events": {id: t}}
LABEL = 'com.jarvis.proactive'
FEATURES = {'events': 'jarvisProactiveEvents', 'deadlines': 'jarvisProactiveDeadlines', 'system': 'jarvisProactiveSystem',
            'resume': 'jarvisProactiveResume', 'email': 'jarvisProactiveEmail'}
DEFAULT_ON = {'events', 'deadlines', 'system', 'resume'}

ON = re.compile(r"(?:turn on|enable|start) (?:proactive (?:suggestions|alerts|help|mode)|being proactive)", re.I)
OFF = re.compile(r"(?:turn off|disable|stop) (?:proactive (?:suggestions|alerts|help|mode)|being proactive)", re.I)
PAUSE = re.compile(r"(?:pause|mute|quiet) (?:proactive )?(?:suggestions|alerts|notifications) for (?:an? |one )?(hour|\d+ hours?|the (?:day|rest of the day))", re.I)
FEATURE = re.compile(r"(turn on|enable|turn off|disable) (?:the )?(?:proactive )?(event|calendar|deadline|system|resume|email|e-mail)(?: event)? (?:alerts|reminders|warnings|suggestions|follow-?ups)", re.I)
STATUS = re.compile(r"what (?:proactive )?(?:alerts|suggestions|notifications) (?:are on|do you send|will you give me)|(?:show|list) (?:my )?proactive (?:settings|alerts)", re.I)


def _j():
    import jarvis
    return jarvis


def state():
    s = _j()._load(STATE, {})
    s.setdefault('sent', []); s.setdefault('once', {}); s.setdefault('events', {})
    return s


def focus_on():
    """True/False when macOS's Focus state is readable (needs Full Disk Access), None when it isn't."""
    import json
    path = os.path.join(_j().A['HOME'], 'Library', 'DoNotDisturb', 'DB', 'Assertions.json')
    try:
        with open(path) as f: data = json.load(f)
    except (OSError, ValueError): return None
    return any(r.get('storeAssertionRecords') for r in data.get('data', []))


def running(app):
    return subprocess.run(['/usr/bin/pgrep', '-xq', app], capture_output=True).returncode == 0


def sent_today(key, now=None):
    return state()['once'].get(key) == time.strftime('%Y-%m-%d', time.localtime(now or time.time()))


def enabled(feature):
    j = _j()
    return bool(j.A['pref']('jarvisProactive', True)) and bool(j.A['pref'](FEATURES[feature], feature in DEFAULT_ON))


def alert(key, title, text, priority='normal', once_per_day=False, now=None):
    """Deliver one proactive alert if the rules allow it. Returns True when it went out."""
    from . import safety, monitor
    j = _j(); now = now or time.time(); s = state()
    day = time.strftime('%Y-%m-%d', time.localtime(now))
    if now < s.get('paused_until', 0) or safety.stopped_since(now - 3600): return False      # "stop everything" pauses an hour
    if safety.privacy_on() and not (priority == 'high' and key.startswith('system')): return False
    quiet = monitor.quiet_now(now)
    if quiet and priority == 'low': return False
    if once_per_day and s['once'].get(key) == day: return False
    recent = [x for x in s['sent'] if now - x[0] < 3600]
    if len(recent) >= int(j.A['pref']('jarvisProactiveMaxPerHour', 3)) and priority != 'high': return False
    # Notifications follow macOS Focus by themselves. Speaking is opt-in and never happens while Focus is (or may be) on.
    if priority == 'high' and not quiet and j.A['pref']('jarvisProactiveSpeak', False) and focus_on() is False:
        j.deliver(title, text)
    else:
        j.A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run', 'Jarvis · ' + title, text[:240])
    s['sent'] = [x for x in s['sent'] if now - x[0] < 86400] + [[now, key]]
    if once_per_day: s['once'][key] = day
    j._save(STATE, s)
    return True


# --- the hourly check ---------------------------------------------------------------------------------------
def plan_event_alerts(now=None):
    """Schedule exact one-off alerts 10 minutes before timed events starting in the next ~75 minutes."""
    from . import agenda
    j = _j(); now_dt = dt.datetime.fromtimestamp(now or time.time()).astimezone()
    evs = agenda.events(now_dt, now_dt + dt.timedelta(minutes=75))
    if evs == agenda.NEED: return 0
    s = state(); made = 0
    for e in evs:
        if e['all_day']: continue
        at = e['start'] - dt.timedelta(minutes=10)
        key = f"{e['title']}@{e['start'].isoformat()}"
        if key in s['events'] or at.timestamp() <= (now or time.time()): continue
        j.add_job({'kind': 'once', 'at': at.timestamp(), 'do': 'proactive-event', 'text': e['title'], 'start': e['start'].isoformat()})
        s['events'][key] = at.timestamp(); made += 1
    s['events'] = {k: v for k, v in s['events'].items() if v > (now or time.time()) - 86400}
    j._save(STATE, s)
    return made


def check_system(now=None):
    from . import system
    mem, disk, therm = system.memory(), system.storage(), system.thermal()
    if mem['pressure'].startswith('high'):
        alert('system-memory', 'Memory is critical', 'macOS reports critical memory pressure. Say “what is using the most RAM?” to see why.', 'high', True, now)
    if disk and disk['free'] < 10e9:
        alert('system-disk', 'Storage nearly full', f"Only {disk['free'] / 1e9:.1f} GB free. Your Mac slows down when storage runs out.", 'normal', True, now)
    if therm['state'] in ('serious', 'critical'):
        alert('system-heat', 'Mac is hot', f"macOS reports a {therm['state']} thermal state and is slowing things down. Say “is my Mac overheating?”.", 'high', True, now)


def check_deadlines(now=None):
    from . import reminders
    hour = time.localtime(now or time.time()).tm_hour
    if not 7 <= hour <= 11 or sent_today('deadlines', now): return   # one morning notice
    was_open = running('Reminders')
    due = reminders.reminders_list(due_today=True)
    if not was_open: _j().A['osa']('tell application "Reminders" to quit', timeout=10)   # leave it as it was
    if due:
        names = ', '.join(n for n, _ in due[:4]) + (f' and {len(due) - 4} more' if len(due) > 4 else '')
        alert('deadlines', 'Due today', f"{len(due)} task{'s' if len(due) != 1 else ''} due today or overdue: {names}.", 'normal', True, now)


def check_email(now=None):
    from . import comms
    if not 15 <= time.localtime(now or time.time()).tm_hour <= 18 or sent_today('email', now): return   # once each afternoon
    if not running('Mail'): return   # never opens Mail by itself
    rows = [r for r in comms.scan(4) if r['kind'] == 'needs-reply' and not r.get('replied')]
    if rows:
        alert('email', 'Emails waiting', f"{len(rows)} email{'s' if len(rows) != 1 else ''} may need your reply: "
              + ', '.join(f"{r['from']} ({r['subject'][:30]})" for r in rows[:3]) + '. Say “check my email”.', 'low', True, now)


def tick(now=None):
    """`atticus.py --jarvis-proactive`: the hourly check. Local rules only."""
    j = _j()
    if not j.A['pref']('jarvisProactive', True): return
    for feature, fn in (('events', plan_event_alerts), ('system', check_system), ('deadlines', check_deadlines), ('email', check_email)):
        if enabled(feature):
            try: fn(now)
            except Exception as e: j.log_error(f'proactive {feature}', e)


def on_unlock(now=None):
    """Back after "I'm leaving": suggest picking up where you left off (once per break)."""
    j = _j(); now = now or time.time()
    if not enabled('resume'): return
    log = j._load(j.ACTIVITY, [])
    snap = log[-1] if log else {}
    if not snap.get('leaving') or not 300 <= now - snap['t'] <= 3 * 86400: return
    s = state()
    if s.get('resumed') == snap['t']: return
    if alert('resume', 'Welcome back', f"Before you left you were {j.describe(snap)}. Say “take me back” to reopen it.", 'normal', False, now):
        s = state(); s['resumed'] = snap['t']; j._save(STATE, s)


def event_due(row):
    """A scheduled proactive-event job fired (10 minutes before)."""
    when = dt.datetime.fromisoformat(row['start'])
    alert(f"event-{row['start']}", 'Coming up', f"{row['text']} starts at {_j().fmt_clock(when.hour, when.minute)}.", 'high')


# --- the timer ----------------------------------------------------------------------------------------------
def plist_path():
    j = _j()
    root = os.path.join(j.A['DIR'], 'launchagents') if os.environ.get('ATTICUS_DIR') else os.path.join(j.A['HOME'], 'Library', 'LaunchAgents')
    return os.path.join(root, f'{LABEL}.plist')


def sync_unlock_index():
    """Atticus.app only starts Python on unlock when the trigger index asks for it."""
    from . import reminders
    reminders.save_triggers(reminders.triggers())


def ensure(on=None):
    """Install or remove the hourly timer to match the master switch. Cheap: one stat when nothing changes."""
    j = _j()
    on = j.A['pref']('jarvisProactive', True) if on is None else on
    path = plist_path()
    if on and not os.path.exists(path):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        job = {'Label': LABEL, 'ProgramArguments': [sys.executable, j.A['ME'], '--jarvis-proactive'], 'StartInterval': 3600,
               'ProcessType': 'Background', 'LowPriorityIO': True, 'StandardOutPath': '/dev/null', 'StandardErrorPath': '/dev/null'}
        with open(path + '.tmp', 'wb') as f: plistlib.dump(job, f)
        os.chmod(path + '.tmp', 0o600); os.replace(path + '.tmp', path)
        if not os.environ.get('ATTICUS_DIR'): subprocess.run(['/bin/launchctl', 'bootstrap', f'gui/{os.getuid()}', path], capture_output=True)
    elif not on and os.path.exists(path):
        os.remove(path)
        if not os.environ.get('ATTICUS_DIR'): subprocess.run(['/bin/launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL}'], capture_output=True)
    else:
        return
    sync_unlock_index()


# --- voice --------------------------------------------------------------------------------------------------
def handle(t, live):
    j = _j()
    if live: return None
    if t.lower() in ('speak proactive alerts', 'turn on proactive speech', 'turn off proactive speech', 'stop speaking proactive alerts'):
        on = 'off' not in t.lower() and 'stop' not in t.lower()
        print(f"⚙ jarvisProactiveSpeak {'true' if on else 'false'}", flush=True); j.A['save_pref']('jarvisProactiveSpeak', on)
        return ('I\'ll speak urgent proactive alerts, but only when I can see Focus is off.' if on else 'Proactive alerts will be silent notifications.')
    if ON.fullmatch(t) or OFF.fullmatch(t):
        on = bool(ON.fullmatch(t))
        print(f"⚙ jarvisProactive {'true' if on else 'false'}", flush=True); j.A['save_pref']('jarvisProactive', on)
        ensure(on)
        return ('Proactive help is on: upcoming events, deadlines, system warnings and a welcome-back suggestion, quietly and never with AI.'
                if on else 'Proactive help is off. I\'ll only speak when you ask.')
    m = PAUSE.fullmatch(t)
    if m:
        s = state(); w = m[1].lower()
        hours = 1 if w == 'hour' else int(w.split()[0]) if w[0].isdigit() else max(1, 24 - time.localtime().tm_hour)
        s['paused_until'] = time.time() + hours * 3600; j._save(STATE, s)
        return f"Proactive alerts paused for {hours} hour{'s' if hours != 1 else ''}."
    m = FEATURE.fullmatch(t)
    if m:
        word = m[2].lower().replace('e-mail', 'email').replace('calendar', 'event').replace('deadline', 'deadlines')
        key = {'event': 'events', 'deadlines': 'deadlines', 'system': 'system', 'resume': 'resume', 'email': 'email'}[word]
        on = m[1].lower() in ('turn on', 'enable')
        print(f"⚙ {FEATURES[key]} {'true' if on else 'false'}", flush=True); j.A['save_pref'](FEATURES[key], on)
        if key == 'resume': sync_unlock_index()
        return f"{key.capitalize()} alerts {'on' if on else 'off'}."
    if STATUS.fullmatch(t):
        if not j.A['pref']('jarvisProactive', True): return 'Proactive help is off.'
        on = [k for k in FEATURES if enabled(k)]
        return f"On: {', '.join(on) or 'nothing'}. Off: {', '.join(k for k in FEATURES if k not in on) or 'nothing'}. At most {j.A['pref']('jarvisProactiveMaxPerHour', 3)} an hour; silent in quiet hours."
    return None
