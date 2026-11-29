"""Phase 6: automatic brain routing, decided on this Mac with no extra AI call.

Order of execution for every ask (the first that applies wins):
  1. Native, deterministic commands (Jarvis's `personal()`, then Atticus's instant commands): no AI at all.
  2. One AI brain, chosen here from: what the ask needs (drawing, teach-me and background agents are Claude-only),
     each brain's recent health (usage limits, sign-in problems, repeated failures → a cooldown), response times,
     the user's preferred brain, and which brain handled the conversation so far.
  3. The other brain as a fallback, only when nothing was done yet (see brain_run in __init__.py).

Health lives in ~/.config/atticus/jarvis-brains.json. Cooldowns are Jarvis's own retry times, never a guess
at a provider's quota or reset time.
"""
import re
import time

HEALTH = 'jarvis-brains.json'
NAMES = {'claude': 'Claude', 'pi': 'Codex'}
MODES = ('auto', 'off', 'quick-codex', 'quick-claude')
CONTINUITY = 600            # a follow-up within 10 minutes stays with the brain that has the conversation
LATENCIES = 20              # response times kept per brain
# Cooldowns in seconds. Limits back off: 30 min, 1 h, 2 h, then 4 h at most, while they keep happening.
LIMIT_BASE, LIMIT_MAX = 1800, 4 * 3600
COOLDOWN = {'rate_limited': 120, 'signed_out': 900, 'provider_needed': 900, 'setup_needed': 900, 'model_missing': 900,
            'outdated': 900}
FLAKY = {'unavailable', 'timed_out', 'stopped', 'server_rejected', 'offline'}   # three in a row: 10 minutes off
FLAKY_STREAK, FLAKY_COOLDOWN = 3, 600
# Asks that Atticus hands to a background agent, or that are long multi-step jobs: Claude (agents need Claude Code).
AGENTISH = re.compile(r"\b(?:find me|research|look into|compare|investigate|organi[sz]e|clean up my|go through|turn (?:these|this|them)|"
                      r"convert (?:these|this|all)|download|book (?:a|me)|order (?:a|me)|in the background|agent|keep an eye|"
                      r"every (?:day|week|morning|hour)|build (?:me )?a|make (?:me )?a (?:website|spreadsheet|presentation|pdf|report))\b", re.I)
DRAW = re.compile(r"\b(?:draw|sketch|diagram|show me (?:where|how)|point (?:at|to)|teach me|walk me through)\b", re.I)


def _j():
    import jarvis
    return jarvis


def health():
    data = _j()._load(HEALTH, {})
    return {b: data.get(b, {}) if isinstance(data.get(b), dict) else {} for b in NAMES}


def _save(data):
    _j()._save(HEALTH, data)


def resting(brain, now=None):
    """Seconds left in this brain's cooldown (0 when available)."""
    now = time.time() if now is None else now
    return max(0.0, float(health()[brain].get('until', 0)) - now)


def median_latency(brain):
    lat = sorted(x for x in health()[brain].get('lat', []) if isinstance(x, (int, float)))
    return lat[len(lat) // 2] if lat else None


def record(brain, ok, why='', secs=None, now=None):
    """After every attempt: remember the outcome, and start or clear a cooldown."""
    if brain not in NAMES: return
    now = time.time() if now is None else now
    data = health(); h = data[brain]
    if ok:
        h.update(streak=0, limits=0, until=0, why='', last_ok=now)
        if isinstance(secs, (int, float)) and secs > 0: h['lat'] = (h.get('lat', []) + [round(secs, 2)])[-LATENCIES:]
        h['ok'] = h.get('ok', 0) + 1
    elif why and why not in ('cancelled', 'paused', 'too_long'):   # the user's own choices never count against a brain
        h['err'] = h.get('err', 0) + 1
        h['streak'] = h.get('streak', 0) + 1
        h['why'], h['last_fail'] = why, now
        if why in ('plan_limit', 'billing'):
            h['limits'] = h.get('limits', 0) + 1
            h['until'] = now + min(LIMIT_MAX, LIMIT_BASE * 2 ** (h['limits'] - 1))
        elif why in COOLDOWN:
            h['until'] = now + COOLDOWN[why]
        elif why in FLAKY and h['streak'] >= FLAKY_STREAK:
            h['until'] = now + FLAKY_COOLDOWN
    data[brain] = h
    _save(data)


def last_brain(now=None):
    """The brain that answered the latest ask, if it was recent enough to be the same conversation."""
    now = time.time() if now is None else now
    last = _j()._load(HEALTH, {}).get('last', {})
    return last.get('brain') if isinstance(last, dict) and now - last.get('t', 0) < CONTINUITY else None


def remember_answer(brain, now=None):
    data = _j()._load(HEALTH, {})
    data['last'] = {'brain': brain, 't': time.time() if now is None else now}
    _j()._save(HEALTH, data)


def needs_claude(route, task):
    """Claude-only capabilities: drawing and pointing (teach-me), and background agents for long jobs."""
    return route == 'show' or bool(DRAW.search(task or '')) or bool(AGENTISH.search(task or '')) or len((task or '').split()) > 40


def choose(route, task, preferred, now=None):
    """(brain, reason) for one ask in automatic mode. reason is '' when it is simply the preferred brain."""
    now = time.time() if now is None else now
    other = 'pi' if preferred == 'claude' else 'claude'
    if needs_claude(route, task):
        order, why = ['claude', 'pi'], 'needs Claude'
    else:
        order, why = [preferred, other], ''
        follow = last_brain(now)
        if follow and follow != preferred:
            order, why = [follow, preferred], 'same conversation'
        elif route == 'easy':
            fast = {b: median_latency(b) for b in order}
            if all(fast.values()) and fast[other] < fast[preferred] * .7:   # clearly faster for quick asks
                order, why = [other, preferred], 'faster for quick asks'
    for brain in order:
        if resting(brain, now) <= 0:
            return brain, ('' if brain == preferred and not why else why)
    # both resting: try the one whose cooldown ends first; its failure is reported plainly
    brain = min(order, key=lambda b: resting(b, now))
    return brain, 'both brains are resting'


def status_line(now=None):
    """Spoken status: which brain is preferred, and any cooldowns, with Jarvis's own retry times only."""
    import datetime
    now = time.time() if now is None else now
    j = _j(); parts = []
    for brain, name in NAMES.items():
        left = resting(brain, now)
        if left > 0:
            h = health()[brain]
            what = {'plan_limit': 'hit its usage limit', 'billing': 'hit its usage limit', 'rate_limited': 'is rate-limited',
                    'signed_out': 'needs signing in again', 'provider_needed': 'needs setting up'}.get(h.get('why'), 'kept failing')
            back = datetime.datetime.fromtimestamp(now + left).strftime('%-I:%M %p')
            parts.append(f'{name} {what}, so I\'m resting it and will try it again after {back}')
    return '; '.join(parts)
