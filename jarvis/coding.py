"""Coding agents by voice: "ask Codex to add tests for the focus timer in the Jarvis project".

Safety by construction: the agent never works in your folder. Jarvis makes a git worktree on a new branch
(~/Projects/.jarvis-worktrees/<project>-<id>, branch jarvis/<words>-<id>) from your last commit and runs the agent there,
so your own checkout, uncommitted work and main branch are untouched; merging is yours. Only git projects in ~/Projects.
Claude Code runs `claude -p` (no settings, MCP, shell or web tools; edits only inside the worktree); Codex runs `codex exec --sandbox workspace-write` without your
~/.codex config (its sign-in only). Blocked in privacy and local-only mode. Uses plan usage only when you ask.
When it ends, the same detached shell line runs `atticus.py --jarvis-coding-done ID` (no polling): notification + voice.
State: jarvis-coding.json (list of sessions); logs in jarvis-coding/<id>.log.
"""
import contextlib
import difflib
import fcntl
import os
import re
import shlex
import signal
import subprocess
import time
import uuid

STATE = 'jarvis-coding.json'
_AGENT = r"(claude code|codex)"
START = re.compile(r"(?:ask|tell|have|get) " + _AGENT + r" to (.+?)(?: (?:in|for|on) (?:my |the )?([\w .'-]+?)(?: project| repo| repository| folder| codebase| app))?", re.I)
STATUS = re.compile(r"how(?:'s| is) (?:my |the )?(?:coding agent|claude code|codex)(?: doing| going)?|what(?:'s| is) (?:my |the )?(?:coding agent|claude code|codex) doing|"
                    r"(?:coding agent|codex|claude code) status|is (?:my |the )?(?:coding agent|claude code|codex) (?:done|finished)(?: yet)?", re.I)
CHANGES = re.compile(r"what did (?:my |the )?(?:coding agent|claude code|codex) (?:change|do)|show (?:me )?(?:the )?coding changes", re.I)
STOP = re.compile(r"(?:stop|cancel|kill) (?:my |the )?(?:coding agent|claude code|codex)(?: session| task)?", re.I)
OPEN = re.compile(r"open (?:the )?(?:coding (?:changes|branch|worktree)|(?:codex|claude code)(?:'s)? (?:changes|work))(?: in (vs code|visual studio code|cursor|finder|terminal))?", re.I)
APPS = {'vs code': 'Visual Studio Code', 'visual studio code': 'Visual Studio Code', 'cursor': 'Cursor', 'terminal': 'Terminal', 'finder': None}


def _j():
    import jarvis
    return jarvis


def sessions():
    return [s for s in _j()._load(STATE, []) if isinstance(s, dict) and s.get('id')]


def save(rows):
    _j()._save(STATE, rows[-20:])


@contextlib.contextmanager
def locked():
    """One read-modify-write of jarvis-coding.json at a time (two agents can finish together)."""
    with open(_j()._path(STATE + '.lock'), 'a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f, fcntl.LOCK_UN)


def update(sid, **changes):
    with locked():
        rows = sessions()
        for r in rows:
            if r['id'] == sid: r.update(changes)
        save(rows)


def latest():
    rows = sessions()
    return rows[-1] if rows else None


def projects_dir():
    return os.path.join(_j().A['HOME'], 'Projects')


def find_project(words):
    """~/Projects/<name> for spoken words (exact, then a close match), or None."""
    root = projects_dir()
    try: names = [d for d in os.listdir(root) if not d.startswith('.') and os.path.isdir(os.path.join(root, d))]
    except OSError: return None
    key = lambda n: re.sub(r"[^a-z0-9]", '', n.lower())
    want = key(re.sub(r"^(?:the|my) ", '', words.strip(), flags=re.I))
    if not want: return None
    by = {key(n): n for n in names}
    hit = want if want in by else next(iter(difflib.get_close_matches(want, list(by), n=1, cutoff=0.75)), None)
    return os.path.join(root, by[hit]) if hit else None


def slug(text):
    return '-'.join(re.findall(r"[a-z0-9]+", text.lower())[:5])[:40] or 'task'


def blocked():
    from . import safety
    if safety.privacy_on(): return safety.PRIVACY_REPLY
    if _j().A['pref']('jarvisLocalOnly', False): return 'Local-only mode is on, so I won\'t start a cloud coding agent.'
    return None


def command(agent, task, wt, last):
    if agent == 'codex':
        return ['codex', 'exec', '--ignore-user-config', '--ignore-rules', '--ephemeral', '--skip-git-repo-check', '--sandbox', 'workspace-write',
                '--disable', 'apps', '--disable', 'plugins', '--disable', 'multi_agent', '-c', 'mcp_servers={}', '-C', wt, '-o', last, '--', task]
    # No user/project settings (so no saved "allow Bash" rules), no MCP servers, no shell or web tools; acceptEdits only
    # approves edits inside the worktree (its working folder), anything else would need a prompt and is refused in -p mode.
    return ['claude', '-p', task, '--setting-sources', '', '--strict-mcp-config', '--disallowedTools', 'Bash', 'WebFetch', 'NotebookEdit',
            '--permission-mode', 'acceptEdits', '--output-format', 'text']


def who(s):
    return 'Codex' if s['agent'] == 'codex' else 'Claude Code'


def start(agent, task, words):
    j = _j()
    why = blocked()
    if why: return why
    project = find_project(words)
    if not project: return f"I couldn't find a project called “{words}” in your Projects folder."
    name = os.path.basename(project)
    if not os.path.exists(os.path.join(project, '.git')):
        return f"{name} isn't a git project, so I can't give the agent its own safe copy. Run “git init” there first."
    if any(s.get('status') == 'running' and s['project'] == project for s in sessions()):
        return f"A coding agent is already working in {name}. Say “how's the coding agent doing” or “stop the coding agent”."
    sid = uuid.uuid4().hex[:8]
    wt = os.path.join(projects_dir(), '.jarvis-worktrees', f"{re.sub(r'[^A-Za-z0-9]+', '-', name)}-{sid}")
    branch = f"jarvis/{slug(task)}-{sid[:4]}"
    os.makedirs(os.path.dirname(wt), exist_ok=True)
    # hooksPath=/dev/null: the project's own git hooks (post-checkout…) never run on Jarvis's behalf
    made = subprocess.run(['git', '-C', project, '-c', 'core.hooksPath=/dev/null', 'worktree', 'add', '-b', branch, wt, 'HEAD'], capture_output=True, text=True, timeout=60)
    if made.returncode: return f"I couldn't make a safe copy of {name}: {(made.stderr or made.stdout).strip()[:160]}"
    logs = j._path('jarvis-coding'); os.makedirs(logs, mode=0o700, exist_ok=True)
    log, last = os.path.join(logs, f'{sid}.log'), os.path.join(logs, f'{sid}.last')
    agent = 'codex' if agent.lower() == 'codex' else 'claude'
    run = ' '.join(shlex.quote(a) for a in command(agent, task, wt, last))
    done = ' '.join(shlex.quote(a) for a in ['/bin/sh', j.A['ME'], '--jarvis-coding-done', sid])
    line = f"cd {shlex.quote(wt)} && {run} > {shlex.quote(log)} 2>&1 < /dev/null; echo $? > {shlex.quote(log + '.exit')}; {done}"
    path = os.pathsep.join([os.environ.get('PATH', ''), os.path.join(j.A['HOME'], '.local', 'bin'), '/opt/homebrew/bin', '/usr/local/bin'])
    row = {'id': sid, 'agent': agent, 'project': project, 'dir': wt, 'branch': branch, 'task': task, 'pid': None,
           'started': time.time(), 'status': 'running', 'log': log, 'last': last}
    with locked(): save(sessions() + [row])   # saved before the agent starts, so a fast finish always finds it
    try:
        p = spawn(['/bin/sh', '-c', line], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, env={**os.environ, 'PATH': path})
    except OSError as e:
        update(sid, status='failed', ended=time.time())
        return f"I couldn't start {who(row)}: {e}"
    update(sid, pid=p.pid)
    j.A['fast'].cmds = []
    return (f"{who(row)} is working on “{task}” in {name}, on its own branch {branch}, so your files stay untouched. "
            f"I'll tell you when it's done.")


def spawn(args, **kw):
    return subprocess.Popen(args, **kw)


def changed(s):
    out = subprocess.run(['git', '-C', s['dir'], 'status', '--porcelain'], capture_output=True, text=True, timeout=20).stdout
    return [l[3:] for l in out.splitlines() if l.strip()]


def summary(s, lines=2):
    text = ''
    for path in (s.get('last'), s.get('log')):
        try:
            with open(path, errors='replace') as f: text = f.read().strip()
        except (OSError, TypeError): continue
        if text: break
    keep = [l.strip() for l in text.splitlines() if l.strip()][-lines:]
    return ' '.join(keep)[:300]


def finished(sid):
    """`--jarvis-coding-done ID`: mark it done and tell the user."""
    j = _j()
    with locked():
        rows = sessions(); s = next((r for r in rows if r['id'] == sid), None)
        if not s or s.get('status') != 'running': return None
        try:
            with open(s['log'] + '.exit') as f: code = int(f.read().strip() or 1)
        except (OSError, ValueError): code = 1
        s['status'] = 'done' if code == 0 else 'failed'; s['ended'] = time.time(); save(rows)
    if code != 0:
        text = f"{who(s)} stopped with an error on “{s['task']}”. {summary(s, 1)}"
    else:
        files = changed(s)
        text = (f"{who(s)} finished “{s['task']}” in {os.path.basename(s['project'])}: {len(files)} file{'s' if len(files) != 1 else ''} changed "
                f"on branch {s['branch']}. Say “what did {who(s)} change” or “open the coding changes in VS Code”.")
    j.deliver('Coding agent', text)
    return text


def handle(t, live):
    j = _j()
    s = t.strip().rstrip('.!?')
    m = START.fullmatch(s)
    if m:
        task, words = m[2].strip(), (m[3] or '').strip()
        tail = re.fullmatch(r"(.+) (?:in|on) (?:my |the )?([\w .'-]+)", task, re.I) if not words else None
        if tail and find_project(tail[2]): task, words = tail[1], tail[2]   # "… in Jarvis" without the word "project"
        if not words or not find_project(words): return None   # no real project named: Atticus's own Codex/agents take it
        if live: return None
        return start(m[1], task, words)
    if STATUS.fullmatch(s):
        cur = latest()
        if not cur: return None
        if cur['status'] == 'running':
            mins = int((time.time() - cur['started']) // 60)
            return f"{who(cur)} has been working on “{cur['task']}” for {mins} minute{'s' if mins != 1 else ''}. Latest: {summary(cur, 1) or 'nothing yet'}"
        return f"{who(cur)} {'finished' if cur['status'] == 'done' else cur['status']} “{cur['task']}”. {summary(cur, 2)}".strip()
    if CHANGES.fullmatch(s):
        cur = latest()
        if not cur: return None
        files = changed(cur)
        if not files: return f"No file changes on {cur['branch']} yet."
        return f"On {cur['branch']}: " + ', '.join(files[:8]) + (f", and {len(files) - 8} more" if len(files) > 8 else '') + '. ' + summary(cur, 2)
    if STOP.fullmatch(s):
        cur = next((r for r in reversed(sessions()) if r.get('status') == 'running'), None)
        if not cur or live: return None
        try: os.killpg(cur['pid'], signal.SIGTERM)
        except (OSError, TypeError): pass
        update(cur['id'], status='stopped'); j.A['fast'].cmds = []
        return f"Stopped the coding agent. What it changed so far stays on branch {cur['branch']}."
    m = OPEN.fullmatch(s)
    if m:
        cur = latest()
        if not cur or live: return None
        app = APPS.get((m[1] or 'vs code').lower())
        subprocess.run(['/usr/bin/open'] + (['-a', app] if app else []) + [cur['dir']], capture_output=True, timeout=15)
        j.A['fast'].cmds = []
        return f"Opened {cur['branch']}" + (f" in {app}." if app else ' in Finder.')
    return None
