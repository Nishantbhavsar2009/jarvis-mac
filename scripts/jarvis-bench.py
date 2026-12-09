#!/usr/bin/env python3
"""JARVIS: end-to-end latency benchmark that replays what Atticus.app does for a spoken ask.

For each request: start `atticus.py --wait` (the app does this at key-down, so Python start and the warm Claude worker
overlap your speech), wait SPEAK seconds as if you were talking, send the words, and time the output lines:
  first   - first line of any kind (a step, a status)
  visible - first answer text the box shows (streamed "…" or final "✓")
  spoken  - first complete sentence available to speak (what read-aloud needs to start)
  done    - final answer
plus CPU seconds used by the request's processes and their peak memory.

Usage: python3 scripts/jarvis-bench.py [--ai] [--app PATH] [--json out.json]
  Without --ai only local requests run (no Claude or Codex usage).
"""
import json
import os
import re
import resource
import subprocess
import sys
import threading
import time

APP = os.path.expanduser('~/Applications/Atticus.app/Contents/Resources/atticus.py')
SPEAK = 1.5
FRONT = 'Finder'
LOCAL = [
    ('local', 'what is 16 times 5'), ('local', 'list my notes'), ('local', 'which brain are you using?'),
    ('local', 'is privacy mode on?'), ('local', 'list my routines'), ('local', 'list my layouts'),
    ('local', 'what did you just do?'), ('local', 'what words do you know?'), ('local', 'what time is it?'),
    ('local', "what's today's date?"), ('local', 'what day is it tomorrow?'),
    ('tools', 'convert 5 miles to km'), ('tools', 'what time is it in Tokyo?'), ('tools', 'define serendipity'),
    ('tools', 'flip a coin'), ('tools', '18% tip on 64.50'), ('tools', 'help with timers'), ('tools', 'list my countdowns'),
    ('tools', 'how many flashcards do I have?'), ('tools', 'list my alarms'),
    ('night3', 'what day is March 3?'), ('night3', 'how many days until Thanksgiving?'), ('night3', '20 is what percent of 80?'),
    ('night3', 'is 97 prime?'), ('night3', "what's the atomic number of iron?"), ('night3', "what's the moon phase?"),
    ('night3', 'tell me a joke'), ('night3', 'how much did I spend this week?'), ('night3', "what's my AirPods battery?"),
    ('diagnostics', 'how much storage do I have left?'), ('diagnostics', 'how much swap am I using?'),
    ('diagnostics', "how's my battery health?"), ('diagnostics', 'which apps are using the most CPU?'),
    ('diagnostics', 'is my mac overheating?'), ('diagnostics', 'give me a system health check'),
    ('diagnostics', 'what is using the most RAM?'),
]
AI = [
    ('ai-simple', 'what is the capital of peru?'), ('ai-simple', 'how many legs does a spider have?'),
    ('ai-simple', 'translate thank you very much into spanish'),
    ('ai-medium', 'in two sentences, why is the sky blue?'),
    ('screen', 'what app am I using right now?'),
    ('ai-complex', 'give me three pros and three cons of electric cars, briefly'),
]
SENTENCE = re.compile(r'[^.!? ]{8,}[.!?](?:\s|$)')


def clean_env():
    keep = ('HOME', 'USER', 'LOGNAME', 'TMPDIR', 'LANG')
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env['PATH'] = '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:' + os.path.expanduser('~/.local/bin')
    return env


def one(kind, words, app):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    commit = f'/tmp/jarvis-bench-commit-{os.getpid()}'
    if os.path.exists(commit): os.remove(commit)
    binary = os.path.join(os.path.dirname(os.path.dirname(app)), 'MacOS', 'Atticus')
    env = {**clean_env(), 'ATTICUS_UI': '1', 'ATTICUS_FRONT': FRONT, 'ATTICUS_COMMIT': commit, 'ATTICUS_APP': binary}   # as Atticus.app sets them
    p = subprocess.Popen(['/bin/sh', app, '--wait'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, env=env, cwd='/tmp', start_new_session=True)
    time.sleep(SPEAK)
    open(commit, 'w').close()   # the app confirms the words when the shortcut is released
    sent = time.perf_counter()
    marks, text = {}, ''
    def read():
        nonlocal text
        for line in p.stdout:
            t = time.perf_counter() - sent
            marks.setdefault('first', t)
            tag, body = line[:1], line[2:].rstrip('\n')
            if tag in ('…', '✓') and body.strip():
                marks.setdefault('visible', t)
                if tag == '✓' or SENTENCE.search(body): marks.setdefault('spoken', t)
            if tag == '✓': text = body; marks['done'] = t
            if tag == '⌬': marks['brain'] = body
    reader = threading.Thread(target=read, daemon=True); reader.start()
    p.stdin.write(json.dumps({'front': FRONT, 'task': words}) + '\n'); p.stdin.close()
    try: p.wait(timeout=120)
    except subprocess.TimeoutExpired: p.kill()
    reader.join(2)
    if os.path.exists(commit): os.remove(commit)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {'kind': kind, 'ask': words, **{k: round(v, 2) for k, v in marks.items() if isinstance(v, float)},
            'brain': marks.get('brain', 'local' if 'done' in marks else ''), 'cpu': round(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 2),
            'peak_mb': round(after.ru_maxrss / 1e6), 'answer': text.replace(' ', ' ')[:90]}


def main():
    app = sys.argv[sys.argv.index('--app') + 1] if '--app' in sys.argv else APP
    cases = LOCAL + (AI if '--ai' in sys.argv else [])
    rows = [one(k, w, app) for k, w in cases]
    print(f"{'kind':12} {'first':>6} {'visible':>8} {'spoken':>7} {'done':>6} {'cpu s':>6}  brain     ask → answer")
    for r in rows:
        f = lambda k: f"{r[k]:.2f}" if k in r else '  -'
        print(f"{r['kind']:12} {f('first'):>6} {f('visible'):>8} {f('spoken'):>7} {f('done'):>6} {r['cpu']:>6}  {r['brain'][:9]:9} {r['ask'][:38]} → {r['answer'][:50]}")
    if '--json' in sys.argv:
        json.dump(rows, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)


if __name__ == '__main__':
    main()
