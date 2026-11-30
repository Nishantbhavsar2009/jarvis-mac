"""Phase 10: Apple Shortcuts through Apple's own `shortcuts` command-line tool (list and run). Local, no AI.

Jarvis can't see inside a shortcut, so a shortcut is trusted only after you approve it once by voice. Shortcuts whose
names suggest sending, posting, buying, paying or deleting ask every single time, and modes skip them (Jarvis's
"never send, buy or delete without showing you" rule). Privacy and local-only modes block shortcuts (they may use the network).
"""
import difflib
import re
import subprocess
import time

STORE = 'jarvis-shortcuts.json'   # {"approved": [...], "cache": [...], "cached_at": t, "last": name}
RISKY = re.compile(r"\b(?:send|text|message|email|mail|post|tweet|share|upload|publish|reply|delete|remove|erase|clear|buy|order|pay|purchase|"
                   r"transfer|donate|book|call|facetime)\b", re.I)
LIST = re.compile(r"(?:what|which) shortcuts do i have|(?:list|show)(?: me)? my shortcuts", re.I)
RUN = re.compile(r"(?:run|launch) (?:my |the )?(.+?)(?: shortcut)?|(?:start|do|use|open) (?:my |the )?(.+?) shortcut", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|run it|do it|go ahead))*|run it|go ahead|do it", re.I)


def _j():
    import jarvis
    return jarvis


def store():
    s = _j()._load(STORE, {})
    s.setdefault('approved', []); s.setdefault('cache', [])
    return s


def names(refresh=False):
    s = store()
    if refresh or time.time() - s.get('cached_at', 0) > 600 or not s['cache']:
        try:
            out = subprocess.run(['/usr/bin/shortcuts', 'list'], capture_output=True, text=True, timeout=10).stdout
            s['cache'], s['cached_at'] = [n.strip() for n in out.splitlines() if n.strip()], time.time()
            _j()._save(STORE, s)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return s['cache']


def find(words):
    """The shortcut a spoken name means: exact, then contained words, then a close spelling. None if unsure."""
    w = ' '.join(words.lower().replace('shortcut', '').split())
    if not w: return None
    all_ = names()
    exact = [n for n in all_ if n.lower() == w]
    if exact: return exact[0]
    contained = [n for n in all_ if w in n.lower() or all(x in n.lower() for x in w.split())]
    if len(contained) == 1: return contained[0]
    close = difflib.get_close_matches(w, [n.lower() for n in all_], n=1, cutoff=.8)
    return next((n for n in all_ if close and n.lower() == close[0]), None)


def risky(name):
    return bool(RISKY.search(name))


def approved(name):
    return name in store()['approved'] and not risky(name)


def run(name, timeout=60):
    """Run it now (caller has checked approval). Returns what to say."""
    from . import safety
    j = _j()
    if safety.privacy_on() or j.A['pref']('jarvisLocalOnly', False):
        return f"I didn't run “{name}”: privacy or local-only mode is on, and shortcuts can reach the internet."
    s = store(); s['last'] = name; j._save(STORE, s)
    try:
        r = subprocess.run(['/usr/bin/shortcuts', 'run', name], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"“{name}” is still running after {timeout} seconds; I've stopped waiting for it."
    except OSError:
        return 'I couldn\'t reach the Shortcuts app.'
    if r.returncode: return f"“{name}” didn't finish: {(r.stderr or 'Shortcuts reported an error').strip()[:160]}"
    out = (r.stdout or '').strip()
    return f"Ran “{name}”." + (f" It said: {out[:200]}" if out else '')


def handle(t, live):
    j = _j()
    if LIST.fullmatch(t):
        all_ = names(refresh=True)
        if not all_: return 'You have no shortcuts, or I couldn\'t read them.'
        return f"You have {len(all_)} shortcuts: " + ', '.join(all_[:25]) + ('…' if len(all_) > 25 else '.')
    pending = j._load(j.PENDING, {})
    if pending.get('kind') == 'shortcut' and time.time() - pending.get('t', 0) < 120 and YES.fullmatch(t):
        if live: return None
        j._save(j.PENDING, {})
        name = pending['name']
        if not risky(name):
            s = store(); s['approved'] = sorted(set(s['approved']) | {name}); j._save(STORE, s)
        j.A['fast'].cmds = []
        return run(name)
    m = RUN.fullmatch(t)
    if m:
        name = find(m[1] or m[2])
        if not name: return None   # not a shortcut name: Atticus handles the words as usual
        if live: return None
        j.A['fast'].cmds = []
        if approved(name): return run(name)
        j._save(j.PENDING, {'kind': 'shortcut', 'name': name, 't': time.time()})
        why = ('Its name suggests it sends, buys or deletes something, so I ask every time.' if risky(name) else
               'I can\'t see inside shortcuts, so I ask once; after that it runs straight away.')
        return f"Run the “{name}” shortcut? {why} Say “yes” to run it."
    return None
