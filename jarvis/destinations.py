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
        return False, 'I couldn\'t reach Reminders. Allow Jarvis to control Reminders in System Settings → Privacy & Security → Automation.'


class Things:
    """Phase 9 fills this in (official URL scheme and AppleScript)."""
    name, label, supports = 'things', 'Things', set()

    def add(self, text, **options):
        return False, 'Things isn\'t connected yet.'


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
