"""Two small Mac helpers, both local:
- Keep awake: "keep my Mac awake for 2 hours", "don't let my Mac sleep until 5 pm", "keep the screen on", "let my Mac sleep",
  "is my Mac being kept awake". Runs macOS's own `caffeinate -di -t SECONDS` (at most 12 hours), tracked in jarvis-awake.json
  {pid, until}; "stop everything" ends it too. Nothing else changes: no power settings are touched.
- Device batteries: "what's my AirPods battery", "how much battery does my mouse have", "battery of my Bluetooth devices".
  Read-only: system_profiler SPBluetoothDataType (AirPods/headphones, ~0.1 s) + ioreg BatteryPercent (Apple mice/keyboards/trackpads).
"""
import json
import os
import re
import signal
import subprocess
import time

AWAKE = 'jarvis-awake.json'
MAX = 12 * 3600

AWAKE_ON = re.compile(r"(?:keep|make sure) (?:my |the )?(?:mac|computer|laptop|screen|display)(?: is| stays?)? (?:awake|on|from sleeping)(?: (?:for|until|till) (.+))?|"
                      r"(?:don'?t|do not) let (?:my |the )?(?:mac|computer|laptop|screen|display) (?:go to )?sleep(?: (?:for|until|till) (.+))?|"
                      r"(?:stop|prevent) (?:my |the )?(?:mac|computer|laptop|screen) (?:from )?(?:going to )?sleep(?:ing)?(?: (?:for|until|till) (.+))?|"
                      r"caffeinate(?: (?:for|until) (.+))?|(?:turn on|start) (?:caffeine|keep awake|stay awake)(?: (?:for|until) (.+))?", re.I)
AWAKE_OFF = re.compile(r"(?:let|allow) (?:my |the )?(?:mac|computer|laptop|screen|display) (?:to )?sleep(?: again| normally)?|stop keeping (?:my |the )?(?:mac|computer|laptop|screen|display|it) (?:awake|on)|"
                       r"(?:turn off|stop|cancel) (?:caffeine|caffeinate|keep awake|stay awake|keeping (?:it )?awake)", re.I)
AWAKE_ASK = re.compile(r"is (?:my |the )?(?:mac|computer|laptop|screen) (?:being kept|kept|staying) (?:awake|on)|how long (?:will|is) (?:my |the )?(?:mac|computer|laptop) (?:stay|staying|be kept) awake", re.I)
BATTERY = re.compile(r"(?:what(?:'s| is) |how(?:'s| is) |check |tell me )?(?:the )?(?:battery(?: level)?(?: of| on| for| in)? (?:my |the )?(airpods(?: pro| max)?|headphones|earbuds|beats|mouse|keyboard|trackpad|magic mouse|magic keyboard|magic trackpad|bluetooth devices|devices|accessories|controller)|"
                     r"(?:my |the )?(airpods(?: pro| max)?|headphones|earbuds|beats|mouse|keyboard|trackpad|magic mouse|magic keyboard|magic trackpad|bluetooth devices|accessories|controller)(?:'s?| battery| batteries| battery level| charge)+)|"
                     r"how much (?:battery|charge) (?:do|does|is left (?:on|in)) (?:my |the )?(airpods(?: pro| max)?|headphones|earbuds|mouse|keyboard|trackpad|controller)(?: have)?(?: left)?|"
                     r"(?:are|is) (?:my |the )?(airpods|headphones|mouse|keyboard|trackpad) (?:charged|low|dying|running low)", re.I)


def _j():
    import jarvis
    return jarvis


def _alive(pid):
    try: os.kill(pid, 0); return True
    except (OSError, TypeError): return False


def state():
    s = _j()._load(AWAKE, {})
    if not isinstance(s, dict) or not _alive(s.get('pid')) or s.get('until', 0) <= time.time(): return {}
    return s


def duration(words, now=None):
    """"2 hours", "an hour", "30 minutes", "5 pm", "the end of the day" -> seconds (capped at 12 h), or None."""
    from . import timers
    now = now or time.time()
    if not words: return 2 * 3600   # a sensible default, said in the reply
    w = words.lower().strip()
    if re.fullmatch(r"(?:i say (?:stop|so)|i tell you(?: to stop)?|further notice|i'?m done|later)", w): return MAX
    secs = timers.seconds(w)
    if secs: return min(int(secs), MAX)
    at = timers.alarm_time(w, now)
    if at and at > now: return min(int(at - now), MAX)
    return None


def keep_awake(words, now=None):
    from . import safety, timers, undo
    now = now or time.time()
    secs = duration(words, now)
    if not secs: return None
    stop()
    p = timers.spawn(['/usr/bin/caffeinate', '-di', '-t', str(secs)], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = getattr(p, 'pid', None)
    safety.track_pid(pid)
    _j()._save(AWAKE, {'pid': pid, 'until': now + secs})
    undo.record('kept your Mac awake', 'awake', {'pid': pid})
    until = time.strftime('%-I:%M %p', time.localtime(now + secs))
    capped = ' (12 hours is the most I allow, to protect the battery)' if secs == MAX and words and not timers.seconds(words.lower()) else ''
    default = ' Say “keep my Mac awake for 4 hours” for longer.' if not words else ''
    return f"Your Mac and its screen will stay awake until {until}{capped}. Say “let my Mac sleep” to stop sooner.{default}"


def stop():
    s = _j()._load(AWAKE, {})
    pid = s.get('pid') if isinstance(s, dict) else None
    was = _alive(pid) and s.get('until', 0) > time.time()
    if isinstance(pid, int) and pid > 1:
        try: os.killpg(pid, signal.SIGTERM)
        except OSError:
            try: os.kill(pid, signal.SIGTERM)
            except OSError: pass
    _j()._save(AWAKE, {})
    return was


def batteries():
    """[(name, "Left 81%, right 81%, case 78%")] for connected Bluetooth devices that report a battery."""
    out = []
    try:
        raw = subprocess.run(['/usr/sbin/system_profiler', 'SPBluetoothDataType', '-json'], capture_output=True, text=True, timeout=8).stdout
        for ctl in json.loads(raw or '{}').get('SPBluetoothDataType', []):
            for dev in ctl.get('device_connected', []) or []:
                for name, info in dev.items():
                    parts = [(label, info.get(key)) for label, key in (('left', 'device_batteryLevelLeft'), ('right', 'device_batteryLevelRight'),
                                                                     ('case', 'device_batteryLevelCase'), ('', 'device_batteryLevelMain'), ('', 'device_batteryLevel'))]
                    parts = [(l, v) for l, v in parts if v]
                    if parts: out.append((name.replace('’', "'"), ', '.join(f"{l} {v}".strip() for l, v in parts), info.get('device_minorType', '')))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:   # Apple mice, keyboards and trackpads report through IOKit
        raw = subprocess.run(['/usr/sbin/ioreg', '-r', '-l', '-k', 'BatteryPercent'], capture_output=True, text=True, timeout=5).stdout
        for block in raw.split('+-o ')[1:]:
            name = re.search(r'"Product" = "([^"]+)"', block); pct = re.search(r'"BatteryPercent" = (\d+)', block)
            if name and pct and not any(name[1] == n for n, _, _ in out): out.append((name[1], f"{pct[1]}%", ''))
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def battery_answer(kind):
    devs = batteries()
    k = (kind or '').lower()
    if not devs: return "None of your connected Bluetooth devices report a battery level right now. AirPods report theirs only while connected."
    want = {'airpods': r"airpods", 'headphones': r"airpods|headphone|beats|buds|headset", 'earbuds': r"airpods|buds|beats", 'beats': r"beats",
            'mouse': r"mouse", 'keyboard': r"keyboard", 'trackpad': r"trackpad", 'controller': r"controller|dualsense|xbox|gamepad"}
    pattern = next((v for key, v in want.items() if k.startswith(key) or (key in k)), None) if k not in ('bluetooth devices', 'devices', 'accessories') else None
    hits = [d for d in devs if re.search(pattern, d[0] + ' ' + d[2], re.I)] if pattern else devs
    if not hits: return f"I can't see a connected {kind} reporting its battery. Connected: {', '.join(d[0] for d in devs)}."
    lines = [f"{name}: {level}" for name, level, _ in hits]
    low = [n for n, lvl, _ in hits if any(int(x) <= 20 for x in re.findall(r"(\d+)%", lvl))]
    return '; '.join(lines) + '.' + (f" {', '.join(low)} {'is' if len(low) == 1 else 'are'} low: worth charging." if low else '')


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    low = s.lower()
    if not re.search(r"awake|sleep|caffein|screen on|battery|batteries|charge|charged|airpods|mouse|keyboard|trackpad|headphones|earbuds|low|dying", low): return None
    j = _j()
    m = AWAKE_ON.fullmatch(s)
    if m:
        words = next((g for g in m.groups() if g), None)
        if live: return None
        out = keep_awake(words)
        if out: j.A['fast'].cmds = []
        return out
    if AWAKE_OFF.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        return "Okay, your Mac can sleep normally again." if stop() else "Your Mac wasn't being kept awake; it sleeps normally."
    if AWAKE_ASK.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        st = state()
        return f"Yes, until {time.strftime('%-I:%M %p', time.localtime(st['until']))}." if st else "No, it sleeps normally."
    m = BATTERY.fullmatch(s)
    if m:
        if live: return None
        j.A['fast'].cmds = []
        return battery_answer(next((g for g in m.groups() if g), 'devices'))
    return None
