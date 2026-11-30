"""Phase 12: lightweight monitoring on native events. Nothing polls and waiting never uses AI.

- Downloads and file changes: a launchd job with WatchPaths (macOS starts `atticus.py --jarvis-watch <id>` only when the
  folder or file changes). Download done = the partial file (.crdownload/.download/.part) is gone.
- A process finishing: a detached waiter on the kernel's exit event (kqueue NOTE_EXIT): `--jarvis-wait-pid`.
- Scheduled Jarvis routines: "tell me if my scheduled routine fails" (`jarvisNotifyFailures`), checked when they run.
- Battery thresholds: Phase 7 (power-source events). Coding agents ("tell me when Codex is done"): Atticus's own watcher.
- App responsiveness: not reliably detectable through public macOS interfaces, so Jarvis says so.
Watches are listed in `jarvis-watches.json`. "Stop everything" cancels them; privacy mode and quiet hours
(`jarvisQuietStart`/`jarvisQuietEnd`, "HH:MM") turn alerts into silent notifications.
"""
import os
import plistlib
import re
import subprocess
import sys
import time
import uuid

WATCHES = 'jarvis-watches.json'
PARTIAL = ('.crdownload', '.download', '.part', '.partial', '.opdownload', '.tmp')

DOWNLOAD = re.compile(r"(?:tell|notify|alert|let) me (?:know )?when (?:this|the|my) download(?:s)? (?:finishes|is (?:done|finished|complete)|completes?|ends)", re.I)
FILE_CHANGE = re.compile(r"(?:tell|notify|alert|let) me (?:know )?(?:when|if) (?:this|the|my) (?:file|document|doc)(?: (.+?))? (?:changes|is (?:changed|edited|updated|modified)|gets (?:edited|updated))", re.I)
FOLDER_NEW = re.compile(r"(?:tell|notify|alert|let) me (?:know )?when (?:a |any )?(?:new )?files? (?:appears?|is added|arrives?|shows? up) in (?:my |the )?(.+?)(?: folder)?", re.I)
PROCESS = re.compile(r"(?:tell|notify|alert|let) me (?:know )?when (.+?) (?:finishes|is (?:done|finished|complete)|completes|exits|ends|stops running)", re.I)
FAILS = re.compile(r"(?:tell|notify|alert|let) me (?:know )?(?:if|when) (?:my |a |any )?(?:scheduled )?(?:routines?|jobs?|schedules?) (?:fails?|breaks?|(?:doesn'?t|don'?t|didn'?t) (?:work|run))", re.I)
RESPONSIVE = re.compile(r"(?:tell|notify|alert|let) me (?:know )?(?:if|when) (.+?) (?:stops responding|freezes|hangs|is not responding|isn'?t responding)", re.I)
QUIET = re.compile(r"(?:set )?(?:my )?quiet hours (?:from |to )?(.+?) (?:to|until|-) (.+)|(?:turn off|no|remove) quiet hours", re.I)
LIST = re.compile(r"what are you (?:watching|monitoring)|(?:list|show)(?: me)? (?:my |the )?(?:watches|monitors)", re.I)
CANCEL = re.compile(r"stop (?:watching|monitoring)(?: (?:everything|all|it|that|the download|the file))?|cancel (?:my |all )?(?:watches|monitors)", re.I)


def _j():
    import jarvis
    return jarvis


def watches():
    return [w for w in _j()._load(WATCHES, []) if isinstance(w, dict) and w.get('id')]


def save(rows):
    _j()._save(WATCHES, rows)


def plist_path(wid):
    j = _j()
    root = os.path.join(j.A['DIR'], 'launchagents') if os.environ.get('ATTICUS_DIR') else os.path.join(j.A['HOME'], 'Library', 'LaunchAgents')
    return os.path.join(root, f'com.jarvis.watch.{wid}.plist')


def add(kind, watch_path, **extra):
    """Register a launchd WatchPaths job; macOS runs it only when the path changes."""
    j = _j()
    row = {'id': uuid.uuid4().hex[:10], 'kind': kind, 'path': watch_path, 'created': time.time(), **extra}
    path = plist_path(row['id']); os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    job = {'Label': f"com.jarvis.watch.{row['id']}", 'ProgramArguments': [sys.executable, j.A['ME'], '--jarvis-watch', row['id']],
           'WatchPaths': [watch_path], 'ThrottleInterval': 5, 'StandardOutPath': '/dev/null', 'StandardErrorPath': '/dev/null'}
    with open(path + '.tmp', 'wb') as f: plistlib.dump(job, f)
    os.chmod(path + '.tmp', 0o600); os.replace(path + '.tmp', path)
    if not os.environ.get('ATTICUS_DIR'):
        subprocess.run(['/bin/launchctl', 'bootstrap', f'gui/{os.getuid()}', path], capture_output=True)
    save(watches() + [row])
    return row


def remove(wid):
    save([w for w in watches() if w['id'] != wid])
    path = plist_path(wid)
    if os.path.exists(path):
        os.remove(path)
        if not os.environ.get('ATTICUS_DIR'):
            subprocess.run(['/bin/launchctl', 'bootout', f'gui/{os.getuid()}/com.jarvis.watch.{wid}'], capture_output=True)


def cancel_all():
    for w in watches(): remove(w['id'])


def quiet_now(now=None):
    j = _j()
    start, end = j.A['pref']('jarvisQuietStart', 'off'), j.A['pref']('jarvisQuietEnd', 'off')
    if not re.fullmatch(r"\d\d:\d\d", str(start)) or not re.fullmatch(r"\d\d:\d\d", str(end)): return False
    t = time.localtime(now or time.time()); minutes = t.tm_hour * 60 + t.tm_min
    to_min = lambda s: int(s[:2]) * 60 + int(s[3:5])
    a, b = to_min(start), to_min(end)
    return a <= minutes < b if a < b else minutes >= a or minutes < b


def alert(title, text):
    """A monitor alert: spoken like other Jarvis alerts, silent during quiet hours and privacy mode."""
    j = _j()
    from . import safety
    if quiet_now() or safety.privacy_on():
        j.A['osa']('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run', 'Jarvis · ' + title, text[:240])
    else:
        j.deliver(title, text)


def fire(wid):
    """launchd saw a change for this watch."""
    row = next((w for w in watches() if w['id'] == wid), None)
    if not row:
        remove(wid); return
    if row['kind'] == 'download':
        if os.path.exists(row['partial']): return   # still downloading
        done = row['partial'].rsplit('.', 1)[0]
        name = os.path.basename(done) if os.path.exists(done) else os.path.basename(done) + ' (it may have been renamed)'
        alert('Download finished', f'{name} has finished downloading.')
        remove(wid)
    elif row['kind'] == 'file':
        try: mtime = os.stat(row['path']).st_mtime
        except OSError:
            alert('File changed', f"{os.path.basename(row['path'])} was moved or deleted."); remove(wid); return
        if mtime != row.get('mtime'):
            alert('File changed', f"{os.path.basename(row['path'])} just changed."); remove(wid)
    elif row['kind'] == 'folder':
        try: names = set(os.listdir(row['path']))
        except OSError: return
        new = sorted(n for n in names - set(row.get('names', [])) if not n.startswith('.') and not n.endswith(PARTIAL))
        if new:
            alert('New file', f"New in {os.path.basename(row['path'])}: {', '.join(new[:3])}.")
            save([{**w, 'names': sorted(names)} if w['id'] == wid else w for w in watches()])


def wait_pid(pid, name):
    """`--jarvis-wait-pid`: sleep on the kernel's process-exit event, then alert. No polling."""
    import select
    try:
        kq = select.kqueue()
        kq.control([select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD | select.KQ_EV_ONESHOT, select.KQ_NOTE_EXIT)], 0)
        kq.control(None, 1, None)
    except (OSError, ValueError):
        pass   # already gone
    save([w for w in watches() if not (w['kind'] == 'process' and w.get('pid') == pid)])
    alert('Finished', f'{name} has finished.')


def partial_download():
    folder = os.path.join(_j().A['HOME'], 'Downloads')
    try: parts = [e for e in os.scandir(folder) if e.name.endswith(PARTIAL)]
    except OSError: return None
    return max(parts, key=lambda e: e.stat().st_mtime).path if parts else None


def handle(t, live):
    j = _j()
    if live: return None
    if DOWNLOAD.fullmatch(t):
        part = partial_download()
        if not part: return 'I don\'t see a download in progress in your Downloads folder.'
        add('download', os.path.dirname(part), partial=part)
        return f"I'll tell you when {os.path.basename(part.rsplit('.', 1)[0])} finishes downloading."
    m = FILE_CHANGE.fullmatch(t)
    if m:
        path = os.path.expanduser(m[1]) if m[1] and m[1].startswith(('~', '/')) else ''
        if not path:
            snap = j.capture(); doc = snap.get('doc', '')
            import urllib.parse
            path = urllib.parse.unquote(doc[7:]) if doc.startswith('file://') else ''
        if not path or not os.path.exists(path): return 'Bring the document to the front first (I watch the file it\'s showing).'
        add('file', path, mtime=os.stat(path).st_mtime)
        return f"I'll tell you when {os.path.basename(path)} changes."
    m = FOLDER_NEW.fullmatch(t)
    if m:
        name = m[1].strip()
        path = os.path.expanduser(name) if name.startswith(('~', '/')) else os.path.join(j.A['HOME'], name.capitalize())
        if not os.path.isdir(path): return f"I couldn't find a folder called {name}."
        add('folder', path, names=sorted(os.listdir(path)))
        return f"I'll tell you when something new appears in {os.path.basename(path)}."
    if FAILS.fullmatch(t):
        print('⚙ jarvisNotifyFailures true', flush=True); j.A['save_pref']('jarvisNotifyFailures', True)
        return 'Done. If one of my scheduled routines fails, I\'ll tell you. (Atticus\'s AI routines already report their own results.)'
    m = RESPONSIVE.fullmatch(t)
    if m:
        return (f"I can't reliably tell when {m[1]} stops responding: macOS doesn't offer that to other apps. "
                'If it freezes, ⌥⌘Esc shows Force Quit, which marks apps that aren\'t responding.')
    m = PROCESS.fullmatch(t)
    if m and not re.search(r"\b(?:codex|claude(?: code)?|the agent|download|file|document|battery|charging)\b", m[1], re.I):
        name = re.sub(r"^(?:the|my)\s+", '', m[1].strip(), flags=re.I)
        out = subprocess.run(['/usr/bin/pgrep', '-i', '-n', '-f', name], capture_output=True, text=True).stdout.split()
        if not out: return None   # not a running process: leave it to Atticus's own watcher
        pid = int(out[0])
        helper = subprocess.Popen(['/bin/sh', j.A['ME'], '--jarvis-wait-pid', str(pid), name], start_new_session=True,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        from . import safety
        safety.track_pid(helper.pid)
        save(watches() + [{'id': uuid.uuid4().hex[:10], 'kind': 'process', 'pid': pid, 'path': name, 'created': time.time()}])
        return f"I'll tell you when {name} finishes."
    m = QUIET.fullmatch(t)
    if m:
        if not m[1]:
            for k in ('jarvisQuietStart', 'jarvisQuietEnd'): print(f'⚙ {k} off', flush=True); j.A['save_pref'](k, 'off')
            return 'Quiet hours are off.'
        times = []
        for word in (m[1], m[2]):
            cm = re.fullmatch(j.CLOCK, word.strip(), re.I)
            clock = j.clock_of(cm.groups()) if cm else None
            if not clock: return 'Say it like “quiet hours from 10 pm to 7 am”.'
            times.append(f'{clock[0]:02d}:{clock[1]:02d}')
        for k, v in zip(('jarvisQuietStart', 'jarvisQuietEnd'), times): print(f'⚙ {k} {v}', flush=True); j.A['save_pref'](k, v)
        return f"Quiet hours set: {j.fmt_clock(*map(int, times[0].split(':')))} to {j.fmt_clock(*map(int, times[1].split(':')))}. Alerts stay silent then."
    if LIST.fullmatch(t):
        rows = watches()
        if not rows: return 'I\'m not watching anything.'
        return 'Watching: ' + '; '.join({'download': f"the download {os.path.basename(w.get('partial', ''))}", 'file': f"changes to {os.path.basename(w['path'])}",
                                         'folder': f"new files in {os.path.basename(w['path'])}", 'process': f"{w['path']} finishing"}[w['kind']] for w in rows) + '.'
    if CANCEL.fullmatch(t) and watches():
        n = len(watches()); cancel_all()
        return f"Stopped {n} watch{'es' if n != 1 else ''}."
    return None
