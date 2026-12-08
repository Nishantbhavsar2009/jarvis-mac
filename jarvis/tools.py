"""Everyday instant tools, all local and without AI (each answer well under 0.5 s):

- Unit conversion: "convert 5 miles to km", "72 fahrenheit in celsius", "how many cups in a liter".
- World clock: "what time is it in Tokyo", "what's 3 pm in London", "time difference with New York".
- Dictionary (macOS's own Dictionary app data): "define serendipity", "what does ephemeral mean", "spell necessary".
- Random: "flip a coin", "roll two dice", "roll a d20", "pick a number between 1 and 50", "pick one: pizza or tacos".
- Money maths: "18% tip on 64.50", "split 120 four ways", "split 80 between 3 with a 20% tip", "percent change from 50 to 65".
- Countdowns you name: "add a countdown to my exam on March 3", "how many days until my exam", "list my countdowns".
- Text tools on the selected text: "count the words in this", "make this uppercase" (result goes on the clipboard).
State: jarvis-countdowns.json [{name, date (YYYY-MM-DD), added}].
"""
import datetime as dt
import os
import random
import re
import subprocess
import time

COUNTDOWNS = 'jarvis-countdowns.json'
NUMWORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'eleven': 11, 'twelve': 12, 'twenty': 20, 'fifty': 50, 'hundred': 100, 'a hundred': 100, 'half a': .5, 'half an': .5}
_NUM = r"(-?\d+(?:[.,]\d+)?|" + '|'.join(sorted(map(re.escape, NUMWORDS), key=len, reverse=True)) + r")"


def _j():
    import jarvis
    return jarvis


def num(w):
    w = w.lower().strip()
    if w in NUMWORDS: return NUMWORDS[w]
    return float(w.replace(',', '')) if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", w) else float(w.replace(',', '.'))


def nice(x, places=2):
    """12.0 -> "12", 3.14159 -> "3.14", 1234567.8 -> "1,234,567.8", tiny/huge -> 3 significant figures."""
    if x == 0: return '0'
    if abs(x) < 0.01 or abs(x) >= 1e12: return f"{x:.3g}"
    p = places if abs(x) >= 1 else 4
    return f"{round(x, p):,.{p}f}".rstrip('0').rstrip('.')


# --- unit conversion ---------------------------------------------------------------------------------------
# unit -> (dimension, factor to the base unit). Base: metre, kilogram, litre, second, metre/second, byte, square metre, joule.
UNITS = {}
def _u(dim, factor, *names):
    for n in names: UNITS[n] = (dim, factor)
_u('length', 1, 'm', 'meter', 'meters', 'metre', 'metres')
_u('length', 1000, 'km', 'kilometer', 'kilometers', 'kilometre', 'kilometres', 'kms')
_u('length', .01, 'cm', 'centimeter', 'centimeters', 'centimetre', 'centimetres')
_u('length', .001, 'mm', 'millimeter', 'millimeters', 'millimetre', 'millimetres')
_u('length', 1609.344, 'mi', 'mile', 'miles')
_u('length', .9144, 'yd', 'yard', 'yards')
_u('length', .3048, 'ft', 'foot', 'feet')
_u('length', .0254, 'in', 'inch', 'inches')
_u('length', 1852, 'nautical mile', 'nautical miles')
_u('mass', 1, 'kg', 'kilo', 'kilos', 'kilogram', 'kilograms', 'kgs')
_u('mass', .001, 'g', 'gram', 'grams', 'gm', 'gms')
_u('mass', 1e-6, 'mg', 'milligram', 'milligrams')
_u('mass', .45359237, 'lb', 'lbs', 'pound', 'pounds')
_u('mass', .028349523125, 'oz', 'ounce', 'ounces')
_u('mass', 6.35029318, 'stone', 'stones')
_u('mass', 1000, 'tonne', 'tonnes', 'metric ton', 'metric tons')
_u('volume', 1, 'l', 'liter', 'liters', 'litre', 'litres')
_u('volume', .001, 'ml', 'milliliter', 'milliliters', 'millilitre', 'millilitres')
_u('volume', 3.785411784, 'gallon', 'gallons', 'gal')
_u('volume', .946352946, 'quart', 'quarts', 'qt')
_u('volume', .473176473, 'pint', 'pints', 'pt')
_u('volume', .2365882365, 'cup', 'cups')
_u('volume', .0295735295625, 'fluid ounce', 'fluid ounces', 'fl oz')
_u('volume', .01478676478125, 'tablespoon', 'tablespoons', 'tbsp')
_u('volume', .00492892159375, 'teaspoon', 'teaspoons', 'tsp')
_u('time', 1, 's', 'sec', 'secs', 'second', 'seconds')
_u('time', 60, 'min', 'mins', 'minute', 'minutes')
_u('time', 3600, 'h', 'hr', 'hrs', 'hour', 'hours')
_u('time', 86400, 'day', 'days')
_u('time', 604800, 'week', 'weeks')
_u('time', 31557600, 'year', 'years')
_u('speed', 1, 'meters per second', 'm/s')
_u('speed', 1000 / 3600, 'km/h', 'kmh', 'kph', 'kilometers per hour', 'kilometres per hour')
_u('speed', 1609.344 / 3600, 'mph', 'miles per hour')
_u('speed', 1852 / 3600, 'knot', 'knots')
_u('data', 1, 'byte', 'bytes')
_u('data', 1e3, 'kb', 'kilobyte', 'kilobytes')
_u('data', 1e6, 'mb', 'megabyte', 'megabytes')
_u('data', 1e9, 'gb', 'gigabyte', 'gigabytes', 'gig', 'gigs')
_u('data', 1e12, 'tb', 'terabyte', 'terabytes')
_u('area', 1, 'square meter', 'square meters', 'square metre', 'square metres', 'sq m', 'm2')
_u('area', .09290304, 'square foot', 'square feet', 'sq ft')
_u('area', 4046.8564224, 'acre', 'acres')
_u('area', 10000, 'hectare', 'hectares')
_u('area', 1e6, 'square kilometer', 'square kilometers', 'square km', 'km2')
_u('area', 2589988.110336, 'square mile', 'square miles')
_u('energy', 1, 'joule', 'joules')
_u('energy', 4184, 'kcal', 'kilocalorie', 'kilocalories', 'calorie', 'calories')
_u('energy', 3.6e6, 'kwh', 'kilowatt hour', 'kilowatt hours')
TEMPS = {'c': 'C', 'celsius': 'C', 'centigrade': 'C', 'f': 'F', 'fahrenheit': 'F', 'k': 'K', 'kelvin': 'K'}
SHORT = {'C': '°C', 'F': '°F', 'K': 'K'}
_UNIT = r"((?:square |sq |fluid |nautical |metric |degrees? )?[a-z/2]+(?: (?:per) (?:hour|second))?(?: (?:ounces?|hours?|feet|foot|miles?|meters?|metres?|kilometers?|km|ft|m))?)"
CONVERT = re.compile(r"(?:convert |what(?:'s| is) |how much is )?" + _NUM + r" ?" + _UNIT + r" (?:to|in|into|in to|as) " + _UNIT, re.I)
HOW_MANY = re.compile(r"how many " + _UNIT + r" (?:are )?(?:in|is|make|equal|per) (?:an? |one )?(?:" + _NUM + r" )?" + _UNIT, re.I)


def _unit(word):
    w = word.lower().strip().replace('²', '2')
    w = re.sub(r"^degrees? ", '', w)
    if w in TEMPS: return ('temp', TEMPS[w])
    if w in UNITS: return UNITS[w]
    if w.endswith('s') and w[:-1] in UNITS: return UNITS[w[:-1]]
    return None


def _temp(v, a, b):
    c = v if a == 'C' else (v - 32) * 5 / 9 if a == 'F' else v - 273.15
    return c if b == 'C' else c * 9 / 5 + 32 if b == 'F' else c + 273.15


PLURALS = {'foot': 'feet', 'inch': 'inches', 'feet': 'feet', 'square foot': 'square feet'}


def _label(word, value):
    w = word.lower().strip()
    if abs(value) == 1:
        if w == 'feet': return 'foot'
        if w == 'inches': return 'inch'
        if w.endswith('s') and w[:-1] in UNITS and len(w) > 4: return w[:-1]
        return w
    if w in PLURALS: return PLURALS[w]
    if w in UNITS and len(w) > 3 and '/' not in w and not w.endswith(('s', 'mph', 'kph', 'kmh')) and ' per ' not in w and w not in ('kcal', 'kwh', 'tbsp'): return w + 's'
    return w


def convert(value, a, b):
    """The converted amount as a sentence, or None when the units aren't the same kind."""
    ua, ub = _unit(a), _unit(b)
    if not ua or not ub or ua[0] != ub[0]: return None
    if ua[0] == 'temp':
        out = _temp(value, ua[1], ub[1])
        return f"{nice(value)}{SHORT[ua[1]]} is {nice(out, 1)}{SHORT[ub[1]]}."
    out = value * ua[1] / ub[1]
    return f"{nice(value)} {_label(a, value)} is {nice(out)} {_label(b, out)}."


# --- world clock -------------------------------------------------------------------------------------------
ZONES = {
    'london': 'Europe/London', 'uk': 'Europe/London', 'england': 'Europe/London', 'britain': 'Europe/London', 'dublin': 'Europe/Dublin',
    'ireland': 'Europe/Dublin', 'paris': 'Europe/Paris', 'france': 'Europe/Paris', 'berlin': 'Europe/Berlin', 'germany': 'Europe/Berlin',
    'madrid': 'Europe/Madrid', 'spain': 'Europe/Madrid', 'rome': 'Europe/Rome', 'italy': 'Europe/Rome', 'amsterdam': 'Europe/Amsterdam',
    'zurich': 'Europe/Zurich', 'switzerland': 'Europe/Zurich', 'stockholm': 'Europe/Stockholm', 'moscow': 'Europe/Moscow', 'russia': 'Europe/Moscow',
    'istanbul': 'Europe/Istanbul', 'turkey': 'Europe/Istanbul', 'athens': 'Europe/Athens', 'greece': 'Europe/Athens', 'lisbon': 'Europe/Lisbon',
    'portugal': 'Europe/Lisbon', 'dubai': 'Asia/Dubai', 'uae': 'Asia/Dubai', 'abu dhabi': 'Asia/Dubai', 'riyadh': 'Asia/Riyadh',
    'saudi arabia': 'Asia/Riyadh', 'doha': 'Asia/Qatar', 'qatar': 'Asia/Qatar', 'india': 'Asia/Kolkata', 'mumbai': 'Asia/Kolkata',
    'delhi': 'Asia/Kolkata', 'new delhi': 'Asia/Kolkata', 'bangalore': 'Asia/Kolkata', 'bengaluru': 'Asia/Kolkata', 'ahmedabad': 'Asia/Kolkata',
    'pune': 'Asia/Kolkata', 'kolkata': 'Asia/Kolkata', 'chennai': 'Asia/Kolkata', 'hyderabad': 'Asia/Kolkata', 'surat': 'Asia/Kolkata',
    'vadodara': 'Asia/Kolkata', 'gujarat': 'Asia/Kolkata', 'karachi': 'Asia/Karachi', 'pakistan': 'Asia/Karachi', 'dhaka': 'Asia/Dhaka',
    'kathmandu': 'Asia/Kathmandu', 'nepal': 'Asia/Kathmandu', 'colombo': 'Asia/Colombo', 'sri lanka': 'Asia/Colombo',
    'singapore': 'Asia/Singapore', 'kuala lumpur': 'Asia/Kuala_Lumpur', 'malaysia': 'Asia/Kuala_Lumpur', 'bangkok': 'Asia/Bangkok',
    'thailand': 'Asia/Bangkok', 'jakarta': 'Asia/Jakarta', 'bali': 'Asia/Makassar', 'hong kong': 'Asia/Hong_Kong', 'shanghai': 'Asia/Shanghai',
    'beijing': 'Asia/Shanghai', 'china': 'Asia/Shanghai', 'taipei': 'Asia/Taipei', 'taiwan': 'Asia/Taipei', 'seoul': 'Asia/Seoul',
    'korea': 'Asia/Seoul', 'south korea': 'Asia/Seoul', 'tokyo': 'Asia/Tokyo', 'japan': 'Asia/Tokyo', 'osaka': 'Asia/Tokyo',
    'manila': 'Asia/Manila', 'philippines': 'Asia/Manila', 'sydney': 'Australia/Sydney', 'melbourne': 'Australia/Melbourne',
    'australia': 'Australia/Sydney', 'brisbane': 'Australia/Brisbane', 'perth': 'Australia/Perth', 'auckland': 'Pacific/Auckland',
    'new zealand': 'Pacific/Auckland', 'honolulu': 'Pacific/Honolulu', 'hawaii': 'Pacific/Honolulu', 'new york': 'America/New_York',
    'nyc': 'America/New_York', 'boston': 'America/New_York', 'washington': 'America/New_York', 'miami': 'America/New_York',
    'atlanta': 'America/New_York', 'toronto': 'America/Toronto', 'montreal': 'America/Toronto', 'chicago': 'America/Chicago',
    'dallas': 'America/Chicago', 'houston': 'America/Chicago', 'austin': 'America/Chicago', 'denver': 'America/Denver',
    'phoenix': 'America/Phoenix', 'los angeles': 'America/Los_Angeles', 'la': 'America/Los_Angeles', 'san francisco': 'America/Los_Angeles',
    'seattle': 'America/Los_Angeles', 'silicon valley': 'America/Los_Angeles', 'california': 'America/Los_Angeles', 'vancouver': 'America/Vancouver',
    'mexico city': 'America/Mexico_City', 'mexico': 'America/Mexico_City', 'sao paulo': 'America/Sao_Paulo', 'brazil': 'America/Sao_Paulo',
    'buenos aires': 'America/Argentina/Buenos_Aires', 'argentina': 'America/Argentina/Buenos_Aires', 'lima': 'America/Lima',
    'bogota': 'America/Bogota', 'santiago': 'America/Santiago', 'cairo': 'Africa/Cairo', 'egypt': 'Africa/Cairo', 'lagos': 'Africa/Lagos',
    'nigeria': 'Africa/Lagos', 'nairobi': 'Africa/Nairobi', 'kenya': 'Africa/Nairobi', 'johannesburg': 'Africa/Johannesburg',
    'cape town': 'Africa/Johannesburg', 'south africa': 'Africa/Johannesburg', 'tel aviv': 'Asia/Jerusalem', 'israel': 'Asia/Jerusalem',
    'tehran': 'Asia/Tehran', 'iran': 'Asia/Tehran', 'utc': 'UTC', 'gmt': 'UTC',
    'eastern': 'America/New_York', 'est': 'America/New_York', 'edt': 'America/New_York', 'central': 'America/Chicago',
    'cst': 'America/Chicago', 'mountain': 'America/Denver', 'mst': 'America/Denver', 'pacific': 'America/Los_Angeles',
    'pst': 'America/Los_Angeles', 'pdt': 'America/Los_Angeles', 'ist': 'Asia/Kolkata', 'indian': 'Asia/Kolkata', 'bst': 'Europe/London',
    'cet': 'Europe/Paris', 'jst': 'Asia/Tokyo', 'aest': 'Australia/Sydney',
}
_PLACE = r"(?:the )?([a-z][a-z .']{0,30}?)"
TIME_IN = re.compile(r"what(?:'s| is) the (?:time|current time) (?:in|at) " + _PLACE + r"(?: right now| now)?|what time is it (?:in|at) " + _PLACE + r"(?: right now| now)?|"
                     r"(?:current |the )?time in " + _PLACE + r"(?: now)?", re.I)
_CLK = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"
AT_THERE = re.compile(r"(?:what(?:'s| is| time is) |convert )?" + _CLK + r"(?: here| my time| our time| for me)? (?:in|to) " + _PLACE + r"(?: time)?", re.I)
AT_HERE = re.compile(r"(?:what(?:'s| is| time is) |convert )?" + _CLK + " " + _PLACE + r" time(?: (?:here|in my time|for me|my time|to my time|local time|in local time))?", re.I)
DIFF = re.compile(r"(?:what(?:'s| is) the )?time difference (?:between (?:me|here|us) and|with|to|from) " + _PLACE + r"|how many hours (?:ahead|behind) is " + _PLACE + r"|how far ahead is " + _PLACE, re.I)


def zone(place):
    from zoneinfo import ZoneInfo
    p = re.sub(r"\s+", ' ', (place or '').lower().strip(" .?!'")).removesuffix(' city').removesuffix(' time')
    name = ZONES.get(p)
    if not name: return None
    try: return ZoneInfo(name)
    except Exception: return None


def _clock(d):
    return f"{d.hour % 12 or 12}:{d.minute:02d} {'AM' if d.hour < 12 else 'PM'}"


def _offset(tz, now):
    h = (now.astimezone(tz).utcoffset() - now.astimezone().utcoffset()).total_seconds() / 3600
    if h == 0: return 'the same time as you'
    return f"{nice(abs(h))} hour{'s' if abs(h) != 1 else ''} {'ahead of' if h > 0 else 'behind'} you"


def _day_note(a, b):
    d = (a.date() - b.date()).days
    return ' tomorrow' if d == 1 else ' yesterday' if d == -1 else ''


def _name(place):
    p = place.strip()
    return p.upper() if len(p) <= 4 and p.lower() in ZONES else p.title()


def world_time(place, now=None):
    tz = zone(place)
    if not tz: return None
    now = now or dt.datetime.now().astimezone()
    there = now.astimezone(tz)
    return f"It's {_clock(there)}{_day_note(there, now)} ({there.strftime('%A')}) in {_name(place)}, {_offset(tz, now)}."


def _hm(h, m, ap):
    h, m, ap = int(h), int(m or 0), (ap or '').lower().replace('.', '')
    if h > 23 or m > 59 or (ap and not 1 <= h <= 12): return None
    if ap == 'pm' and h < 12: h += 12
    elif ap == 'am' and h == 12: h = 0
    return h, m


def time_between(h, m, ap, place, to_there, now=None):
    tz = zone(place); hm = _hm(h, m, ap)
    if not tz or not hm: return None
    now = now or dt.datetime.now().astimezone()
    if to_there:
        here = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        there = here.astimezone(tz)
        return f"{_clock(here)} your time is {_clock(there)}{_day_note(there, here)} in {_name(place)}."
    there = now.astimezone(tz).replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    here = there.astimezone(now.tzinfo)
    return f"{_clock(there)} in {_name(place)} is {_clock(here)}{_day_note(here, there)} your time."


# --- dictionary ----------------------------------------------------------------------------------------------
_WORD = r"[\"“']?([a-z][a-z'-]{1,30}(?: [a-z][a-z'-]{1,30}){0,2}?)[\"”']?"
DEFINE = re.compile(r"(?:define|definition of|what(?:'s| is) the (?:definition|meaning) of|meaning of|look up the word) (?:the word )?" + _WORD + r"|"
                    r"what does (?:the word )?" + _WORD + r" mean", re.I)
SPELL = re.compile(r"(?:how (?:do (?:you|i)|to) spell|spell(?: out)?(?: the word)?) [\"“']?([a-z][a-z'-]{1,40})[\"”']?", re.I)
_DCS = []


def lookup(word):
    """The macOS dictionary's entry for a word (local, ~70 ms the first time), or None."""
    import ctypes
    if not _DCS:
        cs = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/CoreServices.framework/CoreServices')
        cf = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        class Range(ctypes.Structure): _fields_ = [('loc', ctypes.c_long), ('len', ctypes.c_long)]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cs.DCSCopyTextDefinition.restype = ctypes.c_void_p
        cs.DCSCopyTextDefinition.argtypes = [ctypes.c_void_p, ctypes.c_void_p, Range]
        cf.CFStringGetLength.restype = ctypes.c_long; cf.CFStringGetLength.argtypes = [ctypes.c_void_p]
        cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _DCS.extend((cs, cf, Range))
    cs, cf, Range = _DCS
    s = cf.CFStringCreateWithCString(None, word.encode(), 0x08000100)
    if not s: return None
    d = cs.DCSCopyTextDefinition(None, s, Range(0, len(word)))
    cf.CFRelease(s)
    if not d: return None
    n = cf.CFStringGetLength(d); buf = ctypes.create_string_buffer(n * 4 + 1)
    cf.CFStringGetCString(d, buf, n * 4 + 1, 0x08000100); cf.CFRelease(d)
    return buf.value.decode('utf-8', 'replace')


POS = r"(noun|verb|adjective|adverb|exclamation|preposition|pronoun|conjunction|abbreviation|prefix|suffix|determiner)"


def define(word):
    raw = lookup(word)
    if not raw: return None
    parts = raw.split('|')
    head = ' '.join(parts[0].split()[:len(word.split())]) or word
    if ' ' in word and head.lower() != word.lower(): return None   # it matched only part of the words ("the fox say" -> "the")
    if ' ' not in word: head = parts[0].split()[0] if parts[0].split() else word   # "ran" -> the entry for "run"
    body = '|'.join(parts[2:]) if len(parts) >= 3 else raw[len(parts[0]):]
    m = re.match(r"\s*" + POS + r"\b(.*)", body, re.S)
    pos, rest = (m[1], m[2]) if m else ('', body)
    rest = re.sub(r"^\s*(?:\([^)]*\)\s*)+", '', rest)                       # inflections: "(runs) (, running …)"
    rest = re.split(r"\s+(?:ORIGIN|PHRASES|DERIVATIVES|PHRASAL VERBS)\b", rest)[0]
    first = re.split(r"\s+•\s+|\s+2\s+(?=[\[a-z(])|\s+" + POS + r"\s", rest)[0]
    first = re.sub(r"^\s*1\s+", '', first)
    first = re.sub(r"\[[^\]]*\]\s*", '', first)
    first = re.sub(r"^\s*(?:informal|formal|literary|archaic|chiefly \w+|British|North American|technical)\s+", '', first)
    meaning, _, example = first.partition(':')
    meaning = ' '.join(meaning.split()).strip(' ;,')
    if not meaning: return None
    example = ' '.join(example.split()).split(' | ')[0].strip(' .')
    return f"{head.capitalize()}{', ' + pos if pos else ''}: {meaning}." + (f" For example: “{example}.”" if example and len(example) < 120 else '')


# --- random -------------------------------------------------------------------------------------------------
COIN = re.compile(r"(?:flip|toss) (?:a |the )?coin|heads or tails", re.I)
DICE = re.compile(r"roll (?:a |an |the )?(?:" + _NUM + r" )?(?:dice|die|d(\d{1,4}))(?: dice)?", re.I)
PICK_NUM = re.compile(r"(?:pick|choose|give me|generate) (?:me )?(?:a )?random number(?: between (-?\d+) and (-?\d+)| from (-?\d+) to (-?\d+))?|"
                      r"(?:pick|choose) a number (?:between (-?\d+) and (-?\d+)|from (-?\d+) to (-?\d+))", re.I)
PICK_ONE = re.compile(r"(?:pick|choose|decide)(?: one)?(?: for me)?(?: between| from)?:? (.+?,? or .+)|should i (.{1,40}?) or (.{1,40})", re.I)
YES_NO = re.compile(r"(?:yes or no|magic (?:8|eight)[- ]ball)(?:[:,] .+)?", re.I)


def rng():
    return random.SystemRandom()


# --- money maths --------------------------------------------------------------------------------------------
_MONEY = r"(?:\$|₹|£|€|rs\.? ?)?(\d+(?:\.\d{1,2})?)(?: ?(?:dollars|bucks|rupees|pounds|euros|rs))?"
TIP = re.compile(r"(?:what(?:'s| is) (?:a |the )?|calculate (?:a |the )?|how much is (?:a |the )?)?(?:(\d{1,2}(?:\.\d)?) ?(?:%|percent) )?tip (?:on|for) (?:a |an )?" + _MONEY +
                 r"(?: bill)?(?:,? split (?:between |among |by )?(\d{1,2})(?: ways| people)?)?", re.I)
SPLIT = re.compile(r"split " + _MONEY + r"(?: bill)? (?:between |among |by |into )?(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)(?: ways| people| of us)?"
                   r"(?: with (?:a |an )?(\d{1,2}(?:\.\d)?) ?(?:%|percent) tip)?", re.I)
CHANGE = re.compile(r"(?:what(?:'s| is) the )?percent(?:age)? (?:change|increase|decrease|difference) (?:from|between) (-?\d+(?:\.\d+)?) (?:to|and) (-?\d+(?:\.\d+)?)", re.I)


def an(n):
    return 'An' if re.match(r"(?:8|11|18)(?:\D|$)|8\d", n) else 'A'


def money(x):
    return f"{x:,.2f}" if round(x, 2) != int(x) else f"{int(x):,}"


# --- countdowns -----------------------------------------------------------------------------------------------
_EV = r"(?:my |the |our )?([a-z][\w' -]{1,40}?)"
CD_ADD = re.compile(r"(?:add|start|create|make|set(?: up)?) (?:a )?countdown (?:to|for|until) " + _EV + r" (?:on|in) (.+)|"
                    r"(?:remember (?:that )?)?(?:my|our) ([a-z][\w' -]{1,40}?) is on (.+)", re.I)
CD_ASK = re.compile(r"how (?:many (?:days|weeks|sleeps)|long) (?:until|till|before|to|left until) (?:my |our )([a-z][\w' -]{1,40}?)|"
                    r"when is (?:my |our )([a-z][\w' -]{1,40}?)|how many days (?:until|till) (?:the )?([a-z][\w' -]{1,40}?)", re.I)
CD_SINCE = re.compile(r"how (?:many days|long)(?: has it been)? since (?:my |our |the )?([a-z][\w' -]{1,40}?)", re.I)
CD_LIST = re.compile(r"(?:list|show|what are) (?:my |all )?(?:the )?countdowns", re.I)
CD_DEL = re.compile(r"(?:delete|remove|cancel|stop) (?:the |my )?(?:countdown (?:to|for) (?:my |the )?([a-z][\w' -]{1,40}?)|([a-z][\w' -]{1,40}?) countdown)", re.I)


def parse_date(words, today=None):
    """"March 3", "3rd of march", "next friday", "tomorrow", "2027-01-15", "in 3 weeks", "march 3 2027" -> date or None."""
    from . import quick
    today = today or dt.date.today()
    w = ' '.join(words.lower().strip(' .?!').split())
    w = re.sub(r"^(?:on |the )", '', w)
    if w == 'today': return today
    if w == 'tomorrow': return today + dt.timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", w)
    if m:
        try: return dt.date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError: return None
    m = re.fullmatch(r"in (\d{1,4}|a|an|one|two|three|four|five|six) (day|week|month|year)s?", w)
    if m:
        n = int(m[1]) if m[1].isdigit() else NUMWORDS[m[1]]
        if m[2] in ('month', 'year'):   # calendar months; the 31st becomes the month's last day
            import calendar
            months = today.month - 1 + n * (12 if m[2] == 'year' else 1)
            y, mo = today.year + months // 12, months % 12 + 1
            if y > 9999: return None
            return dt.date(y, mo, min(today.day, calendar.monthrange(y, mo)[1]))
        if n * (7 if m[2] == 'week' else 1) > 36500: return None
        return today + dt.timedelta(days=n * (7 if m[2] == 'week' else 1))
    m = re.fullmatch(r"(?:(this|next) )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", w)
    if m:
        ahead = (quick.DAYS.index(m[2]) - today.weekday()) % 7 or 7
        return today + dt.timedelta(days=ahead + (7 if m[1] == 'next' and ahead < 7 else 0))
    m = re.fullmatch(r"(.+?),? (\d{4})", w)
    if m:
        d = quick._target(m[1], dt.date(int(m[2]), 1, 1))
        return d if d and d.year == int(m[2]) else None
    return quick._target(w, today)


def countdowns():
    return [c for c in _j()._load(COUNTDOWNS, []) if isinstance(c, dict) and c.get('name') and c.get('date')]


def find(name):
    import difflib
    key = re.sub(r"^(?:my|the|our) ", '', name.lower().strip(" ?.!"))
    rows = countdowns()
    hit = next((c for c in rows if c['name'] == key), None)
    if hit: return hit
    close = difflib.get_close_matches(key, [c['name'] for c in rows], n=1, cutoff=.8)
    return next((c for c in rows if close and c['name'] == close[0]), None)


def until(c, today=None):
    today = today or dt.date.today()
    d = dt.date.fromisoformat(c['date'])
    n = (d - today).days
    when = d.strftime('%A, %B ') + str(d.day) + (f", {d.year}" if d.year != today.year else '')
    if n == 0: return f"Your {c['name']} is today!"
    if n < 0: return f"Your {c['name']} was {-n} day{'s' if n != -1 else ''} ago, on {when}."
    weeks = f" (about {round(n / 7)} weeks)" if n >= 21 else ''
    return f"{n} day{'s' if n != 1 else ''} until your {c['name']}{weeks}: {when}."


def upcoming(days=7, today=None):
    """For the briefing and the day recap: countdowns in the next few days ('' when none)."""
    today = today or dt.date.today()
    soon = sorted((c for c in countdowns() if 0 <= (dt.date.fromisoformat(c['date']) - today).days <= days), key=lambda c: c['date'])
    return ' '.join(until(c, today) for c in soon[:3])


# --- text tools on the selection ------------------------------------------------------------------------------
_THIS = r"(?:this|the selection|the selected text|my selection|it|the text)"
WORDS = re.compile(r"(?:count (?:the )?(?:words|characters|letters) in|how many (?:words|characters) (?:are )?in|word count (?:of|for)) " + _THIS + r"|"
                   r"how long (?:will|would) (?:this|it) take to read|reading time(?: for this)?|word count", re.I)
CASE = re.compile(r"(?:make|turn|convert|change|put) " + _THIS + r" (?:to |into |in )?(upper ?case|lower ?case|title case|sentence case|all caps|capitals)", re.I)


def selection():
    return (os.environ.get('ATTICUS_SELECTION') or '').strip()


def copy(text):
    subprocess.run(['/usr/bin/pbcopy'], input=text.encode(), timeout=5)


def recase(text, how):
    h = how.lower().replace(' ', '')
    if h in ('uppercase', 'allcaps', 'capitals'): return text.upper()
    if h == 'lowercase': return text.lower()
    if h == 'titlecase':
        small = {'a', 'an', 'the', 'and', 'or', 'but', 'of', 'in', 'on', 'at', 'to', 'for', 'by', 'with'}
        return ' '.join(w if i and w in small else w[:1].upper() + w[1:] for i, w in enumerate(text.lower().split(' ')))
    return re.sub(r"(^\s*|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text.lower())


# --- dispatch --------------------------------------------------------------------------------------------------
def handle(t, live, now=None):
    j = _j()
    s = t.strip().rstrip('?.!').strip()
    low = s.lower()
    if any(w in low for w in (' to ', ' in ', ' into ', 'how many ', ' as ')):
        m = CONVERT.fullmatch(s)
        if m:
            out = convert(num(m[1]), m[2], m[3])
            if out: return out
        m = HOW_MANY.fullmatch(s)
        if m:
            out = convert(num(m[2]) if m[2] else 1, m[3], m[1])
            if out: return out
    if 'time' in low or ' in ' in low or ' to ' in low:
        m = TIME_IN.fullmatch(s)
        if m:
            out = world_time(next(g for g in m.groups() if g))
            if out: return out
        m = AT_HERE.fullmatch(s)
        if m and zone(m[4]):
            out = time_between(m[1], m[2], m[3], m[4], False)
            if out: return out
        m = AT_THERE.fullmatch(s)
        if m and zone(m[4]) and (m[3] or m[2]):
            out = time_between(m[1], m[2], m[3], m[4], True)
            if out: return out
        m = DIFF.fullmatch(s)
        if m:
            place = next(g for g in m.groups() if g); tz = zone(place)
            if tz: return f"{_name(place)} is {_offset(tz, dt.datetime.now().astimezone())}."
    m = SPELL.fullmatch(s)
    if m and m[1].lower() not in ('check', 'checker', 'it', 'this', 'that'):
        word = m[1].lower()
        spelled = '-'.join(word.upper())
        return f"{spelled}." if lookup(word) else f"{spelled}. I couldn't find it in the dictionary, so double-check it."
    m = DEFINE.fullmatch(s)
    word = (m[1] or m[2]).strip(" '") if m else ''
    if m and not re.match(r"(?:this|that|it|the screen|my|your|you|he|she|they|we|i)\b", word, re.I):
        out = define(word)
        if out: return out
        if len(word.split()) == 1 and m[1]: return f"I couldn't find “{word}” in the Mac's dictionary."
    if COIN.fullmatch(s):
        return f"{rng().choice(['Heads', 'Tails'])}."
    m = DICE.fullmatch(s)
    if m:
        count = int(num(m[1])) if m[1] else 1
        sides = int(m[2]) if m[2] else 6
        if not 1 <= count <= 10 or not 2 <= sides <= 1000: return None
        rolls = [rng().randint(1, sides) for _ in range(count)]
        return f"You rolled {rolls[0]}." if count == 1 else f"You rolled {', '.join(map(str, rolls))}: {sum(rolls)} in total."
    m = PICK_NUM.fullmatch(s)
    if m:
        g = m.groups()
        lo, hi = next(((int(g[i]), int(g[i + 1])) for i in range(0, 8, 2) if g[i] is not None), (1, 100))
        return f"{rng().randint(min(lo, hi), max(lo, hi))}."
    if YES_NO.fullmatch(s):
        return rng().choice(['Yes.', 'No.', 'Definitely yes.', 'Probably not.', 'Ask again later.', 'Without a doubt.'])
    m = PICK_ONE.fullmatch(s)
    if m:
        options = [m[2], m[3]] if m[2] else re.split(r",\s*(?:or\s+)?|\s+or\s+", m[1])
        options = [o.strip(' .') for o in options if o.strip(' .')]
        longest = 2 if m[2] else 6   # "should I study or sleep" is a coin toss; "should I take the job or stay in school" needs real advice
        if 2 <= len(options) <= 8 and all(len(o.split()) <= longest for o in options):
            return f"I pick {rng().choice(options)}."
    m = TIP.fullmatch(s)
    if m:
        bill = float(m[2]); people = int(m[3]) if m[3] else 1
        if m[1]:
            rate = float(m[1]); tip = bill * rate / 100
            per = f" That's {money((bill + tip) / people)} each for {people}." if people > 1 else ''
            return f"{an(nice(rate))} {nice(rate)}% tip on {money(bill)} is {money(tip)}, so {money(bill + tip)} in total.{per}"
        return f"Tip on {money(bill)}: " + '; '.join(f"{r}% is {money(bill * r / 100)} (total {money(bill * (1 + r / 100))})" for r in (15, 18, 20)) + '.'
    m = SPLIT.fullmatch(s)
    if m:
        bill = float(m[1]); people = int(num(m[2]))
        if people < 2: return None
        total = bill * (1 + (float(m[3]) / 100 if m[3] else 0))
        return f"{money(total)}{' with the tip' if m[3] else ''} split {people} ways is {money(total / people)} each."
    m = CHANGE.fullmatch(s)
    if m:
        a, b = float(m[1]), float(m[2])
        if a == 0: return "A change from zero has no percentage."
        p = (b - a) / abs(a) * 100
        return f"From {nice(a)} to {nice(b)} is a {nice(abs(p), 1)}% {'increase' if p >= 0 else 'decrease'}."
    if 'countdown' in low or ' is on ' in low or 'until' in low or 'till' in low or 'when is' in low or 'since' in low or 'how long' in low:
        if CD_LIST.fullmatch(s):
            rows = sorted((c for c in countdowns() if dt.date.fromisoformat(c['date']) >= dt.date.today()), key=lambda c: c['date'])
            if not rows: return 'No countdowns yet. Say “add a countdown to my exam on March 3”.'
            return ' '.join(until(c) for c in rows[:6])
        m = CD_ADD.fullmatch(s)
        if m:
            name, words = (m[1], m[2]) if m[1] else (m[3], m[4])
            d = parse_date(words)
            if not d: return f"I didn't catch the date for your {name}. Say it like “on March 3”." if m[1] else None
            if live: return None
            key = name.lower().strip()
            if not m[1] and find(key): return None   # "my exam is on March 3" never replaces a countdown silently
            j._save(COUNTDOWNS, [c for c in countdowns() if c['name'] != key] + [{'name': key, 'date': d.isoformat(), 'added': time.time()}])
            from . import undo
            undo.record(f'added a countdown to your {key}', 'countdown', {'name': key})
            j.A['fast'].cmds = []
            return 'Countdown added. ' + until({'name': key, 'date': d.isoformat()})
        m = CD_DEL.fullmatch(s)
        if m:
            c = find(m[1] or m[2])
            if not c or live: return None
            j._save(j.PENDING, {'kind': 'countdown-delete', 'name': c['name'], 't': time.time()}); j.A['fast'].cmds = []
            return f"Remove the countdown to your {c['name']} ({until(c)})? Say “yes, remove it” to confirm."
        m = CD_ASK.fullmatch(s)
        if m:
            c = find(next(g for g in m.groups() if g))
            if c: return until(c)
        m = CD_SINCE.fullmatch(s)
        if m:
            c = find(m[1])
            if c: return until(c)
    m = CASE.fullmatch(s)
    if m:
        text = selection()
        if not text: return 'Select some text first, then ask again.'
        if live: return None
        copy(recase(text, m[1])); j.A['fast'].cmds = []
        how = m[1].lower().replace('all caps', 'uppercase').replace('capitals', 'uppercase')
        return f"Done: it's on your clipboard in {how}. Press ⌘V to paste it."
    if WORDS.fullmatch(s):
        text = selection()
        if not text: return 'Select some text first, then ask again.'
        words = len(re.findall(r"\S+", text)); mins = max(1, round(words / 230))
        return f"{words:,} word{'s' if words != 1 else ''}, {len(text):,} characters; about {mins} minute{'s' if mins != 1 else ''} to read."
    return None
