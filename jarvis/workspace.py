"""Phase 10: the workspace engine. Extends Jarvis's modes (jarvis-modes.json); runs locally, never with AI.

A mode is a list of spoken steps, the same words you'd say yourself. Old entries (a plain list) keep working; new ones may be
{"steps": [...]} with the same steps. Steps:
  open X · close X (chat and mail apps are hidden instead, so drafts survive) · quit X (graceful, after the unsaved check)
  hide X · play X / pause music (Spotify through Atticus) · volume N · dark mode on/off · layout NAME (a saved window layout)
  url ADDRESS · doc PATH · shortcut NAME (only approved, never risky ones) · review tomorrow (calendar + tasks)
  home WORDS (Control4: "home dim the home theater lights to 20", "home close the theater curtains", "home set the AC to 24")
Entering a mode remembers what it changed (`jarvis-active-mode.json`) so "exit <mode>" can put it back where feasible:
hidden apps return, closed apps reopen, music it started pauses, volume and dark mode go back, and the windows go back
to where they were before its layout.
"""
import os
import re
import subprocess
import time
import urllib.parse

ACTIVE = 'jarvis-active-mode.json'
CHAT = {'whatsapp', 'messages', 'telegram', 'slack', 'discord', 'signal', 'mail', 'outlook', 'microsoft outlook', 'spark', 'messenger', 'microsoft teams'}
TEMPLATES = {   # built-in modes that need your choices first: what to ask, in plain words
    'admissions mode': 'which portals (websites), documents and apps to open, e.g. “add commonapp.org to admissions mode”',
    'business mode': 'which projects, apps and websites to open, e.g. “add Notion to business mode”',
    'coding mode': 'which project folder, coding agent, terminal and browser to open, e.g. “add ~/Projects/Jarvis to coding mode”',
    'gaming mode': 'which game to open, e.g. “add Steam to gaming mode” (Focus can only be set through a shortcut you add)',
}
GOODNIGHT = ['review tomorrow', 'pause music']

CREATE = re.compile(r"(?:create|make|add|set up|new)(?: me)? (?:a |an )?(?:new )?mode (?:called|named) (.+?)(?: mode)?|(?:create|make|set up) (?:a |an |my )?(?:new )?(.+?) mode", re.I)
ADD = re.compile(r"(?:add|put|include) (.+?) (?:to|in|into) (?:my |the )?((?:(?! to | into | in ).)+? mode)", re.I)
REMOVE = re.compile(r"(?:remove|take|drop) (.+?) (?:from|out of) (?:my |the )?(.+? mode)", re.I)
WHENEVER = re.compile(r"(?:whenever|when|every time) i say (.+? mode),? (?:open|launch|start) (.+)", re.I)
SAVE_SETUP = re.compile(r"save (?:my |this |the )?(?:current )?(?:setup|workspace|windows|apps)(?: and tabs)? as (?:my |the )?(.+?)(?: mode)?", re.I)
LIST = re.compile(r"(?:list|show)(?: me)? (?:all )?my modes|what modes do i have", re.I)
INSPECT = re.compile(r"what(?:'s| is| does) (?:in )?(?:my |the )?(.+? mode)(?: do| contain| have)?|(?:show|read)(?: me)? (?:my |the )?(.+? mode)", re.I)
DELETE = re.compile(r"(?:delete|remove|forget) (?:my |the )?(.+? mode)", re.I)
EXIT = re.compile(r"(?:exit|leave|end|stop|turn off|quit|close) (?:my |the )?(.+? mode)|(.+? mode) off", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|delete it|do it|go ahead))*|go ahead|do it", re.I)


def _j():
    import jarvis
    return jarvis


def _name(words):
    w = re.sub(r"^jarvis\s+", '', _j()._key(words))   # "Jarvis, test mode" arrives without the wake word, so names never start with it
    return w if w.endswith(' mode') else w + ' mode'


def all_modes():
    """{name: [steps]}: plain lists and {"steps": [...]} entries alike."""
    j = _j(); j.modes()   # writes the defaults the first time
    raw = j._load('jarvis-modes.json', {})
    out = {}
    for k, v in raw.items():
        steps = v if isinstance(v, list) else v.get('steps') if isinstance(v, dict) else None
        if isinstance(steps, list): out[j._key(k)] = [str(s) for s in steps]
    return out


def save_modes(found):
    _j()._save('jarvis-modes.json', found)


def set_mode(name, steps, what):
    from . import undo
    found = all_modes(); before = found.get(name)
    found[name] = steps; save_modes(found)
    undo.record(what, 'mode_edit', {'name': name, 'previous': before})


# --- running ----------------------------------------------------------------------------------------------
def step_kind(step):
    s = step.strip()
    for kind, pattern in (('home', r"home (.+)"), ('url', r"url (.+)"), ('doc', r"doc (.+)"), ('layout', r"layout (.+)"), ('shortcut', r"shortcut (.+)"),
                          ('volume', r"volume (\d{1,3})"), ('dark', r"dark mode (on|off)"), ('review', r"review tomorrow"),
                          ('pause', r"(?:pause|stop) (?:the )?music"), ('hide', r"hide (.+)"), ('quit', r"quit (.+)"), ('close', r"close (.+)")):
        m = re.fullmatch(pattern, s, re.I)
        if m: return kind, (m[1] if m.groups() else '')
    return 'say', s   # open X, play X, anything else Atticus's instant commands understand


def hide(app):
    q = _j().A['osa_quote'](app)
    out = _j().A['osa'](f'tell application "System Events" to if exists process "{q}" then\nset visible of process "{q}" to false\nreturn "ok"\nend if', timeout=5)
    return out == 'ok'


def run_steps(name, steps, state=None):
    """Run a mode's steps; returns (sentences, state) where state records what can be put back on exit."""
    from . import safety, shortcuts
    j = _j()
    state = state if state is not None else {'hidden': [], 'closed': [], 'music': False, 'volume': None, 'dark': None, 'windows': None}
    said, cmds, started = [], [], time.time()
    for step in steps:
        if not str(step).strip(): continue
        if safety.stopped_since(started): said.append('Stopped before the rest'); break
        kind, arg = step_kind(str(step))
        if kind == 'home':
            from . import home
            since = time.time()
            reply = home.handle(arg, False, scene=True)
            for row in j._load('jarvis-history.json', []):
                if row.get('t', 0) < since: continue   # what the lights/fans were, so exiting puts them back
                if row.get('kind') == 'home': state.setdefault('home', []).extend(row.get('data', {}).get('items', []))
            said.append((reply or f"Couldn't {arg}").rstrip('.'))
        elif kind == 'pause':
            said.append(j.pause_music())
        elif kind in ('close', 'hide') and (kind == 'hide' or arg.lower() in CHAT):
            if hide(arg): state['hidden'].append(arg); said.append(f'Hid {arg}' + (' (drafts are safe)' if arg.lower() in CHAT else ''))
            else: said.append(f"{arg} isn't open")
        elif kind in ('close', 'quit'):
            if safety.unsaved(arg): said.append(f'Left {arg} open: it has unsaved changes'); continue
            reply = j.A['fast'].__wrapped__(f'close {arg}')
            cmds += list(getattr(j.A['fast'], 'cmds', []) or [])
            if reply and reply.startswith('Closed '): state['closed'].append(arg)
            said.append(reply or f"Couldn't close {arg}")
        elif kind == 'volume':
            if state['volume'] is None: state['volume'] = safety.get_volume()
            safety.set_volume(int(arg), False); said.append(f'Volume {arg}%')
        elif kind == 'dark':
            if state['dark'] is None: state['dark'] = safety.get_dark()
            safety.set_dark(arg.lower() == 'on'); said.append(f"{'Dark' if arg.lower() == 'on' else 'Light'} mode")
        elif kind == 'layout':
            saved = j.layouts().get(j._key(arg))
            if not saved: said.append(f"No saved layout called {arg}"); continue
            if state['windows'] is None: state['windows'] = [w for w in j.read_windows() if w['app'] in {x['app'] for x in saved}]
            placed, _ = j.apply_layout(saved); said.append(f'{arg.capitalize()} layout ({placed} windows)')
        elif kind == 'url':
            url = arg if re.match(r'https?://', arg) else 'https://' + arg
            subprocess.run(['/usr/bin/open', url], capture_output=True, timeout=10); said.append(f'Opened {urllib.parse.urlparse(url).netloc or url}')
        elif kind == 'doc':
            path = os.path.expanduser(arg)
            if os.path.exists(path): subprocess.run(['/usr/bin/open', path], capture_output=True, timeout=10); said.append(f'Opened {os.path.basename(path)}')
            else: said.append(f"Couldn't find {os.path.basename(path)}")
        elif kind == 'shortcut':
            sc = shortcuts.find(arg) or arg
            if shortcuts.approved(sc): said.append(shortcuts.run(sc).rstrip('.'))
            else: said.append(f"Skipped the “{sc}” shortcut: say “run {sc}” once to approve it" if not shortcuts.risky(sc) else f"Skipped the “{sc}” shortcut: it can send, buy or delete, so it never runs inside a mode")
        elif kind == 'review':
            from . import agenda
            said.append(agenda.schedule('tomorrow').rstrip('.')); said.append(j.tasks_today().rstrip('.') or 'No tasks listed')
        else:
            reply = j.A['fast'].__wrapped__(arg)
            cmds += list(getattr(j.A['fast'], 'cmds', []) or [])
            if reply and re.match(r'play\b', arg, re.I): state['music'] = True
            said.append(reply or f"Couldn't {arg[0].lower() + arg[1:]} instantly")
    j.A['fast'].cmds = cmds
    return said, state


def natural(items):
    items = list(items)
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1] if items else ''


def sentence(parts):
    return ' '.join(p if p.endswith(('.', '!', '?')) else p + '.' for p in parts if p)


def enter(name, scheduled=False):
    from . import undo
    j = _j()
    found = all_modes()
    if name == 'goodnight mode' and name not in found: found[name] = list(GOODNIGHT)
    if name not in found or not found[name]:
        if name in TEMPLATES: return f"{name[0].upper() + name[1:]} isn't set up yet. Tell me {TEMPLATES[name]}. Or arrange everything and say “save my current setup as {name}”."
        return None
    said, state = run_steps(name, found[name])
    j._save(ACTIVE, {'name': name, 'started': time.time(), **state})
    undo.record(f'entered {name}', 'mode_exit', {'name': name})
    tail = ' Say “I\'m leaving” to lock up for the night.' if name == 'goodnight mode' else f' Say “exit {name}” to undo it.' if any(state.get(k) for k in ('hidden', 'closed', 'music', 'windows', 'home')) or state.get('volume') or state.get('dark') is not None else ''
    return f'{name[0].upper() + name[1:]} on. ' + sentence(said) + tail


def exit_mode(name=None):
    """Put back what the active mode changed, where feasible; says honestly what it can't restore."""
    from . import safety
    j = _j(); state = j._load(ACTIVE, {})
    if not state or (name and state.get('name') != name):
        return f"{(name or 'That mode').capitalize()} isn't on." if name else None
    said = []
    for app in state.get('hidden', []):
        j.A['osa'](f'tell application "System Events" to if exists process "{j.A["osa_quote"](app)}" then set visible of process "{j.A["osa_quote"](app)}" to true', timeout=5)
    if state.get('hidden'): said.append(f"Brought back {', '.join(state['hidden'])}")
    for app in state.get('closed', []): subprocess.run(['/usr/bin/open', '-g', '-a', app], capture_output=True, timeout=20)
    if state.get('closed'): said.append(f"Reopened {', '.join(state['closed'])} (anything unsaved before can't come back)")
    if state.get('music'): said.append(j.pause_music())
    if state.get('volume'): safety.set_volume(*state['volume']); said.append(f"Volume back to {state['volume'][0]}%")
    if state.get('dark') is not None: safety.set_dark(state['dark']); said.append(f"{'Dark' if state['dark'] else 'Light'} mode back")
    if state.get('home'):
        from . import home
        try: said.append(home.restore({'items': list({r['id']: r for r in reversed(state['home'])}.values())}).rstrip('.'))   # the earliest state of each
        except home.HomeError as e: said.append(str(e).rstrip('.'))
    if state.get('windows'):
        placed, _ = j.apply_layout(state['windows'], reopen=False); said.append(f'Put {placed} windows back')
    j._save(ACTIVE, {})
    j.A['fast'].cmds = []
    return f"{state['name'][0].upper() + state['name'][1:]} off. " + (sentence(said) if said else 'Nothing needed putting back.')


# --- editing by voice --------------------------------------------------------------------------------------
def step_for(words):
    """What to add for spoken words: this tab/page, this document, a layout, a shortcut, a website, music, or an app."""
    from . import shortcuts
    j = _j()
    w = words.strip().strip('.')
    if re.fullmatch(r"this (?:website|site|page|tab|link)", w, re.I):
        snap = j.capture()
        return f"url {snap['url']}" if snap.get('url') else None
    if re.fullmatch(r"this (?:document|file|doc)", w, re.I):
        snap = j.capture()
        doc = snap.get('doc', '')
        return f"doc {urllib.parse.unquote(doc[7:])}" if doc.startswith('file://') else None
    if re.fullmatch(r"these tabs|my tabs|all (?:my |these )?tabs", w, re.I):
        return [f'url {u}' for u in browser_tabs()] or None
    m = re.fullmatch(r"(?:my |the )?(.+?) layout", w, re.I)
    if m: return f'layout {j._key(m[1])}'
    m = re.fullmatch(r"(?:this|the|my) (?:shortcut|(.+?) shortcut)|(.+?) shortcut", w, re.I)
    if m:
        name = shortcuts.store().get('last') if not (m[1] or m[2]) else shortcuts.find(m[1] or m[2])
        return f'shortcut {name}' if name else None
    if re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", w): return f'url {w}'
    try:
        from . import home
        if home.handle(w, False, dry=True): return f'home {w}'   # "dim the theater lights to 20": a Control4 step
    except Exception: pass
    if re.match(r"(?:play|pause|volume|dark mode|open|close|quit|hide|url|doc|layout|shortcut|review|home) ", w + ' ', re.I): return w
    if w.startswith(('~', '/')): return f'doc {w}'
    if re.search(r"\bplaylist\b|\bmusic\b", w, re.I): return 'play ' + re.sub(r"\s*playlist$", '', w, flags=re.I)
    return f'open {j.A["app_named"](w) or w}' if 'app_named' in j.A else f'open {w}'


def browser_tabs():
    j = _j(); snap = j.capture(); app = snap.get('app', '')
    if app in j.CHROMIUM: out = j.A['osa'](f'tell application "{j.A["osa_quote"](app)}" to get URL of tabs of front window', timeout=5)
    elif app in ('Safari', 'Orion'): out = j.A['osa'](f'tell application "{app}" to get URL of tabs of front window', timeout=5)
    else: return []
    return [u.strip() for u in out.split(', ') if u.strip().startswith('http')][:15]


def save_current(name):
    j = _j()
    windows = j.read_windows()
    if not windows: return f'I couldn\'t see any windows. {j.LISTED} may need Accessibility access.'
    apps = list(dict.fromkeys(w['app'] for w in windows))
    saved = j._load(j.LAYOUTS, {}); saved[name.replace(' mode', '')] = windows; j._save(j.LAYOUTS, saved)
    steps = [f'open {a}' for a in apps] + [f'url {u}' for u in browser_tabs()] + [f"layout {name.replace(' mode', '')}"]
    set_mode(name, steps, f'saved your current setup as {name}')
    return f"Saved {name}: {len(apps)} apps ({', '.join(apps)}), {len(steps) - len(apps) - 1} tabs and their window positions. Say “{name}” to bring it all back."


def handle(t, live):
    j = _j()
    if live: return None   # modes act on the Mac: only on final words
    pending = j._load(j.PENDING, {})
    if pending.get('kind') == 'mode-delete' and time.time() - pending.get('t', 0) < 120 and YES.fullmatch(t):
        j._save(j.PENDING, {})
        found = all_modes(); steps = found.pop(pending['name'], None); save_modes(found)
        from . import undo
        undo.record(f"deleted {pending['name']}", 'mode_edit', {'name': pending['name'], 'previous': steps})
        return f"Deleted {pending['name']}."
    if LIST.fullmatch(t):
        found = all_modes()
        return 'Your modes: ' + ', '.join(sorted(found)) + '. Also ready to set up: ' + ', '.join(m for m in TEMPLATES if m not in found) + '; and goodnight mode.'
    m = EXIT.fullmatch(t)
    if m and _name(m[1] or m[2]) in set(all_modes()) | {'goodnight mode'} | set(TEMPLATES):
        return exit_mode(_name(m[1] or m[2]))
    m = WHENEVER.fullmatch(t)
    if m:
        name = _name(m[1])
        apps = [a.strip() for a in re.split(r",\s*|\s+and\s+", m[2]) if a.strip()]
        set_mode(name, [step_for(a) for a in apps], f'set {name}')
        return f"Done. {name[0].upper() + name[1:]} opens {natural(apps)}."
    m = SAVE_SETUP.fullmatch(t)
    if m: return save_current(_name(m[1]))
    m = CREATE.fullmatch(t)
    if m and (m[1] or m[2]):
        name = _name(m[1] or m[2])
        if name in all_modes(): return f"{name[0].upper() + name[1:]} already exists. Say “what's in {name}”."
        set_mode(name, [], f'created {name}')
        return f"Created {name}. What should it do? Say “add Notion to {name}”, “add this website to {name}” or “add my coding layout to {name}”."
    m = ADD.fullmatch(t)
    if m and not re.search(r"\b(?:tasks?|things|reminders|calendar|vocabulary|inbox)\b", m[1], re.I):
        name = _name(m[2])
        step = step_for(m[1])
        if not step: return f"I couldn't work out what “{m[1]}” is. Bring it to the front, or name the app or website."
        steps = all_modes().get(name, [])
        new = step if isinstance(step, list) else [step]
        set_mode(name, steps + [s for s in new if s not in steps], f'added {m[1]} to {name}')
        return f"Added {', '.join(new) if len(new) < 4 else f'{len(new)} tabs'} to {name}."
    m = REMOVE.fullmatch(t)
    if m:
        name = _name(m[2]); steps = all_modes().get(name)
        if steps is None: return None
        word = m[1].strip().lower()
        kept = [s for s in steps if word not in s.lower()]
        if len(kept) == len(steps): return f"{name[0].upper() + name[1:]} has no step with “{m[1]}”."
        set_mode(name, kept, f'removed {m[1]} from {name}')
        return f"Removed {', '.join(s for s in steps if s not in kept)} from {name}."
    m = INSPECT.fullmatch(t)
    if m:
        name = _name(m[1] or m[2]); steps = all_modes().get(name) or (GOODNIGHT if name == 'goodnight mode' else None)
        if steps is None: return f"{name[0].upper() + name[1:]} isn't set up yet." if name in TEMPLATES else None
        return f"{name[0].upper() + name[1:]}: " + '; '.join(steps) + '.' if steps else f"{name[0].upper() + name[1:]} is empty."
    m = DELETE.fullmatch(t)
    if m and _name(m[1]) in all_modes():
        j._save(j.PENDING, {'kind': 'mode-delete', 'name': _name(m[1]), 't': time.time()})
        return f"Delete {_name(m[1])}? Say “yes” to confirm."
    return None
