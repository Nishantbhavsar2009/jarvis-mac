"""A spending log by voice, local only (jarvis-expenses.json, 0600; never sent anywhere):
- Add: "I spent $12 on lunch", "spent 40 dollars on gas", "I paid 30 for a haircut", "log 15 for movie tickets", "lunch cost me 12".
- Ask: "how much did I spend today / this week / last month / this year", "how much have I spent on food this month",
  "list my expenses this week", "where does my money go".
- Budget: "set my monthly budget to 300", "how much budget do I have left".
- "undo that" removes the last one added.
Categories come from fixed keywords (food, groceries, transport, shopping, fun, bills, health, school, gifts, other).
Data: {"items": [{"id", "amount": 12.5, "cur": "$", "what": "lunch", "cat": "food", "t": epoch}], "budget": {"amount": 300, "cur": "$"}}
"""
import datetime as dt
import re
import time
import uuid

EXPENSES = 'jarvis-expenses.json'
_AMT = r"(?:(\$|₹|£|€|rs\.? ?|inr ?|usd ?)?(\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?)(?: ?(dollars?|bucks|rupees?|pounds?|quid|euros?|rs|cents?))?)"
CUR = {'$': '$', 'usd': '$', 'dollar': '$', 'dollars': '$', 'bucks': '$', '₹': '₹', 'rs': '₹', 'rs.': '₹', 'inr': '₹', 'rupee': '₹', 'rupees': '₹',
       '£': '£', 'pound': '£', 'pounds': '£', 'quid': '£', '€': '€', 'euro': '€', 'euros': '€'}
ADD = re.compile(r"(?:i )?(?:just )?(?:spent|paid) " + _AMT + r" (?:on|for) (?:a |an |the |some |my )?(.{2,60})|"
                 r"(?:log|add|record|track) (?:an? )?(?:expense|purchase)?(?: of)? ?" + _AMT + r" (?:on|for) (?:a |an |the |some |my )?(.{2,60})|"
                 r"(?:my |the )?(.{2,40}?) (?:cost|was|came to) (?:me )?" + _AMT + r"|"
                 r"(?:add|log) (?:an? )?expense:? (.{2,60}?),? " + _AMT, re.I)
PERIOD = r"(today|yesterday|this week|last week|this month|last month|this year|so far|in total|overall|all time)"
ASK = re.compile(r"how much (?:money )?(?:have i|did i|i'?ve|i have|do i) (?:spent|spend)(?: so far)?(?: (?:on|for) (?:my )?([a-z ]{3,30}?))?(?: " + PERIOD + r")?|"
                 r"(?:what(?:'s| is| are) |show me |tell me )?my (?:total )?(?:spending|expenses)(?: (?:on|for) ([a-z ]{3,30}?))?(?: " + PERIOD + r")?|"
                 r"(?:list|show|read)(?: me)? my (?:expenses|purchases|spending)(?: " + PERIOD + r")?|what did i (?:spend money on|buy)(?: " + PERIOD + r")?|"
                 r"where (?:does|did|is) my money go(?:ing)?(?: " + PERIOD + r")?", re.I)
BUDGET_SET = re.compile(r"(?:set|make|change) my (?:monthly )?(?:spending )?budget (?:to|at|of) " + _AMT + r"(?: (?:a|per|each) month)?|my (?:monthly )?budget is " + _AMT, re.I)
BUDGET_ASK = re.compile(r"how much (?:budget|money) (?:do i have |have i got |is )?left(?: (?:in|of|on) my budget| this month| to spend)?|how much (?:do i have |is )?left (?:in|of|on) my budget|what(?:'s| is) left (?:in|of) my budget|"
                        r"(?:what(?:'s| is) |how(?:'s| is) )my budget(?: looking| doing)?|am i (?:over|under|within) (?:my )?budget", re.I)

CATEGORIES = (
    ('food', r"lunch|dinner|breakfast|brunch|coffee|starbucks|tea|snack|food|pizza|burger|sushi|restaurant|cafe|meal|takeout|takeaway|"
             r"mcdonald|subway|chipotle|ice cream|boba|drink|drinks|doordash|uber ?eats|zomato|swiggy"),
    ('groceries', r"grocer|supermarket|walmart|costco|trader joe|whole foods|milk|eggs|vegetables|fruit"),
    ('transport', r"gas|petrol|fuel|uber|lyft|taxi|cab|bus|train|metro|subway pass|parking|toll|flight|ticket to|car wash|bike"),
    ('fun', r"movie|cinema|film|concert|game|games|steam|playstation|xbox|netflix|spotify|disney|hulu|bowling|arcade|show|event|tickets?"),
    ('shopping', r"clothes|shirt|shoes|jeans|jacket|amazon|shopping|headphones|phone case|gadget|watch|bag|hoodie"),
    ('bills', r"rent|electric|electricity|water bill|internet|wifi|phone bill|bill|subscription|insurance"),
    ('health', r"doctor|dentist|medicine|pharmacy|gym|vitamins?|haircut|barber|therapy|clinic"),
    ('school', r"book|books|textbook|tuition|school|course|class|supplies|notebook|stationery|exam fee|sat|act|college|application"),
    ('gifts', r"gift|present|birthday|donation|charity"),
)


def _j():
    import jarvis
    return jarvis


def data():
    d = _j()._load(EXPENSES, {})
    if not isinstance(d, dict): d = {}
    d['items'] = [x for x in d.get('items', []) if isinstance(x, dict) and isinstance(x.get('amount'), (int, float))]
    return d


def save(d):
    import os
    j = _j(); j._save(EXPENSES, d)
    try: os.chmod(os.path.join(j.A['DIR'], EXPENSES), 0o600)
    except OSError: pass


def category(what):
    w = what.lower()
    return next((name for name, words in CATEGORIES if re.search(r"\b(?:" + words + r")", w)), 'other')


def amount(sym, digits, word):
    value = float(digits.replace(',', ''))
    word = (word or '').lower()
    if word.startswith('cent'): value /= 100
    cur = CUR.get((sym or '').strip().lower().rstrip('.') or word, '')
    if not cur and (sym or '').strip().lower().startswith('rs'): cur = '₹'
    return value, cur


def usual(d):
    used = [r.get('cur', '') for r in d['items'] if r.get('cur')]
    return max(set(used), key=used.count) if used else (d.get('budget') or {}).get('cur', '')


def money(v, cur=''):
    text = f"{v:,.2f}".replace('.00', '')
    return f"{cur}{text}" if cur else text


def span(period, now=None):
    now = now or dt.datetime.now()
    today = now.date()
    p = (period or 'this month').lower()
    if p == 'today': a, b = today, today + dt.timedelta(days=1)
    elif p == 'yesterday': a, b = today - dt.timedelta(days=1), today
    elif p == 'this week': a, b = today - dt.timedelta(days=today.weekday()), today + dt.timedelta(days=1)
    elif p == 'last week':
        b = today - dt.timedelta(days=today.weekday()); a = b - dt.timedelta(days=7)
    elif p == 'last month':
        b = today.replace(day=1); a = (b - dt.timedelta(days=1)).replace(day=1)
    elif p == 'this year': a, b = today.replace(month=1, day=1), today + dt.timedelta(days=1)
    elif p in ('so far', 'in total', 'overall', 'all time'): a, b = dt.date(1970, 1, 2), today + dt.timedelta(days=1)
    else: p, a, b = 'this month', today.replace(day=1), today + dt.timedelta(days=1)
    ts = lambda d: time.mktime(d.timetuple())
    return p, ts(a), ts(b)


def totals(rows):
    out = {}
    for r in rows: out[r.get('cur', '')] = out.get(r.get('cur', ''), 0) + r['amount']
    return ' and '.join(money(v, c) for c, v in sorted(out.items(), key=lambda x: -x[1])) or '0'


def month_spent(d, cur, now=None):
    _, a, b = span('this month', now)
    return sum(r['amount'] for r in d['items'] if a <= r['t'] < b and (not cur or r.get('cur', '') in (cur, '')))


def budget_line(d, now=None):
    bud = d.get('budget') or {}
    if not bud.get('amount'): return ''
    spent = month_spent(d, bud.get('cur', ''), now)
    left = bud['amount'] - spent
    if left < 0: return f" You're {money(-left, bud.get('cur', ''))} over your {money(bud['amount'], bud.get('cur', ''))} monthly budget."
    return f" {money(left, bud.get('cur', ''))} left in this month's budget."


def report(period, about=None, listing=False, now=None):
    d = data()
    p, a, b = span(period, now)
    rows = [r for r in d['items'] if a <= r['t'] < b]
    if about:
        cat = about.strip().lower()
        cat = {'eating out': 'food', 'restaurants': 'food', 'travel': 'transport', 'gas': 'transport', 'entertainment': 'fun',
               'games': 'fun', 'clothes': 'shopping', 'books': 'school', 'subscriptions': 'bills'}.get(cat, cat)
        rows = [r for r in rows if r.get('cat') == cat or cat in r.get('what', '').lower()]
        if not rows: return f"Nothing logged for {about} {p}."
        return f"{totals(rows)} on {about} {p} ({len(rows)} item{'s' if len(rows) != 1 else ''})."
    if not rows:
        return (f"Nothing logged {p}." if d['items'] else "No spending logged yet. Say “I spent 12 dollars on lunch”.") + budget_line(d, now)
    if listing:
        recent = sorted(rows, key=lambda r: -r['t'])[:8]
        items = '; '.join(f"{money(r['amount'], r.get('cur', ''))} {r['what']}" for r in recent)
        more = f" and {len(rows) - 8} more" if len(rows) > 8 else ''
        return f"{p[0].upper() + p[1:]}: {items}{more}. Total {totals(rows)}." + budget_line(d, now)
    by = {}
    for r in rows: by[r.get('cat', 'other')] = by.get(r.get('cat', 'other'), 0) + r['amount']
    top = sorted(by.items(), key=lambda x: -x[1])[:3]
    curs = [r.get('cur', '') for r in rows]
    cur = max(set(curs), key=curs.count) if len(set(curs)) == 1 else ''
    split = ', '.join(f"{c} {money(v, cur)}" for c, v in top) if len(by) > 1 else ''
    return f"You spent {totals(rows)} {p} ({len(rows)} item{'s' if len(rows) != 1 else ''})" + (f": mostly {split}." if split else '.') + budget_line(d, now)


def add(value, cur, what, now=None):
    from . import undo
    d = data()
    what = re.sub(r"\s+(?:today|just now|yesterday)$", '', what.strip().rstrip('.')).strip()
    if not cur: cur = usual(d)   # no currency said: the one used most
    row = {'id': uuid.uuid4().hex[:8], 'amount': round(value, 2), 'cur': cur, 'what': what, 'cat': category(what), 't': now or time.time()}
    d['items'] = d['items'][-4999:] + [row]
    save(d)
    undo.record(f"logged {money(value, cur)} for {what}", 'expense', {'id': row['id']})
    _, a, b = span('today')
    today = [r for r in d['items'] if a <= r['t'] < b]
    return f"Logged {money(value, cur)} for {what} ({row['cat']}). Today: {totals(today)}." + budget_line(d)


def remove(row_id):
    d = data()
    keep = [r for r in d['items'] if r.get('id') != row_id]
    if len(keep) == len(d['items']): return False
    d['items'] = keep; save(d)
    return True


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    low = s.lower()
    if not re.search(r"spen[dt]|paid|expense|purchase|cost|budget|money|came to|log|record|track|bought|buy|was ", low): return None
    j = _j()
    m = ADD.fullmatch(s)
    if m:
        g = m.groups()
        if g[0] is not None or g[1]: sym, digits, word, what = g[0], g[1], g[2], g[3]
        elif g[5]: sym, digits, word, what = g[4], g[5], g[6], g[7]
        elif g[10]: what, sym, digits, word = g[8], g[9], g[10], g[11]
        else: what, sym, digits, word = g[12], g[13], g[14], g[15]
        if not digits or not what: return None
        if m[9] and not (sym or word) and not re.search(r"\b(?:lunch|dinner|breakfast|coffee|ticket|tickets|bill|rent|haircut|meal|taxi|uber|book|books|gas)\b", what, re.I):
            return None   # "my score was 90" is not spending: the "X cost me N" form needs money words or a purchase word
        value, cur = amount(sym, digits, word)
        if value <= 0 or value > 1_000_000: return None
        if live: return None
        j.A['fast'].cmds = []
        return add(value, cur, what)
    m = BUDGET_SET.fullmatch(s)
    if m:
        g = m.groups()
        sym, digits, word = (g[0], g[1], g[2]) if g[1] else (g[3], g[4], g[5])
        value, cur = amount(sym, digits, word)
        if value <= 0: return None
        if live: return None
        j.A['fast'].cmds = []
        d = data()
        if not cur: cur = usual(d)
        d['budget'] = {'amount': value, 'cur': cur}; save(d)
        return f"Your monthly budget is {money(value, cur)}." + budget_line(d)
    if BUDGET_ASK.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        d = data()
        if not (d.get('budget') or {}).get('amount'): return "You haven't set a budget. Say “set my monthly budget to 300”."
        return budget_line(d).strip() + f" Spent so far this month: {totals([r for r in d['items'] if span('this month')[1] <= r['t']])}."
    m = ASK.fullmatch(s)
    if m:
        if live: return None
        j.A['fast'].cmds = []
        g = m.groups()
        about = g[0] or g[2]
        period = next((x for x in (g[1], g[3], g[4], g[5], g[6]) if x), None)
        listing = bool(g[4] or g[5]) or low.startswith(('list', 'show', 'read', 'what did i'))
        if about and re.fullmatch(r"(?:today|yesterday|this week|last week|this month|last month|this year)", about): period, about = about, None
        return report(period, about, listing)
    return None
