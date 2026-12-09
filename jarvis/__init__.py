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
LISTED = 'Jarvis (listed as At\u2060ticus)'   # the word joiner keeps the real app name through the name swap in say()
BRAINS = {'claude': 'Claude', 'pi': 'Codex'}
PERSONA = ('You are Jarvis, the user\'s personal Mac assistant in a small box. Personality: calm, quietly witty, a little formal, '
           'like a capable butler; dry humor at most once per reply, never at the expense of clarity or brevity. '
           'Address the user as "sir" only occasionally.')
# Failures where the other brain may well succeed. Not: cancelled, too_long, offline (both would fail), a failed action.
FALLBACK_WHY = {'plan_limit', 'rate_limited', 'billing', 'unavailable', 'signed_out', 'provider_needed', 'setup_needed',
                'timed_out', 'stopped', 'model_missing', 'outdated', 'server_rejected'}
SWITCH = re.compile(r"(?:(?:hey|ok|okay)\s+)?(?:jarvis\W*\s*)?(?:please\s+)?(?:use|switch to|change to|go to|talk to|swap to)\s+"
                    r"(?:the\s+)?(codex|chat\s?gpt|gpt|open\s?ai|claude|anthropic)(?:\s+(?:brain|model|instead|now|please))*\W*", re.I)
ROUTE_MODE = re.compile(r"(?:(?:hey\s+)?jarvis\W*\s*)?(?:always use (?:the\s+)?(codex|chat\s?gpt|claude|anthropic)(?:\s+(?:for everything|brain))?|"
                        r"(?:choose|pick|decide)(?: the brain)?(?: for yourself| yourself| automatically)|(?:use |turn on |switch to )?(?:automatic|auto) (?:routing|brain|mode for brains))\W*", re.I)
WHICH = re.compile(r"(?:(?:hey\s+)?jarvis\W*\s*)?(?:which|what)\s+(?:brain|model|ai)\s+(?:are\s+you\s+using|is\s+(?:on|active|this))\W*", re.I)

A = {}            # atticus.py's globals (the live dict after install, so test patches show through)
_turn = {'brain': None, 'route': None, 'setup': False, 'hold_setup': False, 'depth': 0, 'reason': '', 'extra': '', 'speed': ''}
# Phase 7.5: speed. Per ask: "answer quickly" / "think deeply about this". Whole mode by voice: Atticus's own Intelligence
# setting (fast = cheapest, balanced, deep = capable); "local only mode" blocks every cloud AI request.
QUICKLY = re.compile(r"\b(?:quickly|briefly)\b|\b(?:answer|reply|tell me) fast\b|\bquick answer\b|\bin (?:a|one) (?:word|sentence)\b", re.I)
DEEPLY = re.compile(r"\bthink (?:deeply|hard|carefully)\b|\btake your time\b|\bin depth\b|\bthorough(?:ly)?\b|\bstep by step\b", re.I)
SPEED_MODE = re.compile(r"(?:(?:switch to|use|turn on|go to|enable)\s+)?(fast|quick|balanced|deep thinking|deep|smart(?:est)?)\s+mode(?:\s+on)?", re.I)
LOCAL_ONLY = re.compile(r"(?:(?:switch to|use|turn on|go|enable)\s+)?local(?:[ -]only)?\s+mode(?:\s+(on|off))?|(?:turn off|disable|leave|exit)\s+local(?:[ -]only)?\s+mode", re.I)


def other(brain):
    return 'pi' if brain == 'claude' else 'claude'


def main_brain():
    c = A['pref']('client', 'claude')
    return c if c in BRAINS else 'claude'


def turn_brain(route=None, task=''):
    """The brain for this ask. Automatic (default): jarvis/routing.py decides locally; else the user's fixed rule."""
    routing = A['pref']('jarvisRouting', 'auto')
    _turn['reason'] = ''
    if A['pref']('client', 'claude') not in BRAINS or A['server']():   # Devin or a custom server: Atticus as is
        return None
    if routing == 'auto':
        from . import routing as auto
        brain, _turn['reason'] = auto.choose(route, task, main_brain())
        return brain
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
        _turn['speed'] = 'deep' if DEEPLY.search(task or '') else 'fast' if QUICKLY.search(task or '') else ''
        _turn['route'] = route
        _turn['brain'] = turn_brain(route, task)   # decided before Atticus picks a model and warms a worker
        return route

    def run(task, p=None, shots=(), **kw):
        from . import safety
        if A['pref']('jarvisLocalOnly', False) and not safety.privacy_on():   # Local only: answers that need cloud AI say so
            r = g['run']; r.ok, r.why, r.ran, r.cmds, r.handoff, r.handoffs = False, 'paused', [], [], None, []
            if p is not None: g['stop_claude'](p)
            original_say('⌬', 'Local only')
            return 'Local-only mode is on, so I only answer what I can work out on this Mac. Say “local only mode off” to use Claude or Codex again.', 0, []
        if safety.privacy_on():   # enforced here, not by a prompt: no request leaves the Mac
            r = g['run']; r.ok, r.why, r.ran, r.cmds, r.handoff, r.handoffs = False, 'paused', [], [], None, []
            if p is not None: g['stop_claude'](p)
            original_say('⌬', 'Privacy mode')
            return safety.PRIVACY_REPLY, 0, []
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
        from . import safety
        started = time.time()
        fallback = bool(A['pref']('jarvisFallback', True))
        _turn['hold_setup'], _turn['setup'] = fallback, False
        from . import routing as auto, perf
        perf.pi_reset()
        if _turn.get('extra'):   # "analyze it in depth": the brain gets Jarvis's local measurements as data
            task, _turn['extra'] = task + '\n' + _turn['extra'], ''
        try:
            result = original_run(task, p, shots, **kw)
        finally:
            _turn['hold_setup'] = False
        r = g['run']   # Atticus keeps per-attempt state on its run function's attributes
        why = getattr(r, 'why', '') or ''
        auto.record(brain, getattr(r, 'ok', False), why, time.time() - started)
        failed = not getattr(r, 'ok', False) and not isinstance(getattr(r, 'handoff', None), dict) and why in FALLBACK_WHY
        acted = list(getattr(r, 'ran', []) or [])
        if fallback and failed and (acted or safety.stopped_since(started)):
            # The first brain already ran commands: retrying elsewhere could do them twice (a second message, a second purchase).
            if acted: original_say('▸', f'{BRAINS[brain]} stopped partway, after acting. Not retrying on {BRAINS[other(brain)]}, to avoid doing anything twice')
            fallback = False
        if fallback and failed and auto.resting(other(brain)) > 0:   # the other brain is resting too: don't spend time on a sure failure
            original_say('▸', f'{BRAINS[other(brain)]} is resting after recent failures, so I didn\'t retry there')
            fallback = False
        if fallback and failed:
            first, second = BRAINS[brain], BRAINS[other(brain)]
            reason = 'hit its usage limit' if why in ('plan_limit', 'rate_limited', 'billing') else "couldn't answer"
            original_say('▸', f'{first} {reason}. Asking {second}')
            ran, observed = list(getattr(r, 'ran', []) or []), list(getattr(r, 'observed', []) or [])
            retry = task + f'\nThe {first} brain failed ({why}); continue the same request.' + g['continuation_context'](ran, observed)
            _turn['brain'] = other(brain)
            perf.pi_reset()
            second_started = time.time()
            result = original_run(retry, None, shots, **kw)
            auto.record(other(brain), getattr(r, 'ok', False), getattr(r, 'why', '') or '', time.time() - second_started)
            r.ran = ran + list(getattr(r, 'ran', []) or [])
            note = f'{second} · {first} {reason}' if getattr(r, 'ok', False) else f'{first} and {second} both unavailable'
        else:
            note = BRAINS[_turn['brain']] + (f" · {_turn['reason']}" if _turn.get('reason') else '')
        if getattr(r, 'ok', False): auto.remember_answer(_turn['brain'])   # follow-ups stay with this brain (context carries over either way)
        if _turn['setup'] and not getattr(r, 'ok', False):
            original_say('!', 'setup')   # both brains failed (or no fallback): Setup can help now
        original_say('⌬', note)
        return result

    # --- voice: "use Codex" / "use Claude" / "which brain are you using?" -----------------------
    def fast(text):
        t = ' '.join(str(text or '').split())
        from . import perf, knowledge
        attached = _turn.get('extra')
        try:
            mine = personal(t)
        except Exception as e:   # a Jarvis bug must never break Atticus: log it privately and carry on as plain Atticus
            log_error('personal', e)
            return original_fast(text)
        if mine is not None:
            perf.answered.set()
            return mine
        if _turn.get('extra') != attached: return None   # data was just attached for an AI brain ("yes" to consent): no instant reply
        if knowledge.capturing(): return None   # brainstorming: half-heard words must never act through Atticus's commands
        m = SPEED_MODE.fullmatch(t)
        if m and not os.environ.get('ATTICUS_LIVE') == '1':
            word = m[1].lower()
            mode = 'cheapest' if word in ('fast', 'quick') else 'balanced' if word == 'balanced' else 'capable'
            from . import undo
            undo.record(f'switched to {word} mode', 'pref', {'key': 'routing', 'previous': A['routing_mode']()})
            print(f'⚙ routing {mode}', flush=True); A['save_pref']('routing', mode)
            g['fast'].cmds = []; g['fast'].shortcut = g['fast'].failed = None
            return {'cheapest': 'Fast mode: quick, light models for everything.', 'balanced': 'Balanced mode: light models for quick asks, stronger ones for real work.',
                    'capable': 'Deep thinking mode: the strongest model for every ask. Slower, and it uses more of your plan.'}[mode]
        m = LOCAL_ONLY.fullmatch(t)
        if m and not os.environ.get('ATTICUS_LIVE') == '1':
            on = not (m[1] and m[1].lower() == 'off' or re.match(r"(?:turn off|disable|leave|exit)", t, re.I))
            print(f"⚙ jarvisLocalOnly {'true' if on else 'false'}", flush=True); A['save_pref']('jarvisLocalOnly', on)
            g['fast'].cmds = []; g['fast'].shortcut = g['fast'].failed = None
            return ('Local-only mode is on: instant commands, notes, diagnostics and everything on this Mac still work; nothing goes to cloud AI.' if on
                    else 'Local-only mode is off. Claude and Codex are available again.')
        m = ROUTE_MODE.fullmatch(t)
        if m:
            if os.environ.get('ATTICUS_LIVE') == '1': return None
            g['fast'].cmds = []; g['fast'].shortcut = g['fast'].failed = None
            from . import undo
            undo.record('changed how I choose a brain', 'pref', {'key': 'jarvisRouting', 'previous': A['pref']('jarvisRouting', 'auto')})
            if m[1]:   # "always use Codex"
                brain = 'claude' if m[1].lower() in ('claude', 'anthropic') else 'pi'
                for key, value in (('jarvisRouting', 'off'), ('client', brain)):
                    print(f'⚙ {key} {value}', flush=True); A['save_pref'](key, value)
                return f'Very well. I\'ll use {BRAINS[brain]} for everything' + (', and the other only if it fails.' if A['pref']('jarvisFallback', True) else '.')
            print('⚙ jarvisRouting auto', flush=True); A['save_pref']('jarvisRouting', 'auto')
            return f'Very well. I\'ll choose the brain for each ask myself, preferring {BRAINS[main_brain()]}.'
        m = SWITCH.fullmatch(t)
        if m or WHICH.fullmatch(t):
            if os.environ.get('ATTICUS_LIVE') == '1': return None   # mid-speech: the words may still change
            g['fast'].cmds = []; g['fast'].shortcut = g['fast'].failed = None
            if not m:
                from . import routing as auto
                mode = A['pref']('jarvisRouting', 'auto')
                said = (f"I choose automatically for each ask, preferring {BRAINS[main_brain()]}; instant commands use no AI at all." if mode == 'auto' else
                        f'{BRAINS[main_brain()]} is my main brain at the moment' + (', with the other standing by.' if A['pref']('jarvisFallback', True) else '.'))
                rest = auto.status_line()
                return said + (f' {rest[0].upper() + rest[1:]}.' if rest else '')
            brain = 'claude' if m[1].lower() in ('claude', 'anthropic') else 'pi'
            from . import undo
            undo.record(f'switched my main brain to {BRAINS[brain]}', 'brain', {'previous': main_brain()})
            print(f'⚙ client {brain}', flush=True)   # Atticus.app saves it, like the Settings switch
            A['save_pref']('client', brain)          # and this process sees it at once
            return f'Very well. {BRAINS[brain]} is now my main brain' + (f', with {BRAINS[other(brain)]} as backup.' if A['pref']('jarvisFallback', True) else '.')
        reply = original_fast(text)
        if reply is not None and os.environ.get('ATTICUS_LIVE') != '1': perf.answered.set()   # Atticus's own instant answer
        return reply
    fast.__dict__.update(original_fast.__dict__)
    fast.__wrapped__ = original_fast   # modes run their steps through Atticus's own instant commands

    original_model = g['ask_model']
    def ask_model(route='work'):   # "answer quickly" → the light model; "think deeply" → the strongest
        if _turn.get('speed') == 'fast': return 'haiku'
        if _turn.get('speed') == 'deep': return 'opus'
        return original_model(route)
    ask_model.__wrapped__ = original_model
    g.update(client=client, ask_route=ask_route, run=run, fast=fast, say=say, ask_model=ask_model)
    from . import perf, safety, voice
    perf.install(g)     # Claude starts in an empty folder; instant answers don't wait for the screen read
    voice.install(g)    # dictation cleanup stays local unless jarvisAIDictation is on
    safety.install(g)   # privacy and hard rules wrap everything else
    if not os.environ.get('ATTICUS_DIR'):   # Phase 15: the hourly proactive timer matches its switch (one stat)
        from . import proactive
        try: proactive.ensure()
        except Exception as e: log_error('proactive ensure', e)
    if sys.argv[1:] == ['--jarvis-stop']:   # Atticus.app's stop shortcut: the Python side of "stop everything"
        safety.stop_local(); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-trigger'] and len(sys.argv) in (3, 4):   # Atticus.app: an app came forward, or the Mac unlocked
        from . import reminders, proactive
        if sys.argv[2] == 'unlock':
            try: proactive.on_unlock()
            except Exception as e: log_error('proactive unlock', e)
        reminders.fire_event(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else ''); sys.exit(0)
    if sys.argv[1:] == ['--jarvis-proactive']:   # launchd, hourly: Phase 15 checks (local rules, no AI)
        from . import proactive
        proactive.tick(); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-clip']:   # Atticus.app: newly copied text on stdin (Phase 12)
        from . import clipboard
        clipboard.main_capture(); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-watch'] and len(sys.argv) == 3:   # launchd: a watched path changed
        from . import monitor
        monitor.fire(sys.argv[2]); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-wait-pid'] and len(sys.argv) == 4:   # waits on the kernel's exit event for one process
        from . import monitor
        monitor.wait_pid(int(sys.argv[2]), sys.argv[3]); sys.exit(0)
    if sys.argv[1:] == ['--jarvis-battery-event']:   # Atticus.app saw a macOS power-source change
        from . import system
        system.battery_event(); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-coding-done'] and len(sys.argv) == 3:   # a coding agent's job finished
        from . import coding
        coding.finished(sys.argv[2]); sys.exit(0)
    if sys.argv[1:] in (['--jarvis-home-login'], ['--jarvis-home-refresh']):   # Control4: login in Terminal (password hidden) / re-read the home
        from . import home
        if sys.argv[1] == '--jarvis-home-login': sys.exit(home.login_cli())
        try: print(home.summary(home.discover())); sys.exit(0)
        except home.HomeError as e: print(e); sys.exit(1)
    if sys.argv[1:2] == ['--jarvis-timer'] and len(sys.argv) == 3:   # a voice timer's sleep ended
        from . import timers
        timers.ring(sys.argv[2]); sys.exit(0)
    if sys.argv[1:2] == ['--jarvis-fire'] and len(sys.argv) == 3:   # a Jarvis job's launchd timer
        fire(sys.argv[2]); sys.exit(0)
    # Attributes Atticus reads from these functions (run.ok, fast.cmds, ...) keep working on the wrappers.
    for wrapper, original in ((run, original_run), (fast, original_fast)):
        wrapper.__dict__.update(original.__dict__)



# --- Phase 2: personal notes, "add X to my tasks", ready-made modes --------------------------------
# All instant (no AI) and local. Each returns a reply, or None to let Atticus handle the words as usual.
WAKE = re.compile(r"^(?:(?:hey|ok|okay)\s+)?jarvis\b[\s,.!:;-]*", re.I)
LEAD = re.compile(r"^(?:(?:i mean|just|so|and|also|well|okay so|ok so|um+|uh+|er+|actually|then|now|right)\b[\s,]*)+|"
                  r"^(?:(?:can|could|would) you (?:please )?)?tell me(?=\s+(?:what|how|which|who|where)\b)\s*", re.I)   # never yes/no/hi
POLITE = re.compile(r"^(?:please|can you|could you|would you)\s+|[\s,]*(?:please|thanks|thank you)?[.!?]*$", re.I)
MY = r"(?:(?:my|our)\s+|(?=[\w-]+'s\s))"   # "my locker code", or someone's: "mom's number"
NOTE_SET = re.compile(r"(?:remember|note|save|store|keep in mind)(?:\s+that)?\s+" + MY + r"(.+?)\s+(?:is|are|=)\s+(.+)", re.I)
NOTE_GET = re.compile(r"(?:what(?:'s|\s+is|\s+are|'re|\s+was|\s+were)|tell me|remind me(?:\s+of)?|do you (?:know|remember))\s+" + MY + r"(.+?)\??", re.I)
NOTE_FORGET = re.compile(r"(?:forget|delete|remove)\s+" + MY + r"(.+?)(?:\s+note)?", re.I)
NOTE_LIST = re.compile(r"(?:list|show|read)(?: me)?\s+my\s+notes|what notes do you have|what(?:'s| is) in my notes", re.I)
TASK = re.compile(r"(?:add|put)\s+(.+?)\s+(?:to|on|in(?:to)?)\s+my\s+(?:tasks?|task list|to-?dos?|to-?do list|reminders?|reminder list)"
                  r"|(?:add|new|create)\s+(?:a\s+)?task(?:\s+to)?[:,]?\s+(.+)", re.I)
THINGS_ADD = re.compile(r"(?:add|put|create)\s+(.+?)\s+(?:to|in|into)\s+(?:my\s+)?(?:(.+?)\s+(?:project|area|list)\s+(?:in|on)\s+)?things(?:\s*3)?"
                        r"(?:\s+(?:for\s+)?(today|tomorrow|this evening|tonight|someday|anytime|next week))?", re.I)
WEEKDAYS_FULL = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
MODE = re.compile(r"(?:(?:start|begin|enter|activate|turn on|go into|switch to|time for)\s+)?(?:the\s+)?(.+?\s+mode)(?:\s+(?:on|now))?", re.I)
DEFAULT_MODES = {
    'study mode': ['close WhatsApp', 'close Telegram', 'close Messages', 'close Arc', 'open Yab', 'open Things', 'play Deep Focus'],
    'break mode': ['pause music', 'open YouTube'],
}


def _path(name):
    return os.path.join(A['DIR'], name)


def log_error(where, error):
    """Private, bounded error log (jarvis-errors.log, last ~200 lines) so failures are visible without breaking anything."""
    import traceback
    try:
        path = _path('jarvis-errors.log')
        lines = (open(path).read().splitlines() if os.path.exists(path) else [])[-200:]
        lines.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {where}: {type(error).__name__}: {error} | {traceback.format_exc(limit=3).splitlines()[-2:]}")
        with open(path, 'w') as f: f.write('\n'.join(lines) + '\n')
        os.chmod(path, 0o600)
    except OSError:
        pass


def _load(name, default):
    import json
    try:
        with open(_path(name)) as f: data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except ValueError:   # damaged file: keep a copy for recovery before anything overwrites it, then carry on with the default
        try:
            broken = _path(name) + '.corrupt'
            if not os.path.exists(broken): os.replace(_path(name), broken)
        except OSError:
            pass
        return default
    except OSError:
        return default


def _save(name, data):
    os.makedirs(A['DIR'], mode=0o700, exist_ok=True)
    A['private_json'](_path(name), data)   # 0600: only this user can read it


def _key(words):
    words = re.sub(r"^(?:the|a|an)\s+", '', words.strip().lower())
    return ' '.join(re.sub(r"[^\w\s'-]", ' ', words).split())


def note_index():
    """{key: {'t': saved at}}. Values live in the macOS Keychain (service "Jarvis Notes"); old plaintext values move there once."""
    from . import keychain
    index = _load('jarvis-notes.json', {})
    if any(isinstance(v, str) for v in index.values()):
        moved = {}
        for k, v in index.items():
            if isinstance(v, str):
                if not keychain.set(k, v): return {k: v for k, v in index.items()}   # Keychain unavailable: keep them where they are
                moved[k] = {'t': time.time()}
            else: moved[k] = v
        _save('jarvis-notes.json', moved); index = moved
    return {k: v for k, v in index.items() if isinstance(v, dict)}


def notes():
    """{key: value}, read from the Keychain."""
    from . import keychain
    out = {}
    for k in note_index():
        value = keychain.get(k)
        if value is not None: out[k] = value
    return out


def note_store(key, value):
    from . import keychain
    if not keychain.set(key, value): return False
    index = note_index(); index[key] = {'t': time.time()}; _save('jarvis-notes.json', index)
    return True


def note_drop(key):
    from . import keychain
    keychain.delete(key)
    index = note_index(); index.pop(key, None); _save('jarvis-notes.json', index)


def find_note(key):
    found = note_index()
    if key in found: return key
    words = set(key.split())
    close = [k for k in found if words and (words <= set(k.split()) or set(k.split()) <= words)]
    return close[0] if len(close) == 1 else None


def modes():
    if not os.path.exists(_path('jarvis-modes.json')):
        _save('jarvis-modes.json', DEFAULT_MODES)   # written once, so it can be edited by hand
        return dict(DEFAULT_MODES)
    return {_key(k): (v if isinstance(v, list) else v.get('steps', [])) for k, v in _load('jarvis-modes.json', {}).items() if isinstance(v, (list, dict))}


def pause_music():
    out = A['osa']('set r to ""\nrepeat with a in {"Spotify", "Music"}\nif application a is running then\n'
                   'tell application a to if player state is playing then\npause\nset r to r & a\nend if\nend if\nend repeat\nreturn r')
    return 'Paused the music.' if out else 'Nothing was playing.'


def run_mode(name, steps):
    """Phase 10: modes run through the workspace engine (hides chat apps, remembers what to put back on exit)."""
    from . import workspace, undo
    said, state = workspace.run_steps(name, steps)
    _save(workspace.ACTIVE, {'name': name, 'started': time.time(), **state})
    undo.record(f'entered {name}', 'mode_exit', {'name': name})
    return f'{name[0].upper() + name[1:]} on. ' + workspace.sentence(said)


def run_mode_phase2(name, steps):   # the Phase 2 runner, kept for reference; no longer called
    from . import safety, undo
    said, cmds, closed, music, started = [], [], [], False, time.time()
    for step in steps:
        step = str(step).strip()
        if not step: continue
        if safety.stopped_since(started):   # "stop everything" mid-mode: the rest never runs
            said.append('Stopped before the rest'); break
        if re.fullmatch(r"(?:pause|stop) (?:the )?music", step, re.I):
            said.append(pause_music()); continue
        quit_ = re.fullmatch(r"(?:close|quit) (.+)", step, re.I)
        if quit_ and safety.unsaved(quit_[1]):
            said.append(f'Left {quit_[1]} open: it has unsaved changes'); continue
        reply = A['fast'].__wrapped__(step) if hasattr(A['fast'], '__wrapped__') else None
        cmds += list(getattr(A['fast'], 'cmds', []) or [])
        if quit_ and reply and reply.startswith('Closed '): closed.append(reply[7:].rstrip('.'))
        music = music or bool(reply and re.match(r"play", step, re.I))
        said.append(reply or f'Couldn\'t {step[0].lower() + step[1:]} instantly.')
    A['fast'].cmds = cmds
    if closed or music:
        undo.record(f'ran {name}' + (f", closing {', '.join(closed)}" if closed else ''), 'apps_closed', {'apps': closed, 'music': music})
    return f'{name[0].upper() + name[1:]} on. ' + ' '.join(s if s.endswith(('.', '!', '?')) else s + '.' for s in said)


def personal(text):
    """Phase 2 commands, before Atticus's own fast path."""
    t = POLITE.sub('', WAKE.sub('', text)).strip()
    lead, previous = t, None   # "I mean, just give me…", "and tell me what's…": fillers never send a local command to the AI
    while lead != previous: previous, lead = lead, LEAD.sub('', lead).strip()
    if lead: t = lead[0].upper() + lead[1:] if t[:1].isupper() else lead
    if not t: return None
    live = os.environ.get('ATTICUS_LIVE') == '1'   # mid-speech: the words may still change, so never act yet
    from . import safety, knowledge
    done = safety.handle(t, live)
    if done is not None: return done
    if not knowledge.capturing():   # an open scratchpad owns everything said
        from . import focus, habits, recap, study, expenses
        for daily in (study.handle, focus.handle, expenses.handle, habits.handle, recap.handle):   # flashcard quiz (answers first), focus timer, spending, habits, recap
            done = daily(t, live)
            if done is not None: return done
    attached = _turn.get('extra')
    done = knowledge.handle(t, live)   # Phase 8: scratchpad (first: it owns everything said while open), capture, search
    if done is not None or knowledge.capturing() or _turn.get('extra') != attached: return done   # new data attached: an AI brain answers
    from . import comms
    done = comms.handle(t, live)       # Phase 11: email and WhatsApp intelligence (AI only after a spoken yes)
    if done is not None or _turn.get('extra') != attached: return done
    from . import files, clipboard, monitor
    for phase12 in (clipboard.handle, monitor.handle, files.handle):   # Phase 12: clipboard history, watches, file search
        done = phase12(t, live)
        if done is not None or _turn.get('extra') != attached: return done
    from . import coding
    done = coding.handle(t, live)   # coding agents on their own git branch ("ask Codex to … in the Jarvis project")
    if done is not None: return done
    from . import timers, tools, guide
    done = guide.handle(t, live)    # "what can you do", "help with timers", "give me a tip"
    if done is not None: return done
    done = timers.handle(t, live)   # timers, alarms, stopwatch, "remind me to … in 20 minutes" (no AI, nothing polls)
    if done is not None: return done
    done = tools.handle(t, live)    # units, world clock, dictionary, dice, tips, countdowns, text tools (local, no AI)
    if done is not None: return done
    from . import calc, science, fun, macx
    for extra in (calc.handle, science.handle, fun.handle, macx.handle):   # dates/maths/numbers, science, jokes/NATO/breathing, keep awake/device batteries
        done = extra(t, live)
        if done is not None: return done
    from . import voice
    try: voice.refresh()   # keeps the speech hints current; never in the way of an answer
    except Exception: pass
    done = voice.handle(t, live)
    if done is not None: return done
    from . import quick, system, agenda, reminders, perf
    done = reminders.handle(t, live)   # Phase 9: smart reminders, Reminders/Things lists (before notes and the scheduler)
    if done is not None: return done
    done = agenda.handle(t, live)      # Phase 9: calendar intelligence
    if done is not None: return done
    from . import home
    done = home.handle(t, live)        # Control4 lights, fans, curtains, ACs (local network, no AI)
    if done is not None: return done
    done = quick.handle(t, live)    # date and time: instant
    if done is not None: return done
    done = system.handle(t, live)   # diagnostics and battery: measured locally, no AI
    if done is not None: return done
    done = perf.handle(t, live)        # Phase 14+: memory saver
    if done is not None: return done
    from . import proactive
    done = proactive.handle(t, live)   # Phase 15: proactive alert settings
    if done is not None: return done

    m = NOTE_SET.fullmatch(t)
    if m and not re.match(r"how to\b", m[1], re.I):
        if live: return None
        key, value = _key(m[1]), m[2].strip().rstrip('.')
        if not key or not value: return None
        from . import keychain, safety, undo
        before = keychain.get(key) if key in note_index() else None
        safety.SECRETS.update(v for v in (value, before) if v)
        if not note_store(key, value): return 'I couldn\'t save that in your Keychain, so I didn\'t keep it.'
        undo.record(f'saved your {key}', 'note_set', {'key': key, 'had': before is not None}, secret=before)
        A['fast'].cmds = []
        return f'Noted. Your {key} is {value}.'
    m = NOTE_GET.fullmatch(t)
    if m:
        key = find_note(_key(m[1]))
        if key is None:   # not a note: maybe a contact ("what's mom's number"), else Atticus answers ("what's my IP address?")
            from . import contacts
            return contacts.handle(t, live)
        from . import keychain, safety
        value = keychain.get(key)
        if value is None: return f"I have a note called {key}, but I couldn't read it from your Keychain."
        safety.SECRETS.add(value); A['fast'].cmds = []
        return f'Your {key} is {value}.'
    m = NOTE_FORGET.fullmatch(t)
    if m:
        key = find_note(_key(m[1]))
        if key is None: return None
        if live: return None
        from . import keychain, undo
        value = keychain.get(key)
        note_drop(key)
        undo.record(f'forgot your {key}', 'note_forget', {'key': key}, secret=value)
        A['fast'].cmds = []
        return f'Forgotten: your {key}.'
    if NOTE_LIST.fullmatch(t):
        from . import safety
        saved = notes(); safety.SECRETS.update(saved.values())
        A['fast'].cmds = []
        if not saved: return 'You have no notes yet. Say, for example, "remember my locker code is 2580".'
        return 'Your notes: ' + '; '.join(f'{k}: {v}' for k, v in sorted(saved.items())) + '.'

    from . import contacts
    done = contacts.handle(t, live)   # "when is Priya's birthday", "what's Sam's email" (read-only Contacts lookup)
    if done is not None: return done

    m = THINGS_ADD.fullmatch(t)
    if m and not re.fullmatch(r"(?:this|that|it)", m[1].strip(), re.I):
        if live: return None
        from . import knowledge, destinations
        return knowledge.store('task', m[1], t, dest_override=destinations.get('things'), list=(m[2] or '').strip(), when=(m[3] or '').lower())
    m = TASK.fullmatch(t)
    if m:
        item = (m[1] or m[2] or '').strip().strip('"\'').rstrip('.')
        if not item: return None
        if live: return None
        from . import knowledge, destinations
        return knowledge.store('task', item, t, dest_override=destinations.named_in(t))   # default destination, no duplicates

    from . import workspace, shortcuts
    done = workspace.handle(t, live)   # Phase 10: create, edit, inspect, exit and delete modes
    if done is not None: return done
    m = MODE.fullmatch(t)
    if m:
        name = _key(m[1])
        if name in modes() or name in workspace.TEMPLATES or name == 'goodnight mode':
            if live: return None
            return workspace.enter(name)
    done = shortcuts.handle(t, live)   # Phase 10: Apple Shortcuts (approved ones only)
    if done is not None: return done
    return phase3(t, live)


# --- Phase 3: scheduler, morning briefing, "I'm leaving", "what was I doing?", follow-ups, easy routines ----------
# Jarvis jobs are macOS launchd timers that run `atticus.py --jarvis-fire <id>`: no AI, $0 while waiting.
# Results arrive as a notification and, when "Read answers aloud" is on, spoken.
import json
import shlex
import subprocess
import time
import uuid

JOBS = 'jarvis-jobs.json'
ACTIVITY = 'jarvis-activity.json'
PENDING = 'jarvis-pending.json'
LATE = {'briefing': 4 * 3600, 'mode': 3600, 'followup': 7 * 24 * 3600, 'remind': 6 * 3600, 'proactive-event': 300, 'focus-end': 3600, 'recap': 3 * 3600, 'alarm': 3600}   # how late a missed run (Mac asleep) may still happen
NUM = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
       'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'forty five': 45, 'fifty': 50, 'ninety': 90,
       'a couple of': 2, 'couple of': 2, 'a few': 3, 'few': 3}
CLOCK = r"(?:(noon|midday|midnight)|(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?|o'?clock)?)"
BRIEFING = re.compile(r"(?:give me |read me |start |run |do )?(?:my |the )?(?:morning |daily )?briefing|brief me|"
                      r"what(?:'s| is| does) my day(?: look(?:ing)?)?(?: like)?(?: today)?|how(?:'s| is) my day(?: looking)?", re.I)
LEAVING = re.compile(r"(?:i'?m|i am)\s+(?:leaving|heading out|off|going out|out|stepping out|done for (?:now|today|the day))(?:\s+now)?|"
                     r"(?:good ?bye|bye|see you(?: later)?)(?:\s+jarvis)?", re.I)
WHAT_WAS = re.compile(r"what was i (?:doing|working on|looking at)(?: before)?(?: (?:my|the) break)?|where (?:was i|did i leave off)|"
                      r"what did i leave(?: open)?|catch me up", re.I)
TAKE_BACK = re.compile(r"take me back(?: there)?|(?:let'?s )?(?:pick up|continue|carry on|start again) (?:from )?where i (?:left off|was|stopped)|(?:re)?open (?:it|that) (?:again|back up)|bring (?:it|that) back(?: now)?|resume (?:that|it|where i was)", re.I)
FOLLOWUP = re.compile(r"(?:remind me (?:about|of|to look at|to come back to) (?:this|that|it)|bring (?:this|that|it) back(?: to me)?|"
                      r"come back to (?:this|that))\s+(.+)", re.I)
LIST_JOBS = re.compile(r"(?:list|show|tell me|what are|read)(?: me)? (?:all )?(?:my |the )?(?:jarvis )?(?:routines|schedules?|scheduled (?:things|jobs)|follow-?ups)|"
                       r"what(?:'s| is) scheduled|what routines do i have", re.I)
REMOVE_JOB = re.compile(r"(?:cancel|remove|delete|stop|turn off|unschedule)\s+(?:my |the )?(.+?)(?:\s+(?:routine|schedule|follow-?up|reminder))?", re.I)
YES_REMOVE = re.compile(r"yes(?:,)?(?:\s+(?:please|remove it|cancel it|delete it|do it|go ahead))*|remove it|cancel it|go ahead", re.I)
DAYS = re.compile(r"\b(?:every ?day|daily|each day|every (?:morning|evening|night)|(?:every |on )?weekdays|every weekday|on week ?days)\b", re.I)
SKIP_SAVE = {'Finder', 'Arc', 'Google Chrome', 'Safari', 'Orion', 'Firefox', 'Brave Browser', 'Microsoft Edge', 'WhatsApp', 'Telegram',
             'Messages', 'Spotify', 'Music', 'Terminal', 'iTerm2', 'Claude', 'ChatGPT', 'Mail', 'System Settings', 'Atticus', 'Jarvis'}
CHROMIUM = ('Google Chrome', 'Arc', 'Brave Browser', 'Microsoft Edge', 'Chromium', 'Vivaldi', 'Opera')


def _now():
    return time.time()


def clock_of(groups):
    """(hour, minute) from CLOCK's four groups, or None. With no am/pm: 1-6 means PM, 7-12 as said."""
    word, hour, minute, ampm = groups
    if word:
        return (0, 0) if word.lower() == 'midnight' else (12, 0)
    if not hour: return None
    h, mi, ap = int(hour), int(minute or 0), (ampm or '').lower().replace('.', '')
    if mi > 59 or h > 23: return None
    if ap.startswith('p') and h < 12: h += 12
    elif ap.startswith('a') and h == 12: h = 0
    elif not ap.startswith(('a', 'p')) and 1 <= h <= 6: h += 12
    return h, mi


def day_window():
    """(start hour, end hour) of the user's day: settings jarvisDayStart/jarvisDayEnd, default 8 to 22."""
    try: return int(A['pref']('jarvisDayStart', 8)), int(A['pref']('jarvisDayEnd', 22))
    except (TypeError, ValueError): return 8, 22


def fmt_clock(h, m):
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def next_at(h, m, now=None, tomorrow=False):
    now = _now() if now is None else now
    t = time.localtime(now)
    due = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + (1 if tomorrow else 0), h, m, 0, 0, 0, -1))
    return due if due > now else time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, h, m, 0, 0, 0, -1))


def parse_when(words, now=None):
    """A follow-up time: "in 2 hours", "in half an hour", "at 5", "tomorrow", "tomorrow at 8 pm", "tonight". None if unclear."""
    now = _now() if now is None else now
    w = ' '.join(words.lower().replace('-', ' ').split()).rstrip('.?!')
    if re.fullmatch(r"in (?:half an hour|30 min(?:ute)?s?)", w): return now + 1800
    m = re.fullmatch(r"in (\d+|" + '|'.join(sorted(NUM, key=len, reverse=True)) + r")\s*(?:(and a half)\s+)?(min(?:ute)?s?|h(?:ou)?rs?|hours?)(?: and a half)?", w)
    if m:
        n = float(m[1]) if m[1].isdigit() else NUM[m[1]]
        if m[2] or w.endswith('and a half'): n += .5
        return now + n * (60 if m[3].startswith('m') else 3600)
    m = re.fullmatch(r"(tomorrow|tonight|this evening|later today)?(?:\s*(?:morning|afternoon|evening))?\s*(?:at\s+" + CLOCK + r")?", w)
    if m and (m[1] or m[3] or m[2]):
        clock = clock_of(m.groups()[1:5]) if (m[2] or m[3]) else None
        if m[1] == 'tomorrow': h, mi = clock or ((14, 0) if 'afternoon' in w else (19, 0) if 'evening' in w else (9, 0)); return next_at(h, mi, now, tomorrow=True)
        if m[1] in ('tonight', 'this evening') and not clock: return next_at(20 if m[1] == 'tonight' else 18, 0, now)
        if clock: return next_at(*clock, now)
    return None


# --- jobs -------------------------------------------------------------------------------------------------
def jobs():
    rows = _load(JOBS, [])
    return [r for r in rows if isinstance(r, dict) and re.fullmatch(r'[a-f0-9]{12}', str(r.get('id', '')))]


def job_label(row):
    what = {'proactive-event': 'heads-up for ' + row.get('text', ''), 'briefing': 'morning briefing', 'focus-end': 'end of your focus session', 'recap': 'day recap', 'alarm': 'alarm', 'mode': row.get('mode', ''), 'remind': 'remind you to ' + row.get('text', ''),
            'followup': 'bring back ' + (row.get('snap', {}).get('title') or row.get('snap', {}).get('app') or 'that')}[row['do']]
    if row['kind'] == 'interval':
        n = row['every'] // 60
        return f"Every {'hour' if n == 60 else f'{n // 60} hours' if n % 60 == 0 else f'{n} minutes'}: {what}"
    if row['kind'] == 'weekly':
        return f"Every {WEEKDAYS_FULL[row['wd']].capitalize()} at {fmt_clock(row['h'], row['m'])}: {what}"
    if row['kind'] == 'once':
        return f"{time.strftime('%a %b %d at ', time.localtime(row['at']))}{fmt_clock(*time.localtime(row['at'])[3:5])}: {what}"
    return f"{'Weekdays' if row['kind'] == 'weekdays' else 'Every day'} at {fmt_clock(row['h'], row['m'])}: {what}"


def job_plist(identifier):
    root = os.path.join(A['DIR'], 'launchagents') if os.environ.get('ATTICUS_DIR') else os.path.join(A['HOME'], 'Library', 'LaunchAgents')
    return os.path.join(root, f'com.jarvis.job.{identifier}.plist')


def install_job(row):
    import plistlib
    path = job_plist(row['id']); os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    job = {'Label': f"com.jarvis.job.{row['id']}", 'ProgramArguments': [sys.executable, A['ME'], '--jarvis-fire', row['id']],
           'ProcessType': 'Interactive', 'StandardOutPath': '/dev/null', 'StandardErrorPath': os.path.join(A['DIR'], 'jarvis-jobs.err')}
    if row['kind'] == 'once':
        t = time.localtime(row['at']); job['StartCalendarInterval'] = {'Month': t.tm_mon, 'Day': t.tm_mday, 'Hour': t.tm_hour, 'Minute': t.tm_min}
    elif row['kind'] == 'interval':   # "every hour": launchd wakes it; _fire keeps it to the day window
        job['StartInterval'] = int(row['every'])
    elif row['kind'] == 'weekdays':
        job['StartCalendarInterval'] = [{'Weekday': d, 'Hour': row['h'], 'Minute': row['m']} for d in range(1, 6)]
    elif row['kind'] == 'weekly':   # launchd counts Sunday as 0, Python's weekday() counts Monday as 0
        job['StartCalendarInterval'] = {'Weekday': (row['wd'] + 1) % 7, 'Hour': row['h'], 'Minute': row['m']}
    else:
        job['StartCalendarInterval'] = {'Hour': row['h'], 'Minute': row['m']}
    with open(path + '.tmp', 'wb') as f: plistlib.dump(job, f)
    os.chmod(path + '.tmp', 0o600); os.replace(path + '.tmp', path)
    if not os.environ.get('ATTICUS_DIR'):
        target = f'gui/{os.getuid()}'
        subprocess.run(['/bin/launchctl', 'bootout', target, path], capture_output=True)
        if subprocess.run(['/bin/launchctl', 'bootstrap', target, path], capture_output=True).returncode:
            time.sleep(.3)
            if subprocess.run(['/bin/launchctl', 'bootstrap', target, path], capture_output=True).returncode:
                os.remove(path); raise OSError('macOS would not accept the timer')


def add_job(row):
    row = {'id': uuid.uuid4().hex[:12], 'created': _now(), **row}
    rows = jobs()
    if row['do'] == 'briefing' and row['kind'] != 'once':   # one morning briefing: a new time replaces the old one
        for old in [r for r in rows if r['do'] == 'briefing' and r['kind'] != 'once']: remove_job(old['id']); rows = jobs()
    _save(JOBS, rows + [row])
    try: install_job(row)
    except Exception:
        _save(JOBS, [r for r in jobs() if r['id'] != row['id']]); raise
    return row


def remove_job(identifier):
    _save(JOBS, [r for r in jobs() if r['id'] != identifier])
    path = job_plist(identifier)
    if os.path.exists(path):
        os.remove(path)
        if not os.environ.get('ATTICUS_DIR'):   # last: unloading the job that is running stops this process
            subprocess.run(['/bin/launchctl', 'bootout', f'gui/{os.getuid()}/com.jarvis.job.{identifier}'], capture_output=True)


def due_late(row, now=None):
    """Seconds since this run was due (None: not due, e.g. a weekend for a weekday job)."""
    now = _now() if now is None else now
    if row['kind'] == 'once': return now - row['at'] if now >= row['at'] - 90 else None
    t = time.localtime(now)
    due = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, row['h'], row['m'], 0, 0, 0, -1))
    if due > now + 90: due = time.mktime((t.tm_year, t.tm_mon, t.tm_mday - 1, row['h'], row['m'], 0, 0, 0, -1))
    if row['kind'] == 'weekdays' and time.localtime(due).tm_wday >= 5: return None
    if row['kind'] == 'weekly' and time.localtime(due).tm_wday != row['wd']: return None
    return max(0, now - due)


def fire(identifier, now=None):
    try:
        return _fire(identifier, now)
    except Exception as e:   # Phase 12: "tell me if my scheduled routine fails"
        if A['pref']('jarvisNotifyFailures', False):
            from . import monitor
            row = next((r for r in jobs() if r['id'] == identifier), None)
            monitor.alert('Routine failed', f"{job_label(row) if row else 'A scheduled routine'} didn't finish: {str(e)[:120]}")
        raise


def _fire(identifier, now=None):
    row = next((r for r in jobs() if r['id'] == identifier), None)
    if not row: return None
    now = _now() if now is None else now
    if row['kind'] == 'interval':   # repeating nudge: only in the day window, not paused, quiet or focusing; never twice in half a period
        from . import monitor, focus
        start, end = day_window(); hour = time.localtime(now).tm_hour
        if not (start <= hour < end) or A['pref']('paused', False) or monitor.quiet_now() or _load(focus.STATE, {}).get('end', 0) > now: return None
        if now - row.get('last_t', 0) < row['every'] / 2: return None
        _save(JOBS, [{**r, 'last_t': now} if r['id'] == identifier else r for r in jobs()])
        from . import reminders
        reminders.deliver('Reminder', row['text'][0].upper() + row['text'][1:] + '.')
        return row['text']
    late = due_late(row, now)
    if row['do'] == 'focus-end':   # always clean up (apps back), even late or paused; speak only when on time
        from . import focus
        text = focus.finish(session=row.get('session'))
        if text and late is not None and late <= LATE['focus-end'] and not A['pref']('paused', False): deliver('Focus', text)
        remove_job(identifier)   # last: unloading the running launchd job ends this process
        return text
    slot = time.strftime('%Y-%m-%d', time.localtime(now - (late or 0)))
    if late is None or late > LATE[row['do']] or row.get('last') == slot or A['pref']('paused', False):
        if row['kind'] == 'once' and late is not None: remove_job(identifier)
        return None
    if row['kind'] != 'once':
        _save(JOBS, [{**r, 'last': slot} if r['id'] == identifier else r for r in jobs()])
    from . import safety
    safety.track_pid(os.getpid())   # "stop everything" can end this run
    if row['do'] == 'briefing':
        title, text = 'Morning briefing', briefing(now)
    elif row['do'] == 'mode':
        from . import workspace
        title, text = row['mode'][0].upper() + row['mode'][1:], workspace.enter(row['mode'], scheduled=True) or f"{row['mode']} has no steps."
    elif row['do'] == 'proactive-event':
        from . import proactive
        proactive.event_due(row); remove_job(identifier)   # last: unloading the running launchd job ends this process
        return row['text']
    elif row['do'] == 'alarm':
        from . import timers
        text = timers.ring_alarm(row)
        remove_job(identifier)   # last: unloading the running launchd job ends this process
        return text
    elif row['do'] == 'recap':
        from . import recap
        title, text = 'Day recap', recap.recap(now)
    elif row['do'] == 'remind':
        from . import reminders
        reminders.deliver('Reminder', row['text'][0].upper() + row['text'][1:] + '.')
        if row['kind'] == 'once': remove_job(identifier)
        return row['text']
    else:
        snap = row.get('snap', {})
        reopen(snap)
        title, text = 'Follow-up', f"You asked me to bring this back: {snap.get('title') or snap.get('app') or 'what you were looking at'}."
    deliver(title, text)
    if row['kind'] == 'once': remove_job(identifier)
    return text


def deliver(title, text):
    from . import monitor
    quiet = monitor.quiet_now()
    A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)' + ('' if quiet else ' sound name "Glass"') + '\nend run', 'Jarvis · ' + title, text[:240])
    if A['pref']('speak', True) and not quiet:   # quiet hours: a silent notification only
        spoken = re.sub(r'[*_`#]', '', text)
        subprocess.run(['/usr/bin/say', '-r', str(int(A['pref']('voiceRate', 196))), spoken], capture_output=True, timeout=180)


# --- what's on screen now ---------------------------------------------------------------------------------
def capture():
    app, title = A['front']()
    snap = {'t': _now(), 'app': app or '', 'title': title or ''}
    if app in CHROMIUM or app in ('Safari', 'Orion'):
        tab = 'active tab of front window' if app in CHROMIUM else 'current tab of front window'
        out = A['osa'](f'tell application "{A["osa_quote"](app)}" to get {{URL, title}} of {tab}', timeout=5)
        if out.startswith(('http://', 'https://')):
            url, _, page = out.partition(', ')
            snap.update(url=url, title=page or title)
    elif app:
        doc = A['osa'](f'tell application "System Events" to tell process "{A["osa_quote"](app)}" to get value of attribute "AXDocument" of front window', timeout=5)
        if doc.startswith('file://'): snap['doc'] = doc
    return snap


def remember_activity(snap):
    if not snap.get('app') or snap['app'] in ('Atticus', 'Jarvis'): return
    _save(ACTIVITY, (_load(ACTIVITY, []) + [snap])[-30:])


def reopen(snap):
    target = snap.get('url') or snap.get('doc')
    if target and snap.get('app'): subprocess.run(['/usr/bin/open', '-a', snap['app'], target], capture_output=True, timeout=20)
    elif target: subprocess.run(['/usr/bin/open', target], capture_output=True, timeout=20)
    elif snap.get('app'): subprocess.run(['/usr/bin/open', '-a', snap['app']], capture_output=True, timeout=20)


def ago(seconds):
    minutes = int(seconds // 60)
    if minutes < 1: return 'just now'
    if minutes < 60: return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 24: return f"about {hours} hour{'s' if hours != 1 else ''} ago"
    return f"{hours // 24} day{'s' if hours >= 48 else ''} ago"


def describe(snap):
    where = snap.get('title') or 'a window'
    return f"in {snap['app']}" + (f", on “{where}”" if where and where != snap['app'] else '')


# --- morning briefing -------------------------------------------------------------------------------------
def weather():
    import urllib.request
    try:
        req = urllib.request.Request('https://wttr.in/?format=j1', headers={'User-Agent': 'curl/8'})
        with urllib.request.urlopen(req, timeout=6) as r: d = json.load(r)
        now, today = d['current_condition'][0], d['weather'][0]
        country = d.get('nearest_area', [{}])[0].get('country', [{}])[0].get('value', '')
        f = country in ('United States of America', 'United States', 'Liberia', 'Myanmar')
        unit = 'F' if f else 'C'
        rain = max((int(h.get('chanceofrain', 0)) for h in today.get('hourly', [])), default=0)
        text = (f"It's {now['temp_' + unit]}°{unit} and {now['weatherDesc'][0]['value'].strip().lower()}, "
                f"high {today['maxtemp' + unit]}°, low {today['mintemp' + unit]}°")
        return text + (f", with a {rain}% chance of rain." if rain >= 30 else '.')
    except Exception:
        return 'I couldn\'t reach the weather service.'


def calendar_today(now=None):
    from datetime import datetime, timedelta
    now = datetime.fromtimestamp(_now() if now is None else now).astimezone()
    end = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    try: d = A['calendar_backend']({'action': 'list', 'from': now.isoformat(), 'to': end.isoformat()})
    except Exception: return 'I couldn\'t read your calendar.'
    if d.get('need'): return f'I can\'t see your calendar yet: allow Calendars for {LISTED} in System Settings → Privacy & Security.'
    events = sorted((e for e in d.get('events', []) if isinstance(e, dict)), key=lambda e: e.get('start', ''))
    if not events: return 'Your calendar is clear for the rest of today.'
    def when(e):
        if e.get('allDay'): return 'all day'
        try: s = datetime.fromisoformat(e['start'].replace('Z', '+00:00')).astimezone(); return fmt_clock(s.hour, s.minute)
        except (KeyError, ValueError): return ''
    items = [f"{e.get('title') or 'an event'} {('at ' + when(e)) if when(e) != 'all day' else '(all day)'}".strip() for e in events[:5]]
    more = f", and {len(events) - 5} more" if len(events) > 5 else ''
    return f"Today you have {len(events)} event{'s' if len(events) != 1 else ''}: " + '; '.join(items) + more + '.'


def reminders_today():
    from . import reminders
    names = [n for n, _ in reminders.reminders_list(due_today=True)]
    if not names: return 'No tasks are due today.'
    shown = ', '.join(names[:5]) + (f", and {len(names) - 5} more" if len(names) > 5 else '')
    return f"{len(names)} task{'s are' if len(names) != 1 else ' is'} due: {shown}."


def briefing(now=None):
    hour = time.localtime(_now() if now is None else now).tm_hour
    hello = 'Good morning, sir.' if hour < 12 else 'Good afternoon, sir.' if hour < 18 else 'Good evening, sir.'
    email = ''
    if A['pref']('jarvisBriefingEmail', False):   # off by default: it reads Mail (macOS asks once)
        from . import comms
        email = comms.briefing_line()
    return ' '.join(x for x in [hello, weather(), calendar_today(now), tasks_today(), email, study_line()] if x)


def study_line():
    """Briefing extras, local and silent when empty: countdowns this week, flashcards due, alarms set."""
    out = []
    try:
        from . import tools, study, timers
        out.append(tools.upcoming(7))
        n = len(study.due())
        if n: out.append(f"{n} flashcard{'s' if n != 1 else ''} due: say “quiz me”.")
        al = [r for r in timers.alarms() if r['at'] - _now() < 24 * 3600]
        if al: out.append('Alarm set for ' + ', '.join(time.strftime('%-I:%M %p', time.localtime(r['at'])) for r in al) + '.')
    except Exception as e: log_error('briefing extras', e)
    return ' '.join(x for x in out if x)


def tasks_today():
    """The briefing's task line, from the default task destination (setting jarvisBriefingTasks turns it off)."""
    if not A['pref']('jarvisBriefingTasks', True): return ''
    from . import destinations
    dest = destinations.default_task()
    if dest.name == 'things':
        ok, items = dest.today()
        if not ok: return items
        return f"{len(items)} task{'s' if len(items) != 1 else ''} in Things today: {', '.join(items[:5])}." if items else 'Nothing in Things\' Today list.'
    return reminders_today()


# --- voice ------------------------------------------------------------------------------------------------
def schedule_words(t):
    """("every day" / "weekdays" / None, (h, m) or None, the rest of the words) for a routine-like sentence."""
    days = DAYS.search(t)
    kind = None if not days else 'weekdays' if 'week' in days[0].lower() else 'daily'
    rest = DAYS.sub(' ', t) if days else t
    at = re.search(r"\b(?:at|for|to)\s+" + CLOCK + r"(?=\W|$)", rest, re.I) or re.search(r"\b(\d{1,2}[:.]\d{2}\s*(?:a\.?m\.?|p\.?m\.?)?|\d{1,2}\s*(?:a\.?m\.?|p\.?m\.?))(?=\W|$)", rest, re.I)
    clock = None
    if at:
        clock = clock_of(at.groups()[:4]) if at.re.pattern.startswith(r"\b(?:at") else clock_of(re.fullmatch(CLOCK, at[1].strip(), re.I).groups())
        rest = rest[:at.start()] + ' ' + rest[at.end():]
    if days and days[0].lower().endswith(('evening', 'night')) and clock and clock[0] < 12: clock = (clock[0] + 12, clock[1])
    rest = re.sub(r"^(?:(?:please|and|then|do|run|start|set|schedule|put on|turn on|me)\b[\s,]*)+|[\s,]+$", '', ' '.join(rest.replace(',', ' ').split()), flags=re.I)
    return kind, clock, rest


def what_to_schedule(words):
    w = re.sub(r"^(?:my|the|a)\s+", '', words.strip(), flags=re.I)
    if BRIEFING.fullmatch(w) or re.fullmatch(r"(?:set|schedule)?\s*(?:my |the )?(?:morning |daily )?briefing", w, re.I): return {'do': 'briefing'}
    from . import recap
    if recap.RECAP.fullmatch(w) or re.fullmatch(r"(?:day|daily|evening) recap", w, re.I): return {'do': 'recap'}
    name = _key(re.sub(r"^(?:start|turn on|enter|begin)\s+", '', w, flags=re.I))
    if name.endswith(' mode') and name in modes(): return {'do': 'mode', 'mode': name}
    return None


def phase3(t, live):
    done = phase4(t, live)
    if done is not None: return done
    # yes to a pending removal
    pending = _load(PENDING, {})
    if pending.get('id') and _now() - pending.get('t', 0) < 120 and YES_REMOVE.fullmatch(t):
        if live: return None
        _save(PENDING, {})
        row = next((r for r in jobs() if r['id'] == pending['id']), None)
        if not row: return 'That one is already gone.'
        remove_job(row['id']); A['fast'].cmds = []
        from . import undo
        undo.record(f'removed the schedule “{job_label(row)}”', 'job_remove', {'row': row})
        return f"Removed: {job_label(row)}."

    if BRIEFING.fullmatch(t):
        if live: return None
        A['fast'].cmds = []
        return briefing()

    if LEAVING.fullmatch(t):
        if live: return None
        snap = {**capture(), 'leaving': True}; remember_activity(snap)
        saved = ''
        if snap['app'] and snap['app'] not in SKIP_SAVE:
            A['osa'](f'tell application "System Events" to tell process "{A["osa_quote"](snap["app"])}" to if frontmost then keystroke "s" using command down', timeout=5)
            saved = f"Pressed Save (⌘S) in {snap['app']}, "
        # after the reply is spoken: pause music, mute, lock (Control-Command-Q)
        later = ('sleep 6; osascript -e \'repeat with a in {"Spotify", "Music"}\' -e \'if application a is running then tell application a to pause\' -e \'end repeat\'; '
                 'osascript -e \'set volume with output muted\'; '
                 'osascript -e \'tell application "System Events" to keystroke "q" using {control down, command down}\'')
        from . import safety
        safety.remember_volume('muted the sound and locked the screen when you left (unlocking is up to you)')
        helper = subprocess.Popen(['/bin/sh', '-c', later], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        safety.track_pid(helper.pid)   # "stop everything" in the next few seconds cancels the mute and lock
        A['fast'].cmds = []
        return f"Very well, sir. {saved or ''}{'m' if saved else 'M'}uting and locking the screen in a few seconds. I'll remember where you were."

    if WHAT_WAS.fullmatch(t):
        A['fast'].cmds = []
        log = _load(ACTIVITY, [])
        if log:
            snap = log[-1]
            return f"{ago(_now() - snap['t'])[0].upper() + ago(_now() - snap['t'])[1:]} you were {describe(snap)}. Say “take me back” to reopen it."
        turns = [r for r in A['recent']() if r.get('q')] if callable(A.get('recent')) else []
        if turns:
            return f"I didn't note what you were doing, but your last request to me, {ago(_now() - turns[-1]['t'])}, was: “{turns[-1]['q']}”."
        return 'I have no record of that yet. Next time, say “I\'m leaving” before a break and I\'ll remember.'

    if TAKE_BACK.fullmatch(t):
        log = _load(ACTIVITY, [])
        if not log: return None
        if live: return None
        reopen(log[-1]); A['fast'].cmds = []
        return f"Reopening {describe(log[-1])[3:]}."

    m = FOLLOWUP.fullmatch(t)
    if m:
        due = parse_when(m[1])
        if not due: return None
        if live: return None
        snap = capture()
        if not snap['app'] or snap['app'] in ('Atticus', 'Jarvis'): return 'I can\'t tell what “this” is. Bring the window to the front and ask again.'
        remember_activity(snap)
        row = add_job({'kind': 'once', 'at': due, 'do': 'followup', 'snap': snap}); A['fast'].cmds = []
        from . import undo
        undo.record(f'scheduled a follow-up for {describe(snap)[3:]}', 'job_add', {'id': row['id']})
        day = '' if time.localtime(due).tm_yday == time.localtime(_now()).tm_yday else time.strftime(' on %A', time.localtime(due))
        return f"Very well. I'll bring back {describe(snap)[3:]} at {fmt_clock(*time.localtime(due)[3:5])}{day}."

    if LIST_JOBS.fullmatch(t):
        A['fast'].cmds = []
        rows = [r for r in jobs() if r['do'] not in ('proactive-event', 'focus-end')]   # automatic heads-ups aren't your routines
        others = len(A['routines']()) if callable(A.get('routines')) else 0
        tail = f" You also have {others} AI routine{'s' if others != 1 else ''} in Settings → General." if others else ''
        if not rows: return 'Nothing is scheduled.' + tail
        return 'Scheduled: ' + ' '.join(f"{i}. {job_label(r)}." for i, r in enumerate(rows, 1)) + tail

    m = REMOVE_JOB.fullmatch(t)
    if m and jobs():
        words = _key(re.sub(r"^reminding me (?:to |about )?|^(?:the )?reminders? (?:to |about )", '', m[1], flags=re.I)); rows = [r for r in jobs() if r['do'] not in ('proactive-event', 'focus-end')]
        numbered = re.fullmatch(r"(?:number |routine )?(\d+)", words)
        hits = [rows[int(numbered[1]) - 1]] if numbered and 0 < int(numbered[1]) <= len(rows) else \
               [r for r in rows if set(words.split()) - {'my', 'the', 'routine'} <= set(_key(job_label(r)).split())]
        if len(hits) == 1:
            if live: return None
            _save(PENDING, {'id': hits[0]['id'], 't': _now()}); A['fast'].cmds = []
            return f"Remove “{job_label(hits[0])}”? Say “yes, remove it” to confirm."
        if len(hits) > 1:
            return 'Which one? ' + ' '.join(f"{rows.index(r) + 1}. {job_label(r)}." for r in hits) + ' Say “cancel routine” and its number.'

    kind, clock, rest = schedule_words(t)
    if clock and rest:
        thing = what_to_schedule(rest)
        if thing:
            if live: return None
            h, mi = clock
            if thing['do'] == 'briefing' and not kind and not re.search(r"\b(?:today|tomorrow|tonight|once)\b", t, re.I): kind = 'daily'
            row = add_job({**thing, 'kind': kind, 'h': h, 'm': mi} if kind else {**thing, 'kind': 'once', 'at': next_at(h, mi)})
            A['fast'].cmds = []
            from . import undo
            undo.record(f'scheduled “{job_label(row)}”', 'job_add', {'id': row['id']})
            return f"Done. {job_label(row)}. Say “list my routines” to see them all."
    return None


# --- Phase 4: saved window layouts, WhatsApp with a preview before sending ---------------------------------
LAYOUTS = 'jarvis-layouts.json'
SAVE_LAYOUT = re.compile(r"(?:save|remember|store)\s+(?:this|these windows|my windows|the windows)\s+as\s+(?:my |the |a )?(.+?)\s+layout|"
                         r"(?:save|remember|store)(?:\s+(?:this|the|my))?(?:\s+current)?(?:\s+window)?\s+layout\s+(?:as|called|named|for)\s+(?:my |the )?(.+?)(?:\s+layout)?", re.I)
LOAD_LAYOUT = re.compile(r"(?:(?:load|restore|apply|use|open|switch to|set up|go to|bring up|put on)\s+)?(?:my |the )?(.+?)\s+layout(?:\s+please)?", re.I)
LIST_LAYOUTS = re.compile(r"(?:list|show|what are)(?: me)?\s+(?:all )?(?:my |the )?(?:saved )?(?:window )?layouts|what layouts do i have", re.I)
DELETE_LAYOUT = re.compile(r"(?:delete|remove|forget)\s+(?:my |the )?(.+?)\s+layout", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|do it|go ahead|remove it|delete it|send it))*|go ahead|do it", re.I)
SEND = re.compile(r"(?:yes[,.]?\s+)?(?:send(?: it| that| the message)?(?: now)?|go ahead and send(?: it)?)", re.I)
DONT_SEND = re.compile(r"(?:no|nope|don'?t send(?: it)?|cancel(?: it| that| the message)?|never mind)", re.I)
WHATSAPP = [   # (name, message) in the order people say them
    re.compile(r"(?:send\s+(?:a\s+)?)?whats ?app,?(?:\s+message)?(?:\s+to)?\s+(.+?)(?:\s+saying|\s+that|:|,)\s+(.+)", re.I),
    re.compile(r"(?:message|text|tell|send)\s+(.+?)\s+on\s+whats ?app(?:\s+saying|\s+that|:|,)?\s+(.+)", re.I),
    re.compile(r"(?:message|text|tell)\s+(.+?)(?:\s+saying|\s+that|:|,)\s+(.+?)\s+on\s+whats ?app", re.I),
]
WHATSAPP_LOOSE = re.compile(r"(?:send\s+(?:a\s+)?)?whats ?app,?(?:\s+message)?(?:\s+to)?\s+(.+)", re.I)   # "WhatsApp Mom I'll be late"

LAYOUT_READ = """set out to ""
tell application "System Events"
repeat with p in (processes whose background only is false and visible is true)
set n to name of p
set b to ""
try
set b to bundle identifier of p
end try
try
repeat with w in windows of p
set mini to false
try
set mini to value of attribute "AXMinimized" of w
end try
set full to false
try
set full to value of attribute "AXFullScreen" of w
end try
if mini is false and full is false then
set {x, y} to position of w
set {ww, hh} to size of w
set t to ""
try
set t to name of w as text
end try
set out to out & n & tab & b & tab & t & tab & x & tab & y & tab & ww & tab & hh & linefeed
end if
end repeat
end try
end repeat
end tell
return out"""

LAYOUT_PLACE = """on run argv
set procName to item 1 of argv
set specs to items 2 thru -1 of argv
set moved to 0
tell application "System Events" to tell process procName
set visible to true
set ws to windows
set used to {}
repeat with s in specs
set AppleScript's text item delimiters to tab
set parts to text items of (s as text)
set AppleScript's text item delimiters to ""
set target to missing value
repeat with i from 1 to count of ws
if used does not contain i then
set t to ""
try
set t to name of item i of ws as text
end try
if t is (item 1 of parts) then
set target to i
exit repeat
end if
end if
end repeat
if target is missing value then
repeat with i from 1 to count of ws
if used does not contain i then
set target to i
exit repeat
end if
end repeat
end if
if target is not missing value then
set end of used to target
set w to item target of ws
try
set position of w to {(item 2 of parts) as integer, (item 3 of parts) as integer}
set size of w to {(item 4 of parts) as integer, (item 5 of parts) as integer}
set moved to moved + 1
end try
end if
end repeat
end tell
return moved
end run"""


def layouts():
    return {_key(k): v for k, v in _load(LAYOUTS, {}).items() if isinstance(v, list)}


def read_windows():
    rows = []
    for line in A['osa'](LAYOUT_READ, timeout=30).splitlines():
        parts = line.split('\t')
        if len(parts) != 7: continue
        app, bid, title, *box = parts
        try: x, y, w, h = (int(float(v)) for v in box)
        except ValueError: continue
        if app in ('Atticus', 'Jarvis') or w < 150 or h < 100: continue   # Jarvis's own box, palettes and tiny panels stay out
        rows.append({'app': app, 'bundle': bid if bid != 'missing value' else '', 'title': '' if title == 'missing value' else title,
                     'x': x, 'y': y, 'w': w, 'h': h})
    return rows


def apply_layout(windows, reopen=True):
    """Place saved windows. reopen: start apps that are closed (undo never does)."""
    apps, placed, missing = {}, 0, []
    for row in windows: apps.setdefault(row['app'], []).append(row)
    for app, rows in apps.items():
        bid = rows[0].get('bundle')
        running = A['osa'](f'tell application "System Events" to (exists process "{A["osa_quote"](app)}")', timeout=5) == 'true'
        if not running and not reopen:
            missing.append(app); continue
        if not running:
            apply_layout.opened.append(app)
            subprocess.run(['/usr/bin/open', '-g'] + (['-b', bid] if bid else ['-a', app]), capture_output=True, timeout=20)
            for _ in range(16):   # up to 8 s for its first window
                if A['osa'](f'tell application "System Events" to count windows of process "{A["osa_quote"](app)}"', timeout=5) not in ('', '0'): break
                time.sleep(.5)
        specs = [f"{r['title']}\t{r['x']}\t{r['y']}\t{r['w']}\t{r['h']}" for r in rows]
        out = A['osa'](LAYOUT_PLACE, app, *specs, timeout=30)
        n = int(out) if out.isdigit() else 0
        placed += n
        if n < len(rows): missing.append(app)
    return placed, missing
apply_layout.opened = []   # apps a layout had to start, so undo can say it left them open


WHATSAPP_COMPOSER = '''tell application "System Events" to tell process "WhatsApp"
if not frontmost then return "!notfront"
set v to ""
try
set v to value of attribute "AXValue" of (value of attribute "AXFocusedUIElement")
end try
return "=" & v
end tell'''


def whatsapp_verify(pending):
    """Right before Return: reopen the chat by the saved phone number (so the recipient is that number, whatever is on screen),
    then read the message box and require the exact saved text. True, or why nothing was sent."""
    if not pending.get('phone'):
        return 'I lost track of who that message was for, so I didn\'t send it. Check WhatsApp and press Return yourself.'
    subprocess.run(['/usr/bin/open', 'whatsapp://send?phone=' + pending['phone']], capture_output=True, timeout=20)
    time.sleep(1.2)   # WhatsApp switches chats
    out = A['osa'](WHATSAPP_COMPOSER, timeout=5)
    if out == '!notfront' or not out.startswith('='):
        return 'WhatsApp didn\'t come to the front, so I didn\'t send anything. Check the message there and press Return yourself.'
    typed = ' '.join(out[1:].split())
    if typed != ' '.join(pending['text'].split()):
        if not typed: return f"The message box in {pending['to']}'s chat is empty now, so I didn't send anything."
        _save(PENDING, {**pending, 'text': typed, 't': _now()})   # show the new words first; a second "send it" sends them
        return f"The message to {pending['to']} now reads: “{typed}”. I didn't send it. Say “send it” to send this version, or “cancel”."
    return True


def contact_phone(name):
    """[(display name, phone)] for a spoken name: a Jarvis note first ("mom's number"), then Contacts."""
    key = _key(name)
    for suffix in ("'s whatsapp", "'s whatsapp number", "'s number", "'s phone", "'s phone number", "'s mobile", "'s cell"):
        found = find_note(key + suffix) if notes() else None
        if found: return [(name, notes()[found])]
    people = []
    for query in dict.fromkeys([name, RELATION.get(key, name)]):   # "Mom" may be a card named Mom, or your own card's Mother
        try: data = json.loads(A['contacts'](query))
        except (ValueError, TypeError, KeyError): return None   # Contacts unavailable
        for person in data.get('matches', []):
            phones = [p for p in person.get('phones', []) if re.sub(r'\D', '', p)]
            if phones and (person.get('name') or name, phones[0]) not in people: people.append((person.get('name') or name, phones[0]))
        if people: break
    return people


MESSAGE_WORDS = set("i i'll i'm im i've i'd we we're we'll you you're will be am is are was on at the to in running late coming "
                    "home here there can can't cant don't dont please just so ok okay yes no hi hey hello love call me my".split())
RELATION = {'mom': 'mother', 'mum': 'mother', 'mommy': 'mother', 'mummy': 'mother', 'mama': 'mother', 'ma': 'mother',
            'dad': 'father', 'daddy': 'father', 'papa': 'father', 'pa': 'father', 'bro': 'brother', 'sis': 'sister',
            'grandma': 'grandmother', 'grandpa': 'grandfather', 'nana': 'grandmother', 'hubby': 'husband', 'wifey': 'wife'}


def whatsapp_split(t):
    for pattern in WHATSAPP:
        m = pattern.fullmatch(t)
        if m: return [(m[1], m[2])]
    m = WHATSAPP_LOOSE.fullmatch(t)
    if not m: return []
    words = m[1].split()
    return [(' '.join(words[:n]), ' '.join(words[n:])) for n in (3, 2, 1)   # longest name first
            if len(words) > n and not any(w.lower().strip(',.!?') in MESSAGE_WORDS for w in words[1:n])]


def phase4(t, live):
    pending = _load(PENDING, {})
    fresh = _now() - pending.get('t', 0) < 180

    # --- WhatsApp: confirm or drop the message on screen
    if pending.get('kind') == 'whatsapp' and fresh:
        if SEND.fullmatch(t):
            if live: return None
            _save(PENDING, {})   # one confirmation, one send: cleared before anything else can go wrong
            verdict = whatsapp_verify(pending)
            if verdict is not True: return verdict
            A['osa']('tell application "System Events" to tell process "WhatsApp" to key code 36', timeout=5)   # Return
            from . import undo
            undo.record(f"sent a WhatsApp to {pending['to']}", None, {'hint': 'A sent message can\'t be unsent by me; in WhatsApp you can use Delete for everyone.'}, reversible=False)
            A['fast'].cmds = []
            return f"Sent to {pending['to']}: “{pending['text']}”."
        if DONT_SEND.fullmatch(t):
            _save(PENDING, {}); A['fast'].cmds = []
            return 'Not sent. The text is still typed in WhatsApp; delete it there if you like.'

    # --- layouts: confirm a deletion
    if pending.get('kind') == 'layout' and fresh and YES.fullmatch(t):
        if live: return None
        _save(PENDING, {})
        saved = _load(LAYOUTS, {})
        name = next((k for k in saved if _key(k) == pending['name']), None)
        if not name: return 'That layout is already gone.'
        windows = saved.pop(name); _save(LAYOUTS, saved); A['fast'].cmds = []
        from . import undo
        undo.record(f"deleted the {pending['name']} layout", 'layout_delete', {'name': pending['name'], 'windows': windows})
        return f"Deleted the {pending['name']} layout."

    m = SAVE_LAYOUT.fullmatch(t)
    if m:
        if live: return None
        name = _key(m[1] or m[2])
        name = re.sub(r"\s+layout$", '', name)
        if not name: return None
        windows = read_windows()
        if not windows: return f'I couldn\'t see any windows. {LISTED} may need Accessibility access in System Settings → Privacy & Security.'
        saved = _load(LAYOUTS, {}); previous = saved.get(name); saved[name] = windows; _save(LAYOUTS, saved); A['fast'].cmds = []
        from . import undo
        undo.record(f'saved the {name} layout', 'layout_save', {'name': name, 'previous': previous})
        apps = list(dict.fromkeys(w['app'] for w in windows))
        return f"Saved the {name} layout: {len(windows)} window{'s' if len(windows) != 1 else ''} in {', '.join(apps)}. Say “{name} layout” to bring it back."

    if LIST_LAYOUTS.fullmatch(t):
        A['fast'].cmds = []
        saved = layouts()
        if not saved: return 'You have no saved layouts. Arrange your windows, then say “save this layout as coding”.'
        return 'Your layouts: ' + ', '.join(sorted(saved)) + '.'

    m = DELETE_LAYOUT.fullmatch(t)
    if m and _key(m[1]) in layouts():
        if live: return None
        _save(PENDING, {'kind': 'layout', 'name': _key(m[1]), 't': _now()}); A['fast'].cmds = []
        return f"Delete the {_key(m[1])} layout? Say “yes” to confirm."

    m = LOAD_LAYOUT.fullmatch(t)
    if m and _key(m[1]) in layouts():
        if live: return None
        name = _key(m[1])
        wanted = layouts()[name]
        apps = {w['app'] for w in wanted}
        before = [w for w in read_windows() if w['app'] in apps]   # where they are now, for undo
        apply_layout.opened = []
        placed, missing = apply_layout(wanted)
        from . import undo
        undo.record(f'arranged your windows into the {name} layout', 'windows', {'windows': before, 'opened': apply_layout.opened})
        A['fast'].cmds = []
        tail = f" I couldn't place every window of {', '.join(missing)}; open more of its windows and ask again." if missing else ''
        return f"{name[0].upper() + name[1:]} layout ready: placed {placed} window{'s' if placed != 1 else ''}.{tail}"

    # --- WhatsApp: type the message into the chat, never send it yet
    if re.search(r"whats ?app", t, re.I):
        options = whatsapp_split(t)
        if not options: return None
        if live: return None
        for name, text in options:
            text = text.strip().strip('"“”').strip()
            if not text: continue
            people = contact_phone(name)
            if people is None:
                return f'I couldn\'t open Contacts. Allow {LISTED} to use Contacts in System Settings → Privacy & Security, or say “remember Mom\'s number is …”.'
            if len(people) > 1:
                return f"Which {name}? " + '; '.join(f"{n} ({p})" for n, p in people[:4]) + '. Say the full name.'
            if people:
                who, phone = people[0]
                digits = re.sub(r'\D', '', phone)
                url = 'whatsapp://send?' + __import__('urllib.parse').parse.urlencode({'phone': digits, 'text': text})
                if subprocess.run(['/usr/bin/open', url], capture_output=True, timeout=20).returncode:
                    return 'I couldn\'t open WhatsApp. Is it installed and signed in?'
                _save(PENDING, {'kind': 'whatsapp', 'to': who, 'phone': digits, 'text': text, 't': _now()}); A['fast'].cmds = []
                return (f"Here's the message for {who} ({phone}): “{text}”. It's typed into WhatsApp but not sent. "
                        f"Say “send it” to send, or “cancel”.")
        return f"I couldn't find a phone number for {options[-1][0] if len(options) > 1 else options[0][0]}. Say “remember Mom's number is …” or add it in Contacts."
    return None

__all__ = ['install']
