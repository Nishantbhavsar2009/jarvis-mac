"""Focus timer: "focus for 45 minutes". Local, no AI.

Starting hides chat and mail apps that are open (drafts stay safe) or, if you made a "focus mode", runs that mode instead
(so it can also dim your desk light or start music). A one-off Jarvis timer (launchd, nothing polls) ends it: the apps come
back, the minutes go into the habit log, and Jarvis tells you to take a break. "How long left", "stop focusing".
State: jarvis-focus.json {start, end, minutes, job, hidden, mode}.
"""
import re
import time
import uuid

STATE = 'jarvis-focus.json'
NUMS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'ten': 10, 'fifteen': 15, 'twenty': 20, 'thirty': 30,
        'forty': 40, 'forty five': 45, 'forty-five': 45, 'fifty': 50, 'sixty': 60, 'ninety': 90}
_N = r"(\d{1,3}|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty(?:[- ]five)?|fifty|sixty|ninety|half an?)"
START = re.compile(r"(?:let'?s |i want to |help me )?(?:start (?:a |an |my )?|begin (?:a |an )?)?(?:focus|deep work|concentrate|study)(?:ing)?(?: session| time| mode)?"
                   r" for " + _N + r" ?(minutes?|mins?|hours?|hrs?)|"
                   r"(?:start (?:a |an |my )?|begin (?:a |an )?)?" + _N + r"[- ]?(minutes?|mins?|hours?|hrs?)[- ](?:focus|deep work|study)(?: session| block| timer)?|"
                   r"(?:start (?:a |an |my )?)(pomodoro|focus session|focus timer)|pomodoro", re.I)
LEFT = re.compile(r"how (?:much time|long)(?: do i have)?(?: is)? left(?: in (?:my |the )?(?:focus|session|pomodoro)(?: session)?)?|(?:focus|session) time left|am i (?:still )?focusing", re.I)
STOP = re.compile(r"(?:stop|end|cancel|finish|quit) (?:my |the )?(?:focus(?:ing)?|focus session|focus timer|pomodoro|deep work|study session)(?: session| early| now)*|i'?m done focusing", re.I)


def _j():
    import jarvis
    return jarvis


def minutes(n, unit):
    n = n.lower()
    value = 0.5 if n.startswith('half') else NUMS[n] if n in NUMS else int(n)
    return int(round(value * (60 if unit.lower().startswith('h') else 1)))


def visible_chat_apps():
    from . import workspace
    out = _j().A['osa']('tell application "System Events" to get name of every application process whose visible is true', timeout=5) or ''
    return [a.strip() for a in out.split(',') if a.strip().lower() in workspace.CHAT]


def start(total):
    from . import workspace
    j = _j()
    if not 1 <= total <= 240: return 'I can run a focus session from 1 minute up to 4 hours.'
    old = j._load(STATE, {})
    if old.get('end', 0) > time.time(): return f"You're already focusing. {left()} Say “stop focusing” to end it."
    if old: finish(early=True)   # an ended session whose timer hasn't run yet (Mac asleep): put its apps back first
    sid = uuid.uuid4().hex[:8]
    end = time.time() + total * 60
    state = {'id': sid, 'start': time.time(), 'end': end, 'minutes': total, 'job': None, 'hidden': [], 'mode': False}
    j._save(STATE, state)   # saved before anything changes, so "stop focusing" can always put it back
    if 'focus mode' in workspace.all_modes():   # your own focus mode (it can dim lights, play music, hide apps)
        state['mode'] = True; j._save(STATE, state)
        said = (workspace.enter('focus mode') or '').replace('Focus mode on. ', '')
        said = re.sub(r"\s*Say “exit focus mode” to undo it\.", '', said)
    else:
        for app in visible_chat_apps():
            if workspace.hide(app): state['hidden'].append(app); j._save(STATE, state)
        said = f"I hid {workspace.natural(state['hidden'])} until then." if state['hidden'] else ''
    try: row = j.add_job({'kind': 'once', 'at': end, 'do': 'focus-end', 'session': sid})
    except Exception:
        finish(early=True)
        return "I couldn't set the timer on this Mac, so I put everything back. Try again in a moment."
    state['job'] = row['id']; j._save(STATE, state)
    j.A['fast'].cmds = []
    return (f"Focusing for {total} minutes, until {time.strftime('%-I:%M %p', time.localtime(end))}. " + said).strip()


def left():
    rest = _j()._load(STATE, {}).get('end', 0) - time.time()
    if rest <= 0: return "You're not in a focus session."
    return f"{int(rest // 60)} minutes {int(rest % 60)} seconds left." if rest < 600 else f"{int(round(rest / 60))} minutes left."


def finish(early=False, session=None):
    """End the session: bring apps back, log the minutes. Returns what to say (None: a stale timer for an older session)."""
    from . import workspace, habits
    j = _j(); s = j._load(STATE, {})
    if session and s.get('id') != session: return None
    if not s: return "You're not in a focus session."
    j._save(STATE, {})
    if early and s.get('job'):
        try: j.remove_job(s['job'])
        except Exception: pass
    done = max(1, int(round((min(time.time(), s['end']) - s['start']) / 60)))
    habits.add('focus', done, 'minutes')
    back = ''
    if s.get('mode'):
        back = (workspace.exit_mode('focus mode') or '').replace('Focus mode off. ', '')
    else:
        for app in s.get('hidden', []):
            q = j.A['osa_quote'](app)
            j.A['osa'](f'tell application "System Events" to if exists process "{q}" then set visible of process "{q}" to true', timeout=5)
        if s.get('hidden'): back = f"{workspace.natural(s['hidden'])} {'is' if len(s['hidden']) == 1 else 'are'} back."
    mins = f"{done} minute{'s' if done != 1 else ''}"
    head = f"Stopped after {mins} of focus." if early else f"Focus done: {mins}. Time for a short break."
    return ' '.join(x for x in (head, back) if x)


def handle(t, live):
    s = t.strip().rstrip('.!?')
    m = START.fullmatch(s)
    if m:
        if live: return None
        total = minutes(m[1] or m[3], m[2] or m[4]) if (m[1] or m[3]) else 25   # "pomodoro" / "start a focus session": 25 minutes
        return start(total)
    if LEFT.fullmatch(s):
        return left() if _j()._load(STATE, {}) else None
    if STOP.fullmatch(s):
        if live: return None
        _j().A['fast'].cmds = []
        return finish(early=True)
    return None
