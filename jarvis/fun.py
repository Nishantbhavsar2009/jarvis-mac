"""Light things, answered locally so they never spend AI usage:
- "tell me a joke", "another one", "motivate me" / "give me a quote", "tell me a fun fact".
- "spell Nishant in the NATO alphabet" / "how do I spell Nishant phonetically", "Nishant in Morse code", "what is ... --- ... in Morse".
- "help me breathe" / "breathing exercise" / "help me calm down": one minute of box breathing, spoken (stop everything ends it).
Recently told jokes, quotes and facts are remembered (jarvis-fun.json: {"joke": [index, …], …}) so they don't repeat soon.
"""
import random
import re
import subprocess
import time

FUN = 'jarvis-fun.json'

JOKES = [
    "I told my computer I needed a break, and it said: no problem, I'll go to sleep.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "Why did the scarecrow win an award? He was outstanding in his field.",
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Why don't scientists trust atoms? Because they make up everything.",
    "What do you call a fake noodle? An impasta.",
    "Why did the math book look sad? It had too many problems.",
    "I would tell you a construction joke, but I'm still working on it.",
    "Why can't a bicycle stand up on its own? It's two-tired.",
    "What do you call a bear with no teeth? A gummy bear.",
    "Parallel lines have so much in common. It's a shame they'll never meet.",
    "Why did the coffee file a police report? It got mugged.",
    "How does a penguin build its house? Igloos it together.",
    "Why are elevator jokes so good? They work on so many levels.",
    "I only know 25 letters of the alphabet. I don't know y.",
    "What did the ocean say to the beach? Nothing, it just waved.",
    "Why did the golfer bring two pairs of trousers? In case he got a hole in one.",
    "Why do bees have sticky hair? Because they use honeycombs.",
    "What do you call a fish wearing a bowtie? Sofishticated.",
    "I used to hate facial hair, but then it grew on me.",
    "Why did the student eat his homework? The teacher said it was a piece of cake.",
    "What's an astronaut's favourite part of a computer? The space bar.",
    "Why was the computer cold? It left its Windows open.",
    "There are 10 kinds of people: those who understand binary and those who don't.",
    "Why did the photon refuse to check a bag? It was travelling light.",
    "A neutron walks into a café and asks how much for a coffee. The barista says: for you, no charge.",
    "Why do cows wear bells? Because their horns don't work.",
    "I asked the librarian if the library had books on paranoia. She whispered: they're right behind you.",
    "What did one wall say to the other? I'll meet you at the corner.",
    "Why don't eggs tell jokes? They'd crack each other up.",
    "How do you organise a space party? You planet.",
    "What did the left eye say to the right eye? Between you and me, something smells.",
    "Why did the tomato blush? It saw the salad dressing.",
    "My calendar's days are numbered.",
    "Why is Cinderella bad at football? She keeps running away from the ball.",
]
QUOTES = [
    ("The journey of a thousand miles begins with one step.", "Lao Tzu"),
    ("Well begun is half done.", "Aristotle"),
    ("We suffer more often in imagination than in reality.", "Seneca"),
    ("Luck is what happens when preparation meets opportunity.", "attributed to Seneca"),
    ("It does not matter how slowly you go, as long as you do not stop.", "attributed to Confucius"),
    ("Waste no more time arguing what a good man should be. Be one.", "Marcus Aurelius"),
    ("Well done is better than well said.", "Benjamin Franklin"),
    ("Energy and persistence conquer all things.", "Benjamin Franklin"),
    ("Do what you can, with what you have, where you are.", "Theodore Roosevelt"),
    ("Knowing is not enough; we must apply. Willing is not enough; we must do.", "Goethe"),
    ("He who has a why to live can bear almost any how.", "Nietzsche"),
    ("Act as if what you do makes a difference. It does.", "William James"),
    ("Genius is one percent inspiration and ninety-nine percent perspiration.", "Thomas Edison"),
    ("The secret of getting ahead is getting started.", "attributed to Mark Twain"),
    ("Fall seven times, stand up eight.", "Japanese proverb"),
    ("Whether you think you can, or you think you can't, you're right.", "attributed to Henry Ford"),
    ("Quality is not an act, it is a habit.", "after Aristotle"),
    ("The best time to plant a tree was 20 years ago. The second best time is now.", "proverb"),
    ("Discipline is choosing between what you want now and what you want most.", "proverb"),
    ("Small deeds done are better than great deeds planned.", "Peter Marshall"),
]
FACTS = [
    "Octopuses have three hearts and blue blood.",
    "Botanically, bananas are berries, but strawberries aren't.",
    "A day on Venus (243 Earth days) is longer than its year (225 Earth days).",
    "Wombats produce cube-shaped droppings.",
    "Sharks have been around longer than trees.",
    "The Eiffel Tower can be around 15 cm taller in summer, because the iron expands in the heat.",
    "A group of flamingos is called a flamboyance.",
    "Sunlight takes about 8 minutes and 20 seconds to reach Earth.",
    "The shortest war on record, between Britain and Zanzibar in 1896, lasted under an hour.",
    "Cleopatra lived closer in time to the Moon landing than to the building of the Great Pyramid.",
    "Oxford University was teaching students before the Aztec capital Tenochtitlan was founded.",
    "Venus spins in the opposite direction to most planets, so the Sun rises in the west there.",
    "Saturn is less dense than water.",
    "Butterflies taste with their feet.",
    "Koalas have fingerprints so close to ours that they could confuse a crime scene.",
    "An ostrich's eye is bigger than its brain.",
    "Scotland's national animal is the unicorn.",
    "Nintendo was founded in 1889 to make playing cards.",
    "The dot over a lowercase i or j is called a tittle.",
    "Antarctica is the largest desert on Earth.",
    "Pluto hasn't finished a single orbit of the Sun since it was discovered in 1930: one takes 248 years.",
    "Jupiter's Great Red Spot is a storm wider than Earth.",
    "In 1947, engineers found a real moth stuck in the Harvard Mark II computer and taped it into the log as the first actual bug.",
    "Honey found in ancient Egyptian tombs was still edible.",
    "There are more possible games of chess than atoms in the observable universe.",
    "Your brain uses about 20% of your body's energy, though it's about 2% of your weight.",
    "Hot air balloons were first flown with a sheep, a duck and a rooster as passengers, in 1783.",
    "A teaspoon of neutron star would weigh around a billion tonnes on Earth.",
]
NATO = dict(zip('abcdefghijklmnopqrstuvwxyz0123456789',
                'Alfa Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo Sierra '
                'Tango Uniform Victor Whiskey X-ray Yankee Zulu Zero One Two Three Four Five Six Seven Eight Niner'.split()))
MORSE = dict(zip('abcdefghijklmnopqrstuvwxyz0123456789.,?!/@&:=+-\'"',
                 '.- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.. ----- .---- ..--- '
                 '...-- ....- ..... -.... --... ---.. ----. .-.-.- --..-- ..--.. -.-.-- -..-. .--.-. .-... ---... -...- .-.-. -....- .----. .-..-.'.split()))
FROM_MORSE = {v: k for k, v in MORSE.items()}

JOKE = re.compile(r"(?:tell me |say |give me |know any |got any |do you know )?(?:a |another |any |some )?(?:good |funny |random |nerdy |dad |math |science |programming |coding )?jokes?"
                  r"(?: please)?|make me laugh|(?:one more|another one)(?: joke)?|say something funny", re.I)
QUOTE = re.compile(r"(?:give me |tell me |say |share )?(?:a |an |another )?(?:motivational |inspirational |inspiring |random )?quote(?: of the day)?|motivate me|"
                   r"inspire me|i need (?:some )?motivation|give me (?:some )?motivation|say something (?:motivating|inspiring)", re.I)
FACT = re.compile(r"(?:tell me |give me |share |say )?(?:a |an |another |some )?(?:fun |random |cool |interesting |weird )facts?|"
                  r"tell me something (?:interesting|cool|i don'?t know|random)|teach me something(?: new)?|did you know", re.I)
SPELL_NATO = re.compile(r"(?:spell|say) (.+?) (?:in|using|with) (?:the )?(?:nato|phonetic|military|police|radio)(?: phonetic)?(?: alphabet)?|"
                        r"how do (?:i|you) spell (.+?) phonetically|(.+?) in (?:the )?(?:nato|phonetic)(?: phonetic)?(?: alphabet)?|phonetically spell (.+)", re.I)
TO_MORSE = re.compile(r"(?:what(?:'s| is) |how do (?:i|you) (?:write|say|spell) |write |say |spell |translate |convert )?(.+?) (?:in|to|into|as) morse(?: code)?", re.I)
FROM_MORSE_ASK = re.compile(r"(?:what(?:'s| is| does) |translate |decode )?([.\- /]+?)(?: mean)?(?: in| from)? morse(?: code)?(?: mean)?(?: to english)?", re.I)
BREATHE = re.compile(r"(?:help me |let'?s |guide me through (?:a |some )?|start (?:a )?|do (?:a |some )?)?(?:breathe|breathing(?: exercises?)?|box breathing|a breathing exercise)"
                     r"(?: with me)?|help me (?:calm down|relax|de-?stress)|i(?:'m| am) (?:so )?(?:stressed|anxious|overwhelmed)(?: out)?|calm me down", re.I)

STEPS = ['Breathe in', 'Hold', 'Breathe out', 'Hold']


def _j():
    import jarvis
    return jarvis


def pick(kind, items):
    """A random item not told in the last ~10 (remembered across asks)."""
    j = _j()
    seen = j._load(FUN, {})
    recent = [i for i in seen.get(kind, []) if isinstance(i, int)][-min(10, len(items) - 1):]
    i = random.choice([i for i in range(len(items)) if i not in recent] or range(len(items)))
    j._save(FUN, {**seen, kind: recent + [i]})
    return items[i]


def nato(words):
    letters = [NATO.get(ch) for ch in words.lower() if ch.isalnum()]
    if not letters or None in letters or len(letters) > 40: return None
    out, last = [], None
    for ch in words.lower():
        if ch.isalnum(): out.append(NATO[ch])
        elif ch == ' ' and out and out[-1] != '/': out.append('/')
    return f"{words.strip()}: " + ' '.join(out).replace(' / ', ', then ') + '.'


def to_morse(words):
    w = words.strip().strip('"“”').lower()
    if not w or len(w) > 80 or any(ch not in MORSE and ch != ' ' for ch in w): return None
    return f"{words.strip().strip(chr(34))} in Morse code: " + ' / '.join(' '.join(MORSE[ch] for ch in part) for part in w.split()) + '  (/ separates words)'


def from_morse(code):
    words = []
    for part in re.split(r"\s*/\s*|\s{3,}", code.strip()):
        letters = [FROM_MORSE.get(sym) for sym in part.split()]
        if not letters or None in letters: return None
        words.append(''.join(letters))
    return f"That's “{' '.join(words).upper()}” in Morse code."


def breathe(rounds=4):
    """Box breathing (4 counts in, hold, out, hold), spoken in a detached process that "stop everything" ends."""
    from . import safety, timers
    lines = ['say "Let\'s breathe together. Four rounds of box breathing."', 'sleep 1']
    for r in range(rounds):
        for step in STEPS:
            lines += [f'say "{step}"', 'sleep 3']
    lines.append('say "Well done. Notice how you feel."')
    p = timers.spawn(['/bin/sh', '-c', '; '.join(lines)], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    safety.track_pid(getattr(p, 'pid', None))
    return ("Let's breathe. In for four, hold for four, out for four, hold for four: four rounds, about a minute. "
            "I'll guide you out loud. Say “stop everything” to end it early.")


def handle(t, live):
    s = t.strip().rstrip('?.!').strip()
    s = re.sub(r"^(?:can you |could you |please |hey |jarvis,? )+", '', s, flags=re.I)
    low = s.lower()
    if not re.search(r"joke|laugh|funny|another|one more|quote|motivat|inspir|fact|something|did you know|nato|phonetic|morse|breath|calm|relax|stress|anxious|overwhelmed", low):
        return None
    j = _j()
    if JOKE.fullmatch(s):
        state = j._load(FUN, {})
        if re.fullmatch(r"(?:one more|another one)", low) and (state.get('last') not in ('joke', 'quote', 'fact') or time.time() - state.get('at', 0) > 600): return None
        if live: return None
        j.A['fast'].cmds = []
        last = j._load(FUN, {}).get('last')
        kind = last if re.fullmatch(r"(?:one more|another one)", low) else 'joke'
        out = pick(kind, {'joke': JOKES, 'quote': QUOTES, 'fact': FACTS}[kind])
        j._save(FUN, {**j._load(FUN, {}), 'last': kind, 'at': time.time()})
        return out if isinstance(out, str) else f"“{out[0]}” {out[1]}."
    if QUOTE.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        q, who = pick('quote', QUOTES)
        j._save(FUN, {**j._load(FUN, {}), 'last': 'quote', 'at': time.time()})
        return f"“{q}” {who[0].upper() + who[1:]}."
    if FACT.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        out = pick('fact', FACTS)
        j._save(FUN, {**j._load(FUN, {}), 'last': 'fact', 'at': time.time()})
        return out
    m = SPELL_NATO.fullmatch(s)
    if m:
        out = nato(next(g for g in m.groups() if g))
        if out:
            if live: return None
            j.A['fast'].cmds = []
            return out
    m = FROM_MORSE_ASK.fullmatch(s)
    if m and re.search(r"[.\-]", m[1]):
        out = from_morse(m[1])
        if out:
            if live: return None
            j.A['fast'].cmds = []
            return out
    m = TO_MORSE.fullmatch(s)
    if m:
        out = to_morse(m[1])
        if out:
            if live: return None
            j.A['fast'].cmds = []
            return out
    if BREATHE.fullmatch(s):
        if live: return None
        j.A['fast'].cmds = []
        return breathe()
    return None
