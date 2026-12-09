"""Maths, dates and numbers by voice, all local and instant (no AI):
- Dates: "what day is March 3", "what's the date in 45 days", "what was the date 100 days ago", "how many days between June 1 and
  August 15", "what week is it", "how many days are left in the year", holidays that move ("when is Thanksgiving", "when is Easter").
- Age: "how old is someone born on May 1 2009", "if I was born in 2009 how old am I".
- Percent: "20 is what percent of 80", "30% off 45", "increase 50 by 10%", "80 plus 15 percent".
- Grades and lists: "average of 85, 92 and 78", "median of 3 9 4 1", "what do I need on my final to get a 90 if I have an 85 and the
  final is worth 30%".
- Number facts: "is 97 prime", "factors of 84", "prime factors of 360", "gcd of 12 and 18", "lcm of 4 and 6", "is 7 odd or even".
- Formats: "42 in binary", "hex ff in decimal", "1999 in roman numerals", "MCMXCIV in numbers", "write 1234 in words".
Atticus's own calculator still answers plain sums ("910 times 305", "15 percent of 80"). Nothing is stored.
"""
import datetime as dt
import math
import re

_N = r"(-?\d[\d,]*(?:\.\d+)?)"
_LIST = r"((?:-?\d[\d,]*(?:\.\d+)?(?:,? (?:and )?|, ?|$))+)"


def _j():
    import jarvis
    return jarvis


def _num(w):
    return float(w.replace(',', ''))


def fmt(x, places=2):
    """12.0 -> "12", 12.345 -> "12.35", 1234567 -> "1,234,567"."""
    if abs(x - round(x)) < 1e-9: return f"{int(round(x)):,}"
    return f"{x:,.{places}f}".rstrip('0').rstrip('.')


# --- dates ----------------------------------------------------------------------------------------------------------------
def easter(year):
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return dt.date(year, month, (h + l - 7 * m + 114) % 31 + 1)


def _nth(year, month, weekday, n):   # n-th weekday of a month (n = -1: the last one)
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _fixed(m, d): return lambda y: dt.date(y, m, d)
def _thanks(y): return _nth(y, 11, 3, 4)


HOLIDAYS = {   # US dates for the US holidays; "UK Mother's Day" is Mothering Sunday
    'easter': easter, 'easter sunday': easter, 'good friday': lambda y: easter(y) - dt.timedelta(days=2),
    'easter monday': lambda y: easter(y) + dt.timedelta(days=1), 'thanksgiving': _thanks,
    "mother's day": lambda y: _nth(y, 5, 6, 2), "uk mother's day": lambda y: easter(y) - dt.timedelta(days=21),
    "father's day": lambda y: _nth(y, 6, 6, 3), 'memorial day': lambda y: _nth(y, 5, 0, -1), 'labor day': lambda y: _nth(y, 9, 0, 1),
    'labour day': lambda y: _nth(y, 9, 0, 1), 'martin luther king day': lambda y: _nth(y, 1, 0, 3), 'mlk day': lambda y: _nth(y, 1, 0, 3),
    "presidents' day": lambda y: _nth(y, 2, 0, 3), 'black friday': lambda y: _thanks(y) + dt.timedelta(days=1),
    'cyber monday': lambda y: _thanks(y) + dt.timedelta(days=4), 'independence day': _fixed(7, 4), 'fourth of july': _fixed(7, 4),
    'christmas': _fixed(12, 25), 'christmas day': _fixed(12, 25), 'christmas eve': _fixed(12, 24), 'boxing day': _fixed(12, 26),
    "new year's eve": _fixed(12, 31), "new year's day": _fixed(1, 1), "new year's": _fixed(1, 1), 'new year': _fixed(1, 1),
    'halloween': _fixed(10, 31), "valentine's day": _fixed(2, 14), "st patrick's day": _fixed(3, 17), "saint patrick's day": _fixed(3, 17),
    'veterans day': _fixed(11, 11), 'juneteenth': _fixed(6, 19), 'earth day': _fixed(4, 22), "april fools' day": _fixed(4, 1),
    "april fool's day": _fixed(4, 1), 'pi day': _fixed(3, 14), 'groundhog day': _fixed(2, 2), 'cinco de mayo': _fixed(5, 5),
}


def _holiday_key(w):
    w = w.replace('’', "'")
    for plain, proper in (('mothers day', "mother's day"), ('fathers day', "father's day"), ('valentines day', "valentine's day"),
                          ('patricks day', "patrick's day"), ('new years', "new year's"), ('presidents day', "presidents' day"),
                          ('april fools day', "april fools' day")):
        w = w.replace(plain, proper)
    return w


def holiday(words, today):
    w = _holiday_key(' '.join(words.lower().strip(' ?.!').split()))
    w = re.sub(r"^(?:the next |next |this year'?s |this )", '', w)
    year = None
    m = re.fullmatch(r"(.+?),? (?:in )?(\d{4})", w)
    if m: w, year = m[1], int(m[2])
    w = re.sub(r"^the (?=fourth|new year)", '', w) if not w.startswith('the fourth') else w[4:]
    w = re.sub(r"^the ", '', w)
    f = HOLIDAYS.get(w)
    if not f: return None
    if year: return f(year) if 1583 <= year <= 9999 else None
    d = f(today.year)
    return d if d >= today else f(today.year + 1)


def date_of(words, today):
    from . import tools
    return holiday(words, today) or tools.parse_date(words, today)


def say_date(d, today):
    text = f"{d:%A, %B} {d.day}" + (f", {d.year}" if d.year != today.year else '')
    n = (d - today).days
    when = 'today' if n == 0 else 'tomorrow' if n == 1 else 'yesterday' if n == -1 else f"in {n:,} days" if n > 0 else f"{-n:,} days ago"
    return text, when


DAY_OF = re.compile(r"what day (?:of the week )?(?:is|was|will be|does) (.+?)(?: (?:fall|land) on| on)?|(?:when|what day) is (.+)|"
                    r"what(?:'s| is) the date (?:of|for) (.+)|how (?:many days|long) (?:is it )?(?:until|till|to) (.+)", re.I)
IN_DAYS = re.compile(r"what(?:'s| is| will be| was)? the date (?:in|after) (\d{1,5}) (days?|weeks?|months?|years?)(?: from (?:now|today))?|"
                     r"what (?:date|day) (?:is|will it be|was it|was) (\d{1,5}) (days?|weeks?) (from (?:now|today)|ago)|"
                     r"what(?:'s| is| was) the date (\d{1,5}) (days?|weeks?) ago|(\d{1,5}) (days?|weeks?) from (?:now|today)", re.I)
BETWEEN = re.compile(r"how many (days|weeks) (?:are there )?(?:between|from) (.+?) (?:and|to|until|till) (.+)", re.I)
WEEK = re.compile(r"what(?:'s| is) (?:the )?(?:current )?week(?: number)?(?: is it| is this| today)?|what week (?:number )?is (?:it|this)(?: today)?|which week is (?:it|this)", re.I)
LEFT = re.compile(r"how many days (?:are )?(?:left|remaining) (?:in|of|until the end of) (?:the |this )?(year|month|week)|"
                  r"what day of the year is (?:it|today)|what(?:'s| is) the day of the year", re.I)
AGE = re.compile(r"how old (?:is|would be|will be) (?:someone|a person|somebody|anyone|a kid|a baby) (?:who was |who's |who is )?born (?:on|in) (.+)|"
                 r"(?:if i was|if i'?m) born (?:on|in) (.+?),? how old (?:am i|will i be|would i be)|how old am i if i was born (?:on|in) (.+)", re.I)
NOT_DATES = re.compile(r"(?:it|today|it today|this|that|my .*|your .*|our .*|the meeting.*|next meeting|.*\b(?:meeting|class|appointment|call|flight|exam|test)\b.*)", re.I)


def _unit(n, unit):
    unit = unit.lower().rstrip('s')
    return f"{n:,} {unit}{'' if n == 1 else 's'}"


def dates(s, today):
    from . import tools
    m = IN_DAYS.fullmatch(s)
    if m:
        if m[1]: n, unit, back = int(m[1]), m[2], False
        elif m[3]: n, unit, back = int(m[3]), m[4], m[5].lower() == 'ago'
        elif m[6]: n, unit, back = int(m[6]), m[7], True
        else: n, unit, back = int(m[8]), m[9], False
        if unit.lower().startswith(('month', 'year')): d = tools.parse_date(f"in {n} {unit}", today)
        else:
            days = n * (7 if unit.lower().startswith('week') else 1)
            if days > 36500: return None
            d = today + dt.timedelta(days=-days if back else days)
        if not d: return None
        text, _ = say_date(d, today)
        return f"{_unit(n, unit)} {'ago was' if back else 'from today is'} {text}."
    m = BETWEEN.fullmatch(s)
    if m:
        a, b = date_of(m[2], today), date_of(m[3], today)
        if not a or not b: return None
        if b < a and not re.search(r"\d{4}", m[3]): b = b.replace(year=b.year + 1) if (b.month, b.day) != (2, 29) else b
        days = abs((b - a).days)
        span = f"{a:%B} {a.day}{', ' + str(a.year) if a.year != today.year else ''} and {b:%B} {b.day}{', ' + str(b.year) if b.year != today.year else ''}"
        if m[1].lower() == 'weeks': return f"{fmt(days / 7, 1)} weeks ({days:,} days) between {span}."
        return f"{days:,} days between {span}."
    if WEEK.fullmatch(s):
        year, week, _ = today.isocalendar()
        return f"It's week {week} of {year}."
    m = LEFT.fullmatch(s)
    if m:
        if not m[1]: return f"Today is day {today.timetuple().tm_yday} of {today.year}."
        unit = m[1].lower()
        end = dt.date(today.year, 12, 31) if unit == 'year' else \
            (dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1) - dt.timedelta(days=1)) if unit == 'month' else \
            today + dt.timedelta(days=6 - today.weekday())
        n = (end - today).days
        return f"{n} day{'s' if n != 1 else ''} left in the {unit} after today."
    m = AGE.fullmatch(s)
    if m:
        words = (m[1] or m[2] or m[3]).strip()
        if re.fullmatch(r"\d{4}", words):
            n = today.year - int(words)
            if not 0 < n <= 150: return None
            return f"Born in {words}: {n - 1} or {n}, depending on whether the birthday has passed this year ({n} by the end of the year)."
        born = tools.parse_date(words, today) if re.search(r"\d{4}", words) else None
        if not born or born > today: return None
        n = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        try: nxt = born.replace(year=today.year)
        except ValueError: nxt = dt.date(today.year, 3, 1)   # born on February 29
        if nxt == today: return f"{n} years old today. Happy birthday to them!"
        if nxt < today:
            try: nxt = born.replace(year=today.year + 1)
            except ValueError: nxt = dt.date(today.year + 1, 3, 1)
        return f"{n} years old. They turn {n + 1} on {nxt:%B} {nxt.day}{', ' + str(nxt.year) if nxt.year != today.year else ''}."
    m = DAY_OF.fullmatch(s)
    if m:
        words = next(g for g in m.groups() if g).strip()
        if NOT_DATES.fullmatch(words): return None   # "when is my exam" (countdowns), "when is the meeting" (calendar)
        named = holiday(words, today)
        d = named or tools.parse_date(words, today)
        if not d: return None
        text, when = say_date(d, today)
        name = re.sub(r"^the |,? (?:in )?\d{4}$", '', _holiday_key(words.lower()))
        name = ' '.join(w if w in ('of', 'de') else w.upper() if w in ('mlk', 'uk') else w[:1].upper() + w[1:] for w in name.split())
        name = name[0].upper() + name[1:]
        n = (d - today).days
        if m[4]:
            if n < 0: return None
            return f"{n:,} day{'s' if n != 1 else ''} until {name} ({text})." if named else f"{n:,} days until {text}."
        if named: return f"{name} is {text}, {when}." if n else f"{name} is today!"
        return f"{text}, {when}." if n else f"That's today, {text}."
    return None


# --- percent, lists, grades -----------------------------------------------------------------------------------------------
PCT_OF = re.compile(r"what percent(?:age)? (?:of )?" + _N + r" is " + _N + r"|" + _N + r" is what percent(?:age)? of " + _N +
                    r"|what percent(?:age)? is " + _N + r" (?:of|out of) " + _N + r"|" + _N + r" (?:out of|over) " + _N + r" (?:as a |in )percent(?:age)?", re.I)
OFF = re.compile(r"(?:what(?:'s| is) )?" + _N + r" ?(?:%|percent) off(?: of)? (?:a |an )?\$?" + _N + r"(?: dollars?)?|"
                 r"(?:what(?:'s| is) )?\$?" + _N + r"(?: dollars?)? (?:with|minus|at) " + _N + r" ?(?:%|percent) off", re.I)
ADJUST = re.compile(r"(?:what(?:'s| is) )?(?:(increase|raise|decrease|reduce|lower) " + _N + r" by " + _N + r" ?(?:%|percent)|" +
                    _N + r" (plus|minus) " + _N + r" ?(?:%|percent))", re.I)
STATS = re.compile(r"(?:what(?:'s| is) )?(?:the )?(average|mean|median|sum|total|range|maximum|minimum|highest|lowest|biggest|smallest|largest|standard deviation) (?:of )?(?:the numbers )?" + _LIST, re.I)
FINAL = re.compile(r"what (?:do i need|grade do i need|score do i need|should i get) (?:to get |on (?:my|the) (?:final|exam|final exam|test)(?: exam)? to get )(?:an? )?" + _N +
                   r"(?: ?%| percent)?(?: (?:overall|in the class|in the course|in this class))?,? (?:if|when|since) (?:i have|i've got|my grade is|i'?m at) (?:an? )?" + _N +
                   r"(?: ?%| percent)?(?: now)?,? and (?:the|my) (?:final|exam|final exam|test) is (?:worth )?" + _N + r" ?(?:%|percent)(?: of (?:my|the) grade)?", re.I)


def _and(ns):
    ns = [f"{n:,}" for n in ns]
    return ns[0] if len(ns) == 1 else ', '.join(ns[:-1]) + ' and ' + ns[-1]


def numbers(text):
    return [_num(x) for x in re.findall(r"-?\d+(?:,\d{3})*(?:\.\d+)?(?!\d)", re.sub(r",\s+", ' ', text))]


def money_or_maths(s):
    m = PCT_OF.fullmatch(s)
    if m:
        g = m.groups()
        whole, part = (g[0], g[1]) if g[0] else (g[3], g[2]) if g[2] else (g[5], g[4]) if g[4] else (g[7], g[6])
        part, whole = _num(part), _num(whole)
        if whole == 0: return "That's out of zero, so there's no percentage."
        return f"{fmt(part)} is {fmt(part / whole * 100)}% of {fmt(whole)}."
    m = OFF.fullmatch(s)
    if m:
        pct, price = (_num(m[1]), _num(m[2])) if m[1] else (_num(m[4]), _num(m[3]))
        if not 0 <= pct <= 100: return None
        save = price * pct / 100
        return f"{fmt(pct)}% off {fmt(price)} is {fmt(price - save)}. You save {fmt(save)}."
    m = ADJUST.fullmatch(s)
    if m:
        if m[1]: up, base, pct = m[1].lower() in ('increase', 'raise'), _num(m[2]), _num(m[3])
        else: up, base, pct = m[5].lower() == 'plus', _num(m[4]), _num(m[6])
        out = base * (1 + pct / 100) if up else base * (1 - pct / 100)
        return f"{fmt(base)} {'plus' if up else 'minus'} {fmt(pct)}% is {fmt(out)}."
    m = FINAL.fullmatch(s)
    if m:
        goal, have, weight = _num(m[1]), _num(m[2]), _num(m[3])
        if not 0 < weight <= 100: return None
        kept = have * (1 - weight / 100)
        need = (goal - kept) / (weight / 100)
        if need <= 0: return f"You already have it: even a 0 on the final leaves you at {fmt(kept, 1)}."
        if need > 100: return f"You'd need {fmt(need, 1)}% on the final, more than 100%, so {fmt(goal)} is out of reach. A perfect final gets you {fmt(kept + weight, 1)}."
        return f"You need {fmt(need, 1)}% on the final to finish with {fmt(goal)}."
    m = STATS.fullmatch(s)
    if m:
        xs = numbers(m[2])
        if len(xs) < 2: return None
        kind = m[1].lower()
        if kind in ('average', 'mean'): v, name = sum(xs) / len(xs), 'The average'
        elif kind == 'median':
            ys = sorted(xs); n = len(ys)
            v, name = (ys[n // 2] if n % 2 else (ys[n // 2 - 1] + ys[n // 2]) / 2), 'The median'
        elif kind in ('sum', 'total'): v, name = sum(xs), 'The total'
        elif kind == 'range': v, name = max(xs) - min(xs), 'The range'
        elif kind in ('maximum', 'highest', 'biggest', 'largest'): v, name = max(xs), 'The highest'
        elif kind in ('minimum', 'lowest', 'smallest'): v, name = min(xs), 'The lowest'
        else:
            mean = sum(xs) / len(xs)
            v, name = math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs)), 'The standard deviation'
        return f"{name} of those {len(xs)} numbers is {fmt(v)}."
    return None


# --- number facts and formats ---------------------------------------------------------------------------------------------
PRIME = re.compile(r"is " + _N + r" (?:a )?prime(?: number)?|(?:what are |list )?(?:all )?(?:the )?(prime )?(?:factors|divisors) of " + _N +
                   r"|(?:factor|factori[sz]e|prime factori[sz]e) " + _N + r"|is " + _N + r" (?:an? )?(?:odd or even|even or odd|even|odd)(?: number)?", re.I)
GCD = re.compile(r"(?:what(?:'s| is) )?(?:the )?(gcd|gcf|hcf|greatest common (?:factor|divisor)|highest common factor|lcm|least common multiple|lowest common multiple) (?:of )?" + _LIST, re.I)
BASE = re.compile(r"(?:convert |what(?:'s| is) )?" + _N + r" (?:in|to|into) (binary|hex(?:adecimal)?|octal)|"
                  r"(?:convert |what(?:'s| is) )?(?:the )?(binary|hex(?:adecimal)?|octal) (?:number )?([0-9a-f]+) (?:in|to|into|as) (?:decimal|base 10|a number|normal numbers?)|"
                  r"(?:convert |what(?:'s| is) )?([0-9a-f]+) (?:in )?(binary|hex(?:adecimal)?|octal) (?:in|to|into|as) (?:decimal|base 10|a number)", re.I)
ROMAN = re.compile(r"(?:what(?:'s| is) |write |convert )?(\d{1,5}) (?:in|to|as|into) roman(?: numerals?)?|"
                   r"(?:what(?:'s| is) )?(?:the )?roman numeral (?:for )?(\d{1,5})|"
                   r"(?:what(?:'s| is) |convert )?(?:the roman numeral )?([mdclxvi]+) (?:in|to|as|into) (?:numbers|a number|digits|normal numbers|arabic(?: numerals)?)|"
                   r"what (?:number )?is (?:the )?roman numeral ([mdclxvi]+)", re.I)
WORDS = re.compile(r"(?:write|say|spell|how do (?:you|i) (?:write|say|spell)) " + _N + r" (?:in|as|out in) words|(?:write|spell) out " + _N +
                   r"|how do you (?:write|say) (?:the number )?" + _N + r" in english", re.I)

ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()


def in_words(n):
    if n < 0: return 'minus ' + in_words(-n)
    if n < 20: return ONES[n]
    if n < 100: return TENS[n // 10 - 2] + ('-' + ONES[n % 10] if n % 10 else '')
    if n < 1000: return ONES[n // 100] + ' hundred' + (' and ' + in_words(n % 100) if n % 100 else '')
    for size, name in ((10 ** 12, 'trillion'), (10 ** 9, 'billion'), (10 ** 6, 'million'), (1000, 'thousand')):
        if n >= size:
            rest = n % size
            return in_words(n // size) + ' ' + name + ((' and ' if rest < 100 else ' ') + in_words(rest) if rest else '')
    return str(n)


def to_roman(n):
    out = ''
    for v, s in ((1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while n >= v: out += s; n -= v
    return out


def from_roman(s):
    vals = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    s = s.upper(); total = 0
    for i, ch in enumerate(s):
        v = vals[ch]
        total += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    return total if 0 < total < 4000 and to_roman(total) == s else None   # only well-formed numerals


def is_prime(n):
    if n < 2: return False
    if n % 2 == 0 or n % 3 == 0: return n in (2, 3)
    i = 5
    while i * i <= n:
        if n % i == 0 or n % (i + 2) == 0: return False
        i += 6
    return True


def prime_factors(n):
    out, d = [], 2
    while d * d <= n:
        while n % d == 0: out.append(d); n //= d
        d += 1 if d == 2 else 2
    if n > 1: out.append(n)
    return out


def divisors(n):
    small = [d for d in range(1, math.isqrt(n) + 1) if n % d == 0]
    return small + [n // d for d in reversed(small) if d * d != n]


def number_facts(s):
    m = PRIME.fullmatch(s)
    if m:
        x = _num(m[1] or m[3] or m[4] or m[5])
        if x != int(x) or abs(x) > 10 ** 12: return None
        n = int(x)
        if m[5]: return f"{n:,} is {'even' if n % 2 == 0 else 'odd'}."
        if m[1]:
            if is_prime(n): return f"Yes, {n:,} is prime."
            if n < 2: return f"No, {n:,} isn't prime: primes start at 2."
            return f"No, {n:,} isn't prime: it's {' × '.join(map(str, prime_factors(n)))}."
        if n < 1: return None
        if m[2] or m[4]:
            if n < 2: return f"{n} has no prime factors."
            f = prime_factors(n)
            if len(f) == 1: return f"{n:,} is prime, so its only prime factor is itself."
            return f"{n:,} = " + ' × '.join(f"{p}^{f.count(p)}" if f.count(p) > 1 else str(p) for p in sorted(set(f))) + '.'
        if n > 10 ** 10: return None
        ds = divisors(n)
        if len(ds) > 40: return f"{n:,} has {len(ds)} factors. The smallest are {', '.join(map(str, ds[:12]))}…"
        return f"The factors of {n:,} are {', '.join(f'{d:,}' for d in ds)} ({len(ds)} in all)."
    m = GCD.fullmatch(s)
    if m:
        xs = numbers(m[2])
        if len(xs) < 2 or any(x != int(x) or x <= 0 or x > 10 ** 15 for x in xs): return None
        ns = [int(x) for x in xs]
        if m[1].lower().startswith(('gc', 'hc', 'greatest', 'highest')):
            return f"The greatest common factor of {_and(ns)} is {math.gcd(*ns):,}."
        return f"The least common multiple of {_and(ns)} is {math.lcm(*ns):,}."
    m = BASE.fullmatch(s)
    if m:
        if m[1]:
            x = _num(m[1])
            if x != int(x) or abs(x) > 2 ** 64: return None
            n, to = int(x), m[2].lower()
            body = (bin(n) if to == 'binary' else oct(n) if to == 'octal' else hex(n)).replace('-', '')[2:]
            return f"{n:,} in {to} is {'-' if n < 0 else ''}{body.upper() if to.startswith('hex') else body}."
        kind, digits = (m[3], m[4]) if m[3] else (m[6], m[5])
        kind = kind.lower(); base = {'binary': 2, 'octal': 8}.get(kind, 16)
        try: n = int(digits, base)
        except ValueError: return f"{digits} isn't a valid {kind} number."
        return f"{kind.capitalize()} {digits.upper() if base == 16 else digits} is {n:,} in decimal."
    m = ROMAN.fullmatch(s)
    if m:
        if m[1] or m[2]:
            n = int(m[1] or m[2])
            if not 1 <= n <= 3999: return "Roman numerals only go from 1 to 3,999."
            return f"{n} in Roman numerals is {to_roman(n)}."
        numeral = (m[3] or m[4]).upper()
        n = from_roman(numeral)
        return f"{numeral} is {n}." if n else f"{numeral} isn't a valid Roman numeral."
    m = WORDS.fullmatch(s)
    if m:
        x = _num(m[1] or m[2] or m[3])
        if x != int(x) or abs(x) >= 10 ** 15: return None
        return in_words(int(x)).capitalize() + '.'
    return None


GATE = re.compile(r"\d|\bday|\bweek|\bdate|when is|how old|roman|percent|easter|christmas|thanksgiving|halloween|valentine|new year|"
                  r"decimal|\bin (?:numbers|a number|digits)\b", re.I)


def handle(t, live, today=None):
    s = t.strip().rstrip('?.!').strip()
    s = re.sub(r"^(?:can you |could you |please |hey |tell me |do you know |i want to know )+", '', s, flags=re.I)
    if not GATE.search(s): return None   # cheap: most asks have none of these
    today = today or dt.date.today()
    for f in (dates, money_or_maths, number_facts):
        try: out = f(s, today) if f is dates else f(s)
        except (ValueError, OverflowError, ZeroDivisionError, IndexError): out = None
        if out:
            if live: return None
            _j().A['fast'].cmds = []
            return out
    return None
