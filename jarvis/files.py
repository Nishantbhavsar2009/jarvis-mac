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
OPEN_NAME = re.compile(r"(?:open|pull up|bring up|show me)(?: up)? (my |the |that |our )?(.+?)(?: (?:in|with|using) ([\w .'-]+?))?\??", re.I)
FOLDERS = {'downloads': 'Downloads', 'documents': 'Documents', 'desktop': 'Desktop', 'pictures': 'Pictures', 'photos folder': 'Pictures',
           'movies': 'Movies', 'music folder': 'Music', 'home': '', 'home folder': '', 'applications': 'Applications', 'projects': 'Projects'}
NAMES = 'jarvis-files-names.json'      # the user's own words → the file they picked ("resume" → ~/Documents/CV 2026.pdf)
PICKING = 'jarvis-files-picking.json'  # the words behind the last numbered list, so "open 2" also teaches them
FILE_WORDS = re.compile(r"\b(?:file|folder|document|doc|docs|notes|pdf|essay|resume|cv|spreadsheet|presentation|slides|deck|photo|picture|screenshot|project)s?\b", re.I)
NOT_FILES = re.compile(r"\b(?:mode|app|website|site|tab|tabs|window|settings|preferences|url|link|light|lights|lamp|fan|fans|ac|curtains?|blinds?|blackout|shades?|"
                       r"email|emails|mail|inbox|messages?|whatsapp|calendar|reminders|music|spotify|youtube|google|browser|chat|clipboard|scratchpad)\b", re.I)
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


def apps():
    """Installed app names, lower case → real name (a few ms: three folder listings)."""
    found = {}
    for folder in ('/Applications', '/System/Applications', '/System/Applications/Utilities', os.path.join(_j().A['HOME'], 'Applications')):
        try: found.update({n[:-4].lower(): n[:-4] for n in os.listdir(folder) if n.endswith('.app')})
        except OSError: pass
    return found


def _clean(words):
    w = re.sub(r"\b(?:file|folder|document|doc|pdf)s?\b|[\"“”?.!]", ' ', words, flags=re.I)
    return ' '.join(w.split()).lower()


def _open(path, app=None):
    subprocess.run(['/usr/bin/open'] + (['-a', app] if app else []) + [path], capture_output=True, timeout=10)


CODE_EXT = {'.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.py', '.swift', '.json', '.map', '.d', '.css', '.scss', '.html', '.go', '.rs', '.java',
            '.kt', '.c', '.h', '.cpp', '.rb', '.php', '.sh', '.lock', '.yml', '.yaml', '.toml', '.xml', '.plist', '.pyc'}
NOISE = re.compile(r"/(?:node_modules|\.git|\.venv|venv|site-packages|__pycache__|build|dist|DerivedData|\.next|Pods|vendor)(?:/|$)")


def _rank(p, words):
    """Exact name first; people's documents before code; shallow before deep; then most recently used."""
    stem, ext = os.path.splitext(os.path.basename(p))
    try: used = os.stat(p).st_atime
    except OSError: used = 0
    depth = p.replace(_j().A['HOME'], '', 1).count('/')
    return (ext.lower() in CODE_EXT, depth > 4, stem.lower() != words, depth, -used)


def by_name(words, folder=False):
    """Files and folders whose name holds every spoken word, best first (see _rank)."""
    terms = [w.replace('"', '') for w in re.findall(r"[\w'-]+", words) if len(w) > 1]
    if not terms: return []
    q = ' && '.join(f'kMDItemDisplayName == "*{w}*"cd' for w in terms) + (' && kMDItemContentType == "public.folder"' if folder else '')
    paths = [p for p in mdfind(q, limit=80) if not NOISE.search(p)]
    return sorted(paths, key=lambda p: _rank(p, words))[:6]


def best(hits, words):
    """The one clear winner, or None: a single hit, or a top hit that beats the next on kind (not code, not buried deep),
    on an exact name, or on an exact name fewer folders deep."""
    if len(hits) == 1: return hits[0]
    a, b = _rank(hits[0], words), _rank(hits[1], words)
    if a[2] and any(not _rank(p, words)[2] for p in hits): return None   # something has exactly that name: don't guess past it
    if a[:3] < b[:3] or (not a[2] and a[:4] < b[:4]): return hits[0]
    return None


def open_by_name(t, live):
    """"open my resume", "open the Jarvis folder", "open my physics notes in Pages". None when it isn't a file ask."""
    m = OPEN_NAME.fullmatch(t)
    if not m or re.match(r"(?:file |number |result )?\d+\b", m[2], re.I): return None
    j = _j(); said = m[2].strip(); app_words = (m[3] or '').strip()
    known = apps(); app = None
    if app_words:
        app = known.get(app_words.lower()) or known.get(re.sub(r"^the ", '', app_words.lower()))
        if not app: said, app_words = f'{said} in {app_words}', ''   # "open the notes in biology": part of the name
    words = _clean(said)
    if not words or words in known or NOT_FILES.search(words) or re.search(r"\w\.(?:com|org|net|io|in|ai|dev|edu)\b|://", said): return None
    names = j._load(NAMES, {})
    wanted_folder = bool(re.search(r"\bfolder\b", said, re.I))
    path = names.get(words) if isinstance(names.get(words), str) and os.path.exists(names.get(words)) else None
    if path is None and words in FOLDERS and (wanted_folder or m[1]): path = os.path.join(j.A['HOME'], FOLDERS[words]).rstrip('/')
    if path is None:
        if not (m[1] or FILE_WORDS.search(said)): return None   # "open Safari"-like asks stay with Atticus
        try:
            from . import home
            if words in {w.lower() for w in home.words()}: return None   # a Control4 room or device name
        except Exception: pass
        hits = by_name(words, wanted_folder)
        if not hits and re.search(r"\bnotes?\b", words): hits = by_name(re.sub(r"\s*\bnotes?\b\s*", ' ', words).strip(), wanted_folder)   # "my physics notes"
        if not hits: return f"I couldn't find a file or folder called “{words}”." if FILE_WORDS.search(said) else None
        path = best(hits, words)
        if path is None:
            if live: return None
            j._save(PICKING, {'words': words, 'paths': hits, 'app': app})
            return describe(hits, '').replace('Say “open 1”', 'Which one? Say “open 1”') + ' I\'ll remember your pick.'
    if live: return None
    _open(path, app)
    return f"Opening {os.path.basename(path) or path}" + (f" in {app}" if app else '') + '.'


def handle(t, live):
    j = _j()
    m = OPEN_N.fullmatch(t)
    if m:
        paths = j._load(LISTED, [])
        n = int(m[2])
        if not 0 < n <= len(paths): return None
        if live: return None
        path = paths[n - 1]
        picking = j._load(PICKING, {})
        if m[1].lower() == 'open' and picking.get('paths') == paths and picking.get('words'):   # "open 2" after "open my resume": learn it
            names = j._load(NAMES, {}); names[picking['words']] = path; j._save(NAMES, names); j._save(PICKING, {})
            _open(path, picking.get('app'))
            return f"Opening {os.path.basename(path)}. Next time “{picking['words']}” opens it straight away."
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
        if live and t.lower().startswith('open'): return None   # partial words must not replace the numbered list
        if t.lower().startswith('open') and m[1] and m[1].lower() not in ('last', 'latest', 'newest', 'recent') and not (m[3] or m[5]):
            done = open_by_name(t, live)   # "open my resume pdf": a name, not a kind
            if done is not None: return done
        if t.lower().startswith('open') and (m[1] or '').lower() in ('last', 'latest', 'newest', 'recent'):
            hits = search(m[1], kind, m[3], m[4], m[5])
            if hits and not live: _open(hits[0]); return f"Opening {os.path.basename(hits[0])}."
        return describe(search(m[1], kind, m[3], m[4], m[5]), f"I couldn't find a {kind.lower()}" + (f" you {m[3].lower()}" if m[3] else '') +
                        (f" about {m[4]}" if m[4] else '') + (f" {m[5].lower()}" if m[5] else '') + '.')
    return open_by_name(t, live)
