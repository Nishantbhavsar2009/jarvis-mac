"""Jarvis: Nishant's personal layer on top of Atticus (atticus.py).

Everything Jarvis adds lives here, so upstream Atticus updates merge cleanly. atticus.py calls install(globals())
once at startup (see the "JARVIS:" hook near its end); install() wraps a few Atticus functions in place:

- the name: "Jarvis" in what the user sees or hears, and a calm, witty, slightly formal personality;
- two brains: Claude (Claude Code, Atticus client "claude") and Codex (Pi on the ChatGPT plan, client "pi"):
  * the main brain is Atticus's own `client` setting (Settings, or by voice: "use Codex" / "use Claude");
  * fallback (`jarvisFallback`, on by default): if one brain fails or hits its limit, the request is retried on the other;
  * routing (`jarvisRouting`): "off", "quick-codex" (quick asks on Codex, heavy work on Claude) or "quick-claude";
  * a "⌬ <brain>" line tells the box which brain answered.
"""
import os
import re
import sys

NAME = 'Jarvis'
BRAINS = {'claude': 'Claude', 'pi': 'Codex'}
PERSONA = ('You are Jarvis, the user\'s personal Mac assistant in a small box. Personality: calm, quietly witty, a little formal, '
           'like a capable butler; dry humor at most once per reply, never at the expense of clarity or brevity. '
           'Address the user as "sir" only occasionally.')
# Failures where the other brain may well succeed. Not: cancelled, too_long, offline (both would fail), a failed action.
FALLBACK_WHY = {'plan_limit', 'rate_limited', 'billing', 'unavailable', 'signed_out', 'provider_needed', 'setup_needed',
                'timed_out', 'stopped', 'model_missing', 'outdated', 'server_rejected'}
SWITCH = re.compile(r"(?:(?:hey|ok|okay)\s+)?(?:jarvis\W*\s*)?(?:please\s+)?(?:use|switch to|change to|go to|talk to|swap to)\s+"
                    r"(?:the\s+)?(codex|chat\s?gpt|gpt|open\s?ai|claude|anthropic)(?:\s+(?:brain|model|instead|now|please))*\W*", re.I)
WHICH = re.compile(r"(?:(?:hey\s+)?jarvis\W*\s*)?(?:which|what)\s+(?:brain|model|ai)\s+(?:are\s+you\s+using|is\s+(?:on|active|this))\W*", re.I)

A = {}            # atticus.py's globals (the live dict after install, so test patches show through)
_turn = {'brain': None, 'route': None, 'setup': False, 'hold_setup': False, 'depth': 0}


def other(brain):
    return 'pi' if brain == 'claude' else 'claude'


def main_brain():
    c = A['pref']('client', 'claude')
    return c if c in BRAINS else 'claude'


def turn_brain(route=None):
    """The brain for this ask: routing first (when on), else the main brain from Settings."""
    routing = A['pref']('jarvisRouting', 'off')
    if A['pref']('client', 'claude') not in BRAINS or A['server']():   # Devin or a custom server: Atticus as is
        return None
    if routing in ('quick-codex', 'quick-claude') and route:
        quick = 'pi' if routing == 'quick-codex' else 'claude'
        # Teach-me/drawing and anything heavy (agents included) go to the other brain; only Claude can draw or start agents.
        return quick if route == 'easy' else other(quick)
    return main_brain()


def install(g):
    global A
    A = g
    original_client, original_run, original_route, original_fast, original_say = g['client'], g['run'], g['ask_route'], g['fast'], g['say']

    # --- personality and name -------------------------------------------------------------
    for key, value in list(g.items()):
        if key.isupper() and isinstance(value, str) and value.startswith('You are Atticus'):
            g[key] = value.replace('You are Atticus, a Mac helper in a small box.', PERSONA, 1).replace('Atticus', NAME)

    def say(tag, text):
        if tag == '!' and text == 'setup' and _turn['hold_setup']:
            _turn['setup'] = True   # a failing first brain must not open Setup while the other brain can still answer
            return
        if isinstance(text, str) and tag in ('✓', '…', '!', '▸', '♬', '·', 'i'):
            text = text.replace('Atticus', NAME)
        return original_say(tag, text)

    # --- brains ----------------------------------------------------------------------------
    def client():
        return _turn['brain'] or original_client()

    def ask_route(task):
        route = original_route(task)
        _turn['route'] = route
        _turn['brain'] = turn_brain(route)   # decided before Atticus picks a model and warms a worker
        return route

    def run(task, p=None, shots=(), **kw):
        if kw.get('walkthrough') or kw.get('routing_retry') or _turn['depth']:   # Atticus's own follow-up steps stay on the brain that started
            return original_run(task, p, shots, **kw)
        _turn['depth'] += 1
        try:
            return brain_run(task, p, shots, **kw)
        finally:
            _turn['depth'] -= 1

    def brain_run(task, p, shots, **kw):
        brain = _turn['brain'] = _turn['brain'] or turn_brain(_turn['route'])
        if not brain:
            return original_run(task, p, shots, **kw)
        if brain != 'claude' and p is not None:
            g['stop_claude'](p); p = None   # the key-down Claude worker is not needed for Codex
        fallback = bool(A['pref']('jarvisFallback', True))
        _turn['hold_setup'], _turn['setup'] = fallback, False
        try:
            result = original_run(task, p, shots, **kw)
        finally:
            _turn['hold_setup'] = False
        r = g['run']   # Atticus keeps per-attempt state on its run function's attributes
        why = getattr(r, 'why', '') or ''
        failed = not getattr(r, 'ok', False) and not isinstance(getattr(r, 'handoff', None), dict) and why in FALLBACK_WHY
        if fallback and failed:
            first, second = BRAINS[brain], BRAINS[other(brain)]
            reason = 'hit its usage limit' if why in ('plan_limit', 'rate_limited', 'billing') else "couldn't answer"
            original_say('▸', f'{first} {reason}. Asking {second}')
            ran, observed = list(getattr(r, 'ran', []) or []), list(getattr(r, 'observed', []) or [])
            retry = task + f'\nThe {first} brain failed ({why}); continue the same request.' + g['continuation_context'](ran, observed)
            _turn['brain'] = other(brain)
            result = original_run(retry, None, shots, **kw)
            r.ran = ran + list(getattr(r, 'ran', []) or [])
            note = f'{second} · {first} {reason}' if getattr(r, 'ok', False) else f'{first} and {second} both unavailable'
        else:
            note = BRAINS[_turn['brain']]
        if _turn['setup'] and not getattr(r, 'ok', False):
            original_say('!', 'setup')   # both brains failed (or no fallback): Setup can help now
        original_say('⌬', note)
        return result

    # --- voice: "use Codex" / "use Claude" / "which brain are you using?" -----------------------
    def fast(text):
        t = ' '.join(str(text or '').split())
        mine = personal(t)
        if mine is not None:
            return mine
        m = SWITCH.fullmatch(t)
        if m or WHICH.fullmatch(t):
            if os.environ.get('ATTICUS_LIVE') == '1': return None   # mid-speech: the words may still change
            g['fast'].cmds = []; g['fast'].shortcut = g['fast'].failed = None
            if not m:
                return f'{BRAINS[main_brain()]} is my main brain at the moment' + (', with the other standing by.' if A['pref']('jarvisFallback', True) else '.')
            brain = 'claude' if m[1].lower() in ('claude', 'anthropic') else 'pi'
            print(f'⚙ client {brain}', flush=True)   # Atticus.app saves it, like the Settings switch
            A['save_pref']('client', brain)          # and this process sees it at once
            return f'Very well. {BRAINS[brain]} is now my main brain' + (f', with {BRAINS[other(brain)]} as backup.' if A['pref']('jarvisFallback', True) else '.')
        return original_fast(text)
    fast.__dict__.update(original_fast.__dict__)
    fast.__wrapped__ = original_fast   # modes run their steps through Atticus's own instant commands

    g.update(client=client, ask_route=ask_route, run=run, fast=fast, say=say)
    # Attributes Atticus reads from these functions (run.ok, fast.cmds, ...) keep working on the wrappers.
    for wrapper, original in ((run, original_run), (fast, original_fast)):
        wrapper.__dict__.update(original.__dict__)



# --- Phase 2: personal notes, "add X to my tasks", ready-made modes --------------------------------
# All instant (no AI) and local. Each returns a reply, or None to let Atticus handle the words as usual.
WAKE = re.compile(r"^(?:(?:hey|ok|okay)\s+)?jarvis\b[\s,.!:;-]*", re.I)
POLITE = re.compile(r"^(?:please|can you|could you|would you)\s+|[\s,]*(?:please|thanks|thank you)?[.!?]*$", re.I)
MY = r"(?:my|our)\s+"
NOTE_SET = re.compile(r"(?:remember|note|save|store|keep in mind)(?:\s+that)?\s+" + MY + r"(.+?)\s+(?:is|are|=)\s+(.+)", re.I)
NOTE_GET = re.compile(r"(?:what(?:'s|\s+is|\s+are|'re|\s+was|\s+were)|tell me|remind me(?:\s+of)?|do you (?:know|remember))\s+" + MY + r"(.+?)\??", re.I)
NOTE_FORGET = re.compile(r"(?:forget|delete|remove)\s+" + MY + r"(.+?)(?:\s+note)?", re.I)
NOTE_LIST = re.compile(r"(?:list|show|read)(?: me)?\s+my\s+notes|what notes do you have|what(?:'s| is) in my notes", re.I)
TASK = re.compile(r"(?:add|put)\s+(.+?)\s+(?:to|on|in(?:to)?)\s+my\s+(?:tasks?|task list|to-?dos?|to-?do list|reminders?|reminder list)"
                  r"|(?:add|new|create)\s+(?:a\s+)?task(?:\s+to)?[:,]?\s+(.+)", re.I)
MODE = re.compile(r"(?:(?:start|begin|enter|activate|turn on|go into|switch to|time for)\s+)?(?:the\s+)?(.+?\s+mode)(?:\s+(?:on|now))?", re.I)
DEFAULT_MODES = {
    'study mode': ['close WhatsApp', 'close Telegram', 'close Messages', 'close Arc', 'open Yab', 'open Things', 'play Deep Focus'],
    'break mode': ['pause music', 'open YouTube'],
}


def _path(name):
    return os.path.join(A['DIR'], name)


def _load(name, default):
    import json
    try:
        with open(_path(name)) as f: data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(name, data):
    os.makedirs(A['DIR'], mode=0o700, exist_ok=True)
    A['private_json'](_path(name), data)   # 0600: only this user can read it


def _key(words):
    words = re.sub(r"^(?:the|a|an)\s+", '', words.strip().lower())
    return ' '.join(re.sub(r"[^\w\s'-]", ' ', words).split())


def notes():
    return _load('jarvis-notes.json', {})


def find_note(key):
    found = notes()
    if key in found: return key
    words = set(key.split())
    close = [k for k in found if words and (words <= set(k.split()) or set(k.split()) <= words)]
    return close[0] if len(close) == 1 else None


def modes():
    if not os.path.exists(_path('jarvis-modes.json')):
        _save('jarvis-modes.json', DEFAULT_MODES)   # written once, so it can be edited by hand
        return dict(DEFAULT_MODES)
    return {_key(k): v for k, v in _load('jarvis-modes.json', {}).items() if isinstance(v, list)}


def pause_music():
    out = A['osa']('set r to ""\nrepeat with a in {"Spotify", "Music"}\nif application a is running then\n'
                   'tell application a to if player state is playing then\npause\nset r to r & a\nend if\nend if\nend repeat\nreturn r')
    return 'Paused the music.' if out else 'Nothing was playing.'


def run_mode(name, steps):
    said, cmds = [], []
    for step in steps:
        step = str(step).strip()
        if not step: continue
        if re.fullmatch(r"(?:pause|stop) (?:the )?music", step, re.I):
            said.append(pause_music()); continue
        reply = A['fast'].__wrapped__(step) if hasattr(A['fast'], '__wrapped__') else None
        cmds += list(getattr(A['fast'], 'cmds', []) or [])
        said.append(reply or f'Couldn\'t {step[0].lower() + step[1:]} instantly.')
    A['fast'].cmds = cmds
    return f'{name[0].upper() + name[1:]} on. ' + ' '.join(s if s.endswith(('.', '!', '?')) else s + '.' for s in said)


def personal(text):
    """Phase 2 commands, before Atticus's own fast path."""
    t = POLITE.sub('', WAKE.sub('', text)).strip()
    if not t: return None
    live = os.environ.get('ATTICUS_LIVE') == '1'   # mid-speech: the words may still change, so never act yet

    m = NOTE_SET.fullmatch(t)
    if m and not re.match(r"how to\b", m[1], re.I):
        if live: return None
        key, value = _key(m[1]), m[2].strip().rstrip('.')
        if not key or not value: return None
        saved = notes(); saved[key] = value; _save('jarvis-notes.json', saved)
        A['fast'].cmds = []
        return f'Noted. Your {key} is {value}.'
    m = NOTE_GET.fullmatch(t)
    if m:
        key = find_note(_key(m[1]))
        if key is None: return None   # not a note: Atticus answers ("what's my IP address?")
        A['fast'].cmds = []
        return f'Your {key} is {notes()[key]}.'
    m = NOTE_FORGET.fullmatch(t)
    if m:
        key = find_note(_key(m[1]))
        if key is None: return None
        if live: return None
        saved = notes(); saved.pop(key, None); _save('jarvis-notes.json', saved)
        A['fast'].cmds = []
        return f'Forgotten: your {key}.'
    if NOTE_LIST.fullmatch(t):
        saved = notes()
        A['fast'].cmds = []
        if not saved: return 'You have no notes yet. Say, for example, "remember my locker code is 4412".'
        return 'Your notes: ' + '; '.join(f'{k}: {v}' for k, v in sorted(saved.items())) + '.'

    m = TASK.fullmatch(t)
    if m:
        item = (m[1] or m[2] or '').strip().strip('"\'').rstrip('.')
        if not item: return None
        if live: return None
        script = 'on run argv\ntell application "Reminders" to make new reminder with properties {name:item 1 of argv}\nreturn "ok"\nend run'
        if A['osa'](script, item) != 'ok':
            return 'I couldn\'t reach Reminders. Allow Jarvis to control Reminders in System Settings → Privacy & Security → Automation.'
        A['fast'].cmds = [A['shlex'].join(['osascript', '-e', script, item])]
        return f'Added “{item}” to your tasks.'

    m = MODE.fullmatch(t)
    if m:
        name = _key(m[1]); found = modes()
        if name in found:
            if live: return None
            return run_mode(name, found[name])
    return None

__all__ = ['install']
