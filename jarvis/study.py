"""Flashcards with spaced repetition, by voice. Local, no AI.

"Add a flashcard: mitochondria is the powerhouse of the cell", "biology flashcard: osmosis means water moving through a
membrane", "flashcard question what is 7 times 8 answer 56". "Quiz me" / "quiz me on biology": Jarvis asks the due cards one at a time;
just say your answer (Jarvis checks it), or "show me", "skip", "I got it", "stop the quiz". Cards you know come back later and
later (Leitner boxes: 1, 2, 4, 8, 16 days); missed cards come back the same session and tomorrow.
"How many flashcards do I have", "list my decks", "delete the last flashcard", "undo that".
State: jarvis-flashcards.json [{id, deck, front, back, box, due, added, right, wrong}], jarvis-quiz.json {card, deck, asked, score}.
"""
import difflib
import re
import time
import uuid

CARDS = 'jarvis-flashcards.json'
QUIZ = 'jarvis-quiz.json'
DAYS = {1: 0, 2: 1, 3: 2, 4: 4, 5: 8, 6: 16}   # box -> days until the card is due again
_DECK = r"(?:(?:to |in |into )?(?:my |the )?([a-z][\w -]{0,20}?) (?:deck|flashcards?|cards?)[:,]?|flash ?cards?[:,]?|(?:my |the )?([a-z][\w -]{0,20}?) flash ?card[:,]?)"
ADD = re.compile(r"(?:add|make|create|new|save)? ?(?:an? |another )?(?:(?:([a-z][\w -]{0,20}?) )?flash ?card(?: (?:to|in|for) (?:my |the )?([a-z][\w -]{0,20}?)(?: deck)?)?)[:,]?\s+(.+)", re.I)
ADD_TO = re.compile(r"add (?:this |a card |a flashcard )?to (?:my |the )?([a-z][\w -]{0,20}?) (?:deck|flashcards)[:,]?\s+(.+)", re.I)
QUIZ_ME = re.compile(r"(?:quiz|test) me(?: (?:on|with|about) (?:my |the )?(.+?))?(?: flash ?cards| deck| cards)?|(?:let'?s |start (?:a |the )?|i want to )?(?:study|review|practi[cs]e) (?:my )?(?:(.+?) )?flash ?cards|(?:start|begin) (?:a |the )?quiz(?: on (.+))?", re.I)
STOP = re.compile(r"(?:stop|end|finish|quit|exit|done with|cancel) (?:the |my |this )?(?:quiz|study session|flash ?cards|review)|i'?m done(?: studying)?|that'?s enough", re.I)
SHOW = re.compile(r"(?:show|tell|give|reveal) (?:me )?(?:the )?answer|i don'?t know|no idea|show me|i give up|pass|what(?:'s| is) the answer", re.I)
SKIP = re.compile(r"skip(?: (?:it|this|that)(?: one)?)?|next(?: (?:one|card|question))?", re.I)
GOT = re.compile(r"i got (?:it|that)(?: right)?|i knew (?:it|that)|(?:that was |mark (?:it|that) )?(?:right|correct)|yes i got it", re.I)
MISSED = re.compile(r"i (?:got (?:it|that) wrong|missed (?:it|that)|didn'?t (?:get|know) (?:it|that))|(?:mark (?:it|that) )?wrong", re.I)
COUNT = re.compile(r"how many flash ?cards(?: do i have)?(?: (?:in|for) (?:my |the )?(.+?)(?: deck)?)?|(?:list|show|what are) (?:my |the )?(?:flash ?card )?decks", re.I)
DELETE = re.compile(r"(?:delete|remove) (?:the |that |my )?(?:last |this )?flash ?card", re.I)
PASS_THROUGH = re.compile(r"(?:open|close|quit|play|pause|set|turn|switch|stop everything|hide|show my|mute|unmute|volume|lock|search|google|call|text|email|"
                          r"what(?:'s| is| are) (?:the weather|the time|my|on)|what time|who is (?:calling|texting)|remind|add|create|log|focus|timer|define|convert|"
                          r"can you|could you|would you|please|tell me|hey jarvis|jarvis|what|who|where|when|why|how|which|"
                          r"(?:is|are|can|do|does|did|will|should|would) (?:it|you|i|there|this|that|my|the|we|they)\b)\b", re.I)   # commands and questions still work during a quiz
ANSWER_WINDOW = 300   # an answer counts for 5 minutes after the question


def _j():
    import jarvis
    return jarvis


def cards():
    return [c for c in _j()._load(CARDS, []) if isinstance(c, dict) and c.get('front') and c.get('back')]


def split(text):
    """"X is Y" / "X means Y" / "question X answer Y" / "X = Y" / "X: Y" -> (front, back) or None."""
    t = text.strip().strip('"“”').rstrip('.')
    m = re.fullmatch(r"(?:question:?\s*)?(.+?)\s*(?:,?\s*answer:?|\s=\s|\s-\s|:)\s*(.+)", t, re.I)
    if m and len(m[1]) > 1: return m[1].strip(' ?'), m[2].strip()
    m = re.fullmatch(r"(.+?)\s+(is|are|was|were|means|mean|equals|stands for|is called|was called)\s+(.+)", t, re.I)
    if m: return m[1].strip(), m[3].strip()
    return None


def ask(card):
    front = card['front']
    if re.match(r"(?:what|who|when|where|why|how|which|define|name|list|explain)\b", front, re.I) or front.endswith('?'):
        return front.rstrip('?') + '?'
    return f"{front[0].upper() + front[1:]}: what is it?" if len(front.split()) <= 6 else front + '?'


def due(deck=None, now=None):
    now = now or time.time()
    rows = [c for c in cards() if not deck or c['deck'] == deck]
    return sorted((c for c in rows if c.get('due', 0) <= now), key=lambda c: (c.get('box', 1), c.get('due', 0)))


def decks():
    out = {}
    for c in cards(): out[c['deck']] = out.get(c['deck'], 0) + 1
    return out


def find_deck(words):
    if not words: return None
    w = re.sub(r"^(?:my|the)\s+|\s+(?:deck|flash ?cards|cards)$", '', words.lower().strip())
    have = decks()
    if w in have: return w
    close = difflib.get_close_matches(w, list(have), n=1, cutoff=.75)
    return close[0] if close else w


def add(front, back, deck='general'):
    from . import undo
    j = _j()
    deck = (deck or 'general').lower().strip()
    if any(c['front'].lower() == front.lower() and c['deck'] == deck for c in cards()):
        return f"You already have a {deck} card for “{front}”."
    row = {'id': uuid.uuid4().hex[:10], 'deck': deck, 'front': front, 'back': back, 'box': 1, 'due': time.time(), 'added': time.time(), 'right': 0, 'wrong': 0}
    j._save(CARDS, cards() + [row])
    undo.record(f'added a {deck} flashcard', 'flashcard', {'id': row['id']})
    n = sum(1 for c in cards() if c['deck'] == deck)
    return f"Added to your {deck} deck ({n} card{'s' if n != 1 else ''}): “{front}” → “{back}”."


def remove(card_id):
    j = _j(); before = cards()
    j._save(CARDS, [c for c in before if c['id'] != card_id])
    return len(before) != len(cards())


def grade(card_id, right):
    j = _j(); rows = cards()
    for c in rows:
        if c['id'] == card_id:
            c['box'] = min(6, c.get('box', 1) + 1) if right else 1
            c['due'] = time.time() + DAYS[c['box']] * 86400 if right else time.time() + 86400
            c['right' if right else 'wrong'] = c.get('right' if right else 'wrong', 0) + 1
    j._save(CARDS, rows)


def similar(said, answer):
    a = re.sub(r"[^a-z0-9 ]", '', said.lower()); b = re.sub(r"[^a-z0-9 ]", '', answer.lower())
    a = re.sub(r"^(?:it'?s|its|it is|they are|the answer is|i think|maybe|um|uh)\s+", '', a).strip()
    a, b = (re.sub(r"^(?:the|a|an)\s+", '', x) for x in (a, b))
    if not a: return False
    if a == b: return True
    neg = re.compile(r"\b(?:not|no|never|isn'?t|aren'?t|doesn'?t|don'?t|cannot|can'?t|non)\b")
    if bool(neg.search(a)) != bool(neg.search(b)): return False   # "not soluble" is not "soluble"
    if any(x == p + y for p in ('in', 'un', 'non', 'dis', 'im', 'ir', 'il', 'a') for x, y in ((a, b), (b, a))): return False   # "insoluble"
    if len(b) <= 4 or b.replace(' ', '').isdigit(): return a.replace(' ', '') == b.replace(' ', '')   # short answers and numbers: exact
    if len(a) > 3 and (a in b or b in a): return True
    stop = {'the', 'a', 'an', 'of', 'is', 'are', 'to', 'and', 'in', 'it', 'its', 'that', 'by'}
    wa, wb = set(a.split()) - stop, set(b.split()) - stop
    if wb and len(wa & wb) / len(wb) >= .6: return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= .75


def quiz():
    return _j()._load(QUIZ, {})


def next_card(state, said=''):
    j = _j()
    deck = state.get('deck')
    seen = set(state.get('seen', []))
    retried = set(state.get('retried', []))
    pool = [c for c in due(deck) if c['id'] not in seen]
    if not pool:   # then each missed card once more, though it is now due tomorrow
        pool = [c for c in cards() if c['id'] in state.get('missed', []) and c['id'] not in retried]
        if pool: state = {**state, 'retried': list(retried | {pool[0]['id']})}
    if not pool:
        score = state.get('score', [0, 0])
        j._save(QUIZ, {})
        end = f"That's every card due{' in ' + deck if deck else ''}. You got {score[0]} of {score[1]} right." if score[1] else f"No cards are due{' in your ' + deck + ' deck' if deck else ''} right now."
        return (said + ' ' + end).strip()
    card = pool[0]
    j._save(QUIZ, {**state, 'card': card['id'], 'asked': time.time(), 'seen': list(seen | {card['id']})})
    return (said + ' ' + ask(card)).strip()


def answer(state, words):
    card = next((c for c in cards() if c['id'] == state.get('card')), None)
    if not card: return next_card(state)
    score = state.get('score', [0, 0])
    practice = card['id'] in state.get('retried', [])   # a missed card's second try is practice: it stays due tomorrow
    def grade_(right):
        if not practice: grade(card['id'], right)
    if SKIP.fullmatch(words):
        return next_card({**state, 'card': None}, 'Skipped.')
    if SHOW.fullmatch(words) or MISSED.fullmatch(words):
        grade_(False)
        return next_card({**state, 'score': [score[0], score[1] + 1], 'missed': state.get('missed', []) + [card['id']]}, f"It's {card['back']}.")
    if GOT.fullmatch(words):
        grade_(True)
        return next_card({**state, 'score': [score[0] + 1, score[1] + 1]}, 'Nice.')
    if similar(words, card['back']):
        grade_(True)
        return next_card({**state, 'score': [score[0] + 1, score[1] + 1]}, 'Correct!')
    grade_(False)
    return next_card({**state, 'score': [score[0], score[1] + 1], 'missed': state.get('missed', []) + [card['id']]},
                     f"Not quite: it's {card['back']}. (Say “I got it” if you meant that.)")


YES = re.compile(r"(?:yes|yeah|yep)(?:[,.!]?\s+(?:please|do it|delete it|go ahead|remove it))*|go ahead|do it|delete it", re.I)


def confirmed(t, live):
    """A spoken yes to a pending flashcard or countdown deletion (the hard rule: deleting always asks first)."""
    j = _j(); p = j._load(j.PENDING, {})
    if p.get('kind') not in ('flashcard-delete', 'countdown-delete') or time.time() - p.get('t', 0) > 120 or not YES.fullmatch(t.strip().rstrip('.!')): return None
    if live: return None
    j._save(j.PENDING, {}); j.A['fast'].cmds = []
    if p['kind'] == 'flashcard-delete':
        card = next((c for c in cards() if c['id'] == p['card']), None)
        if not card: return 'That card is already gone.'
        remove(card['id'])
        if quiz().get('card') == card['id']: j._save(QUIZ, {})
        return f"Deleted the card “{card['front']}”."
    from . import tools
    if not tools.find(p['name']): return 'That countdown is already gone.'
    j._save(tools.COUNTDOWNS, [c for c in tools.countdowns() if c['name'] != p['name']])
    return f"Removed the countdown to your {p['name']}."


def handle(t, live):
    j = _j()
    s = t.strip().rstrip('.!').strip()
    done = confirmed(s, live)
    if done is not None: return done
    state = quiz()
    if state.get('card'):
        if STOP.fullmatch(s.rstrip('?')):
            if live: return None
            score = state.get('score', [0, 0]); j._save(QUIZ, {}); j.A['fast'].cmds = []
            return f"Quiz over: {score[0]} of {score[1]} right." if score[1] else 'Quiz over.'
        if GOT.fullmatch(s) and state.get('last'):   # "I got it" right after "Not quite": count the last card as right
            if live: return None
            grade(state['last'], True)
            sc = state.get('score', [0, 0])
            j._save(QUIZ, {**state, 'score': [sc[0] + 1, sc[1]], 'last': None})
            return 'Okay, counted as right. ' + ask(next((c for c in cards() if c['id'] == state['card']), {'front': 'Next card', 'back': ''}))
        fresh = time.time() - state.get('asked', 0) < ANSWER_WINDOW
        if fresh and not PASS_THROUGH.match(s) and not QUIZ_ME.fullmatch(s):
            if live: return None
            j.A['fast'].cmds = []
            before = state.get('card')
            out = answer({**state, 'last': None}, s)
            if out.startswith('Not quite'):
                j._save(QUIZ, {**quiz(), 'last': before})
            return out
    m = QUIZ_ME.fullmatch(s.rstrip('?'))
    if m:
        if live: return None
        if not cards(): return 'You have no flashcards yet. Say “add a flashcard: mitochondria is the powerhouse of the cell”.'
        deck = find_deck(m[1] or m[2] or m[3])
        if deck and deck not in decks(): return f"You don't have a {deck} deck. Your decks: {', '.join(decks())}."
        j.A['fast'].cmds = []
        n = len(due(deck))
        if not n:
            soon = min((c.get('due', 0) for c in cards() if not deck or c['deck'] == deck), default=0)
            return f"Nothing is due{' in ' + deck if deck else ''}. Next card comes back {time.strftime('%A', time.localtime(soon)) if soon - time.time() > 86400 else 'tomorrow' if soon - time.time() > 3600 else 'soon'}."
        return next_card({'deck': deck, 'score': [0, 0], 'seen': [], 'missed': []}, f"{n} card{'s' if n != 1 else ''} due. Say “show me” if you don't know, “stop the quiz” to finish.")
    m = ADD_TO.fullmatch(s)
    if m:
        pair = split(m[2])
        if pair:
            if live: return None
            j.A['fast'].cmds = []
            return add(*pair, deck=find_deck(m[1]))
    m = ADD.fullmatch(s)
    if m and re.search(r"flash ?card", s[:40], re.I):
        pair = split(m[3])
        if not pair: return 'Say the card like “add a flashcard: osmosis means water moving through a membrane”.'
        if live: return None
        j.A['fast'].cmds = []
        return add(*pair, deck=find_deck(m[1] or m[2]) or 'general')
    m = COUNT.fullmatch(s.rstrip('?'))
    if m:
        have = decks()
        if not have: return 'You have no flashcards yet.'
        if m[1]:
            d = find_deck(m[1]); n = have.get(d, 0)
            return f"Your {d} deck has {n} card{'s' if n != 1 else ''}, {len(due(d))} due now."
        return 'Your decks: ' + ', '.join(f"{d} ({n})" for d, n in sorted(have.items())) + f". {len(due())} due now."
    if DELETE.fullmatch(s):
        rows = cards()
        if not rows: return 'You have no flashcards.'
        if live: return None
        target = next((c for c in rows if c['id'] == state.get('card')), None) or max(rows, key=lambda c: c.get('added', 0))
        j._save(j.PENDING, {'kind': 'flashcard-delete', 'card': target['id'], 't': time.time()}); j.A['fast'].cmds = []
        return f"Delete the card “{target['front']}”? Say “yes, delete it” to confirm."
    return None
