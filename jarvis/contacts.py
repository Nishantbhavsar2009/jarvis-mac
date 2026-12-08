"""Contact lookups by voice: "what's Sam's phone number", "what's mom's email", "when is Priya's birthday", "what's dad's address".
Read-only, through the Contacts app's AppleScript (macOS asks once to allow it). Nothing is sent anywhere, nothing is changed.
"mom"/"dad"/… also match the relations on your own card (Contacts → your card → "mother"), or a contact named that.
Runs only after Jarvis's own notes ("remember mom's number is …" wins).
"""
import re

ASK = re.compile(r"(?:what(?:'s| is)|tell me|give me|read me|find|look up)(?: me)? ([a-z][\w .'-]{0,30}?)'s? (phone(?: number)?|(?:mobile|cell)(?: number)?|number|e-?mail(?: address)?|birthday|address|home address)|"
                 r"when(?:'s| is) ([a-z][\w .'-]{0,30}?)'s? birthday|how do i (?:reach|contact) ([a-z][\w .'-]{0,30})", re.I)
RELATIONS = {'mom': 'mother', 'mum': 'mother', 'mummy': 'mother', 'mommy': 'mother', 'mother': 'mother', 'dad': 'father', 'daddy': 'father',
             'papa': 'father', 'father': 'father', 'sister': 'sister', 'brother': 'brother', 'wife': 'spouse', 'husband': 'spouse',
             'partner': 'partner', 'grandma': 'grandmother', 'grandpa': 'grandfather', 'son': 'child', 'daughter': 'child'}
NOT_PEOPLE = re.compile(r"^(?:my|the|this|that|your|it|its|today|tomorrow|ip|wifi|wi-fi|battery|mac|computer|phone|screen|apple|google)$", re.I)
SCRIPT = '''on run argv
set who to item 1 of argv
set rel to item 2 of argv
set out to ""
tell application "Contacts"
  set found to (every person whose name contains who or nickname contains who)
  if (count of found) is 0 and rel is not "" then
    try
      set relName to value of first related name of my card whose label contains rel
      set found to (every person whose name contains relName)
    end try
  end if
  set n to count of found
  if n > 4 then set n to 4
  repeat with i from 1 to n
    set p to item i of found
    set ph to ""
    repeat with x in phones of p
      set ph to ph & (label of x) & "=" & (value of x) & ";"
    end repeat
    set em to ""
    repeat with x in emails of p
      set em to em & (value of x) & ";"
    end repeat
    set bd to ""
    try
      set d to birth date of p
      if d is not missing value then set bd to (month of d as string) & " " & (day of d as string)
    end try
    set ad to ""
    try
      set ad to formatted address of first address of p
    end try
    set out to out & (name of p) & tab & ph & tab & em & tab & bd & tab & ad & linefeed
  end repeat
end tell
return out
end run'''


def _j():
    import jarvis
    return jarvis


def lookup(name):
    rel = RELATIONS.get(name.lower(), '')
    out = _j().A['osa'](SCRIPT, name, rel, timeout=15)
    people = []
    for line in (out or '').splitlines():
        parts = (line.split('\t') + [''] * 5)[:5]
        if not parts[0].strip(): continue
        phones = [p.split('=', 1) for p in parts[1].split(';') if '=' in p]
        people.append({'name': parts[0].strip(), 'phones': [(re.sub(r"[_$!<>]", '', l).strip().lower() or 'phone', v.strip()) for l, v in phones],
                       'emails': [e.strip() for e in parts[2].split(';') if e.strip()], 'birthday': parts[3].strip(), 'address': ' '.join(parts[4].split())})
    return people


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    m = ASK.fullmatch(s)
    if not m: return None
    name = (m[1] or m[3] or m[4] or '').strip()
    name = re.sub(r"^(?:my|our) ", '', name, flags=re.I)
    what = (m[2] or ('birthday' if m[3] else 'phone')).lower()
    if not name or NOT_PEOPLE.match(name): return None
    if live: return None
    people = lookup(name)
    j = _j()
    if not people:
        return (f"I couldn't find {name} in your Contacts. If Contacts never asked, allow {j.LISTED} under System Settings → Privacy & Security → "
                f"Automation → Contacts." if name.lower() not in RELATIONS else
                f"I couldn't find your {name} in Contacts. Add a relation to your own card (Contacts → your card → add “{RELATIONS[name.lower()]}”) or a contact called {name.title()}.")
    if len(people) > 1 and not any(p['name'].lower() == name.lower() for p in people):
        return f"I found {len(people)} people: {', '.join(p['name'] for p in people)}. Which one? Say their full name."
    p = next((p for p in people if p['name'].lower() == name.lower()), people[0])
    j.A['fast'].cmds = []
    if what.startswith(('phone', 'mobile', 'cell', 'number')):
        if not p['phones']: return f"{p['name']} has no phone number in Contacts."
        mobile = [x for x in p['phones'] if 'mobile' in x[0] or 'iphone' in x[0] or 'cell' in x[0]]
        best = mobile if what.startswith(('mobile', 'cell')) and mobile else p['phones']
        return f"{p['name']}: " + '; '.join(f"{l} {v}" for l, v in best[:3]) + '.'
    if what.startswith('e'):
        return f"{p['name']}: {', '.join(p['emails'][:3])}." if p['emails'] else f"{p['name']} has no email address in Contacts."
    if what == 'birthday':
        return f"{p['name']}'s birthday is {p['birthday']}." if p['birthday'] else f"{p['name']} has no birthday in Contacts."
    if 'address' in what:
        return f"{p['name']}: {p['address']}." if p['address'] else f"{p['name']} has no address in Contacts."
    if p['phones'] or p['emails']:
        return f"{p['name']}: " + '; '.join([f"{l} {v}" for l, v in p['phones'][:2]] + p['emails'][:1]) + '.'
    return f"{p['name']} has no phone number or email in Contacts."
