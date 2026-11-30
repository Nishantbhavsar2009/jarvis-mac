"""Phase 12: file search with Spotlight's index and metadata (mdfind). Local, no AI, nothing uploaded.

Understands a kind (PDF, presentation, spreadsheet, document, screenshot, image, video, audio, archive, code), an action
(downloaded, edited, created/took, opened) and a time ("three days ago", "yesterday", "this morning", "last week"), or a
phrase to look for inside files. Spotlight already skips folders you excluded in System Settings → Spotlight; Jarvis also
skips Library and hidden folders and anything in `jarvisSearchExclude`.
"""
import datetime as dt
import os
import re
import subprocess

LISTED = 'jarvis-files-listed.json'
KINDS = {'pdf': 'kMDItemContentType == "com.adobe.pdf"', 'pdfs': 'kMDItemContentType == "com.adobe.pdf"',
         'presentation': 'kMDItemContentTypeTree == "public.presentation"', 'slides': 'kMDItemContentTypeTree == "public.presentation"',
         'deck': 'kMDItemContentTypeTree == "public.presentation"', 'keynote': 'kMDItemContentTypeTree == "public.presentation"',
         'spreadsheet': 'kMDItemContentTypeTree == "public.spreadsheet"', 'sheet': 'kMDItemContentTypeTree == "public.spreadsheet"',
         'document': '(kMDItemContentTypeTree == "public.composite-content" || kMDItemContentTypeTree == "public.text")',
         'doc': '(kMDItemContentTypeTree == "public.composite-content" || kMDItemContentTypeTree == "public.text")',
         'essay': '(kMDItemContentTypeTree == "public.composite-content" || kMDItemContentTypeTree == "public.text")',
         'screenshot': 'kMDItemIsScreenCapture == 1', 'screen recording': 'kMDItemIsScreenCapture == 1',
         'image': 'kMDItemContentTypeTree == "public.image"', 'photo': 'kMDItemContentTypeTree == "public.image"', 'picture': 'kMDItemContentTypeTree == "public.image"',
         'video': 'kMDItemContentTypeTree == "public.movie"', 'movie': 'kMDItemContentTypeTree == "public.movie"',
         'audio': 'kMDItemContentTypeTree == "public.audio"', 'recording': 'kMDItemContentTypeTree == "public.audio"', 'song': 'kMDItemContentTypeTree == "public.audio"',
         'zip': 'kMDItemContentTypeTree == "public.archive"', 'archive': 'kMDItemContentTypeTree == "public.archive"',
         'code': 'kMDItemContentTypeTree == "public.source-code"', 'script': 'kMDItemContentTypeTree == "public.source-code"',
         'file': '', 'files': ''}
ACTION = {'downloaded': 'kMDItemDateAdded', 'saved': 'kMDItemDateAdded', 'edited': 'kMDItemContentModificationDate', 'changed': 'kMDItemContentModificationDate',
          'modified': 'kMDItemContentModificationDate', 'worked on': 'kMDItemContentModificationDate', 'took': 'kMDItemContentCreationDate',
          'made': 'kMDItemContentCreationDate', 'created': 'kMDItemContentCreationDate', 'opened': 'kMDItemLastUsedDate', 'used': 'kMDItemLastUsedDate'}
NUM = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'ten': 10, 'a couple of': 2, 'a few': 3}

_KIND = '|'.join(sorted((re.escape(k) for k in KINDS), key=len, reverse=True))
FIND = re.compile(r"(?:find|where(?:'s| is)|show me|look for|get|open)(?: me)? (?:the |that |my |all (?:the |my )?)?(?:(\w+) )?(" + _KIND + r")s?"
                  r"(?: (?:i|that i|we) (downloaded|saved|edited|changed|modified|worked on|took|made|created|opened|used))?"
                  r"(?: (?:about|on|for|called|named|related to) (.+?))?"
                  r"(?: (today|yesterday|this morning|this afternoon|this evening|last night|this week|last week|recently|(?:\w+|a couple of|a few) days? ago|(?:\w+|a couple of|a few) weeks? ago|on \w+day))?\??", re.I)
RECENT_DL = re.compile(r"(?:show|list|what are)(?: me)? (?:my )?(?:recent(?:ly)?|latest|newest) downloads?(?:ed files)?|what did i (?:just )?download(?: recently)?|recently downloaded files", re.I)
CONTAINING = re.compile(r"find (?:the |a |any )?(?:document|file|note|pdf)s? (?:containing|that (?:says|contains|mentions)|with|mentioning)(?: the (?:phrase|words?|text))? [\"“]?(.+?)[\"”]?\??", re.I)
PROJECT = re.compile(r"find (?:all )?(?:the )?(?:documents|files) (?:related to|about|for) (this project|.+)", re.I)
OPEN_N = re.compile(r"(open|reveal|show) (?:file |number |result )?(\d+)(?: in finder)?", re.I)


def _j():
    import jarvis
    return jarvis


def window(word, now=None):
    """(start, end) datetimes for a spoken time."""
    now = now or dt.datetime.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    w = (word or '').lower()
    if not w or w == 'recently': return now - dt.timedelta(days=14), now
    if w == 'today': return day, now
    if w == 'yesterday': return day - dt.timedelta(days=1), day
    if w == 'this morning': return day, day.replace(hour=12)
    if w == 'this afternoon': return day.replace(hour=12), day.replace(hour=18)
    if w == 'this evening': return day.replace(hour=17), now
    if w == 'last night': return day - dt.timedelta(hours=6), day + dt.timedelta(hours=4)
    if w == 'this week': return day - dt.timedelta(days=day.weekday()), now
    if w == 'last week': return day - dt.timedelta(days=day.weekday() + 7), day - dt.timedelta(days=day.weekday())
    m = re.fullmatch(r"(\w+|a couple of|a few) (day|week)s? ago", w)
    if m:
        n = int(m[1]) if m[1].isdigit() else NUM.get(m[1], 1)
        mid = day - dt.timedelta(days=n * (7 if m[2] == 'week' else 1))
        pad = dt.timedelta(days=1 if m[2] == 'day' else 4)
        return mid - pad, mid + dt.timedelta(days=1) + pad
    m = re.fullmatch(r"on (\w+day)", w)
    if m:
        days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
        if m[1] in days:
            back = (day.weekday() - days.index(m[1])) % 7 or 7
            return day - dt.timedelta(days=back), day - dt.timedelta(days=back - 1)
    return now - dt.timedelta(days=14), now


def iso(t):
    return f'$time.iso({t.strftime("%Y-%m-%dT%H:%M:%S")})'


def excluded(path):
    j = _j(); home = j.A['HOME']
    if path.startswith(os.path.join(home, 'Library')) or '/.' in path.replace(home, '', 1): return True
    return any(path.startswith(os.path.expanduser(x)) for x in j.A['pref']('jarvisSearchExclude', []) if isinstance(x, str))


def mdfind(query, onlyin=None, limit=8):
    j = _j()
    args = ['/usr/bin/mdfind'] + (['-onlyin', onlyin] if onlyin else ['-onlyin', j.A['HOME']]) + [query]
    try: out = subprocess.run(args, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired): return []
    paths = [p for p in out.splitlines() if p and not excluded(p)]
    def when(p):
        try: return os.stat(p).st_mtime
        except OSError: return 0
    return sorted(paths, key=when, reverse=True)[:limit]


def describe(paths, empty):
    if not paths: return empty
    _j()._save(LISTED, paths)
    home = _j().A['HOME']
    def one(i, p):
        try: t = dt.datetime.fromtimestamp(os.stat(p).st_mtime)
        except OSError: t = None
        folder = os.path.dirname(p).replace(home, '~')
        return f"{i}. {os.path.basename(p)} in {folder}" + (f", {t:%b %-d %-I:%M %p}" if t else '')
    return ' '.join(one(i, p) + '.' for i, p in enumerate(paths, 1)) + ' Say “open 1” or “show 1 in Finder”.'


def search(adjective, kind, action, about, when):
    j = _j()
    kind = (kind or 'file').lower().rstrip('s') if (kind or '').lower() not in KINDS else kind.lower()
    parts = [KINDS.get(kind, '')]
    attr = ACTION.get((action or '').lower(), 'kMDItemContentModificationDate' if when else '')
    if attr and when:
        start, end = window(when)
        parts.append(f'{attr} >= {iso(start)} && {attr} <= {iso(end)}')
    if about: parts.append(' && '.join(f'(kMDItemDisplayName == "*{w}*"cd || kMDItemTextContent == "{w}"cd)' for w in re.findall(r'\w+', about) if len(w) > 2) or '')
    query = ' && '.join(p for p in parts if p) or 'kMDItemContentModificationDate >= ' + iso(dt.datetime.now() - dt.timedelta(days=14))
    onlyin = os.path.join(j.A['HOME'], 'Downloads') if (action or '').lower() == 'downloaded' else None
    return mdfind(query, onlyin)


def recent_downloads(limit=8):
    folder = os.path.join(_j().A['HOME'], 'Downloads')
    try: entries = [e for e in os.scandir(folder) if not e.name.startswith('.')]
    except OSError: return []
    def added(e):
        st = e.stat(); return getattr(st, 'st_birthtime', st.st_mtime)
    return [e.path for e in sorted(entries, key=added, reverse=True)[:limit]]


def handle(t, live):
    j = _j()
    m = OPEN_N.fullmatch(t)
    if m:
        paths = j._load(LISTED, [])
        n = int(m[2])
        if not 0 < n <= len(paths): return None
        if live: return None
        path = paths[n - 1]
        subprocess.run(['/usr/bin/open'] + (['-R'] if m[1].lower() in ('reveal', 'show') else []) + [path], capture_output=True, timeout=10)
        return f"{'Showing' if m[1].lower() in ('reveal', 'show') else 'Opening'} {os.path.basename(path)}."
    if RECENT_DL.fullmatch(t):
        return describe(recent_downloads(), 'Your Downloads folder is empty.')
    m = CONTAINING.fullmatch(t)
    if m:
        phrase = m[1].strip()
        safe = phrase.replace('\\', '\\\\').replace('"', '\\"')   # a quote mark can't break the Spotlight query
        return describe(mdfind(f'kMDItemTextContent == "*{safe}*"cd'), f"No file I can see contains “{phrase}”. (Spotlight only indexes text it can read.)")
    m = PROJECT.fullmatch(t)
    if m:
        words = m[1]
        if words.lower() == 'this project':
            from . import knowledge
            words = knowledge.project_from_screen()
        q = ' && '.join(f'(kMDItemDisplayName == "*{w}*"cd || kMDItemTextContent == "{w}"cd)' for w in re.findall(r'\w+', words) if len(w) > 2)
        return describe(mdfind(q) if q else [], f"Nothing found for {words}.")
    m = FIND.fullmatch(t)
    if m and (m[3] or m[4] or m[5] or (m[2] or '').lower() not in ('file', 'files')):
        kind = m[2]
        return describe(search(m[1], kind, m[3], m[4], m[5]), f"I couldn't find a {kind.lower()}" + (f" you {m[3].lower()}" if m[3] else '') +
                        (f" about {m[4]}" if m[4] else '') + (f" {m[5].lower()}" if m[5] else '') + '.')
    return None
