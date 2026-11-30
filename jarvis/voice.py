"""Phase 6 voice: zero-AI listening and better recognition of the user's own words.

- Vocabulary: ~/.config/atticus/jarvis-vocabulary.json, a list of words and names Atticus.app adds to the hints it gives
  both speech engines (Apple's on-device SpeechAnalyzer context and whisper.cpp's prompt). Built locally from Jarvis's
  own data (mode, layout and note names, people you message, project folders) plus words you teach it.
- Dictation cleanup stays on this Mac unless `jarvisAIDictation` is on: Atticus's "Clean up" mode would otherwise send
  dictated text to Claude. Listening, wake word and transcription never use Claude or Codex.
"""
import os
import re
import time

VOCAB = 'jarvis-vocabulary.json'
WORDS = 'jarvis-words.json'
FIXED = ['Jarvis', 'Claude', 'Codex', 'ChatGPT', 'WhatsApp']
MAX_WORDS, MAX_LEN, REFRESH = 150, 40, 600
LEARN = re.compile(r"(?:learn|remember|add)(?: the)?(?: word| name| spelling(?: of)?)?\s+[\"“]?(.+?)[\"”]?(?:\s+to (?:your|my) (?:vocabulary|dictionary|words))?|"
                   r"(?:add|put)\s+[\"“]?(.+?)[\"”]?\s+to (?:your|my) (?:vocabulary|dictionary|words)", re.I)
FORGET_WORD = re.compile(r"(?:forget|remove|delete) the (?:word|name)\s+[\"“]?(.+?)[\"”]?(?:\s+from (?:your|my) (?:vocabulary|dictionary|words))?", re.I)
LIST_WORDS = re.compile(r"(?:what|which) words (?:do you know|have i taught you|are in your vocabulary)|(?:list|show) (?:my |your )?vocabulary", re.I)


def _j():
    import jarvis
    return jarvis


def taught():
    return [w for w in _j()._load(WORDS, []) if isinstance(w, str)]


def collect():
    """Every word worth hinting, local data only (never note values, only their names)."""
    j = _j()
    words = list(FIXED) + taught()
    try: words += [k.replace(' mode', '') for k in j.modes()]
    except Exception: pass
    words += list(j.layouts())
    words += list(j.note_index())
    try:
        from . import home
        words += home.words()   # Control4 rooms and device names
    except Exception: pass
    for row in j._load('jarvis-history.json', []):
        m = re.match(r'sent a WhatsApp to (.+)', str(row.get('what', '')))
        if m: words.append(m[1])
    projects = os.path.join(j.A['HOME'], 'Projects')
    try: words += sorted(d for d in os.listdir(projects) if not d.startswith('.') and os.path.isdir(os.path.join(projects, d)))[:40]
    except OSError: pass
    seen, out = set(), []
    for w in words:
        w = ' '.join(str(w).replace('-', ' ').replace('_', ' ').split())
        if 2 <= len(w) <= MAX_LEN and w.lower() not in seen:
            seen.add(w.lower()); out.append(w)
    return out[:MAX_WORDS]


def refresh(force=False):
    """Rewrite the vocabulary file when it is stale or something changed (cheap: one stat, a few small files)."""
    j = _j(); path = j._path(VOCAB)
    try:
        if not force and time.time() - os.path.getmtime(path) < REFRESH: return
    except OSError: pass
    words = collect()
    if j._load(VOCAB, None) != words or force:
        j._save(VOCAB, words)
    else:
        os.utime(path)


def handle(t, live):
    j = _j()
    if LIST_WORDS.fullmatch(t):
        words = taught(); j.A['fast'].cmds = []
        return ('Words you taught me: ' + ', '.join(words) + '.') if words else 'You haven\'t taught me any words yet. Say “learn the word …”.'
    m = FORGET_WORD.fullmatch(t)
    if m:
        word = m[1].strip(); words = taught()
        if word.lower() not in [w.lower() for w in words]: return None
        if live: return None
        j._save(WORDS, [w for w in words if w.lower() != word.lower()]); refresh(force=True); j.A['fast'].cmds = []
        return f'I\'ve forgotten the word “{word}”.'
    m = LEARN.fullmatch(t)
    if m:
        word = (m[1] or m[2] or '').strip().strip('.')
        # "remember my locker code is …" and "remember how to …" belong to notes and shortcuts, not words
        if not word or len(word) > MAX_LEN or len(word.split()) > 4 or re.match(r"(?:my|our|how|that|to)\b", word, re.I) or ' is ' in f' {word} ': return None
        if not (re.search(r"\b(?:word|name|spelling|vocabulary|dictionary)\b", t, re.I)): return None
        if live: return None
        words = taught()
        if word.lower() not in [w.lower() for w in words]: j._save(WORDS, words + [word])
        refresh(force=True); j.A['fast'].cmds = []
        return f'Learned “{word}”. I\'ll listen for it from your next request.'
    return None


def install(g):
    original = g['dictate_cleanup']
    def dictate_cleanup(text):
        if g['pref']('jarvisAIDictation', False): return original(text)
        return ''.join(g['dictate_fallback'](chunk) + sep for chunk, sep in g['dictate_chunks'](text)).rstrip()   # local only
    dictate_cleanup.__wrapped__ = original
    g['dictate_cleanup'] = dictate_cleanup
