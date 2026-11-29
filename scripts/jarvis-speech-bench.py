#!/usr/bin/env python3
"""JARVIS: compare local speech recognition engines on the same clips: accuracy (word error rate), speed and memory.

Clips: sentences full of names and technical words, spoken by several installed macOS voices (synthetic, so it measures
vocabulary handling more than accents), plus any of your own recordings in ~/.config/atticus/speech-bench/
(name each recording <anything>.wav or .m4a with a matching <anything>.txt holding what you said).

Engines measured when present (this script never downloads or installs anything):
  - whisper.cpp:   `whisper-cli` (brew install whisper-cpp) with a ggml model in ~/.config/atticus/whisper or WHISPER_MODEL
                   once with no hints and once with Jarvis's vocabulary as the prompt
Apple's on-device recognizer (what Jarvis uses today) runs inside Jarvis.app with its own Speech permission; compare it by
dictating the same sentences with fn and saving what landed as <clip>.apple.txt next to your recordings.

Usage: python3 scripts/jarvis-speech-bench.py [--keep]
"""
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time

SENTENCES = [
    "Jarvis, ask Codex to review the pull request on GitHub.",
    "Remind me to text Saisha about the Kubernetes deployment at five thirty.",
    "Open the Future You project in Antigravity and start study mode.",
    "WhatsApp Mom that I will be late for dinner tonight.",
    "Switch to Claude and summarize the latest Atticus release notes.",
    "Save this layout as coding and play Deep Focus on Spotify.",
]
VOICES = ['Daniel', 'Samantha (English (US))', 'Rishi', 'Karen']
CONFIG = os.path.expanduser('~/.config/atticus')


def words(text):
    return re.findall(r"[a-z0-9']+", text.lower().replace('-', ' '))


def wer(reference, hypothesis):
    """Word error rate: (substitutions + deletions + insertions) / reference words."""
    r, h = words(reference), words(hypothesis)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
    return d[len(h)] / max(1, len(r))


def make_clips(folder):
    clips = []
    for v in VOICES:
        if subprocess.run(['say', '-v', v, 'x', '-o', os.path.join(folder, 'probe.aiff')], capture_output=True).returncode: continue
        for i, text in enumerate(SENTENCES):
            path = os.path.join(folder, f"{re.sub(r'[^A-Za-z]', '', v)}-{i}.wav")
            subprocess.run(['say', '-v', v, '-o', path, '--data-format=LEI16@16000', text], check=True)
            clips.append((path, text, f'synthetic · {v}'))
    own = os.path.join(CONFIG, 'speech-bench')
    if os.path.isdir(own):
        for name in sorted(os.listdir(own)):
            base, ext = os.path.splitext(name)
            if ext in ('.wav', '.m4a') and os.path.exists(os.path.join(own, base + '.txt')):
                wav = os.path.join(folder, base + '-own.wav')
                subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', os.path.join(own, name), wav], check=True)
                clips.append((wav, open(os.path.join(own, base + '.txt')).read().strip(), 'your voice'))
    return clips


def whisper_model():
    candidates = [os.environ.get('WHISPER_MODEL', '')] + [os.path.join(d, f) for d in (os.path.join(CONFIG, 'whisper'),)
                                                          if os.path.isdir(d) for f in sorted(os.listdir(d)) if f.startswith('ggml-')]
    return next((c for c in candidates if c and os.path.exists(c)), None)


def run_whisper(clip, model, prompt=''):
    args = ['/usr/bin/time', '-l', 'whisper-cli', '-m', model, '-f', clip, '-nt', '-l', 'en'] + (['--prompt', prompt] if prompt else [])
    start = time.perf_counter()
    r = subprocess.run(args, capture_output=True, text=True)
    secs = time.perf_counter() - start
    rss = re.search(r'(\d+)\s+maximum resident set size', r.stderr)
    return r.stdout.strip(), secs, int(rss[1]) / 1e6 if rss else None


def main():
    folder = tempfile.mkdtemp(prefix='jarvis-bench-')
    try:
        clips = make_clips(folder)
        print(f'{len(clips)} clips ({len(SENTENCES)} sentences × installed voices, plus your recordings)\n')
        results = {}
        model = whisper_model() if shutil.which('whisper-cli') else None
        if model:
            vocab = ', '.join(json.load(open(os.path.join(CONFIG, 'jarvis-vocabulary.json')))[:60]) if os.path.exists(os.path.join(CONFIG, 'jarvis-vocabulary.json')) else ''
            for label, prompt in (('whisper.cpp ' + os.path.basename(model), ''), ('whisper.cpp + Jarvis words', vocab)):
                rows = [(wer(text, out), secs, mem) for path, text, _ in clips for out, secs, mem in [run_whisper(path, model, prompt)]]
                results[label] = rows
        else:
            print('whisper.cpp: not measured (needs `whisper-cli` and a ggml model; nothing was downloaded).')
        apple = [(wer(text, open(path.rsplit('-own', 1)[0] + '.apple.txt').read()), None, None) for path, text, kind in clips
                 if kind == 'your voice' and os.path.exists(path.rsplit('-own', 1)[0] + '.apple.txt')]
        if apple: results['Apple on-device (your dictations)'] = apple
        print(f"{'engine':40} {'word error':>10} {'secs/clip':>10} {'peak MB':>9}")
        for label, rows in results.items():
            avg = lambda xs: sum(xs) / len(xs) if xs else float('nan')
            secs = [s for _, s, _ in rows if s is not None]; mems = [m for _, _, m in rows if m is not None]
            print(f"{label:40} {avg([w for w, _, _ in rows]):>9.1%} {avg(secs):>10.2f} {max(mems) if mems else float('nan'):>9.0f}")
        if not results: print('Nothing to compare yet.')
    finally:
        if '--keep' not in sys.argv: shutil.rmtree(folder, True)
        else: print('clips kept in', folder)


if __name__ == '__main__':
    main()
