"""Phase 7.5: speed fixes found by profiling (see docs/jarvis-phase7.5.md for the measurements).

1. Claude Code's working folder. Atticus starts every main-ask Claude worker (and the meeting copilot's) in the system temp
   folder. Claude Code indexes its working folder with ripgrep at start-up; on this Mac that folder held ~97,000 entries
   (28 GB), costing 7-15 s of CPU on every key press and slowing everything running beside it. Jarvis starts those
   workers in a small empty folder of their own instead (agents keep their own task folders, unchanged).
2. Instant answers never wait for the speculative front-window read (see install()).
"""
import os
import tempfile
import re
import threading

_quiet_dir = None
_lock = threading.RLock()
answered = threading.Event()   # set when a request was answered locally (no AI)


def quiet_dir():
    """An empty folder for Claude Code to start in (created once, private)."""
    global _quiet_dir
    if _quiet_dir is None:
        path = os.path.join(tempfile.gettempdir(), 'jarvis-claude-cwd')
        os.makedirs(path, mode=0o700, exist_ok=True)
        _quiet_dir = path
    return _quiet_dir


class _TempProxy:
    """The tempfile module, except gettempdir() names the quiet folder: used only while a Claude worker starts."""
    def __init__(self, real): self._real = real
    def gettempdir(self): return quiet_dir()
    def __getattr__(self, name): return getattr(self._real, name)


def install(g):
    real = g['tempfile']
    proxy = _TempProxy(real)

    def scoped(name):
        original = g[name]
        def wrapper(*args, **kw):
            with _lock:   # only these calls see the proxy, and only while they build the command line
                g['tempfile'] = proxy
                try: return original(*args, **kw)
                finally: g['tempfile'] = real
        wrapper.__wrapped__ = original
        wrapper.__dict__.update(original.__dict__)
        g[name] = wrapper

    for name in ('start_claude', 'meeting_process'):
        if name in g: scoped(name)

    # 1b. Memory saver. Atticus starts a ~340 MB Claude worker at every key press so AI answers begin ~1 s sooner. It is skipped
    #     when macOS reports memory pressure, or always with memory saver on; run() then starts one only if an AI is needed.
    if 'start_ai' in g:
        original_start_ai = g['start_ai']
        def start_ai(*args, **kw):
            if not warm_worker_wanted(g): return None
            return original_start_ai(*args, **kw)
        start_ai.__wrapped__ = original_start_ai
        g['start_ai'] = start_ai
    g['jarvis_pi_stream'] = pi_stream

    # 2. The front-window read starts at key-down in case an AI needs it. Atticus's instant path then waits for it to finish
    #    (up to ~1-3 s, it launches the app binary). When the answer is local, the read is abandoned instead: it runs in its
    #    own daemon thread, and this placeholder (non-empty text, so no screenshot is started) is returned at once.
    if 'window_summary' in g:
        original_summary = g['window_summary']
        def window_summary(app=''):
            box = {}
            worker = threading.Thread(target=lambda: box.setdefault('summary', original_summary(app)), daemon=True)
            worker.start()
            while worker.is_alive() and not answered.is_set():
                worker.join(.02)
            return box.get('summary') or {'app': app, 'text': '(not read: answered locally)'}
        window_summary.__wrapped__ = original_summary
        g['window_summary'] = window_summary

    # 2b. Preload. Each ask is a fresh Python started at key-down that waits for the words. Loading Jarvis's modules (~300
    #     patterns to compile, ~0.1 s) used to happen after release; now it overlaps the user's speech in a daemon thread.
    import sys
    if sys.argv[1:] == ['--wait']:
        threading.Thread(target=preload, daemon=True).start()


PRELOAD = ('safety', 'knowledge', 'focus', 'habits', 'recap', 'study', 'comms', 'files', 'clipboard', 'monitor', 'coding', 'guide',
           'timers', 'tools', 'calc', 'science', 'fun', 'expenses', 'macx', 'voice', 'reminders', 'agenda', 'home', 'quick', 'system',
           'proactive', 'undo', 'contacts')


def preload():
    import importlib
    for name in PRELOAD:
        try: importlib.import_module('jarvis.' + name)
        except Exception: pass   # a missing or broken module shows up (and is logged) when it is really used


# 3. Codex (Pi) streaming. Atticus showed Pi's answer only when it was complete (5-6 s); Pi streams its words from ~2 s.
#    A one-line hook in run_pi passes each event here; this emits the same lines the Claude path does:
#    "…" (text so far, for the box) and "♬" (complete sentences so far, for read-aloud).
_pi = {'text': '', 'shown': '', 'spoken': ''}


def pi_reset():
    _pi.update(text='', shown='', spoken='')


def pi_stream(event):
    import jarvis
    g = jarvis.A
    say = g['say']
    kind = event.get('type')
    ev = event.get('assistantMessageEvent') if isinstance(event.get('assistantMessageEvent'), dict) else {}
    if kind == 'tool_execution_start' or ev.get('type') == 'text_start':   # text before a tool call was a note, not the answer
        if _pi['shown']: say('…', '')
        if _pi['spoken']: say('♬!', '')
        pi_reset(); return
    if ev.get('type') != 'text_delta' or not isinstance(ev.get('delta'), str): return
    _pi['text'] += ev['delta']
    commit = os.environ.get('ATTICUS_COMMIT')
    if commit and not os.path.exists(commit): return   # words not confirmed yet: show nothing
    answer = g['SPENT'].sub('', _pi['text']) if 'SPENT' in g else _pi['text']
    if g['pref']('showAnswers', 'stream') == 'stream':
        text = g['streamed_answer'](answer)
        if text != _pi['shown']: say('…', text); _pi['shown'] = text
    if g['pref']('speak', True):
        audible = g['streamed_answer'](answer, minimum=0)
        if audible and audible != _pi['spoken']: say('♬', audible); _pi['spoken'] = audible


def memory_pressured():
    """macOS's own memory pressure level (1 normal, 2 warning, 4 critical): one sysctl, a few milliseconds."""
    import subprocess
    try: level = subprocess.run(['/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level'], capture_output=True, text=True, timeout=2).stdout.strip()
    except Exception: return False
    return level not in ('', '1')


def low_battery():
    """On battery at 20% or less (one `pmset -g batt`, ~10 ms, while the user is still talking)."""
    import subprocess
    try: out = subprocess.run(['/usr/bin/pmset', '-g', 'batt'], capture_output=True, text=True, timeout=2).stdout
    except Exception: return False
    m = re.search(r"(\d+)%;\s*discharging", out)
    return bool(m and int(m[1]) <= 20)


def warm_worker_wanted(g):
    if g['pref']('jarvisMemorySaver', False): return False
    if g['pref']('jarvisPrivacy', False) or g['pref']('jarvisLocalOnly', False): return False   # cloud AI is blocked anyway
    return not memory_pressured() and not low_battery()


SAVER = re.compile(r"(?:turn (on|off)|enable|disable) (?:the )?memory saver(?: mode)?|(use less memory|save memory)", re.I)


def handle(t, live):
    import jarvis
    m = SAVER.fullmatch(t)
    if not m or live: return None
    on = bool(m[2]) or (m[1] or '').lower() == 'on' or t.lower().startswith('enable')
    print(f"⚙ jarvisMemorySaver {'true' if on else 'false'}", flush=True); jarvis.A['save_pref']('jarvisMemorySaver', on)
    return ('Memory saver is on: I no longer start a Claude worker (about 340 MB) at every key press. Local commands are unchanged; '
            'AI answers start about a second later.' if on else
            'Memory saver is off: AI answers start about a second sooner. I still skip the early worker when your Mac is short of memory.')
