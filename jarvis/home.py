"""Control4 smart home by voice (design: docs/jarvis-control4.md). Standard library only, no AI.

Login once in Terminal (`atticus.py --jarvis-home-login`): the password goes straight to the Keychain and nowhere else.
Control4's cloud turns that login into a director token (~24 h); every command then goes over the home network to the
controller's own REST API (self-signed certificate, local address only).
"""
import json
import re
import ssl
import time
import urllib.error
import urllib.request

SERVICE = 'Jarvis Control4'   # Keychain: account "email", "password", "token"
MAP = 'jarvis-home.json'      # {ip, common, rooms, items, nick, at}
STATE = 'jarvis-home-token.json'   # {"expires": t} (the token itself is in the Keychain)
CLOUD = 'https://apis.control4.com'
APP_KEY = '78f6791373d61bea49fdb9fb8897f1f3af193f11'   # Control4's public app key, as used by pyControl4 (Home Assistant)
DEFAULT_IP = '10.0.0.11'
_tok = []   # [token, good-until] for this process


class HomeError(Exception):
    """Something to tell the user plainly (never contains the password or token)."""


def _j():
    import jarvis
    return jarvis


def _kc():
    from . import keychain
    return keychain


def _http(method, url, body=None, token=None, local=False, timeout=8):
    """One JSON request. Local controller: certificate not checked (it's self-signed and on the home network)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Accept', 'application/json')
    if data is not None: req.add_header('Content-Type', 'application/json')
    if token: req.add_header('Authorization', f'Bearer {token}')
    ctx = ssl._create_unverified_context() if local else None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def home():
    return _j()._load(MAP, {})


def logged_in():
    return bool(_kc().get('email', SERVICE) and _kc().get('password', SERVICE))


def _cloud_login():
    """Email + password (Keychain) → account token → controller name → director token. Returns (token, seconds, common)."""
    kc = _kc()
    email, password = kc.get('email', SERVICE), kc.get('password', SERVICE)
    if not (email and password): raise HomeError('Control4 isn\'t set up yet. Run the Control4 login once (see docs/jarvis-control4.md).')
    body = {'clientInfo': {'device': {'deviceName': 'Jarvis', 'deviceUUID': '0000000000000000', 'make': 'Jarvis', 'model': 'Mac',
                                      'os': 'Android', 'osVersion': '10'},
                           'userInfo': {'applicationKey': APP_KEY, 'userName': email, 'password': password}}}
    try:
        account = _http('POST', CLOUD + '/authentication/v1/rest', body)['authToken']['token']
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403): raise HomeError('Control4 didn\'t accept your email or password. Run the Control4 login again.')
        raise HomeError(f'Control4\'s login server answered with error {e.code}.')
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        raise HomeError('I couldn\'t reach Control4\'s login server (internet down?).')
    try:
        common = home().get('common') or _http('GET', CLOUD + '/account/v3/rest/accounts', token=account)['account']['controllerCommonName']
        auth = _http('POST', CLOUD + '/authentication/v1/rest/authorization', {'serviceInfo': {'commonName': common, 'services': 'director'}},
                     token=account)['authToken']
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        raise HomeError('Control4 logged you in but wouldn\'t give me access to your controller.')
    return auth['token'], int(auth.get('validSeconds') or 86400), common


def token(force=False):
    """A director token, renewed from the stored login when it is old (or force). Falls back to the last one offline."""
    j, kc = _j(), _kc()
    if not force and _tok and time.time() < _tok[1]: return _tok[0]   # one Keychain read per request, not per light
    old = kc.get('token', SERVICE)
    if old and not force and time.time() < j._load(STATE, {}).get('expires', 0) - 600:
        _tok[:] = [old, time.time() + 60]; return old
    try:
        new, seconds, common = _cloud_login()
    except HomeError:
        if old and not force: return old   # cloud down: the controller may still take yesterday's token
        raise
    kc.set('token', new, SERVICE)
    j._save(STATE, {'expires': time.time() + seconds})
    _tok[:] = [new, time.time() + 60]
    h = home()
    if h.get('common') != common: h['common'] = common; j._save(MAP, h)
    return new


def api(method, path, body=None):
    """Call the controller. An expired token is renewed once and the call retried once."""
    ip = home().get('ip') or DEFAULT_IP
    for attempt in (0, 1):
        try:
            return _http(method, f'https://{ip}/api/v1{path}', body, token=token(force=attempt == 1), local=True, timeout=5)
        except urllib.error.HTTPError as e:
            if e.code == 401 and attempt == 0: continue
            raise HomeError(f'Your Control4 controller answered with error {e.code}.')
        except (urllib.error.URLError, OSError, ValueError) as e:
            if getattr(getattr(e, 'reason', e), 'errno', None) == 65:   # "no route to host": macOS Local Network permission is off
                raise HomeError(f'macOS is blocking me from your home network. Turn on {_j().LISTED} in System Settings, '
                                'Privacy & Security, Local Network.')
            raise HomeError(f'I can\'t reach your Control4 controller at {ip}. Is the Mac on your home Wi-Fi?')


def kind(item):
    """Fixed rules on Control4's proxy names (the proxy is the thing you control; drivers are type 6 and skipped)."""
    p = str(item.get('proxy') or '').lower()
    n = str(item.get('name') or '').lower()
    if 'lock' in p: return 'lock'
    if re.search(r'\bgarage|garagedoor|\bgate\b', p + ' ' + n): return 'garage'
    if 'security' in p or 'alarm' in p: return 'security'
    if p == 'thermostatv2': return 'ac'
    if p == 'fan' or (p == 'light_v2' and re.search(r'\bfan\b', n)): return 'fan'
    if p == 'light_v2': return 'light'
    if p == 'blind': return 'shade'
    return 'other'


def discover():
    """Read rooms and devices from the controller and save the home map (keeps nicknames and the default room)."""
    raw = api('GET', '/items')
    items = []
    for i in raw:
        if i.get('type') != 7: continue   # 7 = proxy (what the app shows); 6 = the driver/module behind it
        k = kind(i)
        if k == 'other' or re.match(r'spare\b', str(i.get('name', '')), re.I): continue   # unused circuits
        caps = i.get('capabilities') or {}
        row = {'id': i['id'], 'name': i.get('name', ''), 'room': i.get('roomName', ''), 'kind': k, 'proxy': i.get('proxy', '')}
        if k == 'light' and caps.get('dimmer'): row['dim'] = True
        if k == 'fan' and i.get('proxy') == 'fan': row['speeds'] = int(caps.get('speeds_count') or 0)
        items.append(row)
    try:
        scenes = api('GET', '/categories/voice-scene')
        items += [{'id': s['id'], 'name': s.get('name', ''), 'room': s.get('roomName', ''), 'kind': 'scene', 'proxy': 'voice-scene'}
                  for s in scenes if isinstance(s, dict) and 'id' in s]
    except HomeError:
        pass
    h = home()
    h.update(ip=h.get('ip') or DEFAULT_IP, rooms=sorted({i['room'] for i in items if i['room']}), items=items, at=time.time())
    h.setdefault('nick', {})
    _j()._save(MAP, h)
    return h


def summary(h=None):
    h = h or home()
    items = h.get('items', [])
    if not items: return 'I don\'t know your home yet.'
    count = {}
    for i in items: count[i['kind']] = count.get(i['kind'], 0) + 1
    parts = ', '.join(f'{n} {k}{"s" if n != 1 else ""}' for k, n in sorted(count.items(), key=lambda x: -x[1]))
    return f"Your home: {len(h.get('rooms', []))} rooms; {parts}."


def login_cli():
    """Terminal only: ask for the Control4 login (password hidden), store it in the Keychain, test it, read the home."""
    import getpass
    kc = _kc()
    print('Control4 login for Jarvis. Your password is hidden as you type and goes only into your Mac\'s Keychain.')
    email = input('Control4 email: ').strip()
    password = getpass.getpass('Control4 password: ')
    if not email or not password: print('Nothing saved.'); return 1
    ip = input(f'Controller address [{DEFAULT_IP}]: ').strip().strip('.') or DEFAULT_IP
    if not (kc.set('email', email, SERVICE) and kc.set('password', password, SERVICE)):
        print('I couldn\'t save that in the Keychain.'); return 1
    h = home(); h['ip'] = ip; _j()._save(MAP, h)
    try:
        token(force=True)
        print('Logged in. Reading your home…')
        print(summary(discover()))
    except HomeError as e:
        print(e); return 1
    return 0


# ---------------------------------------------------------------------------------------------------------------
# Voice: fixed rules, no AI. "turn off the bedroom lights", "dim the downlight to 30", "open the master blackout",
# "set the AC to 24", "is the desk light on", "what's on in the kitchen". Unknown words → None (Atticus handles them).

CATEGORY = {'light': r'lights?|lamps?', 'fan': r'fans?', 'shade': r'curtains?|blinds?|shades?|drapes?',
            'ac': r'a\.?c\.?|acs|air ?con(?:ditioner|ditioning)?|aircon|cooling'}
EVERYTHING = re.compile(r'\b(?:everything|all devices)\b')
HOUSE = re.compile(r'\b(?:(?:in )?(?:the |my )?(?:whole |entire )?(?:house|home)|everywhere|every room|all rooms)\b')
FILLER = re.compile(r"\b(?:the|my|a|an|all|of|in|on|at|for|please|room's|is|are|light level|lighting|ceiling)\b")
ON_OFF = re.compile(r"(?:turn|switch|put|shut) (on|off) (.+)|(?:turn|switch|shut) (.+?) (on|off)|(.+?) (on|off)", re.I)
LEVEL = re.compile(r"(?:dim|set|turn|bring|put|change|make) (.+?) (?:to|at) (\d{1,3})(?: ?%| percent| degrees?| celsius| c)?", re.I)
DIM = re.compile(r"dim (.+)", re.I)
SPEED = re.compile(r"(?:set )?(.+?) (?:to )?speed (\d)|(?:set )?(.+?) (?:fan )?speed to (\d)", re.I)
SHADE = re.compile(r"(open|close|shut|stop) (.+)", re.I)
TEMP = re.compile(r"(?:set|make|change) (?:the )?(?:temperature|temp)(?: (?:in|of) (.+?))? to (\d{2})(?: degrees?| celsius| c)?", re.I)
STATUS = re.compile(r"(?:is|are) (.+?) (on|off|open|closed)|(?:what'?s|what is|which (?:lights|things) are) on(?: in (.+))?|"
                    r"(?:what'?s|what is) the (?:temperature|ac) (?:in|of) (.+)", re.I)
REFRESH = re.compile(r"(?:refresh|update|reload|re-?read) (?:my |the )?(?:home|house|control ?4)(?: devices| lights| map)?", re.I)
YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|do it|go ahead|all of them))*|go ahead|do it", re.I)


def _norm(s):
    return ' '.join(re.sub(r"[^\w\s'&]", ' ', s.lower().replace('’', "'")).split())


def room_aliases(h):
    """Spoken names for each room: its own name and simple shortenings, plus nicknames and "my room"."""
    out = {}
    for room in h.get('rooms', []):
        r = _norm(room)
        names = {r, r.replace("'s", 's'), r.replace(' & ', ' and ')}
        for part in r.split(' & '): names.add(part.strip())
        names |= {n.replace('bedroom', 'room') for n in list(names)} | {n.replace("'s bedroom", '') + "'s room" for n in names if "'s bedroom" in n}
        if r == 'dining': names.add('dining room')
        if r.startswith('home theater'): names |= {'theater', 'theatre', 'home theatre', 'movie room'}
        if r == 'family sitting': names |= {'family room', 'family', 'family area'}
        if r.startswith('terrace'): names.add('terrace')
        if r.startswith('parents'): names |= {"parents' room", "parent's room", "mom and dad's room"}
        for n in names:
            if len(n) > 2 and n not in ('passage',): out.setdefault(n, room)
    for nick, target in (h.get('nick') or {}).items():
        if target in h.get('rooms', []): out[_norm(nick)] = target
    if h.get('default_room'): out.setdefault('my room', h['default_room']); out.setdefault('my bedroom', h['default_room'])
    return out


def resolve(words, h, kinds=('light', 'fan')):
    """(items, question). items empty + question None means "not a home thing" (let Atticus handle it)."""
    w = _norm(words)
    nick = {_norm(k): v for k, v in (h.get('nick') or {}).items()}
    items = [i for i in h.get('items', []) if i['kind'] in kinds or (i['kind'] == 'scene' and 'scene' in kinds)]
    for k, v in nick.items():   # a nickname for one device ("my desk lamp")
        if re.search(rf'\b{re.escape(k)}\b', w) and not isinstance(v, str):
            hit = [i for i in h['items'] if i['id'] == v]
            if hit: return hit, None
    room = None
    for alias, r in sorted(room_aliases(h).items(), key=lambda x: -len(x[0])):
        if re.search(rf"(?<![\w']){re.escape(alias)}(?![\w'])", w):
            room, w = r, re.sub(rf"(?<![\w']){re.escape(alias)}(?![\w'])", ' ', w, count=1); break
    house = bool(HOUSE.search(w)); w = HOUSE.sub(' ', w)
    every = bool(EVERYTHING.search(w)); w = EVERYTHING.sub(' ', w)
    cats = [k for k, pat in CATEGORY.items() if re.search(rf'\b(?:{pat})\b', w)]
    specific = _norm(FILLER.sub(' ', re.sub('|'.join(rf'\b(?:{CATEGORY[k]})\b' for k in CATEGORY if k != 'fan'), ' ', w)))
    if cats == ['fan'] and specific in ('fan', 'fans'): specific = ''
    if not (room or house or cats or every or specific): return [], None
    pool = [i for i in items if (not cats or i['kind'] in cats or (i['kind'] == 'fan' and 'fan' in cats))]
    if specific:
        exact = [i for i in pool if _norm(i['name']) == specific]
        words_ = [x.rstrip('s') if len(x) > 3 else x for x in specific.split()]
        pool = exact or [i for i in pool if all(re.search(rf'\b{re.escape(x)}', _norm(i['name'])) for x in words_)]
    if not pool: return [], None if not (room or cats) else f"I couldn't find {words.strip()} in your Control4 home."
    if room: pool = [i for i in pool if i['room'] == room]
    elif not house:
        rooms = sorted({i['room'] for i in pool})
        default = h.get('default_room')
        if len(rooms) > 1 and default in rooms: pool = [i for i in pool if i['room'] == default]
        elif len(rooms) > 1:
            return [], 'Which room? ' + ', '.join(rooms[:8]) + ('…' if len(rooms) > 8 else '') + ". Or say “in the whole house”."
    if not pool: return [], f"There's no {specific or ' '.join(cats) or 'device'} like that in {room}."
    return pool, None


def _send(item, command, params=None):
    return api('POST', f"/items/{item['id']}/commands", {'async': True, 'command': command, 'tParams': params or {}})


def _many(items, fn):
    """Run fn(item) for every item, up to 8 at a time (a room is ~0.3 s, the whole house ~1-2 s). Returns failures."""
    from concurrent.futures import ThreadPoolExecutor
    def one(i):
        try: fn(i); return None
        except HomeError as e: return str(e)
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [e for e in pool.map(one, items) if e]


def states(items):
    """{id: {'on': bool, 'level': int|None, 'speed': int|None}} in one request for all of them."""
    want = 'LIGHT_STATE,LIGHT_LEVEL,IS_ON,CURRENT_SPEED,Level,DISPLAY_COOLSETPOINT,HVAC_MODE'
    ids = {i['id'] for i in items}
    out = {i: {} for i in ids}
    for v in api('GET', f'/items/variables?varnames={want}'):
        if isinstance(v, dict) and v.get('id') in ids: out[v['id']][v.get('varName')] = v.get('value')
    return out


def _on(state):
    return bool(int(state.get('LIGHT_STATE') or state.get('IS_ON') or 0)) if state else False


def _set_power(item, on, level=None):
    if item['proxy'] == 'fan':   # level = speed 1-5 (a percentage is turned into a speed)
        if not on: return _send(item, 'OFF')
        if not level: return _send(item, 'ON')
        top = item.get('speeds') or 5
        return _send(item, 'SET_SPEED', {'SPEED': level if level <= top else max(1, round(level / 100 * top))})
    if level is not None and item.get('dim'): return _send(item, 'SET_LEVEL', {'LEVEL': max(0, min(100, level))})
    return _send(item, 'ON' if on else 'OFF')


def _label(items, room_hint=True):
    if len(items) == 1:
        i = items[0]; return f"the {i['name']} in {i['room']}" if room_hint and _norm(i['room']) not in _norm(i['name']) else f"the {i['name']}"
    rooms = sorted({i['room'] for i in items})
    kinds = sorted({i['kind'] for i in items})
    what = ' and '.join({'light': 'lights', 'fan': 'fans', 'shade': 'curtains', 'ac': 'ACs'}.get(k, k) for k in kinds)
    return f"{len(items)} {what} in " + (rooms[0] if len(rooms) == 1 else f"{len(rooms)} rooms")


def _act(items, on, level=None):
    """Switch/dim, remembering what each one was for undo."""
    from . import undo
    before = states(items)
    failed = _many(items, lambda i: _set_power(i, on, level))
    record = [{'id': i['id'], 'proxy': i['proxy'], 'dim': i.get('dim', False), 'on': _on(before.get(i['id'])),
               'level': before.get(i['id'], {}).get('LIGHT_LEVEL'), 'speed': before.get(i['id'], {}).get('CURRENT_SPEED')} for i in items]
    fans = any(i['proxy'] == 'fan' for i in items)
    verb = (f"set to speed {level}" if fans and level <= 5 else f"set to {level}%") if level is not None and on else ('on' if on else 'off')
    undo.record(f'turned {_label(items)} {verb}', 'home', {'items': record})
    if len(failed) == len(items): return failed[0]
    said = f"{_label(items)[0].upper()}{_label(items)[1:]} {'is' if len(items) == 1 else 'are'} {verb}."
    if level is not None and on and not any(i.get('dim') or i['proxy'] == 'fan' for i in items):
        said = f"{_label(items)[0].upper()}{_label(items)[1:]} can only switch on or off, so I turned {'it' if len(items) == 1 else 'them'} on."
    return said + (f" {len(failed)} didn't respond." if failed else '')


def restore(d):
    """Undo: put each light/fan back how it was."""
    h = {i['id']: i for i in home().get('items', [])}
    def back(r):
        item = {**h.get(r['id'], {}), 'id': r['id'], 'proxy': r['proxy'], 'dim': r.get('dim')}
        if r['proxy'] == 'fan': _set_power(item, r['on'], r.get('speed') if r['on'] else None)
        elif r['on'] and r.get('dim') and r.get('level') is not None: _set_power(item, True, int(r['level']))
        else: _set_power(item, r['on'])
    failed = _many(d.get('items', []), back)
    return 'Put the lights back how they were.' + (f" {len(failed)} didn't respond." if failed else '')


def _shade(items, verb):
    command = {'open': 'SET_LEVEL_TARGET:LEVEL_TARGET_OPEN', 'close': 'SET_LEVEL_TARGET:LEVEL_TARGET_CLOSED', 'stop': 'STOP'}[verb]
    failed = _many(items, lambda i: _send(i, command))
    if len(failed) == len(items): return failed[0]
    done = {'open': 'Opening', 'close': 'Closing', 'stop': 'Stopped'}[verb]
    return f"{done} {_label(items)}." + (f" {len(failed)} didn't respond." if failed else '')


def _ac(items, on=None, temp=None):
    if temp is not None and not 16 <= temp <= 30: return 'I can set the AC between 16 and 30 degrees.'
    def go(i):
        if on is False: return _send(i, 'SET_MODE_HVAC', {'MODE': 'Off'})
        _send(i, 'SET_MODE_HVAC', {'MODE': 'Cool'})
        if temp is not None: _send(i, 'SET_SETPOINT_COOL', {'CELSIUS': temp})
    failed = _many(items, go)
    if len(failed) == len(items): return failed[0]
    what = _label(items, room_hint=False)
    said = f"{what[0].upper()}{what[1:]} {'is' if len(items) == 1 else 'are'} " + ('off.' if on is False else f"cooling to {temp}°." if temp else 'on.')
    return said + (f" {len(failed)} didn't respond." if failed else '')


def _status(items, room=None):
    st = states(items)
    if room is not None:
        on = [i for i in items if i['kind'] in ('light', 'fan') and _on(st.get(i['id']))]
        if not on: return f"Everything's off in {room}." if room else 'All the lights and fans are off.'
        return f"On in {room or 'the house'}: " + ', '.join(i['name'] if room else f"{i['room']} {i['name']}" for i in on[:15]) + '.'
    parts = []
    for i in items:
        s = st.get(i['id'], {})
        if i['kind'] == 'ac':
            parts.append(f"{_label([i])} is " + ('off' if s.get('HVAC_MODE') == 'Off' else f"cooling to {s.get('DISPLAY_COOLSETPOINT')}°"))
        elif i['kind'] == 'shade':
            parts.append(f"{_label([i])} is " + ('open' if int(s.get('Level') or 0) > 0 else 'closed'))
        else:
            lvl = s.get('LIGHT_LEVEL') if i.get('dim') else None
            parts.append(f"{_label([i])} is " + (f"on at {lvl}%" if _on(s) and lvl not in (None, 100) else 'on' if _on(s) else 'off'))
    return ('; '.join(parts[:10]) + '.')[0].upper() + ('; '.join(parts[:10]) + '.')[1:]


def words():
    """Room and device names for the speech vocabulary."""
    h = home()
    return list(h.get('rooms', [])) + sorted({i['name'] for i in h.get('items', []) if not re.match(r'(?:fan|spare|.*\(centralized\))', i['name'], re.I)})


def handle(t, live, scene=False, dry=False):
    """scene: a step of the user's own mode (no "which room?"/"yes" questions; nothing read aloud). dry: only say whether
    these words are a home command ('ok' or None), changing nothing."""
    j = _j()
    if scene or dry: live = False
    pending = {} if scene or dry else j._load(j.PENDING, {})
    if pending.get('kind') == 'home' and time.time() - pending.get('t', 0) < 120 and YES.fullmatch(t.strip(' .!')):
        if live: return None
        j._save(j.PENDING, {}); j.A['fast'].cmds = []
        h = home(); ids = set(pending['ids'])
        items = [i for i in h.get('items', []) if i['id'] in ids]
        return _run(pending['op'], items, pending.get('arg'))
    s = t.strip().rstrip('.!?')
    if REFRESH.fullmatch(s):
        if live or scene or dry: return None
        j.A['fast'].cmds = []
        try: return 'Done. ' + summary(discover())
        except HomeError as e: return str(e)
    if not re.search(r'\b(?:turn|switch|shut|put|dim|set|bring|make|change|open|close|stop|is|are|what|which|lights?|fans?|speed|ac|temp)', s, re.I):
        return None
    h = home()
    if not h.get('items'): return None   # Control4 not set up: these words belong to Atticus
    op = arg = None
    m = TEMP.fullmatch(s)
    if m: op, target, arg, kinds = 'ac', (m[1] or '') + ' ac', int(m[2]), ('ac',)
    if not op and (m := SPEED.fullmatch(s)): op, target, arg, kinds = 'speed', m[1] or m[3], int(m[2] or m[4]), ('fan',)
    if not op and (m := LEVEL.fullmatch(s)):
        target, arg = m[1], int(m[2])
        op, kinds = ('ac', ('ac',)) if re.search(rf"\b(?:{CATEGORY['ac']})\b", _norm(target)) else ('level', ('light', 'fan'))
    if not op and (m := STATUS.fullmatch(s)):
        if scene or dry: return None
        if m[3] is not None or (m[0].lower().startswith(('what', 'which')) and not m[4]):
            if live: return None
            room = None
            if m[3]:
                place = re.sub(r"^(?:the|my) ", '', _norm(m[3]))
                room = h.get('default_room') if place in ('here', 'my room', 'my bedroom') else room_aliases(h).get(place)
                if room is None: return None
            items = [i for i in h['items'] if i['kind'] in ('light', 'fan') and (room is None or i['room'] == room)]
            j.A['fast'].cmds = []
            try: return _status(items, room or '')
            except HomeError as e: return str(e)
        op, target, kinds = 'status', m[1] or f"{m[4]} ac", ('light', 'fan', 'shade', 'ac')
    if not op and (m := SHADE.fullmatch(s)):
        op, arg, target, kinds = 'shade', {'shut': 'close'}.get(m[1].lower(), m[1].lower()), m[2], ('shade',)
    if not op and (m := DIM.fullmatch(s)): op, target, arg, kinds = 'level', m[1], 30, ('light',)
    if not op and (m := ON_OFF.fullmatch(s)):
        on = (m[1] or m[4] or m[6]).lower() == 'on'; target = m[2] or m[3] or m[5]
        is_ac = re.search(rf"\b(?:{CATEGORY['ac']})\b", _norm(target))
        op, arg, kinds = ('ac_power', on, ('ac',)) if is_ac else ('power', on, ('light', 'fan'))
    if not op: return None
    items, question = resolve(target, h, kinds)
    if dry: return 'ok' if items else None
    if not items:
        if question is None or scene: return None
        if live: return None
        j.A['fast'].cmds = []; return question
    if live: return None
    j.A['fast'].cmds = []
    rooms = {i['room'] for i in items}
    if op != 'status' and len(rooms) > 1 and not scene:   # more than one room: other people's rooms too, so ask first
        others = sorted(r for r in rooms if r != h.get('default_room'))
        j._save(j.PENDING, {'kind': 'home', 'op': op, 'arg': arg, 'ids': [i['id'] for i in items], 't': time.time()})
        return (f"That's {_label(items)}, including {', '.join(others[:4])}{'…' if len(others) > 4 else ''}, where other people may be. "
                f"Say “yes” to go ahead.")
    return _run(op, items, arg)


def _run(op, items, arg):
    try:
        if op == 'power': return _act(items, arg)
        if op in ('level', 'speed'): return _act(items, arg > 0, arg)
        if op == 'shade': return _shade(items, arg)
        if op == 'ac': return _ac(items, True, arg)
        if op == 'ac_power': return _ac(items, arg)
        if op == 'status': return _status(items)
    except HomeError as e:
        return str(e)
    return None
