"""Phase 12: optional local clipboard history. Off until you turn it on ("turn on clipboard history" or Settings).

Atticus.app checks the clipboard's change counter once a second (macOS has no clipboard-change event; reading an integer
is negligible) and hands new *text* to `atticus.py --jarvis-clip <app>` on stdin. Skipped before it is ever saved:
  - anything the copying app marked concealed/transient/auto-generated (nspasteboard.org markers that password managers use)
  - copies made in password apps (1Password, Bitwarden, Keychain Access, Passwords, …) or apps in `jarvisClipboardExclude`
  - text that looks like a one-time code, a password, a card number, an API key or token, or a private key
  - everything while privacy mode or "pause clipboard history" is on
Automatic detection can't catch every secret (a password made of ordinary words looks like ordinary text), so exclude apps
you copy secrets from. Stored in `jarvis-clipboard.db` (SQLite, 0600) with full-text search; kept `jarvisClipboardDays`
days (default 7), at most 500 items. Search and retrieval never use AI; "summarize clipboard item 2" asks first.
"""
import os
import re
import sqlite3
import subprocess
import sys
import time

DB = 'jarvis-clipboard.db'
LISTED = 'jarvis-clipboard-listed.json'
PASSWORD_APPS = {'1password', '1password 7', 'bitwarden', 'keychain access', 'passwords', 'lastpass', 'dashlane', 'keeper password manager',
                 'enpass', 'proton pass', 'nordpass', 'authy', 'google authenticator', 'raivo otp'}
MAX_ITEMS = 500

SECRETS = [
    re.compile(r"^\s*\d{4,8}\s*$"),                                                        # one-time codes
    re.compile(r"^\s*(?:\d[ -]?){13,19}\s*$"),                                              # card numbers (checked with Luhn below)
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_\w{20,}|xox[abpr]-[\w-]{10,}|"
               r"AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
]
ON = re.compile(r"(?:turn on|enable|start|resume|unpause) (?:my )?clipboard history", re.I)
OFF = re.compile(r"(?:turn off|disable|stop) (?:my )?clipboard history", re.I)
PAUSE = re.compile(r"pause (?:my )?clipboard history", re.I)
SEARCH = re.compile(r"(?:search|look through) (?:my )?clipboard(?: history)? for (.+)|(?:find|what was) (?:the |that )?(?:code snippet|snippet|link|url|text|thing) (?:i copied )?(?:with|about|containing|for) (.+)|"
                    r"find (?:the |that )?(?:code snippet|snippet) (.+)", re.I)
RECENT = re.compile(r"what did i copy(?: recently| earlier| today| before)?|(?:show|list)(?: me)? (?:my )?clipboard(?: history)?|recent clipboard(?: items)?", re.I)
RESTORE = re.compile(r"(?:copy|put|bring) (?:clipboard )?item (\d+) back|(?:restore|get back|recopy) (?:clipboard )?item (\d+)|copy (?:number )?(\d+) again", re.I)
DELETE = re.compile(r"(?:delete|remove|forget) clipboard item (\d+)", re.I)
CLEAR = re.compile(r"(?:clear|erase|wipe|delete) (?:my |all (?:my )?)?clipboard history", re.I)
SUMMARIZE = re.compile(r"summari[sz]e (?:clipboard item|item) (\d+)", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|do it|delete it|clear it|go ahead))*|go ahead|do it", re.I)


def _j():
    import jarvis
    return jarvis


def db():
    j = _j(); path = j._path(DB)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    new = not os.path.exists(path)
    c = sqlite3.connect(path, timeout=5)
    if new: os.chmod(path, 0o600)
    try: c.execute('select count(*) from sqlite_master').fetchone()
    except sqlite3.DatabaseError:   # damaged database: set it aside (kept for recovery) and start a fresh one
        c.close(); os.replace(path, path + f'.corrupt-{int(time.time())}')
        c = sqlite3.connect(path, timeout=5); os.chmod(path, 0o600)
    c.execute('create table if not exists clips(id integer primary key, text text, app text, t real)')
    c.execute('create virtual table if not exists clips_fts using fts5(text, content="clips", content_rowid="id")')
    return c


def luhn(digits):
    d = [int(x) for x in re.sub(r'\D', '', digits)][::-1]
    return len(d) >= 13 and sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d)) % 10 == 0


def looks_secret(text):
    s = text.strip()
    if not s: return True
    for i, p in enumerate(SECRETS):
        if p.search(s): return i != 1 or luhn(s)
    # one "word" mixing upper, lower, digits and symbols, 10-64 long: likely a password or token
    if ' ' not in s and 10 <= len(s) <= 64 and sum(bool(re.search(p, s)) for p in (r'[a-z]', r'[A-Z]', r'\d', r'[^\w]')) >= 3 and not re.match(r'https?://', s):
        return True
    return False


def collecting():
    from . import safety
    j = _j()
    return j.A['pref']('jarvisClipboard', False) and not j.A['pref']('jarvisClipboardPaused', False) and not safety.privacy_on()


def capture(text, app=''):
    """One copied text from Atticus.app. Returns True when it was kept."""
    j = _j()
    if not collecting() or not text or len(text) > 20000: return False
    excluded = {a.lower() for a in j.A['pref']('jarvisClipboardExclude', []) if isinstance(a, str)} | PASSWORD_APPS
    if app.lower() in excluded or looks_secret(text): return False
    now = time.time()
    with db() as c:
        last = c.execute('select text from clips order by id desc limit 1').fetchone()
        if last and last[0] == text: return False
        cur = c.execute('insert into clips(text, app, t) values (?,?,?)', (text, app, now))
        c.execute('insert into clips_fts(rowid, text) values (?,?)', (cur.lastrowid, text))
        keep_after = now - 86400 * int(j.A['pref']('jarvisClipboardDays', 7))
        old = c.execute('select id, text from clips where t < ? or id <= (select max(id) from clips) - ?', (keep_after, MAX_ITEMS)).fetchall()
        for row_id, old_text in old:
            c.execute("insert into clips_fts(clips_fts, rowid, text) values ('delete', ?, ?)", (row_id, old_text))
            c.execute('delete from clips where id = ?', (row_id,))
    return True


def rows(query='', limit=8):
    with db() as c:
        if query:
            terms = ' OR '.join(f'"{w}"*' for w in re.findall(r'[\w.]+', query.lower()) if len(w) > 1)
            if not terms: return []
            try: return c.execute('select clips.id, clips.text, clips.app, clips.t from clips_fts join clips on clips.id = clips_fts.rowid '
                                  'where clips_fts match ? order by bm25(clips_fts), clips.t desc limit ?', (terms, limit)).fetchall()
            except sqlite3.OperationalError: return []
        return c.execute('select id, text, app, t from clips order by t desc limit ?', (limit,)).fetchall()


def describe(found, empty):
    if not found: return empty
    _j()._save(LISTED, [r[0] for r in found])
    def one(i, r):
        text = ' '.join(r[1].split())
        return f"{i}. “{text[:80]}{'…' if len(text) > 80 else ''}”" + (f" from {r[2]}" if r[2] else '')
    return ' '.join(one(i, r) + '.' for i, r in enumerate(found, 1)) + ' Say “copy item 1 back”.'


def listed(n):
    ids = _j()._load(LISTED, [])
    return ids[n - 1] if 0 < n <= len(ids) else None


def get(row_id):
    with db() as c:
        return c.execute('select id, text, app, t from clips where id = ?', (row_id,)).fetchone()


def handle(t, live):
    j = _j()
    if live: return None
    pending = j._load(j.PENDING, {})
    if pending.get('kind') in ('clip-delete', 'clip-clear') and time.time() - pending.get('t', 0) < 120 and YES.fullmatch(t):
        j._save(j.PENDING, {})
        with db() as c:
            if pending['kind'] == 'clip-clear':
                c.execute('delete from clips'); c.execute("insert into clips_fts(clips_fts) values ('delete-all')")
                return 'Clipboard history cleared.'
            row = c.execute('select id, text from clips where id = ?', (pending['id'],)).fetchone()
            if not row: return 'That item is already gone.'
            c.execute("insert into clips_fts(clips_fts, rowid, text) values ('delete', ?, ?)", row); c.execute('delete from clips where id = ?', (row[0],))
        return 'Deleted it.'
    if PAUSE.fullmatch(t):
        print('⚙ jarvisClipboardPaused true', flush=True); j.A['save_pref']('jarvisClipboardPaused', True)
        return 'Clipboard history paused. Say “resume clipboard history” to carry on.'
    if ON.fullmatch(t):
        for k, v in (('jarvisClipboard', 'true'), ('jarvisClipboardPaused', 'false')):
            print(f'⚙ {k} {v}', flush=True); j.A['save_pref'](k, v == 'true')
        return ('Clipboard history is on. I keep copied text for 7 days on this Mac only, and skip anything that looks like a password, '
                'a code or a card number, and copies from password apps. Detection isn\'t perfect, so avoid copying secrets from other apps.')
    if OFF.fullmatch(t):
        print('⚙ jarvisClipboard false', flush=True); j.A['save_pref']('jarvisClipboard', False)
        return 'Clipboard history is off. What\'s saved stays until you say “clear my clipboard history”.'
    if CLEAR.fullmatch(t):
        j._save(j.PENDING, {'kind': 'clip-clear', 't': time.time()})
        return 'Clear your whole clipboard history? Say “yes” to confirm.'
    m = DELETE.fullmatch(t)
    if m:
        row_id = listed(int(m[1]))
        if not row_id: return 'Which one? Say “what did I copy” first.'
        row = get(row_id)
        j._save(j.PENDING, {'kind': 'clip-delete', 'id': row_id, 't': time.time()})
        return f"Delete “{' '.join(row[1].split())[:60]}” from your clipboard history? Say “yes”." if row else 'That item is already gone.'
    if RECENT.fullmatch(t):
        if not j.A['pref']('jarvisClipboard', False) and not rows(): return 'Clipboard history is off. Say “turn on clipboard history” to start it.'
        return describe(rows(), 'Nothing saved yet.')
    m = SEARCH.fullmatch(t)
    if m:
        q = (m[1] or m[2] or m[3]).strip(' ?.')
        return describe(rows(q), f"Nothing in your clipboard history matches {q}.")
    m = RESTORE.fullmatch(t)
    if m:
        row = get(listed(int(m[1] or m[2] or m[3])) or 0)
        if not row: return 'Which one? Say “what did I copy” first.'
        subprocess.run(['/usr/bin/pbcopy'], input=row[1], text=True, timeout=5)
        return f"Copied back: “{' '.join(row[1].split())[:60]}”. Paste it wherever you like."
    m = SUMMARIZE.fullmatch(t)
    if m:
        row = get(listed(int(m[1])) or 0)
        if not row: return 'Which one? Say “what did I copy” first.'
        from . import comms
        return comms.ask_consent(t, 'that clipboard item', row[1], 'Summarizing it')
    return None


def main_capture():
    """`atticus.py --jarvis-clip <app>`: text on stdin."""
    app = sys.argv[2] if len(sys.argv) > 2 else ''
    capture(sys.stdin.read(), app)
