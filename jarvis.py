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

A = {}            # atticus.py's globals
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
    A.update(g)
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

    g.update(client=client, ask_route=ask_route, run=run, fast=fast, say=say)
    # Attributes Atticus reads from these functions (run.ok, fast.cmds, ...) keep working on the wrappers.
    for wrapper, original in ((run, original_run), (fast, original_fast)):
        wrapper.__dict__.update(original.__dict__)


__all__ = ['install']
