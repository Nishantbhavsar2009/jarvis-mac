"""Timers, alarms, a stopwatch and timed reminders by voice. Local, no AI, nothing polls.

- Timers: "set a timer for 10 minutes", "pasta timer for 8 minutes", "timer for 1 hour 30 minutes", "how long is left on my
  timer", "cancel the pasta timer", "list my timers". One detached `sleep` per timer (no CPU while waiting) then
  `atticus.py --jarvis-timer ID` rings: notification, a chime and the spoken label. A timer rings even in quiet hours (you set it).
- Alarms: "set an alarm for 7 am", "wake me up at 6:30 tomorrow", "cancel my alarm". A one-off Jarvis job (launchd), so it
  survives restarts; it rings when the Mac is awake (a sleeping Mac rings when it wakes, up to an hour late, then skips).
- Stopwatch: "start a stopwatch", "lap", "how long has the stopwatch been running", "stop the stopwatch".
- Timed reminders: "remind me to call mom in 20 minutes", "remind me at 5 pm to take my medicine", "remind me tomorrow at 9 to
  email Sam". A real Apple Reminder with an alert time (it also shows on your iPhone); undo removes it.
State: jarvis-timers.json [{id, label, end, minutes, pid}], jarvis-stopwatch.json {start, laps}.
"""
import os
import re
import signal
import subprocess
import sys
import time
import uuid

TIMERS = 'jarvis-timers.json'
WATCH = 'jarvis-stopwatch.json'
NUMS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
        'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'forty five': 45, 'forty-five': 45,
        'fifty': 50, 'sixty': 60, 'ninety': 90}
_N = r"(?:\d+(?:\.\d+)?|" + '|'.join(sorted(map(re.escape, NUMS), key=len, reverse=True)) + r")"
_PART = _N + r" ?(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b"
_DUR = r"((?:(?:and |, ?)?(?:" + _PART + r"|half an hour|an hour and a half|a minute and a half)\s*)+)"
_LABEL = r"([a-z][a-z' -]{0,25}?)"
SET = re.compile(r"(?:set |start |make |put on |give me )?(?:an? |the |my )?(?:" + _LABEL + r" )?timer (?:for |of )?" + _DUR + r"(?:(?: for| called| named| labell?ed) (?:the |my )?" + _LABEL + r")?|"
                 r"(?:set |start )?(?:an? )?" + _DUR + r" (?:" + _LABEL + r" )?timer(?: for (?:the |my )?" + _LABEL + r")?|"
                 r"time (?:me|this) for " + _DUR, re.I)
LEFT = re.compile(r"how (?:much time|long)(?: is| do i have)? left(?: on (?:the |my )?(?:" + _LABEL + r" )?timers?)?|(?:check|show) (?:the |my )?(?:" + _LABEL + r" )?timers?|"
                  r"(?:list|what are) (?:my |the )?timers|(?:" + _LABEL + r" )?timer status", re.I)
CANCEL = re.compile(r"(?:cancel|stop|delete|remove|clear|end|kill) (?:the |my |all (?:of )?(?:the |my )?)?(?:" + _LABEL + r" )?timers?", re.I)
ALARM = re.compile(r"(?:set |make )?(?:an |my |the )?alarm (?:for|at) (.+)|wake me(?: up)? (?:at|by|for) (.+)|wake me(?: up)? (tomorrow|in the morning)? ?at (.+)", re.I)
ALARM_CANCEL = re.compile(r"(?:cancel|delete|remove|turn off|clear|disable) (?:the |my |all (?:of )?(?:the |my )?)?(?:(.+?) )?alarms?", re.I)
ALARM_LIST = re.compile(r"(?:list|show|what are) (?:my |the )?alarms|what (?:time )?(?:is|are) my alarms?(?: set for)?|do i have (?:an |any )?alarms?(?: set)?", re.I)
SW_START = re.compile(r"(?:start|begin|run) (?:a |the |my )?stop ?watch", re.I)
SW_LAP = re.compile(r"lap|(?:take|mark) (?:a )?lap|stop ?watch lap", re.I)
SW_READ = re.compile(r"how long has (?:the |my )?stop ?watch been (?:running|going)|(?:check|read) (?:the |my )?stop ?watch|stop ?watch (?:time|status)|what(?:'s| is) (?:on )?the stop ?watch", re.I)
SW_STOP = re.compile(r"(?:stop|end|pause|reset) (?:the |my )?stop ?watch", re.I)
_AT = r"(?:\d{1,2}(?:[:.]\d{2})?(?: ?[ap]\.?m\.?)?|noon|midnight)"
_WHEN = r"(in " + _DUR + r"|at " + _AT + r"|tomorrow(?: morning| afternoon| evening)?(?: at " + _AT + r")?|tonight(?: at " + _AT + r")?|this (?:afternoon|evening)(?: at " + _AT + r")?)"
REMIND_FIRST = re.compile(r"remind me " + _WHEN + r",? (?:to |about |that )?(.+)", re.I)
REMIND_LEAD = re.compile(_WHEN + r",? remind me (?:to |about |that )?(.+)", re.I)
REMIND_LAST = re.compile(r"remind me (?:to |about |that )?(.+?),? " + _WHEN, re.I)


def _j():
    import jarvis
    return jarvis


def seconds(words):
    """"1 hour 30 minutes" -> 5400, "half an hour" -> 1800, "90 seconds" -> 90; None if unclear."""
    w = ' '.join(words.lower().replace('-', ' ').split())
    if re.fullmatch(r"half an hour", w): return 1800
    if re.fullmatch(r"an hour and a half", w): return 5400
    if re.fullmatch(r"a minute and a half", w): return 90
    total, found = 0.0, False
    for n, unit in re.findall(r"(" + _N.replace('(?:', '(?:', 1) + r") ?(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b", w):
        value = NUMS[n] if n in NUMS else float(n)
        total += value * (3600 if unit.startswith('h') else 60 if unit.startswith('m') else 1); found = True
    if re.search(r"\band a half\b", w) and found:
        last = re.findall(r"(hours?|minutes?)", w)
        total += 1800 if last and last[-1].startswith('h') else 30
    return int(total) if found and total > 0 else None


def spoken(sec):
    sec = int(round(sec))
    h, rest = divmod(sec, 3600); m, s = divmod(rest, 60)
    parts = [f"{h} hour{'s' if h != 1 else ''}" if h else '', f"{m} minute{'s' if m != 1 else ''}" if m else '',
             f"{s} second{'s' if s != 1 else ''}" if s and not h else '']
    return ' '.join(p for p in parts if p) or '0 seconds'


def timers():
    now = time.time()
    return [t for t in _j()._load(TIMERS, []) if isinstance(t, dict) and t.get('id') and t.get('end', 0) > now - 3600]


def spawn(args, **kw):
    return subprocess.Popen(args, **kw)


def _launch(tid, delay):
    j = _j()
    line = f"sleep {int(max(1, delay))}; exec {_q(sys.executable)} {_q(j.A['ME'])} --jarvis-timer {tid}"
    return spawn(['/bin/sh', '-c', line], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _q(s):
    import shlex
    return shlex.quote(s)


def start_timer(sec, label=''):
    j = _j()
    if not 1 <= sec <= 24 * 3600: return 'I can set timers from 1 second up to 24 hours.'
    label = (label or '').strip().lower()
    label = re.sub(r"^(?:a|an|the|my)\s+", '', label)
    if label in ('', 'a', 'an', 'the', 'my', 'new', 'quick'): label = ''
    tid = uuid.uuid4().hex[:8]
    row = {'id': tid, 'label': label, 'end': time.time() + sec, 'seconds': sec, 'pid': None}
    j._save(TIMERS, timers() + [row])   # saved first: the ring finds it, "cancel" can always stop it
    try: p = _launch(tid, sec)
    except OSError:
        j._save(TIMERS, [t for t in timers() if t['id'] != tid])
        return "I couldn't start the timer on this Mac."
    j._save(TIMERS, [{**t, 'pid': p.pid} if t['id'] == tid else t for t in timers()])
    j.A['fast'].cmds = []
    name = f"{label} timer" if label else 'Timer'
    return f"{name[0].upper() + name[1:]} set for {spoken(sec)}, until {time.strftime('%-I:%M %p', time.localtime(row['end']))}."


def _kill(row):
    try: os.killpg(row['pid'], signal.SIGTERM)
    except (OSError, TypeError): pass


def _pick(label, rows):
    label = re.sub(r"^(?:a|an|the|my|all)\s+", '', (label or '').lower().strip())
    if not label or label in ('all', 'all the', 'all my'): return rows
    return [t for t in rows if t['label'] == label or label in t['label']]


def left(label=None):
    rows = [t for t in timers() if t['end'] > time.time()]
    if not rows: return "You don't have any timers running."
    rows = _pick(label, rows) or rows
    out = []
    for t in sorted(rows, key=lambda t: t['end']):
        rest = t['end'] - time.time()
        out.append(f"{spoken(rest if rest < 600 else round(rest / 60) * 60)} left on {'the ' + t['label'] + ' timer' if t['label'] else 'your timer'}")
    return '; '.join(out)[0].upper() + '; '.join(out)[1:] + '.'


def cancel(label=None, all_=False):
    j = _j()
    rows = [t for t in timers() if t['end'] > time.time()]
    if not rows: return "You don't have any timers running."
    hit = rows if all_ else _pick(label, rows)
    if not hit: return f"I couldn't find a {label} timer."
    if len(hit) > 1 and not all_ and not label: return f"You have {len(hit)} timers. Say “cancel all timers” or name one: {', '.join(t['label'] or 'unnamed' for t in hit)}."
    for t in hit: _kill(t)
    gone = {t['id'] for t in hit}
    j._save(TIMERS, [t for t in timers() if t['id'] not in gone]); j.A['fast'].cmds = []
    return f"Cancelled {len(hit)} timers." if len(hit) > 1 else f"Cancelled the {hit[0]['label'] + ' ' if hit[0]['label'] else ''}timer."


def stop_all():
    """"Stop everything": waiting timers are cancelled too."""
    for t in _j()._load(TIMERS, []):
        if isinstance(t, dict): _kill(t)
    _j()._save(TIMERS, [])


def chime(times=3, sound='Glass'):
    """Play a system sound a few times (stoppable with "stop everything")."""
    from . import safety
    path = f'/System/Library/Sounds/{sound}.aiff'
    if not os.path.exists(path): return
    line = '; '.join([f"/usr/bin/afplay {path}"] * times)
    p = subprocess.Popen(['/bin/sh', '-c', line], start_new_session=True)
    safety.track_pid(p.pid)
    try: p.wait(timeout=times * 3 + 5)
    except subprocess.TimeoutExpired: pass


def ring(tid):
    """`--jarvis-timer ID`: the timer is done."""
    j = _j()
    rows = j._load(TIMERS, [])
    row = next((t for t in rows if isinstance(t, dict) and t.get('id') == tid), None)
    if not row: return None   # cancelled
    j._save(TIMERS, [t for t in rows if isinstance(t, dict) and t.get('id') != tid])
    late = time.time() - row['end']
    what = f"Your {row['label']} timer is done" if row['label'] else f"Your {spoken(row.get('seconds', 0))} timer is done"
    text = what + (f" (it rang {spoken(late)} late because the Mac was asleep)." if late > 90 else '.')
    j.A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"\nend run', 'Jarvis · Timer', text)
    chime(3)
    if j.A['pref']('speak', True):
        subprocess.run(['/usr/bin/say', '-r', str(int(j.A['pref']('voiceRate', 196))), text], capture_output=True, timeout=60)
    return text


# --- alarms (Jarvis jobs) ------------------------------------------------------------------------------------
def alarm_time(words, now=None):
    j = _j(); now = now or time.time()
    w = ' '.join(words.lower().replace('.', '').split())
    w = re.sub(r"\b(?:please|for me|o'?clock)\b", '', w).strip()
    tomorrow = bool(re.search(r"\btomorrow\b|\bin the morning\b", w))
    w = re.sub(r"\b(?:tomorrow|in the morning|today|tonight)\b", '', w).strip(' ,')
    w = re.sub(r"^at\s+", '', w)
    m = re.fullmatch(j.CLOCK, w)
    if not m: return None
    word, hour, minute, ampm = m.groups()
    if not word and hour and not ampm:   # no am/pm: the next time that clock comes round ("7" at 10 pm -> 7 am)
        h, mi = int(hour), int(minute or 0)
        if h > 23 or mi > 59: return None
        if h > 12: return j.next_at(h, mi, now, tomorrow=tomorrow and time.localtime(now).tm_hour >= 4)
        if tomorrow:   # "tomorrow at 7": the morning (at 1 am, "tomorrow" means later today)
            return j.next_at(h % 12, mi, now, tomorrow=time.localtime(now).tm_hour >= 4)
        return min(j.next_at(h % 12, mi, now), j.next_at(h % 12 + 12, mi, now))
    hm = j.clock_of(m.groups())
    if not hm: return None
    return j.next_at(*hm, now, tomorrow=tomorrow and time.localtime(now).tm_hour >= 4)   # at 1 am, "tomorrow at 7" means this morning


def alarms():
    return [r for r in _j().jobs() if r.get('do') == 'alarm']


def set_alarm(words):
    j = _j()
    at = alarm_time(words)
    if not at: return None
    if any(abs(r['at'] - at) < 60 for r in alarms()): return f"You already have an alarm at {time.strftime('%-I:%M %p', time.localtime(at))}."
    try: row = j.add_job({'kind': 'once', 'at': at, 'do': 'alarm'})
    except Exception: return "I couldn't set the alarm on this Mac. Try again in a moment."
    from . import undo
    undo.record(f"set an alarm for {time.strftime('%-I:%M %p', time.localtime(at))}", 'job_add', {'id': row['id']})
    j.A['fast'].cmds = []
    day = 'today' if time.localtime(at).tm_yday == time.localtime().tm_yday else 'tomorrow' if at - time.time() < 48 * 3600 else time.strftime('on %A', time.localtime(at))
    away = spoken(max(60, round((at - time.time()) / 60) * 60))
    return f"Alarm set for {time.strftime('%-I:%M %p', time.localtime(at))} {day}, {away} from now. Keep the Mac awake with the sound on."


def ring_alarm(row):
    """From the scheduler: the alarm time came. Rings about 20 seconds (\"stop everything\" stops it)."""
    j = _j()
    text = f"It's {time.strftime('%-I:%M %p')}. Time to get up!" if time.localtime().tm_hour < 11 else f"It's {time.strftime('%-I:%M %p')}: your alarm."
    j.A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"\nend run', 'Jarvis · Alarm', text)
    chime(8, 'Radar' if os.path.exists('/System/Library/Sounds/Radar.aiff') else 'Glass')
    if j.A['pref']('speak', True):
        subprocess.run(['/usr/bin/say', '-r', str(int(j.A['pref']('voiceRate', 196))), text], capture_output=True, timeout=60)
    return text


def list_alarms():
    rows = sorted(alarms(), key=lambda r: r['at'])
    if not rows: return "You don't have any alarms set."
    return 'Alarms: ' + ', '.join(time.strftime('%a %-I:%M %p', time.localtime(r['at'])) for r in rows) + '.'


def cancel_alarm(words=''):
    j = _j()
    rows = alarms()
    if not rows: return "You don't have any alarms set."
    w = (words or '').lower().strip()
    w = re.sub(r"^(?:my|the|all(?: of)?(?: my| the)?)\s*", '', w)
    hit = rows
    if w and w not in ('all', 'morning', "tomorrow's", 'tomorrow'):
        at = alarm_time(w)
        hit = [r for r in rows if at and time.strftime('%H:%M', time.localtime(r['at'])) == time.strftime('%H:%M', time.localtime(at))]
        if not hit: return f"I couldn't find an alarm at {words}. {list_alarms()}"
    if len(hit) > 1 and not re.search(r"\ball\b", words or ''):
        hit = sorted(hit, key=lambda r: r['at'])[:1]
    for r in hit: j.remove_job(r['id'])
    j.A['fast'].cmds = []
    return f"Cancelled the {time.strftime('%-I:%M %p', time.localtime(hit[0]['at']))} alarm." if len(hit) == 1 else f"Cancelled {len(hit)} alarms."


# --- stopwatch ----------------------------------------------------------------------------------------------
def stopwatch(action):
    j = _j()
    s = j._load(WATCH, {})
    now = time.time()
    if action == 'start':
        if s.get('start'): return f"The stopwatch is already running: {spoken(now - s['start'])}."
        j._save(WATCH, {'start': now, 'laps': []}); j.A['fast'].cmds = []
        return 'Stopwatch started.'
    if not s.get('start'): return "The stopwatch isn't running. Say “start a stopwatch”."
    run = now - s['start']
    if action == 'lap':
        laps = s.get('laps', []) + [run]
        j._save(WATCH, {**s, 'laps': laps})
        split = run - (laps[-2] if len(laps) > 1 else 0)
        return f"Lap {len(laps)}: {spoken(split)} (total {spoken(run)})."
    if action == 'read': return f"{spoken(run)} on the stopwatch."
    j._save(WATCH, {}); j.A['fast'].cmds = []
    laps = s.get('laps', [])
    return f"Stopped at {spoken(run)}" + (f" after {len(laps)} lap{'s' if len(laps) != 1 else ''}." if laps else '.')


# --- timed reminders ----------------------------------------------------------------------------------------
def remind_at(words, now=None):
    """Seconds since epoch for "in 20 minutes", "at 5 pm", "tomorrow at 9", "tonight"; None if unclear."""
    j = _j(); now = now or time.time()
    w = ' '.join(words.lower().replace('.', '').split())
    if w.startswith('in '):
        sec = seconds(w[3:])
        return now + sec if sec else None
    return j.parse_when(w, now)


def you(text):
    """"take my medicine" -> "take your medicine" (for what Jarvis says back)."""
    swap = {'my': 'your', 'me': 'you', 'i': 'you', "i'm": "you're", 'mine': 'yours', 'myself': 'yourself', 'am': 'are'}
    return re.sub(r"\b(my|me|i|i'm|mine|myself|am)\b", lambda m: swap[m[1].lower()], text, flags=re.I)


def add_reminder(text, at):
    j = _j()
    text = text.strip().rstrip('.')
    text = text[0].upper() + text[1:] if text else text
    delay = int(at - time.time())
    script = ('on run argv\nset d to (current date) + ((item 2 of argv) as integer)\n'
              'tell application "Reminders" to return id of (make new reminder with properties {name:item 1 of argv, remind me date:d})\nend run')
    made = j.A['osa'](script, text, str(delay), timeout=15)
    when = time.strftime('%-I:%M %p', time.localtime(at)) + ('' if time.localtime(at).tm_yday == time.localtime().tm_yday else time.strftime(' on %A', time.localtime(at)))
    from . import undo
    if made.startswith('x-apple-reminder'):
        undo.record(f'added the reminder “{text}”', 'task_add', {'id': made, 'name': text})
        j.A['fast'].cmds = []
        return f"I'll remind you to {you(text[0].lower() + text[1:])} at {when}. It's in Reminders, so your iPhone gets it too."
    try: row = j.add_job({'kind': 'once', 'at': at, 'do': 'remind', 'text': text[0].lower() + text[1:]})   # Reminders not allowed: a Jarvis timer
    except Exception: return f"I couldn't reach Reminders. Allow {j.LISTED} to control Reminders in System Settings → Privacy & Security → Automation."
    undo.record(f'set a reminder to {text}', 'job_add', {'id': row['id']})
    j.A['fast'].cmds = []
    return f"I'll remind you to {you(text[0].lower() + text[1:])} at {when} (on this Mac: Reminders didn't let me in)."


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    low = s.lower()
    if 'timer' in low or low.startswith('time '):
        m = SET.fullmatch(s)
        if m:
            g = m.groups()
            dur = g[1] or g[3] or g[6]
            label = g[0] or g[2] or g[4] or g[5] or ''
            sec = seconds(dur or '')
            if sec:
                if live: return None
                return start_timer(sec, label)
        m = CANCEL.fullmatch(s)
        if m and not live: return cancel(m[1], all_=bool(re.search(r"\ball\b", low)))
        m = LEFT.fullmatch(s)
        if m: return left(next((x for x in m.groups() if x), None))
    if re.search(r"\bhow (?:much time|long)\b.*\bleft\b", low) and timers() and any(r['end'] > time.time() for r in timers()):
        from . import focus
        if not _j()._load(focus.STATE, {}): return left()
    if 'alarm' in low or 'wake me' in low:
        m = ALARM_LIST.fullmatch(s)
        if m: return list_alarms()
        m = ALARM_CANCEL.fullmatch(s)
        if m:
            if live: return None
            return cancel_alarm(m[1] or ('all' if re.search(r"\ball\b", low) else ''))
        m = ALARM.fullmatch(s)
        if m:
            words = m[1] or m[2] or ((m[3] or '') + ' ' + (m[4] or '')).strip()
            if live: return None
            return set_alarm(words) or "I didn't catch the time. Say it like “set an alarm for 7 am”."
    if 'stopwatch' in low or 'stop watch' in low or low in ('lap', 'take a lap', 'mark a lap'):
        if SW_START.fullmatch(s): return None if live else stopwatch('start')
        if SW_STOP.fullmatch(s): return None if live else stopwatch('stop')
        if SW_READ.fullmatch(s): return stopwatch('read')
        if SW_LAP.fullmatch(s) and _j()._load(WATCH, {}).get('start'): return None if live else stopwatch('lap')
    if 'remind me' in low:
        when = text = None
        m = REMIND_FIRST.fullmatch(s) or REMIND_LEAD.fullmatch(s)
        if m: when, text = m[1], m.groups()[-1]
        else:
            m = REMIND_LAST.fullmatch(s)
            if m: text, when = m[1], m[2]
        if when and text:
            if re.fullmatch(r"(?:this|that|it|about (?:this|that|it))", text.strip(), re.I) or _j().FOLLOWUP.fullmatch(s): return None   # follow-ups
            if re.search(r"\b(?:every|each|daily|weekdays?)\b|\bwhen i\b", s, re.I): return None   # recurring / smart reminders: reminders.py
            at = remind_at(when)
            if not at or at <= time.time(): return None
            if live: return None
            return add_reminder(text, at)
    return None
