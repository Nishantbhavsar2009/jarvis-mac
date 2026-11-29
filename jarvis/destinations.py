"""Where captured tasks go: one small adapter per app, so new destinations plug in without touching capture code.

Each adapter: name, label, supports (set of 'add', 'list', 'complete'), add(text, **options) -> (ok, external_id or reason).
Default task destination: setting `jarvisTaskDestination` ("reminders" or "things"); "… to Things" / "… to Reminders"
overrides one capture. Future You has no supported import interface yet (Phase 13), so it reports that honestly and
the item waits in Jarvis's local inbox instead.
"""


def _j():
    import jarvis
    return jarvis


class Reminders:
    name, label, supports = 'reminders', 'Reminders', {'add', 'list', 'complete'}
    SCRIPT = 'on run argv\ntell application "Reminders" to return id of (make new reminder with properties {name:item 1 of argv})\nend run'

    def add(self, text, **options):
        made = _j().A['osa'](self.SCRIPT, text)
        if made.startswith('x-apple-reminder'): return True, made
        return False, f'I couldn\'t reach Reminders. Allow {_j().LISTED} to control Reminders in System Settings → Privacy & Security → Automation.'


class Things:
    """Things 3 through its official interfaces: the things:/// URL scheme to add (no permission prompt, Things stays in the
    background), and its AppleScript dictionary to read the Today list and complete to-dos (macOS asks once to allow it).
    Options: list (a project or area name), when (today, tomorrow, evening, anytime, someday, or a date), notes."""
    name, label, supports = 'things', 'Things', {'add', 'list', 'complete'}
    WHEN = {'today': 'today', 'tomorrow': 'tomorrow', 'this evening': 'evening', 'tonight': 'evening', 'evening': 'evening',
            'someday': 'someday', 'anytime': 'anytime', 'next week': None}

    def installed(self):
        import os
        return any(os.path.exists(p) for p in ('/Applications/Things3.app', os.path.expanduser('~/Applications/Things3.app')))

    def add(self, text, **options):
        import subprocess, urllib.parse, datetime
        if not self.installed(): return False, 'Things isn\'t installed.'
        params = {'title': text, 'reveal': 'false', 'show-quick-entry': 'false'}
        when = (options.get('when') or '').lower()
        if when == 'next week': params['when'] = (datetime.date.today() + datetime.timedelta(days=7 - datetime.date.today().weekday())).isoformat()
        elif self.WHEN.get(when): params['when'] = self.WHEN[when]
        if options.get('list'): params['list'] = options['list']
        if options.get('notes'): params['notes'] = options['notes'][:2000]
        url = 'things:///add?' + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        r = subprocess.run(['/usr/bin/open', '-g', url], capture_output=True, timeout=10)
        return (True, '') if r.returncode == 0 else (False, 'Things didn\'t accept it.')

    def today(self):
        out = _j().A['osa']('tell application "Things3" to return name of to dos of list "Today"', timeout=10)
        if out == '' and not self.installed(): return False, 'Things isn\'t installed.'
        return True, [x.strip() for x in out.split(', ') if x.strip()]

    def complete(self, words):
        ok, items = self.today()
        hits = [i for i in items if words.lower() in i.lower()] if ok else []
        if not hits: return None
        if len(hits) > 1: return f"Which one? {'; '.join(hits[:4])}."
        out = _j().A['osa']('on run argv\ntell application "Things3"\nset status of (first to do of list "Today" whose name is item 1 of argv) to completed\n'
                            'return "ok"\nend tell\nend run', hits[0], timeout=10)
        if out != 'ok': return f"I couldn't complete “{hits[0]}” in Things."
        from . import undo
        undo.record(f'completed “{hits[0]}” in Things', 'things_done', {'name': hits[0]})
        return f"Completed “{hits[0]}” in Things."


class FutureYou:
    name, label, supports = 'future-you', 'Future You', set()

    def add(self, text, **options):
        return False, 'Future You has no supported way for other apps to add items yet, so I kept it in your Jarvis inbox, marked for Future You.'


ADAPTERS = {a.name: a for a in (Reminders(), Things(), FutureYou())}


def get(name):
    return ADAPTERS.get(name)


def default_task():
    name = _j().A['pref']('jarvisTaskDestination', 'reminders')
    return ADAPTERS.get(name) or ADAPTERS['reminders']


def named_in(text):
    """An explicit destination in the words ("… to Things", "in Reminders", "to Future You"), or None."""
    import re
    m = re.search(r"\b(?:to|in|into|on)\s+(?:my\s+)?(things(?:\s*3)?|reminders?|future\s*you)\b", text, re.I)
    if not m: return None
    word = m[1].lower().replace(' ', '')
    return ADAPTERS['things'] if word.startswith('things') else ADAPTERS['future-you'] if word.startswith('future') else ADAPTERS['reminders']
