"""Science facts by voice, all local and instant (no AI):
- Periodic table: "what's the atomic number of iron", "what element is Fe", "symbol for gold", "atomic mass of carbon",
  "what is element 79", "tell me about neon".
- Constants: "speed of light", "what's Avogadro's number", "acceleration due to gravity", "Planck's constant", "absolute zero".
- The Moon: "what's the moon phase", "when is the next full moon", "when is the next new moon" (computed, accurate to about a day).
Nothing is stored and nothing goes online.
"""
import datetime as dt
import math
import re

# number, symbol, name, standard atomic weight (IUPAC; brackets = the most stable isotope's mass number)
_TABLE = """H Hydrogen 1.008|He Helium 4.0026|Li Lithium 6.94|Be Beryllium 9.0122|B Boron 10.81|C Carbon 12.011|N Nitrogen 14.007|
O Oxygen 15.999|F Fluorine 18.998|Ne Neon 20.180|Na Sodium 22.990|Mg Magnesium 24.305|Al Aluminium 26.982|Si Silicon 28.085|
P Phosphorus 30.974|S Sulfur 32.06|Cl Chlorine 35.45|Ar Argon 39.95|K Potassium 39.098|Ca Calcium 40.078|Sc Scandium 44.956|
Ti Titanium 47.867|V Vanadium 50.942|Cr Chromium 51.996|Mn Manganese 54.938|Fe Iron 55.845|Co Cobalt 58.933|Ni Nickel 58.693|
Cu Copper 63.546|Zn Zinc 65.38|Ga Gallium 69.723|Ge Germanium 72.630|As Arsenic 74.922|Se Selenium 78.971|Br Bromine 79.904|
Kr Krypton 83.798|Rb Rubidium 85.468|Sr Strontium 87.62|Y Yttrium 88.906|Zr Zirconium 91.224|Nb Niobium 92.906|Mo Molybdenum 95.95|
Tc Technetium [98]|Ru Ruthenium 101.07|Rh Rhodium 102.91|Pd Palladium 106.42|Ag Silver 107.87|Cd Cadmium 112.41|In Indium 114.82|
Sn Tin 118.71|Sb Antimony 121.76|Te Tellurium 127.60|I Iodine 126.90|Xe Xenon 131.29|Cs Caesium 132.91|Ba Barium 137.33|
La Lanthanum 138.91|Ce Cerium 140.12|Pr Praseodymium 140.91|Nd Neodymium 144.24|Pm Promethium [145]|Sm Samarium 150.36|
Eu Europium 151.96|Gd Gadolinium 157.25|Tb Terbium 158.93|Dy Dysprosium 162.50|Ho Holmium 164.93|Er Erbium 167.26|Tm Thulium 168.93|
Yb Ytterbium 173.05|Lu Lutetium 174.97|Hf Hafnium 178.49|Ta Tantalum 180.95|W Tungsten 183.84|Re Rhenium 186.21|Os Osmium 190.23|
Ir Iridium 192.22|Pt Platinum 195.08|Au Gold 196.97|Hg Mercury 200.59|Tl Thallium 204.38|Pb Lead 207.2|Bi Bismuth 208.98|
Po Polonium [209]|At Astatine [210]|Rn Radon [222]|Fr Francium [223]|Ra Radium [226]|Ac Actinium [227]|Th Thorium 232.04|
Pa Protactinium 231.04|U Uranium 238.03|Np Neptunium [237]|Pu Plutonium [244]|Am Americium [243]|Cm Curium [247]|Bk Berkelium [247]|
Cf Californium [251]|Es Einsteinium [252]|Fm Fermium [257]|Md Mendelevium [258]|No Nobelium [259]|Lr Lawrencium [262]|
Rf Rutherfordium [267]|Db Dubnium [268]|Sg Seaborgium [269]|Bh Bohrium [270]|Hs Hassium [269]|Mt Meitnerium [278]|
Ds Darmstadtium [281]|Rg Roentgenium [282]|Cn Copernicium [285]|Nh Nihonium [286]|Fl Flerovium [289]|Mc Moscovium [290]|
Lv Livermorium [293]|Ts Tennessine [294]|Og Oganesson [294]"""
ELEMENTS = [(i, *row.split()) for i, row in enumerate((r.strip() for r in _TABLE.replace('\n', '').split('|')), 1)]
BY_NAME = {name.lower(): e for e in ELEMENTS for name in (e[2],)}
BY_NAME.update({'aluminum': BY_NAME['aluminium'], 'cesium': BY_NAME['caesium'], 'sulphur': BY_NAME['sulfur']})
BY_SYMBOL = {e[1].lower(): e for e in ELEMENTS}
# Spoken "F E" / "fe" are fine; single-letter symbols need the word "symbol" ("what element is the symbol C"), since "I"/"a" are words.

CONSTANTS = {
    'speed of light': 'The speed of light in a vacuum is exactly 299,792,458 metres per second (about 300,000 km/s, or 186,282 miles per second).',
    'gravity': "Standard gravity on Earth is 9.80665 m/s² (about 32.2 ft/s²).",
    'gravitational constant': 'The gravitational constant G is 6.674 × 10⁻¹¹ N·m²/kg².',
    "avogadro's number": "Avogadro's number is exactly 6.02214076 × 10²³ per mole.",
    "planck's constant": "Planck's constant is exactly 6.62607015 × 10⁻³⁴ joule-seconds.",
    'boltzmann constant': 'The Boltzmann constant is exactly 1.380649 × 10⁻²³ joules per kelvin.',
    'charge of an electron': 'The elementary charge is exactly 1.602176634 × 10⁻¹⁹ coulombs (an electron carries minus that).',
    'mass of an electron': 'An electron has a mass of about 9.109 × 10⁻³¹ kg.',
    'mass of a proton': 'A proton has a mass of about 1.673 × 10⁻²⁷ kg, about 1,836 times an electron.',
    'gas constant': 'The gas constant R is about 8.314 joules per mole per kelvin.',
    'speed of sound': 'The speed of sound in dry air at 20 °C is about 343 metres per second (1,235 km/h).',
    'absolute zero': 'Absolute zero is 0 kelvin: −273.15 °C or −459.67 °F.',
    'pi': 'Pi is about 3.14159265358979.',
    'e': "Euler's number e is about 2.71828182845905.",
    'golden ratio': 'The golden ratio is about 1.6180339887.',
    'coulomb constant': "Coulomb's constant is about 8.988 × 10⁹ N·m²/C².",
    'radius of the earth': "Earth's mean radius is about 6,371 km (3,959 miles).",
    'distance to the moon': 'The Moon is on average about 384,400 km (238,855 miles) away.',
    'distance to the sun': 'The Sun is on average about 149.6 million km (93 million miles) away: one astronomical unit.',
    'boiling point of water': 'Water boils at 100 °C (212 °F) at sea level.',
    'freezing point of water': 'Water freezes at 0 °C (32 °F) at normal pressure.',
    'light year': 'A light year is about 9.46 trillion km (5.88 trillion miles).',
}
CONST_ALIASES = {
    'the speed of light': 'speed of light', 'c': 'speed of light', 'light speed': 'speed of light',
    'acceleration due to gravity': 'gravity', 'g': 'gravity', 'gravity on earth': 'gravity', "earth's gravity": 'gravity',
    'big g': 'gravitational constant', 'newton\'s gravitational constant': 'gravitational constant', 'universal gravitational constant': 'gravitational constant',
    'avogadro number': "avogadro's number", "avogadro's constant": "avogadro's number", 'avogadro constant': "avogadro's number", 'avogadros number': "avogadro's number",
    'planck constant': "planck's constant", 'plancks constant': "planck's constant", "boltzmann's constant": 'boltzmann constant',
    'elementary charge': 'charge of an electron', 'electron charge': 'charge of an electron', 'charge on an electron': 'charge of an electron',
    'electron mass': 'mass of an electron', 'proton mass': 'mass of a proton', 'ideal gas constant': 'gas constant', 'universal gas constant': 'gas constant',
    "euler's number": 'e', 'eulers number': 'e', 'value of pi': 'pi', "coulomb's constant": 'coulomb constant',
    "earth's radius": 'radius of the earth', 'radius of earth': 'radius of the earth', 'how far is the moon': 'distance to the moon',
    'how far away is the moon': 'distance to the moon', 'how far is the sun': 'distance to the sun', 'how far away is the sun': 'distance to the sun',
    'an astronomical unit': 'distance to the sun', 'astronomical unit': 'distance to the sun', 'a light year': 'light year',
}
CONST = re.compile(r"(?:what(?:'s| is) |tell me )?(?:the )?(?:value of )?(?:the )?(.+?)(?: constant| value)?", re.I)

ELEMENT = re.compile(r"(?:what(?:'s| is) )?(?:the )?(atomic number|atomic mass|atomic weight|symbol|chemical symbol|element symbol|molar mass) (?:of|for) ([a-z]+)|"
                     r"what element (?:is|has) (?:the )?(?:symbol |atomic number |number )?([a-z]{1,2}|\d{1,3})|"
                     r"what(?:'s| is) element (?:number )?(\d{1,3})|(?:which|what) element is number (\d{1,3})|"
                     r"(?:tell me about|what is) (?:the element )?([a-z]+)(?: the element)?|what(?:'s| is) the element ([a-z]{1,2})", re.I)

PHASES = ((1.85, 'a new moon'), (5.54, 'a waxing crescent'), (9.23, 'at first quarter'), (12.92, 'a waxing gibbous'), (16.61, 'a full moon'),
          (20.30, 'a waning gibbous'), (23.99, 'at last quarter'), (27.68, 'a waning crescent'), (29.54, 'a new moon'))
SYNODIC = 29.530588853
NEW_MOON = dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)   # a known new moon
MOON = re.compile(r"(?:what(?:'s| is) )?(?:the )?(?:moon(?: phase)?|phase of the moon|lunar phase)(?: (?:today|tonight|right now|now))?|what does the moon look like(?: tonight)?|"
                  r"is (?:it|there) a full moon(?: tonight| today)?|(?:when(?:'s| is) )?(?:the )?next (full|new) moon|when is (?:the )?(full|new) moon", re.I)


def _j():
    import jarvis
    return jarvis


def element_line(e, what=None):
    n, sym, name, mass = e
    stable = mass.startswith('[')
    m = f"{mass.strip('[]')} (its most stable isotope)" if stable else mass
    if what in ('atomic number',): return f"{name}'s atomic number is {n}."
    if what in ('symbol', 'chemical symbol', 'element symbol'): return f"The symbol for {name.lower()} is {sym}."
    if what in ('atomic mass', 'atomic weight', 'molar mass'):
        return f"{name}'s atomic mass is {m}." if stable else f"{name}'s atomic mass is {mass} u, so its molar mass is {mass} g/mol."
    return f"{name} ({sym}) is element {n}, with an atomic mass of {m}."


def element(s):
    m = ELEMENT.fullmatch(s)
    if not m: return None
    if m[1]:
        e = BY_NAME.get(m[2].lower()) or (BY_SYMBOL.get(m[2].lower()) if len(m[2]) <= 2 else None)
        return element_line(e, m[1].lower()) if e else None
    key = m[3] or m[4] or m[5]
    if key:
        if key.isdigit():
            n = int(key)
            return element_line(ELEMENTS[n - 1]) if 1 <= n <= 118 else f"There's no element {n}: the table goes up to 118, oganesson."
        if len(key) == 1 and 'symbol' not in s.lower(): return None   # "what element is a" is too vague
        e = BY_SYMBOL.get(key.lower())
        return element_line(e) if e else None
    if m[6]:
        e = BY_NAME.get(m[6].lower())
        return element_line(e) if e else None
    if m[7]:
        e = BY_SYMBOL.get(m[7].lower())
        return element_line(e) if e else None
    return None


def constant(s):
    low = re.sub(r"[?.!]+$", '', s.lower().strip())
    low = re.sub(r"^(?:what(?:'s| is) |tell me )?(?:the )?(?:value of )?(?:the )?", '', low)
    if low in CONST_ALIASES or low in CONSTANTS:
        key = CONST_ALIASES.get(low, low)
        if key in ('e', 'g', 'c') and not re.match(r"(?:what(?:'s| is) )?(?:the )?value of", s, re.I): return None   # bare letters only as "value of e"
        return CONSTANTS[key]
    m = re.fullmatch(r"(?:how fast is (?:the speed of )?(light|sound)|how fast does (light|sound) travel)", low)
    if m: return CONSTANTS['speed of ' + (m[1] or m[2])]
    full = s.lower().strip(' ?.!')
    if full in CONST_ALIASES: return CONSTANTS[CONST_ALIASES[full]]
    return None


def moon_age(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return ((now - NEW_MOON).total_seconds() / 86400) % SYNODIC


def moon(s, now=None):
    m = MOON.fullmatch(s)
    if not m: return None
    now = now or dt.datetime.now(dt.timezone.utc)
    age = moon_age(now)
    want = (m[1] or m[2] or '').lower()
    if want or s.lower().startswith('is '):
        target = SYNODIC / 2 if (want or 'full') == 'full' else SYNODIC
        days = (target - age) % SYNODIC
        if s.lower().startswith('is '):
            near = min(abs(age - SYNODIC / 2), SYNODIC - abs(age - SYNODIC / 2))
            if near <= 1: return "Yes, it's a full moon (or within a day of one)."
            return f"No. The next full moon is in about {round(days)} days."
        if days < 0.5 or days > SYNODIC - 0.5: return f"It's a {want} moon right about now."
        when = (now + dt.timedelta(days=days)).astimezone()
        return f"The next {want} moon is around {when:%A, %B} {when.day}, in about {round(days)} days."
    name = next(n for limit, n in PHASES if age < limit)
    lit = round((1 - math.cos(2 * math.pi * age / SYNODIC)) / 2 * 100)
    to_full = (SYNODIC / 2 - age) % SYNODIC
    return (f"It's {name}" if name.startswith('a ') else f"The Moon is {name}") + f", about {lit}% lit. " + (f"Full moon in about {round(to_full)} days." if 1 < to_full < SYNODIC - 1 else '')


GATE = re.compile(r"element|atomic|symbol|molar|moon|constant|speed of|how fast|gravity|avogadro|planck|boltzmann|charge|mass of|electron|proton|"
                  r"absolute zero|\bpi\b|value of|golden ratio|radius|how far|distance to|boiling|freezing|light year|astronomical|tell me about|what is [a-z]+$", re.I)


def handle(t, live, now=None):
    s = t.strip().rstrip('?.!').strip()
    s = re.sub(r"^(?:can you |could you |please |hey |tell me |do you know )+(?=what|which|how|the |when|is )", '', s, flags=re.I)
    if not GATE.search(s): return None
    for f in (lambda: element(s), lambda: constant(s), lambda: moon(s, now)):
        out = f()
        if out:
            if live: return None
            _j().A['fast'].cmds = []
            return out.strip()
    return None
