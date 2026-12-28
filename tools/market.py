"""Where the market keeps a stat, and how much of it an item has. The same stat sits in different places on different items, and asking in the
wrong place is no error there: it finds nothing, and that looks like "nobody sells it".

  1. A total the market adds up itself, on any item: Life, Mana, resistances, Movement Speed, Attributes.
  2. A number printed on the item, above its lines: Evasion on armour, damage on weapons, Spirit on a sceptre, rune sockets.
  3. A line: "+48 to Spirit" on a body armour, "+190 to Evasion Rating" on a ring. Every origin of a line has an id of its own.

where() picks the place for a search and has() counts the same thing on an item. Both go by the kind of item, so a shield, a wand and a ring
each get their own answer. Nothing here goes online.
"""
import collections, difflib, functools, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'db')]
import character, core, gear, now, tables, totals, worth  # noqa: E402

# 1. word: the market's name for its total
TOTALS = {'life': 'total_life', 'mana': 'total_mana', 'fire': 'total_fire_resistance', 'cold': 'total_cold_resistance', 'lightning': 'total_lightning_resistance', 'chaos': 'total_chaos_resistance',
          'elemental': 'total_elemental_resistance', 'movement': 'increased_movement_speed', 'strength': 'total_strength', 'dexterity': 'total_dexterity', 'intelligence': 'total_intelligence', 'attributes': 'total_attributes'}
# 2. word: (the market's filter, its name on the item, does this base have it)
PRINTED = {**{word: (f, name, lambda b, key=key: (b.get('armour') or {}).get(key)) for word, f, name, key in (
               ('armour', 'ar', 'Armour', 'Armour'), ('evasion', 'ev', 'Evasion Rating', 'Evasion'), ('energy shield', 'es', 'Energy Shield', 'EnergyShield'), ('runic ward', 'ward', 'Runic Ward', 'Ward'), ('block', 'block', 'Block chance', 'BlockChance'))},
           **{word: (f, '', lambda b: (b.get('weapon') or {}).get('AttackRateBase')) for word, f in (('dps', 'dps'), ('physical dps', 'pdps'), ('elemental dps', 'edps'))},
           'spirit': ('spirit', 'Spirit', lambda b: b.get('spirit')), 'sockets': ('rune_sockets', '', lambda b: b.get('socketLimit'))}
# 3. short words for the lines that come up most. Any other line works in the game's own words
LINES = {'spirit': 'to Spirit', 'evasion': 'to Evasion Rating', 'energy shield': 'to maximum Energy Shield', 'armour': 'to Armour', 'runic ward': 'to maximum Runic Ward', 'rarity': 'increased Rarity of Items found'}
WORDS = tuple(dict.fromkeys([*TOTALS, *PRINTED, *LINES]))
KINDS = ('explicit', 'implicit', 'crafted', 'enchant', 'rune', 'fractured', 'desecrated')
WITHIN = ('fractured', 'desecrated')  # "explicit" finds these too, so they are only asked for when a line has no explicit id
UNIT = {'life': 25, 'mana': 30, 'fire': 8, 'cold': 8, 'lightning': 8, 'chaos': 7, 'elemental': 16, 'movement': 5, 'energy shield': 15, 'evasion': 60, 'armour': 60, 'runic ward': 15, 'block': 5, 'spirit': 10, 'rarity': 8, 'dps': 25, 'physical dps': 25, 'elemental dps': 25}  # about one tier of each
NAMES = {'life': 'Life', 'mana': 'Mana', 'movement': 'Movement Speed', 'energy shield': 'Energy Shield', 'evasion': 'Evasion', 'armour': 'Armour', 'runic ward': 'Runic Ward', 'block': 'Block', 'spirit': 'Spirit', 'rarity': 'Rarity', 'dps': 'DPS'}
PERCENT = ('fire', 'cold', 'lightning', 'chaos', 'elemental', 'movement', 'rarity', 'block')
SHORT = {'+# to maximum Life': 'life', '+# to maximum Mana': 'mana', '#% increased Movement Speed': 'movement', '+# to maximum Energy Shield': 'energy shield', '+# to Evasion Rating': 'evasion', '+# to Armour': 'armour', '+# to maximum Runic Ward': 'runic ward',
         '+# to Spirit': 'spirit', '#% increased Rarity of Items found': 'rarity'}  # a modifier: its word
FILE = os.path.join(core.DATA, 'market_lines.json')
SHAPE = 2  # one more whenever bare() changes, then the file is made again
_book = {}


# ---------- lines, whatever their numbers are ----------

@functools.lru_cache(maxsize=30000)
def bare(line):
    """A line without its numbers, signs and plurals: '+48 to Spirit', '# to Spirit' and 'to spirit' are the same line, 'an additional' and '2 additional' too."""
    words = re.sub(r'[+-]?\d+(?:\.\d+)?|[#%+]', ' ', line.replace(' (Local)', '').lower()).split()
    return ' '.join(w[:-1] if len(w) > 3 and w.endswith('s') else w for w in words if w not in ('a', 'an'))


def turned(line):
    """The same line said the other way around: to the market "15% reduced" of something is "-15% increased"."""
    return re.sub(r'\b(increased|reduced)\b', lambda m: 'reduced' if m[1].lower() == 'increased' else 'increased', line, flags=re.I)


def amount(it, line):
    """How much of that line an item has, all of its kinds together. "Adds 5 to 9" counts as 7, the way the market does it."""
    want, other, out = bare(line), bare(turned(line)), 0
    for x in character.lines_of(it or {}):
        if bare(x) not in (want, other): continue
        n = [float(k) for k in re.findall(r'-?\d+(?:\.\d+)?', x)]
        out += (sum(n) / len(n) if n else 1) * (1 if bare(x) == want else -1)
    return round(out, 2)


def said(line, n, *items):
    """That line as the game writes it, with n for its number. The words come from the first of the items that has it."""
    x = next((x for it in items for x in character.lines_of(it or {}) if bare(x) in (bare(line), bare(turned(line)))), line)
    return re.sub(r'\+?(?:# to #|#|\d+(?:\.\d+)?(?: to \d+(?:\.\d+)?)?)', f'{abs(n):g}', x, count=1)


# ---------- what an item has ----------

def points_of(it):
    """{Attribute: points} from every line of an item, "+7 to all Attributes" and "+9 to Strength and Dexterity" too."""
    out = collections.Counter()
    for x in character.lines_of(it or {}):
        m = re.fullmatch(r'\+(\d+) to (all Attributes|(?:(?:Strength|Dexterity|Intelligence)(?:, | and )?)+)', x)
        for a in totals.SHORT.values() if m else ():
            if m[2] == 'all Attributes' or a in m[2]: out[a] += int(m[1])
    return out


def sockets(it): return sum(s.get('type') == 'rune' for s in (it or {}).get('sockets') or [])


def value(it):
    """The numbers people compare, from one item, by the words of this file."""
    v = collections.Counter({k: 0 for k in UNIT})
    if not it: return v
    for text, n, _ in worth.pieces(it):
        if text in SHORT: v[SHORT[text]] += n
        for e in worth.resist_of(text): v[e.lower()] += n
    v['elemental'] = v['fire'] + v['cold'] + v['lightning']
    if totals.number_of(it, 'Spirit'): v['spirit'] = totals.number_of(it, 'Spirit')  # a sceptre has its own lines in it already
    v['block'] = totals.number_of(it, 'Block chance')
    v['dps'] = now.weapon_dps(it) or 0
    props = {character.clean(p.get('name')): [str(val[0]) for val in p['values']] for p in it.get('properties') or [] if p.get('values')}
    m = re.search(r'\d+(?:\.\d+)?', props['Attacks per Second'][0]) if props.get('Attacks per Second') else None
    rate = float(m[0]) if m else 0
    def dmg_dps(label):
        total_avg = sum((int(m[1]) + int(m[2])) / 2 for s in props.get(label, ()) if (m := re.fullmatch(r'(\d+)-(\d+)', s)))
        return round(total_avg * rate, 1) if rate else 0
    v['physical dps'] = dmg_dps('Physical Damage')
    v['elemental dps'] = dmg_dps('Elemental Damage')
    v['chaos dps'] = dmg_dps('Chaos Damage')
    return v


def has(it, word, category):
    """How much of a word an item has, counted in the place where() asks the market about."""
    if not it: return 0
    if word == 'sockets': return sockets(it)
    if word == 'attributes': return sum(points_of(it).values())
    if word.capitalize() in totals.SHORT.values(): return points_of(it)[word.capitalize()]
    if word in TOTALS or word.endswith('dps'): return value(it)[word]
    if word in PRINTED and printed_on(word, category): return totals.number_of(it, PRINTED[word][1])
    return amount(it, LINES.get(word, word))


# ---------- where the market has it ----------

def add(groups, ids):
    """The market's own list of lines, sorted by what they say: {bare line: dict(text, ids)}."""
    for g in groups:
        for e in g['entries']:
            if e['id'].split('.')[0] not in KINDS or e['text'].startswith('Bonded'): continue
            x = ids.setdefault(bare(e['text']), dict(text=e['text'].replace(' (Local)', ''), ids=[]))
            if e['id'] not in x['ids']: x['ids'].append(e['id'])
    return ids


def book():
    """Every line the market knows. Path of Building brings the list along, so looking something up costs no call."""
    if not _book: _book.update(core.read_json(FILE, {}))
    if (_book.get('pob'), _book.get('shape')) != (core.pob_version(), SHAPE):
        import build
        lua = build.Lua()
        _book.clear(); _book.update(pob=core.pob_version(), shape=SHAPE, asked=0, ids=add(lua.python(lua.file('TradeSiteStats.lua')), {}))
        core.write_json(FILE, _book)
    return _book['ids']


def lines_with(words):
    """The lines on gear that have those words in them."""
    return [text for text in tables.load()['mods'] if bare(words) in bare(text)]


def can_learn(): book(); return time.time() - _book['asked'] > 86400  # a patch can bring lines that Path of Building does not have yet


def learn(groups):
    """Put the list the market sends today on top."""
    book(); add(groups, _book['ids']); _book['asked'] = time.time()
    core.write_json(FILE, _book)


def gives(pattern):
    """The totals of the market that a line counts for: "+# to all Attributes" is Strength, Dexterity, Intelligence and Attributes."""
    out = {SHORT.get(pattern)} | {e.lower() for e in worth.resist_of(pattern)}
    if out & {'fire', 'cold', 'lightning'}: out.add('elemental')
    if pattern.startswith('+# to '): out |= {x for a in totals.SHORT.values() if a in pattern or pattern.endswith('all Attributes') for x in (a.lower(), 'attributes')}
    return out & set(TOTALS)


def possible(word, category):
    """Can that kind of item have a total or a line like that at all? The market takes the question for anything and is silent about what no item has, which looks
    like "nobody sells it". No jewel has flat Life. What takes runes is left alone, a rune can bring nearly everything, and so is a kind nobody knows the modifiers of."""
    here, mine, t = gear.in_category(category), gear.tags_in(category), tables.load()
    lines = [x for x, m in t['mods'].items() if any(mine & set(tier[3]) for tier in m['tiers'])]
    if not lines or any(b.get('socketLimit') for b in here): return True
    lines += [x for x, tags in t['later'].items() if mine & set(tags) or 'default' in tags] + [tables.pattern(x) for b in here for x in (b.get('implicit') or '').split('\n')]
    return any(word in gives(x) if word in TOTALS else bare(x) == bare(LINES[word]) for x in lines)


def printed_on(word, category): return any(PRINTED[word][2](b) for b in gear.in_category(category))


def elsewhere(line, category):
    """(ids this line has on that kind of item, ids it only has on others). Some lines have twins: "increased Attack Speed" of a weapon is not the one
    of gloves, and sorting only works by the one that is really there. Path of Building knows which modifier rolls where."""
    here, others, mine = set(), set(), gear.tags_in(category)
    for text, m in tables.load()['mods'].items():
        if bare(text) not in (bare(line), bare(turned(line))): continue
        for number, tags in (m.get('ids') or {}).items(): (here if mine & set(tags) else others if tags else set()).add(f'stat_{number}')
    return here, others if here else set()


def ids_of(line, category):
    """[(id, 1 or -1)] of a line in the game's words, the one to sort by first. -1: the market has it the other way around."""
    out = []
    for words, sign in dict.fromkeys([(line, 1), (turned(line), -1 if turned(line) != line else 1)]):
        ids = (book().get(bare(words)) or {}).get('ids') or []; here, others = elsewhere(words, category)
        for i in ids:
            kind, number = i.split('.', 1)
            if number in others or kind in WITHIN and f'explicit.{number}' in ids: continue
            out.append((KINDS.index(kind), number not in here, i, sign))
    return [(i, sign) for _, _, i, sign in sorted(out, key=lambda x: x[:2])]


def where(word, category, unique=False):
    """(place, how to ask for it) for that word on that kind of item. None when it cannot have such a thing. A unique can have any total."""
    if word in TOTALS: return ('total', f'pseudo.pseudo_{TOTALS[word]}') if unique or possible(word, category) else None
    if word in PRINTED and printed_on(word, category): return 'printed', PRINTED[word][0]
    if word in PRINTED and word not in LINES or word in LINES and not unique and not possible(word, category): return None
    ids = ids_of(LINES.get(word, word), category)
    return ('line', ids) if ids else None


def meaning(word, category):
    """The word itself when it is one of WORDS, otherwise the line it stands for, whole or in part ("cast speed"). None when there is no such line."""
    part, mine = bare(word), gear.tags_in(category)
    rolls = lambda m: any(mine & set(t[3]) for t in m['tiers'])
    if word in WORDS:  # Energy Shield on a jewel is "increased maximum Energy Shield", never a number of its own
        instead = [(len(text), text) for text, m in tables.load()['mods'].items() if rolls(m) and text.startswith('#% increased ') and re.sub(r'^(?:increased )(?:maximum )?| rating$', '', bare(text)) == part] if word in LINES and not where(word, category) else []
        return min(instead)[-1] if instead else word
    whole = book()[part]['text'] if part in book() else turned(book()[bare(turned(word))]['text']) if bare(turned(word)) in book() else None
    known = [m for text, m in tables.load()['mods'].items() if whole and bare(text) in (bare(whole), bare(turned(whole)))]
    if whole and (not known or any(map(rolls, known))): return whole
    words = re.compile(r'\b' + r'\b.*\b'.join(map(re.escape, part.split())) + r'\b')
    here = [(part not in bare(text), len(text), text) for text, m in tables.load()['mods'].items() if part and rolls(m) and (part in bare(text) or words.search(bare(text)))]
    if whole: return min(here)[-1] if here else whole  # "increased Physical Damage" is a line of weapons, on a jewel it says "increased Global Physical Damage"
    fit = here or [(0, len(text), text) for text in tables.load()['mods'] if part and part in bare(text)]
    if not fit and len(part.split()) > 2: fit = [(0, len(x['text']), x['text']) for k, x in book().items() if f' {part} ' in f' {k} ']  # a line of a unique: "level of all Flicker Strike skills"
    return min(fit)[-1] if fit else None  # what rolls on that kind of item, then the shortest


def close_to(word): return [book()[k]['text'] for k in difflib.get_close_matches(bare(word), book(), 3, .5)]
