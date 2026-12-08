"""Phase 5 safety: emergency stop, privacy mode, hard rules enforced in code, secret redaction,
and the small reversible system controls (volume, mute, dark mode) that undo can restore.

All of this is deterministic local code: no AI decides whether something is safe.
"""
import json
import os
import re
import signal
import subprocess
import time

from . import undo

STOP_FILE = 'jarvis-stopped-at'
PIDS = 'jarvis-pids.json'
PRIVACY_SAVED = 'jarvis-privacy-saved.json'
# What privacy mode switches off in Atticus.app (restored exactly when it ends).
PRIVACY_PREFS = {'wakeWord': False, 'meeting': False, 'meetingNudge': False, 'meetingDetect': False}
HARD_ASK = ('Send this?', 'Buy this?', 'Delete something?')   # always asks, even with Safe mode off

STOP = re.compile(r"(?:stop|cancel|halt|abort|kill)\s+(?:everything|it all|all of it|all(?:\s+(?:actions|tasks|agents|of that))?)(?:\s+now)?|emergency stop|stop stop stop", re.I)
PRIVACY_ON = re.compile(r"(?:turn on |start |enter |go into |enable |switch on )?(?:the )?privacy mode(?: on)?|go private|privacy on|stop listening to me", re.I)
PRIVACY_OFF = re.compile(r"(?:turn off |end |exit |leave |stop |disable |switch off )(?:the )?privacy mode|privacy mode off|privacy off", re.I)
PRIVACY_ASK = re.compile(r"is privacy mode on|am i in privacy mode|privacy (?:mode )?status", re.I)
UNDO = re.compile(r"undo(?: (?:that|it|this))?|undo (?:what you (?:just )?did|your last (?:action|change)|the last (?:thing|action|change)(?: you did)?)|"
                  r"take that back|revert (?:that|your last (?:action|change))|put (?:it|that|things) back(?: how it was)?", re.I)
UNDO_EXPLICIT = re.compile(r".*\b(?:you|your)\b.*", re.I)   # "undo what you just did" names Jarvis: always ours
WHAT_DID = re.compile(r"what did you (?:just )?do|what was your last action", re.I)
VOLUME = re.compile(r"(?:set (?:the )?)?volume(?: to)? (\d{1,3})(?:\s*(?:%|percent))?|(?:set|turn) (?:the )?volume (?:to )?(\d{1,3})(?:\s*(?:%|percent))?", re.I)
VOLUME_STEP = re.compile(r"(?:turn (?:the )?volume |volume )(up|down)|(?:make it |turn it )?(louder|quieter|softer)", re.I)
MUTE = re.compile(r"(un)?mute(?: (?:the )?(?:sound|volume|audio|mac|computer))?", re.I)
DARK = re.compile(r"(?:turn (on|off) dark mode|dark mode (on|off)|(?:switch to |use |go )(dark|light) mode)", re.I)


def _j():
    import jarvis
    return jarvis


# --- stop -------------------------------------------------------------------------------------------------
def stopped_at():
    try:
        with open(os.path.join(_j().A['DIR'], STOP_FILE)) as f: return float(f.read().strip() or 0)
    except (OSError, ValueError): return 0.0


def stopped_since(started):
    """True when "stop everything" happened after `started`: a cancelled job must not carry on or restart."""
    return stopped_at() > started


def track_pid(pid):
    if not isinstance(pid, int): return
    j = _j(); pids = [p for p in j._load(PIDS, []) if isinstance(p, int) and _alive(p)]
    j._save(PIDS, pids + [pid])


def _alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False


def stop_local():
    """Python side of stop: remember when, drop pending confirmations and queued routine runs, end Jarvis's own helpers."""
    j = _j(); now = time.time()
    os.makedirs(j.A['DIR'], mode=0o700, exist_ok=True)
    with open(os.path.join(j.A['DIR'], STOP_FILE), 'w') as f: f.write(str(now))
    j._save(j.PENDING, {})
    try:
        from . import timers
        timers.stop_all()   # voice timers waiting to ring
    except Exception as e: j.log_error('stop timers', e)
    queue = os.path.join(j.A['DIR'], 'routine-queue.jsonl')
    if os.path.exists(queue): open(queue, 'w').close()   # queued routine runs are dropped, not delayed
    for pid in j._load(PIDS, []):
        if isinstance(pid, int) and pid != os.getpid() and _alive(pid):
            try: os.killpg(pid, signal.SIGTERM)
            except OSError:
                try: os.kill(pid, signal.SIGTERM)
                except OSError: pass
    j._save(PIDS, [])
    from . import monitor
    monitor.cancel_all()   # watches are ongoing waits too: stopped, not resumed later
    subprocess.run(['/usr/bin/killall', 'say'], capture_output=True)   # a spoken briefing or follow-up stops mid-sentence
    return now


def stop_app(keep_current=True):
    """Ask Atticus.app to stop agents, speech, drawings and the meeting copilot (and the current ask unless keep_current)."""
    app = _j().A.get('APP')
    if app and os.path.exists(app):
        subprocess.run([app, '--jarvis-stop'] + (['keep'] if keep_current else []), capture_output=True, timeout=5)


# --- privacy ----------------------------------------------------------------------------------------------
def privacy_on():
    return bool(_j().A['pref']('jarvisPrivacy', False))


PRIVACY_REPLY = 'Privacy mode is on, so nothing goes to cloud AI and nothing on your screen is captured. Say “privacy mode off” to allow it again.'


def set_privacy(on):
    """Flip privacy mode. Atticus.app applies it (stops the wake word and meeting listening, restores them after)."""
    j = _j()
    print(f"⚙ jarvisPrivacy {'true' if on else 'false'}", flush=True)
    j.A['save_pref']('jarvisPrivacy', bool(on))


# --- reversible system controls ---------------------------------------------------------------------------
def get_volume():
    out = _j().A['osa']('set s to get volume settings\nreturn (output volume of s as text) & "," & (output muted of s as text)', timeout=5)
    try:
        v, m = out.split(','); return int(v), m.strip() == 'true'
    except ValueError: return None


def set_volume(volume=None, muted=None):
    parts = []
    if volume is not None: parts.append(f'set volume output volume {max(0, min(100, int(volume)))}')
    if muted is not None: parts.append(f"set volume {'with' if muted else 'without'} output muted")
    if parts: _j().A['osa']('\n'.join(parts), timeout=5)


def get_dark():
    return _j().A['osa']('tell application "System Events" to tell appearance preferences to return dark mode', timeout=5) == 'true'


def set_dark(on):
    _j().A['osa'](f'tell application "System Events" to tell appearance preferences to set dark mode to {"true" if on else "false"}', timeout=5)


def remember_volume(what):
    before = get_volume()
    if before: undo.record(what, 'volume', {'volume': before[0], 'muted': before[1]})


# --- unsaved work -----------------------------------------------------------------------------------------
def unsaved(app):
    """True when the app reports a document with unsaved changes (scriptable apps, or a window marked edited)."""
    j = _j(); q = j.A['osa_quote'](app)
    out = j.A['osa'](f'if application "{q}" is running then\ntry\ntell application "{q}" to return (modified of every document) as text\nend try\nend if\nreturn ""', timeout=4)
    if 'true' in out: return True
    edited = j.A['osa'](f'tell application "System Events" to if exists process "{q}" then\nset r to ""\nrepeat with w in windows of process "{q}"\n'
                        f'try\nif value of attribute "AXDocumentEdited" of w then set r to "true"\nend try\nend repeat\nreturn r\nend if', timeout=4)
    return edited == 'true'


# --- secrets in logs --------------------------------------------------------------------------------------
SECRETS = set()


def redact(value):
    if not isinstance(value, str) or not SECRETS: return value
    for secret in SECRETS:
        if secret and len(secret) >= 2: value = value.replace(secret, '••••')
    return value


# --- voice ------------------------------------------------------------------------------------------------
def handle(t, live):
    """Phase 5 commands. A reply, or None for everything else."""
    j = _j()
    if STOP.fullmatch(t):
        if live: return None
        stop_local(); stop_app(keep_current=True); j.A['fast'].cmds = []
        return 'Stopped everything, sir: agents, speech and anything waiting for you. Nothing will restart on its own.'

    if PRIVACY_OFF.fullmatch(t):
        if live: return None
        if not privacy_on(): return 'Privacy mode is already off.'
        set_privacy(False); j.A['fast'].cmds = []
        return 'Privacy mode is off. Cloud AI and screen reading are allowed again, and your listening settings are back as they were.'
    if PRIVACY_ON.fullmatch(t):
        if live: return None
        if privacy_on(): return 'Privacy mode is already on.'
        set_privacy(True); j.A['fast'].cmds = []
        return ('Privacy mode is on. I stopped listening for my name, the meeting copilot is off, and nothing goes to cloud AI or captures your screen. '
                'Instant commands still work. Say “privacy mode off”, or use the menu bar, to end it.')
    if PRIVACY_ASK.fullmatch(t):
        return 'Yes, privacy mode is on.' if privacy_on() else 'No, privacy mode is off.'

    if WHAT_DID.fullmatch(t):
        row = undo.last()
        if not row: return 'I haven\'t done anything I can tell you about yet.'
        return f"Last, I did this {j.ago(time.time() - row['t'])}: {row['what']}." + (' Say “undo” to reverse it.' if row['reversible'] else ' That one can\'t be undone.')

    if UNDO.fullmatch(t):
        row = undo.last()
        explicit = bool(UNDO_EXPLICIT.fullmatch(t))
        if not row: return 'There is nothing of mine to undo.' if explicit else None
        if not explicit and time.time() - row['t'] > 600: return None   # a bare "undo" long after: probably meant for the front app
        if live: return None
        j.A['fast'].cmds = []
        return undo.undo(row)

    m = VOLUME.fullmatch(t)
    if m:
        if live: return None
        level = int(m[1] or m[2])
        if level > 100: return None
        remember_volume(f'set the volume to {level}%'); set_volume(level, False); j.A['fast'].cmds = []
        return f'Volume {level}%.'
    m = VOLUME_STEP.fullmatch(t)
    if m:
        if live: return None
        now = get_volume()
        if not now: return None
        up = (m[1] or m[2]).lower() in ('up', 'louder')
        level = max(0, min(100, now[0] + (12 if up else -12)))
        remember_volume(f"turned the volume {'up' if up else 'down'}"); set_volume(level, False); j.A['fast'].cmds = []
        return f'Volume {level}%.'
    m = MUTE.fullmatch(t)
    if m:
        if live: return None
        remember_volume('unmuted the sound' if m[1] else 'muted the sound'); set_volume(muted=not m[1]); j.A['fast'].cmds = []
        return 'Sound on.' if m[1] else 'Muted.'
    m = DARK.fullmatch(t)
    if m:
        if live: return None
        want = (m[1] or m[2] or '').lower() == 'on' or (m[3] or '').lower() == 'dark'
        before = get_dark()
        if before == want: return f"{'Dark' if want else 'Light'} mode is already on."
        set_dark(want); undo.record(f"switched to {'dark' if want else 'light'} mode", 'dark', {'previous': before}); j.A['fast'].cmds = []
        return f"{'Dark' if want else 'Light'} mode on."
    return None


# --- enforcement: wrap Atticus functions ------------------------------------------------------------------
def install(g):
    def guard(name, replacement):
        original = g[name]
        def wrapper(*args, **kw):
            return replacement(original, *args, **kw) if privacy_on() else original(*args, **kw)
        wrapper.__name__, wrapper.__wrapped__ = original.__name__, original
        wrapper.__dict__.update(original.__dict__)
        g[name] = wrapper

    # Privacy: no cloud AI, no screen pictures, no agents or routine runs, dictation stays local.
    guard('start_ai', lambda original, *a, **k: None)
    guard('look', lambda original, *a, **k: [])
    guard('screen_for', lambda original, *a, **k: [])
    guard('routine_pop', lambda original, *a, **k: [])
    guard('dictate_cleanup', lambda original, text: ''.join(g['dictate_fallback'](c) + s for c, s in g['dictate_chunks'](text)).rstrip())
    def no_cloud(original, *a, **k): raise RuntimeError('Privacy mode is on.')
    def no_agent(original, *a, **k): raise OSError('Privacy mode is on.')   # Agents treats OSError as "could not start"
    guard('meeting_call', no_cloud)
    guard('start_claude', no_agent)

    # Hard rule: sending, buying and deleting always ask, even with Safe mode off; with nobody to ask, they don't happen.
    original_verdict = g['gate_verdict']
    def gate_verdict(event, external=False):
        ok, reason = original_verdict(event, external)
        if ok is False: return ok, reason
        if privacy_on(): return False, 'Privacy mode is on. Do nothing; tell the user.'
        inp = event.get('tool_input', {}) if isinstance(event.get('tool_input'), dict) else {}
        cmd = inp.get('command', '')
        q = g['risky'](cmd) if isinstance(cmd, str) and cmd else ''
        if q in HARD_ASK and not g['pref']('safe', True):
            if not os.environ.get('ATTICUS_ASK'): return False, 'Jarvis never sends, buys or deletes without the user\'s OK. Say it was not done.'
            answered = g['ask_user']({'q': q, 'cmd': cmd[:800]}, 60)
            return (True, '') if answered == 'y' else (False, 'The user said no. Do not try another way; say it was not done.')
        return ok, reason
    gate_verdict.__wrapped__ = original_verdict
    g['gate_verdict'] = gate_verdict

    # Secrets (note values) never reach the chat history, the log or saved chats.
    for name in ('remember_turn', 'log_turn', 'update_chats', 'report'):
        original = g[name]
        def scrub(*args, __original=original, **kw):
            args = [redact(a) if isinstance(a, str) else a for a in args]
            kw = {k: redact(v) if isinstance(v, str) else ({kk: redact(vv) for kk, vv in v.items()} if isinstance(v, dict) else v) for k, v in kw.items()}
            return __original(*args, **kw)
        scrub.__wrapped__ = original; scrub.__dict__.update(original.__dict__)
        g[name] = scrub
