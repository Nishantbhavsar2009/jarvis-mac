"""Undo for Jarvis's own actions: a short local history of what was done and how to reverse it.

Every entry says honestly whether it can be undone. Values that are secrets (note contents) are never written here:
they wait in the Keychain under a one-time account instead.
"""
import os
import time
import uuid

from . import keychain

HISTORY = 'jarvis-history.json'
KEEP = 50
UNDO_SERVICE = 'Jarvis Undo'


def _j():
    import jarvis
    return jarvis


def entries():
    rows = _j()._load(HISTORY, [])
    return [r for r in rows if isinstance(r, dict) and r.get('what')]


def record(what, kind=None, data=None, reversible=True, secret=None):
    """Note an action. kind/data say how to reverse it; secret (e.g. an old note value) goes to the Keychain."""
    j = _j()
    row = {'id': uuid.uuid4().hex[:12], 't': time.time(), 'what': what, 'kind': kind, 'data': data or {}, 'reversible': bool(reversible and kind)}
    if secret is not None:
        keychain.set(row['id'], secret, UNDO_SERVICE); row['data']['secret'] = True
    rows = entries() + [row]
    for old in rows[:-KEEP]:
        if old.get('data', {}).get('secret'): keychain.delete(old['id'], UNDO_SERVICE)
    j._save(HISTORY, rows[-KEEP:])
    return row


def last():
    rows = [r for r in entries() if not r.get('undone')]
    return rows[-1] if rows else None


def mark_undone(row):
    j = _j()
    j._save(HISTORY, [{**r, 'undone': True} if r['id'] == row['id'] else r for r in entries()])
    if row.get('data', {}).get('secret'): keychain.delete(row['id'], UNDO_SERVICE)


def undo(row):
    """Reverse one entry. Returns what the user hears; never claims more than was done."""
    j = _j()
    if not row.get('reversible'):
        return f"I can't undo that: {row['what']}. " + row.get('data', {}).get('hint', 'It is not reversible.')
    kind, d = row['kind'], row['data']
    secret = keychain.get(row['id'], UNDO_SERVICE) if d.get('secret') else None
    if kind == 'note_set':
        if d.get('had'): j.note_store(d['key'], secret or '')
        else: j.note_drop(d['key'])
        said = f"Your {d['key']} is back to what it was." if d.get('had') else f"I forgot the new note: {d['key']}."
    elif kind == 'note_forget':
        if secret is None: return "I couldn't find the old value in the Keychain, so I can't bring that note back."
        j.note_store(d['key'], secret); said = f"Your {d['key']} note is back."
    elif kind == 'task_add':
        out = j.A['osa']('on run argv\ntell application "Reminders"\nset r to (first reminder whose id is item 1 of argv)\nif completed of r is false then\n'
                         'delete r\nreturn "ok"\nend if\nend tell\nreturn "done"\nend run', d['id'], timeout=15)
        if out == 'done': return f"“{d['name']}” is already marked done in Reminders, so I left it."
        if out != 'ok': return f"I couldn't find “{d['name']}” in Reminders anymore."
        said = f"Removed “{d['name']}” from your tasks."
    elif kind == 'job_add':
        j.remove_job(d['id']); said = 'Cancelled that schedule.'
    elif kind == 'job_remove':
        j.add_job({k: v for k, v in d['row'].items() if k not in ('id', 'created', 'last')}); said = 'The schedule is back.'
    elif kind == 'layout_save':
        saved = j._load(j.LAYOUTS, {})
        if d.get('previous') is None: saved.pop(d['name'], None)
        else: saved[d['name']] = d['previous']
        j._save(j.LAYOUTS, saved)
        said = f"The {d['name']} layout is back to before." if d.get('previous') is not None else f"Removed the new {d['name']} layout."
    elif kind == 'layout_delete':
        saved = j._load(j.LAYOUTS, {}); saved[d['name']] = d['windows']; j._save(j.LAYOUTS, saved); said = f"The {d['name']} layout is back."
    elif kind == 'windows':
        placed, _ = j.apply_layout(d['windows'], reopen=False)
        said = f"Put {placed} window{'s' if placed != 1 else ''} back where they were."
        if d.get('opened'): said += f" I left {', '.join(d['opened'])} open."
    elif kind == 'brain':
        print(f"⚙ client {d['previous']}", flush=True); j.A['save_pref']('client', d['previous'])
        said = f"Back to {j.BRAINS.get(d['previous'], d['previous'])} as my main brain."
    elif kind == 'knowledge_add':
        from . import knowledge
        row = knowledge.get(d['id'])
        if not row: return 'That item is already gone.'
        knowledge.delete_item(d['id']); said = f"Removed “{row['text'][:60]}”."
    elif kind == 'knowledge_delete':
        from . import knowledge
        knowledge.restore_item(d['row']); said = f"Brought back “{d['row']['text'][:60]}”."
    elif kind == 'knowledge_edit':
        from . import knowledge
        knowledge.update_text(d['id'], d['text']); said = f"Changed it back to “{d['text'][:60]}”."
    elif kind == 'trigger_add':
        from . import reminders
        reminders.save_triggers([t for t in reminders.triggers() if t['id'] != d['id']]); said = 'Cancelled that reminder.'
    elif kind == 'reminder_done':
        out = j.A['osa']('on run argv\ntell application "Reminders" to set completed of (first reminder whose id is item 1 of argv) to false\nreturn "ok"\nend run', d['id'], timeout=15)
        if out != 'ok': return f"I couldn't reopen “{d['name']}” in Reminders."
        said = f"“{d['name']}” is open again."
    elif kind == 'things_done':
        out = j.A['osa']('on run argv\ntell application "Things3" to set status of (first to do whose name is item 1 of argv) to open\nreturn "ok"\nend run', d['name'], timeout=15)
        if out != 'ok': return f"I couldn't reopen “{d['name']}” in Things."
        said = f"“{d['name']}” is open again in Things."
    elif kind == 'mode_exit':
        from . import workspace
        return_text = workspace.exit_mode(d['name'])
        mark_undone(row); return return_text or f"{d['name']} isn't on anymore."
    elif kind == 'mode_edit':
        from . import workspace
        found = workspace.all_modes()
        if d.get('previous') is None: found.pop(d['name'], None)
        else: found[d['name']] = d['previous']
        workspace.save_modes(found); said = f"{d['name'][0].upper() + d['name'][1:]} is back to how it was."
    elif kind == 'pref':
        print(f"⚙ {d['key']} {d['previous']}", flush=True); j.A['save_pref'](d['key'], d['previous'])
        said = 'Put that setting back.'
    elif kind == 'volume':
        from . import safety
        safety.set_volume(d['volume'], d['muted']); said = f"Volume is back to {d['volume']}%" + (' and muted.' if d['muted'] else '.')
    elif kind == 'dark':
        from . import safety
        safety.set_dark(d['previous']); said = f"{'Dark' if d['previous'] else 'Light'} mode is back."
    elif kind == 'apps_closed':
        for app in d['apps']: j.subprocess.run(['/usr/bin/open', '-g', '-a', app], capture_output=True, timeout=20)
        said = f"Reopened {', '.join(d['apps'])}. Anything that wasn't saved in them before can't be brought back."
        if d.get('music'):
            j.A['osa']('repeat with a in {"Spotify", "Music"}\nif application a is running then tell application a to pause\nend repeat', timeout=5)
            said += ' Music paused.'
    elif kind == 'flashcard':
        from . import study
        said = 'Removed that flashcard.' if study.remove(d['id']) else 'That flashcard is already gone.'
    elif kind == 'countdown':
        from . import tools
        j._save(tools.COUNTDOWNS, [c for c in tools.countdowns() if c['name'] != d['name']])
        said = f"Removed the countdown to your {d['name']}."
    elif kind == 'habit':
        from . import habits
        said = 'Removed that from your habit log.' if habits.remove(d['id']) else 'That entry is already gone.'
    elif kind == 'expense':
        from . import expenses
        said = 'Removed that expense.' if expenses.remove(d['id']) else 'That expense is already gone.'
    elif kind == 'awake':
        from . import macx
        said = 'Your Mac can sleep normally again.' if macx.stop() else 'Your Mac was already sleeping normally.'
    elif kind == 'home':
        from . import home
        try: said = home.restore(d)
        except home.HomeError as e: return str(e)
    else:
        return "I don't know how to undo that."
    mark_undone(row)
    return said
