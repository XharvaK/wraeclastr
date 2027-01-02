#!/usr/bin/env python3
"""A loot filter for this character: NeverSink's filter with a layer on top that knows the build, the level and the act.

  coach.py filter           writes it into the game's folder and says what is in it
  coach.py filter --dry     only says what would be in it
  coach.py filter --set own_gear no      what the player said, without opening a file. Also: strictness 0 to 6 or auto, only_mine yes or no,
                                         least "1 chaos", least_gear "5 chaos", hide "Belts", show "Sapphire Ring", name "...", asked no (wants none)
  coach.py filter --set hide Runes       every rune that brings less than "least". The word Essences does the same for those
  coach.py filter --set show "Normal Utility Belt"   only the white ones, small and without a sound, also when their class is hidden
  coach.py filter --set show "Unique Tablet"   every orange one of a class or a base, also when most of them bring less than "least_gear". "Rare Tablet" the yellow ones
  coach.py filter --set craft "Gold Ring"      a base the player crafts on: white and blue ones show with a soft sound, blue ones of tier 4 and 5 with the usual one
  coach.py filter --set show Uniques       every orange one, the cheap ones small: with a soft sound when one of that base can bring "least", without one it is a Chance Shard at a vendor
  coach.py filter --set show "Perfect Essence"   every one of them, whatever it brings, also when "hide Essences" is set. "Greater Essence" the same way
  coach.py filter --unset hide "Belts"   takes that back
  coach.py filter --get     downloads NeverSink's filter again (7 files, about 2 MB, from github.com/NeverSinkDev/NeverSink-Filter-for-PoE2)

NeverSink's part follows the game: soft in the acts, stricter in maps ("strictness" under [filter] in build.toml overrules that).
The colour says what a thing is, the brightness what it is worth by today's prices (tools/looks.py has the looks and the sounds). Green means
"this one is for you": better bases for the build, a gem level that can be used now, a rune that replaces an old one, a trial for ascension points.
With "least" under [filter] in build.toml, gear in maps only shows when somebody pays that much for it: uniques by poe.ninja, the rest by what
the market asks for the same thing right now ("coach.py resale"). "least_gear" is a higher bar for gear and uniques alone.

After bigger changes on the character the page says when a new filter would fit better. Nothing is written without a yes.
NeverSink's filter is under the MIT licence. The files are kept in data/filter and never changed.
"""
import argparse, collections, hashlib, math, os, re, shutil, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, core, gear, imports, looks, now, prices, resale, slots, tables, todo, totals, worth  # noqa: E402

STORE = os.path.join(core.DATA, 'filter')
PRICES = core.Mine('auto', 'prices_filter.json')  # the prices the filter was made with. The daily ones change without a new filter
VERSIONS = ('0-SOFT', '1-REGULAR', '2-SEMI-STRICT', '3-STRICT', '4-VERY-STRICT', '5-UBER-STRICT', '6-UBER-PLUS-STRICT')
SITE = 'https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main/'
STEP = 4    # levels the layer looks ahead, and how often it changes in the acts
SPAN = 65   # area level from which it is a map
BARE = 12   # up to that level half of the slots are empty, so a plain piece of the right kind is worth picking up

# The looks of the layer for the acts. Green means "yours"
TOP, GOOD, QUIET = looks.look('yours', 3), looks.look('yours', 2), looks.look('yours', 2, '')
FINE = [x for x in looks.look('yours', 1, icon=False) if not x.startswith('SetTextColor')]  # letters in the colour of its rarity
MINE, MINE_QUIET, TODO = GOOD, QUIET, looks.look('yours', 1)
ONLY = {'Normal': ('plain', 1), 'Rare': ('rare', 2), 'Unique': ('unique', 2)}  # before a base or a class under "show" in the profile: only the white, yellow or orange ones of it, and how they look
ORBS = 'Stackable Currency'  # under "show" in the profile: every orb
UNIQUES = 'Uniques'  # under "show" in the profile: every unique. Jan 2, 2027: a player turns them into Chance Shards, ten of them are an Orb of Chance
KINDS = {'Runes': 'Runes', 'Essences': 'Essences', 'Idols': 'Idols', 'Soul Cores': 'SoulCores', 'Lineage Supports': 'LineageSupportGems', 'Liquids': 'Delirium', 'Flux': 'Expedition', 'Omens': 'Ritual'}  # words for "hide" in the profile: every one of that kind that brings less than "least", by the prices of the day the filter is written. "Idols under 3 exalted" draws the line lower
LOUD, WELL = 40, 8  # what sells, by its price in Exalted
SELLS, SELLS_UNIQUE = ({LOUD: looks.look(f, 3), WELL: looks.look(f, 2, '')} for f in ('orb', 'unique'))

CLASSES = {'Body Armour': 'Body Armours', 'Helmet': 'Helmets', 'Gloves': 'Gloves', 'Boots': 'Boots', 'Focus': 'Foci', 'Quiver': 'Quivers', 'Staff': 'Staves', 'Quarterstaff': 'Quarterstaves'}
SHIELDS = {'Armour': 'Tower Shields', 'Armour/Evasion': 'Targes', 'Armour/Energy Shield': 'Crest Shields', 'Evasion': 'Bucklers'}
JEWELLERY = ('Amulets', 'Belts', 'Rings')
RINGS = {'Fire': 'Ruby Ring', 'Cold': 'Sapphire Ring', 'Lightning': 'Topaz Ring', 'Chaos': 'Amethyst Ring'}
HEADS = {'Armour': 'BaseArmour', 'Evasion': 'BaseEvasion', 'EnergyShield': 'BaseEnergyShield'}


def class_of(base):
    """What the filter calls a kind of item."""
    kind = gear.weapon_type(base) or base['type']
    return SHIELDS.get(base.get('subtype')) if kind == 'Shield' else CLASSES.get(kind, kind + 's')


def names(x): return ' '.join(f'"{n}"' for n in x)


def block(show, why, conditions, look=()):
    return '\n'.join([f"{'Show' if show else 'Hide'} # {why}"] + ['\t' + x for x in [*conditions, *look, *(() if show else ('DisableDropSound True',))]]) + '\n'


# ---------- NeverSink's files ----------

def file_of(k): return f"NeverSink's filter 2 - {VERSIONS[k]}.filter"


def get(say=print):
    """All strictnesses at once, so that a stricter one later needs no download."""
    os.makedirs(STORE, exist_ok=True)
    for k in range(len(VERSIONS)):
        r = urllib.request.Request(SITE + urllib.parse.quote(file_of(k)), headers={'User-Agent': 'wraeclastr/1.0'})
        for again in (3, 10, 0):  # seconds to wait before the next try
            try:
                with urllib.request.urlopen(r, timeout=60) as a: raw = a.read()
                break
            except OSError:
                if not again: raise
                time.sleep(again)
        if b'NeverSink' not in raw[:2000] or b'Show' not in raw: raise ValueError(f'{file_of(k)} is not a filter')
        dest = os.path.join(STORE, file_of(k)); tmp = core.temp_path(dest, '.new')
        with open(tmp, 'wb') as f: f.write(raw)
        core.replace(tmp, dest)
    say(f"NeverSink's filter {version_of(original(0))} is in data/filter.")


def original(k):
    try:
        with open(os.path.join(STORE, file_of(k)), encoding='utf-8-sig') as f: return f.read()
    except OSError: raise SystemExit(f"NeverSink's filter is not here yet. Get it with: {core.CMD} filter --get (7 files, about 2 MB, from GitHub)") from None


def version_of(text): return (re.search(r'VERSION:\s*(\S+)', text) or [0, '?'])[1]


def strictness(level, act):
    """0 (soft) to 6. In the acts everything may be useful, in maps less and less. The steps are a judgement."""
    want = str(core.profile()['filter']['strictness'])
    if want.isdigit(): return min(int(want), len(VERSIONS) - 1)
    return 0 if act < core.ENDGAME else 1 if level < 75 else 2 if level < 85 else 3


def known(text): return set(re.findall(r'"([^"\n]+)"', text))


def known_classes(text): return {x for line in re.findall(r'(?m)^\s*Class([^\n]*)', text) for x in re.findall(r'"([^"]+)"', line)}


def based(text): return {x for line in re.findall(r'(?m)^\s*BaseType([^\n]*)', text) for x in re.findall(r'"([^"]+)"', line)}


known_bases = based


def unique_bases(book):
    """What a unique with a price can drop on, by the names the game itself has. NeverSink's filter does not know the newest ones, and what no block
    names ends as "unknown" there, with the sound of something great."""
    there = gear.bases(); return {base for _, base, _, _ in book['uniques'] if base in there and not prices.FORGED.match(base)}


def rated(text):
    """(names the filter gives a sound already, bases of uniques it rates). Those keep the look NeverSink gave them."""
    loud, tiered = set(), set()
    said = lambda key, p: {x for line in re.findall(rf'(?m)^\s*{key} ([^\n]*)', p) for x in re.findall(r'"([^"]+)"', line)}
    for p in re.split(r'(?m)^(?=(?:Show|Hide)\b|#\s*\[+\d{4}\]+)', text):
        if re.search(r'(?m)^\s*Rarity Unique\s*$', p): tiered |= said('BaseType', p)
        if p.startswith('Show') and 'PlayAlertSound' in p and not re.search(r'(?m)^\s*(StackSize|ItemLevel|Quality|Sockets|UnidentifiedItemTier|Rarity (?!.*(?:Unique|Normal)))', p): loud |= said('BaseType', p) | said('Class', p)
    return loud, tiered


def crumbs(hide, book):
    """The names that "Idols under 3 exalted" and the like mean with the prices of this book. A stack of them that brings "least" shows all the same."""
    worth = {'ex': 1, 'exalted': 1, 'chaos': (book['stack'].get('Chaos Orb') or [0])[0], 'divine': book['divine']}; out = set()
    for x in hide:
        m = re.fullmatch(rf"({'|'.join(KINDS)}) under ([\d.]+) *(ex|exalted|chaos|divine)s?", x, re.I)
        if m: kind = next(v for k, v in KINDS.items() if k.lower() == m[1].lower()); out |= {k for k, v in book['stack'].items() if v[2] == kind and v[0] < float(m[2]) * worth[m[3].lower()]}
    return out


def orbs_hidden(text):
    """The currency that NeverSink's filter hides, when the profile wants to see every orb."""
    if ORBS not in core.profile()['filter']['show']: return set()
    return {x for show, head, conditions, _ in blocks_of(text) if not show and '$type->currency' in head for x in based('\n'.join(conditions))} - set(core.profile()['filter']['hide'])


def rated_bases(text):
    """({base: item levels from which it is worth something plain}, bases that are something special) as NeverSink's filter rates them, by prices."""
    plain, odd = collections.defaultdict(set), set()
    for p in re.split(r'(?m)^(?=#?(?:Show|Hide)\b|# \[\[)', text):
        if not p.startswith('Show'): continue
        head, level = p.split('\n')[0], re.search(r'(?m)^\s*ItemLevel >= (\d+)', p)
        if 'normalcraft->economy' in head or '$type->chancing' in head:
            for b in based(p): plain[b].add(int(level[1]) if level else 0)
        elif '$tier->commonexoticbases' in head:  # these are only special when their level is high
            for b in based(p) if level else (): plain[b].add(int(level[1]))
        elif '$type->exoticbases' in head: odd |= based(p)
    return {b: sorted(x) for b, x in sorted(plain.items())}, sorted(odd)


def seldom(text):
    """The conditions of white pieces with a socket or a quality hardly any has, on the bases NeverSink's filter rates highest. A question about a whole
    group does not find them: on Jan 2, 2027 a white Ancestral Tiara of item level 82 with two sockets asked 50 Divine, and stayed hidden, because thousands of
    other helmets with two sockets ask next to nothing."""
    return [[c for c in conditions if not c.startswith(('Rarity', 'ItemLevel'))] for _, head, conditions, _ in blocks_of(text) if re.search(r'\$tier->over(sockt1|qual1q1)', head)]


def special_bases(text=None):
    """Drops of a special kind. Armour and weapons do not sell for being odd."""
    if text is None: n = needs(); text = original(strictness(n['level'], n['act']))
    fights = {b['name'] for b in gear.bases().values() if class_of(b) in (*resale.ARMOUR, *resale.WEAPONS, *resale.CASTING)}
    return [b for b in rated_bases(text)[1] if b not in fights]


def plain_bases():
    """The plain bases NeverSink's filter calls worth something for this character, for resale.py to ask the market about."""
    n = needs(); text = original(strictness(n['level'], n['act'])); there = known(text)
    return {b: x for b, x in rated_bases(text)[0].items() if b in there}


# ---------- what the character looks for ----------

def jewel():
    """The jewel whose lines do most for the build, None when the engine has not said yet."""
    best = [(sum(x[0] for x in worth.best_lines(b, 65)[:3]), n) for n, b in gear.bases().items() if n in ('Ruby', 'Emerald', 'Sapphire')]
    return max(best)[1] if best and max(best)[0] > 0 else None


def needs(s=None):
    """What this character looks for right now, from the last import."""
    s, c = s or now.build(), character.load(imports.newest())
    level, act = c.get('level') or 1, s['act']
    top = min(-(-(level + 1) // STEP) * STEP, 100); far = dict.fromkeys(('Str', 'Dex', 'Int'), 999)  # Attributes come with the class: the kind of armour and weapon says them already
    usable = totals.gem_wants(c)[1]
    mine = {k: [int(g['level']) for g in s['skills'] if g['kind'] == kind and str(g['level']).isdigit() and not g['corrupted']] for k, kind in (('Skill', 'attack'), ('Spirit', 'buff'))}
    polish, runes = [], set()
    if act >= core.ENDGAME:
        unfinished = lambda test: any(test(g) and g['quality'] < 20 and not g['corrupted'] for g in s['gear'])
        if any(g['quality'] < 20 and g['kind'] != 'item' and not g['corrupted'] for g in s['skills']): polish.append("Gemcutter's Prism")
        if unfinished(lambda g: g['weapon'] and g['hits'] and g['weapon'] not in gear.CASTING): polish.append("Blacksmith's Whetstone")
        if unfinished(lambda g: g['slot'] in ('BodyArmour', 'Helm', 'Gloves', 'Boots')): polish.append("Armourer's Scrap")
        if unfinished(lambda g: g['slot'] == 'Flask' and 'Flask' in g['base']): polish.append("Glassblower's Bauble")
    for j in todo.rune_steps(s['gear'], level):
        old, better = j['test'][2].split('|'); runes.add(better.strip())
    flasks = []
    for g in s['gear']:
        kind = next((k for k in tables.load()['flasks'] if f'{k} Flask' in (g['base'] or '')), None)
        if not kind: continue
        rows = tables.load()['flasks'][kind]; row, best = next((r for r in rows if r[1] in g['base']), None), max((r for r in rows if r[0] <= level), key=lambda r: r[2])
        if row and best[2] > row[2]: flasks.append(best[1])
    # Armour of the right kind, and how strong a base has to be: close to the best one of that level, and one that is still worth a look
    kinds, armour = gear.kinds(), {}
    for word, (slot, kind, _) in gear.SLOTS.items():
        best = gear.best_base(kind, top, far, kinds) if kind in ('Body Armour', 'Helmet', 'Gloves', 'Boots') and kinds else None
        if best: armour[word] = CLASSES[kind], {h: best['armour'].get(k, 0) for k, h in HEADS.items()}
    worn = {x['inventoryId']: gear.base_of(x) for x in c.get('equipment') or []}
    build = core.profile()['build']; named = [w for w in build['weapon'] if w in gear.WEAPONS]
    held = [w for x in ('Weapon', 'Weapon2', 'Offhand', 'Offhand2') if (w := gear.weapon_type(worn.get(x)))]
    # Something that only lies in the second weapon set, like the trap of a new Shadow, is not what the build fights with
    types = list(dict.fromkeys([w for w in held if w in named or w in build['offhand']] or held or named))
    weapons = {}
    for t in types:
        fit = [b for b in gear.bases().values() if gear.weapon_type(b) == t and not b['hidden'] and not gear.SPECIAL.search(b['name']) and b['level'] <= top]
        if not fit: continue
        hits, best = t not in gear.CASTING, max(map(gear.dps, fit)); mine_now = next((gear.dps(b) for b in worn.values() if gear.weapon_type(b) == t), 0)
        weapons[t] = class_of(fit[0]), [b['name'] for b in fit if hits and gear.dps(b) >= .88 * best], [b['name'] for b in fit if hits and gear.dps(b) > 1.03 * mine_now and gear.dps(b) >= .88 * best]
    hands = list(dict.fromkeys(class_of(b) for x in ('Offhand', 'Offhand2') if (b := worn.get(x)) and not gear.weapon_type(b) and class_of(b)))
    res = s['later'] or s['resistances']
    ascend_muted = any(x.lower() in ('ascend', 'ascend again', 'your first ascension') for x in now.muted(now.load_plan()[0]))
    return dict(level=level, act=act, top=top, usable=usable, gems=mine, polish=polish, runes=sorted(runes), flasks=flasks, points=totals.ascension_points(c), ascend_muted=ascend_muted, armour=armour, weapons=weapons, hands=hands, jewel=jewel() if act >= core.ENDGAME else None,
                rings=[RINGS[r['element']] for r in res if r['under'] >= 5 and r['element'] in RINGS and (act >= core.ENDGAME or r['element'] != 'Chaos')], loud={r['slot'] for r in s['swaps'] if r['gain'] is not None and r['gain'] >= slots.CLEAR and not r['new']})


def made_with():
    """The prices the installed filter was made with, today's when there are none for this league. All of a filter counts with one and the same list:
    yesterday's prices against today's Chaos Orb would say that a Chaos Orb brings less than itself."""
    d = core.read_json(PRICES, None)
    return d if d and d.get('league') == prices.league() else prices.load()


def money(known_, loud, tiered, d=None):
    """What sells well, by the saved prices: {'stack': {step: names}, 'unique': {step: bases}, 'gem': {kind: levels}}.

    Only names NeverSink's filter knows, because the game refuses a filter with a wrong one, and nothing it already gives a sound.
    A unique counts by the cheapest one its base can be, because an unidentified one shows only the base."""
    out = dict(stack=collections.defaultdict(list), unique=collections.defaultdict(list), gem=collections.defaultdict(list))
    d = d or made_with()
    if prices.solo() or d.get('league') != prices.league(): return out
    for name, (ex, volume, _) in d['stack'].items():
        gem = re.fullmatch(r'Uncut (\w+) Gem \(Level (\d+)\)', name)
        if gem and ex >= LOUD / 2 and volume >= 5 and int(gem[2]) < 19: out['gem'][gem[1]].append(int(gem[2]))
        step = next((s for s in (LOUD, WELL) if ex >= s), None)
        if not gem and step and volume >= .5 and name in known_ and name not in loud: out['stack'][step].append(name)
    plain = collections.defaultdict(list)
    for name, base, ex, _ in d['uniques']: plain[base].append(ex)
    for base, all_ in plain.items():
        step = next((s for s in (LOUD, WELL) if min(all_) >= s), None)
        if step and base in known_ and base not in loud: out['unique'][step].append(base)
        elif base in known_ and base not in tiered and base not in loud: out['unique'][0].append(base)  # NeverSink has no place for it and would call it unknown
    return out


# ---------- the layer ----------

def only(add, rarity, names_known, classes):
    """The blocks for "Normal Utility Belt", "Rare Tablet" and the like under "show" in the profile."""
    x = sorted(x.partition(' ')[2] for x in core.profile()['filter']['show'] if x.startswith(rarity + ' '))
    for word, these in (('Class', [k for k in x if k in classes and k in names_known]), ('BaseType', [k for k in x if k not in classes and k in names_known])):
        if these: add(True, 'only these of their kind, because the build profile says so', [f'Rarity {rarity}', f'{word} == {names(these)}'], looks.look(*ONLY[rarity]))


def layer(n, sells, names_known, classes_known=None):
    """The blocks for this character, in the order the game reads them."""
    out, maps, mine = [], n['act'] >= core.ENDGAME, core.profile()['filter']
    if classes_known is None: classes_known = set(resale.CLASSES) | {'Charms', 'Life Flasks', 'Mana Flasks', 'Jewels', 'Waystones', 'Stackable Currency', *CLASSES.values(), *SHIELDS.values()}
    add = lambda *a, **k: out.append(block(*a, **k))
    real = lambda x: sorted(b for b in x if b in names_known)  # a wrong name makes the game refuse the whole filter
    def bases(show, why, conditions, x, look):
        if real(x): add(show, why, [*conditions, f'BaseType == {names(real(x))}'], look)
    bases(True, 'always shown, because the build profile says so', [], [x for x in mine['show'] if x not in (ORBS, UNIQUES)], TODO)
    for r in ('Normal', 'Rare'): only(add, r, names_known, classes_known)
    bases(True, 'yours to craft on', ['Corrupted False', 'Mirrored False', 'Rarity Normal Magic'], mine['craft'], TODO)
    hide_classes = [k for k in mine['hide'] if k in classes_known and k in names_known]
    hide_bases = [k for k in mine['hide'] if k not in classes_known and k in names_known]
    if hide_classes: add(False, 'never shown, because the build profile says so', ['Rarity Normal Magic Rare', f'Class == {names(hide_classes)}'])
    if hide_bases: bases(False, 'never shown, because the build profile says so', ['Rarity Normal Magic Rare'], hide_bases, ())
    for step in (LOUD, WELL): bases(True, f'uniques that sell for {step} Exalted or more', ['Rarity Unique'], sells['unique'][step], SELLS_UNIQUE[step])
    only(add, 'Unique', names_known, classes_known)
    bases(True, 'uniques that bring little', ['Rarity Unique'], sells['unique'].get(0, []), looks.look('unique', 1))
    for kind, levels in sorted(sells['gem'].items()):
        for k in sorted(levels): add(True, 'an uncut gem that sells very well', [f'GemLevel {k}', f'BaseType "Uncut {kind} Gem"'], looks.look('socket', 3))
    rare, clean = 'Rarity Rare', 'Corrupted False'
    strong = [x for _, good, _ in n['weapons'].values() for x in good]
    if maps: bases(True, 'the best bases for this build with strong unidentified modifiers', ['UnidentifiedItemTier >= 3', rare], strong, TOP)
    own = (gear.kinds() or '').split('/'); foreign = [f'Base{k} 0' for k in ('Armour', 'Evasion', 'EnergyShield') if k not in [x.replace(' ', '') for x in own]] if own != [''] else []
    for word, (kind, least) in n['armour'].items():
        # Pieces of the right kind only: what the build does not use has to be 0
        at = lambda share: [f'Class == "{kind}"'] + [f'{h} >= {int(share * v)}' if v else f'{h} 0' for h, v in least.items()]
        if maps: add(True, f'{word}: the best bases with strong unidentified modifiers', ['UnidentifiedItemTier >= 3', rare, *at(.88)], TOP)
        add(True, f'{word}: a good base' + (', and an upgrade helps now' if word in n['loud'] else ''), [rare, clean, *at(.88 if maps else .7)], GOOD if word in n['loud'] else QUIET)
        add(True, f'{word}: a weaker base', [rare, *at(.72 if maps else .45)], FINE)
        if not maps: add(True, f'{word}: a good base with fewer modifiers', ['Rarity Magic', *at(.8)], FINE)
        if not maps and mine['only_mine'] and foreign:  # the rest gets hidden below, so what is left of the right kinds has to be named
            add(True, f'{word}: any rare one of the right kinds', [rare, f'Class == "{kind}"', *foreign], FINE)
            if n['top'] <= BARE: add(True, f'{word}: anything of the right kinds, for an empty slot', ['Rarity Normal Magic', f'Class == "{kind}"', *foreign], FINE)
    for t, (kind, good, better) in n['weapons'].items():
        bases(True, f'{t}: a good base', [rare, clean], good, GOOD if 'weapon' in n['loud'] else QUIET)
        if not maps: bases(True, f'{t}: hits harder than the one in use, even plain', ['Rarity Normal Magic'], better, TODO)
        if not maps and mine['only_mine'] and kind in names_known: add(True, f'{t}: any magic one', ['Rarity Magic', f'Class == "{kind}"'], FINE)
        if kind in names_known: add(True, f'{t}: any rare one', [rare, f'Class == "{kind}"'] + ([f"ItemLevel >= {n['top'] - 12}"] if maps else []), (GOOD if 'weapon' in n['loud'] and t in gear.CASTING and not maps else FINE))
    hands = [h for h in n['hands'] if h in names_known]
    if hands: add(True, 'the kind of offhand this build uses', [rare, clean, f'Class == {names(hands)}'], QUIET if 'offhand' in n['loud'] else FINE)
    bases(True, 'rings for the resistance that is short', [rare if maps else 'Rarity Magic Rare', clean], n['rings'], GOOD if maps else TODO)
    if not maps: add(True, 'rare jewellery and belts', [rare, f'Class == {names(JEWELLERY)}'], QUIET)
    if n['jewel']: bases(True, 'the jewel whose modifiers do most for this build', [rare], [n['jewel']], QUIET)
    bases(True, 'a bigger flask than the one in use', ['Rarity Normal Magic'], n['flasks'], TODO)
    # The levels are from wiki pages last edited before 1.0, so a trial shows a little too often rather than not at all
    if n['points'] < 8 and not n.get('ascend_muted'):
        points = n['points']
        add(True, 'a trial that gives ascension points', [f'ItemLevel >= {next(t[1] for t in todo.TRIALS if t[0] > points)}', 'BaseType == "Djinn Barya"'], MINE)
        add(True, 'a trial that gives ascension points', [f'ItemLevel >= {38 if points < 4 and not maps else 60 if points < 4 else 75}', 'BaseType == "Inscribed Ultimatum"'], MINE)
    for kind, levels in n['gems'].items():
        if not levels or not n['usable']: continue
        low = min(levels)
        if low < n['usable']: add(True, f"{kind.lower()} gem level that can be used now", [f"GemLevel {n['usable']}", f'BaseType "Uncut {kind} Gem"'], MINE)
        add(True, 'a better gem level than one in use, or one for later', [f'GemLevel > {low}', 'GemLevel <= 18', f'BaseType "Uncut {kind} Gem"'], MINE_QUIET)
        if maps: add(False, 'gem levels that are outgrown', [f'GemLevel <= {low}', f'BaseType "Uncut {kind} Gem"', f'AreaLevel >= {SPAN}'])
    bases(True, 'finishes a quality on the to-do list', [], n['polish'], TODO)
    bases(True, 'replaces an old rune', [], n['runes'], MINE_QUIET)
    for step in (LOUD, WELL): bases(True, f'sells for {step} Exalted or more', [], sells['stack'][step], SELLS[step])
    bases(True, 'every orb shows, because the build profile says so', [], n['orbs'], looks.look('orb', 0))
    if mine['only_mine']:
        others = [k for k in {*CLASSES.values(), *SHIELDS.values(), *(k + 's' for k in gear.WEAPONS if k not in CLASSES)} if k in names_known]
        add(True, 'what the game itself says to show', ['AlwaysShow True', 'Rarity Normal Magic Rare', f'Class == {names(sorted(others))}'], ['SetFontSize 40', 'PlayEffect Cyan', 'MinimapIcon 1 Cyan Triangle'])
        if maps: add(False, 'rare gear for other classes', ['UnidentifiedItemTier <= 3', rare, f'Class == {names(sorted(others))}', f'AreaLevel >= {SPAN}'])
        else: add(False, 'gear for other classes, and what is too weak by now', ['Rarity Normal Magic Rare', f'Class == {names(sorted(others))}', f'AreaLevel < {SPAN}'])
    return '\n'.join(out)


# ---------- maps, when only what sells may show ----------

def blocks_of(text):
    """[(show, head, conditions, looks)] of a filter, in its order."""
    out = []
    for line in text.split('\n'):
        x = line.split('#')[0].strip() if not re.match(r'\s*(Show|Hide)\b', line) else line.strip()
        if re.match(r'(Show|Hide)\b', x): out.append((x.startswith('Show'), x, [], []))
        elif x and out: out[-1][3 if re.match(r'(Set|Play|Custom|Minimap|DisableDrop|Continue)', x) else 2].append(x)
    return out


NONE = dict(Quality=0, Sockets=0, StackSize=1, UnidentifiedItemTier=0, ItemLevel=80, AreaLevel=79, BaseArmour=0, BaseEvasion=0, BaseEnergyShield=0, Rarity='Normal', Identified=False)
RARITY = ['Normal', 'Magic', 'Rare', 'Unique']


def fits(line, item):
    """Is one condition true for an item? {'BaseType': ..., 'Class': ..., 'Rarity': ...}. What is not said is what an ordinary drop has."""
    key, op, rest = re.match(r'(\w+)\s*(>=|<=|==|=|<|>|!)?\s*(.*)', line).groups(); mine = item.get(key, NONE.get(key))
    if rest in ('True', 'False'): return bool(mine) == (rest == 'True')
    said = re.findall(r'"([^"]*)"|(\S+)', rest); said = [a or b for a, b in said]
    if key in ('BaseType', 'Class'): return mine is not None and (mine in said if op == '==' else any(x in mine for x in said))
    if key == 'Rarity': return mine in said if op in (None, '=', '==') else fits(f'N {op} {RARITY.index(said[0])}', {'N': RARITY.index(mine)})
    if key == 'HasExplicitMod' or mine is None: return False
    n = float(said[0]); return {'>=': mine >= n, '<=': mine <= n, '<': mine < n, '>': mine > n}.get(op, mine == n)


def first(blocks, **item):
    """The block that decides about an item, None when there is none. Decorators only add to a look, so they are passed over."""
    return next((b for b in blocks if 'Continue' not in b[3] and all(fits(x, item) for x in b[2])), None)


ORB = {'Runes': 'socket', 'SoulCores': 'socket', 'Idols': 'socket', 'LineageSupportGems': 'socket', 'Fragments': 'map'}  # the lists of poe.ninja, the rest is something to use up


def step_of(ex, line, divine): return 4 if ex >= divine else 3 if ex >= 5 * line else 2 if ex >= .97 * line else 1 if ex >= .05 * line else 0


def unique_steps(book, line, sure=False):
    """{base: step or None} for every base of a unique with a price. A unique on the ground only shows its base, so it counts what one of that base
    brings on average, and the ones that are often for sale are the ones that drop often. None: not worth a click. sure: four out of five have to bring that much, so that hardly any is
    a disappointment. A gamble shows as well, where one of them is worth a Divine Orb or more and the average is still a tenth of that. It shines bright only
    when the average is a Divine Orb itself."""
    by, out = collections.defaultdict(list), {}
    for _, base, ex, count in book['uniques']: by[base].append((ex, max(count, 1)))
    for base, x in by.items():
        mean = sum(e * n for e, n in x) / sum(n for _, n in x)
        if sure:
            good = sum(n for e, n in x if e >= .97 * line) >= .8 * sum(n for _, n in x)
            out[base] = (max(step_of(mean, line, book['divine']), 2) if good else 3) if good or mean >= max(book['divine'], line) else None
            if out[base] is None and book['divine'] and max(e for e, _ in x) >= max(book['divine'], line) and mean >= book['divine'] / 10: out[base] = 2
            continue
        out[base] = max(step_of(mean, line, book['divine']), 2) if mean >= .97 * line else None
        if out[base] == 4 and min(e for e, _ in x) < line: out[base] = 3  # mostly junk with a jackpot in it
        elif out[base] is None and max(e for e, _ in x) >= max(book['divine'], 5 * line): out[base] = 3 if max(e for e, _ in x) >= book['divine'] else 2
    return out


def ground(n, names_known, text, book=None):
    """The blocks for maps when "least" is set: everything with a price by its price, gear only when it sells."""
    out, mine, look = [], core.profile()['filter'], looks.look
    book = book or made_with(); line, said = resale.least(book); high, asks = resale.least(book, gear=True); sure = bool(mine['least_gear']); bar = resale.Bar(high, sure=sure); d = bar.everything(); maps = f'AreaLevel >= {SPAN}'
    if book.get('league') != prices.league(): book = dict(stack={}, uniques=[], divine=0)
    wished = [k for k in book['stack'] if k.startswith(tuple(f'{x} of ' for x in mine['show']))]; mine = dict(mine, show=[*mine['show'], *wished])  # "Perfect Essence" means every one of them
    kinds = {KINDS[k] for k in KINDS if k in mine['hide']}; mine = dict(mine, hide=[*mine['hide'], *(k for k, v in book['stack'].items() if v[2] in kinds and k not in mine['show'])])
    small = crumbs(mine['hide'], book) - set(mine['show'])
    add = lambda *x: out.append(block(*x))
    real = lambda x: sorted(b for b in x if b in names_known)
    def bases(show, why, conditions, x, lines=()):
        if real(x): add(show, why, [*conditions, f'BaseType == {names(real(x))}'], lines)
    classes = [k for k in (*resale.CLASSES, 'Charms', 'Life Flasks', 'Mana Flasks', 'Jewels') if k in names_known]
    all_classes = set(classes) | known_classes(text) | {'Waystones'}
    hide_classes = [k for k in mine['hide'] if k in all_classes and k in names_known]
    hide_bases = [k for k in mine['hide'] if k not in all_classes and k in names_known]
    gear_names = {b['name'] for b in gear.bases().values()}
    hide_gear_bases, hide_other_bases = [x for x in hide_bases if x in gear_names], [x for x in hide_bases if x not in gear_names]
    top = lambda kinds: [b['name'] for b in gear.bases().values() if (b.get('level') or 0) >= resale.HIGH and class_of(b) in kinds]  # the best bases
    bases(True, 'always shown, because the build profile says so', [], [x for x in mine['show'] if x not in book['stack'] and x not in (ORBS, UNIQUES)], look('yours', 1))
    for r in ('Normal', 'Rare'): only(add, r, names_known, all_classes)
    # uniques
    steps = unique_steps(book, high, sure)
    if not sure: add(True, 'a unique with something no price list knows', ['Rarity Unique', 'HasVaalUniqueMod True'], look('unique', 2)); add(True, 'a unique with something no price list knows', ['Rarity Unique', 'TwiceCorrupted True'], look('unique', 2))
    for s in (4, 3, 2): bases(True, f'uniques, step {s}', ['Rarity Unique'], [b for b, x in steps.items() if x == s], look('unique', s))
    only(add, 'Unique', names_known, all_classes)
    little = [b for b, x in steps.items() if x is None]
    if UNIQUES in mine['show']:
        little += [x for show, head, conditions, _ in blocks_of(text) if not show and 'uniques' in head for x in based('\n'.join(conditions)) if x not in steps]
        some = {base for _, base, ex, _ in book['uniques'] if ex >= .97 * line}  # one of that base brings as much as an orb that is worth picking up
        bases(True, f'uniques under {asks}, but one of that base can bring {said}', [maps, 'Rarity Unique'], [b for b in little if b in some], look('unique', 1, 'coin', volume=looks.SOFT))
        bases(True, f'uniques that bring less than {said}, a Chance Shard each', [maps, 'Rarity Unique'], [b for b in little if b not in some], look('unique', 1))
    else: bases(False, f'uniques that bring less than {asks}', [maps, 'Rarity Unique'], little)
    if hide_classes: add(False, 'never shown, because the build profile says so', ['Rarity Normal Magic Rare', f'Class == {names(hide_classes)}'])
    if hide_gear_bases: bases(False, 'never shown, because the build profile says so', ['Rarity Normal Magic Rare'], hide_gear_bases)
    # for this character: only what is strong enough to be better than bought gear. Nothing when all of it is bought (compose empties these)
    strong = [x for _, good, _ in n['weapons'].values() for x in good]
    bases(True, 'yours: the best bases with the strongest modifiers', ['UnidentifiedItemTier >= 4', 'Rarity Rare'], strong, look('yours', 3))
    for word, (kind, best) in n['armour'].items():
        add(True, f'yours: {word}, the best bases with the strongest modifiers', ['UnidentifiedItemTier >= 4', 'Rarity Rare', f'Class == "{kind}"', *(f'{h} >= {int(.88 * v)}' if v else f'{h} 0' for h, v in best.items())], look('yours', 3))
    # not identified, the way it drops: how good it has to be, group by group. With a bar of its own only exactly what the market was asked about shows
    high_enough = [f'ItemLevel >= {resale.FROM}'] if sure else []
    for t in (5, 4, 3, 2):
        for g, low in d['rare'].items():
            if not low or low > t: continue
            why, what = f'{g.lower()} of tier {t} that sells', [f'UnidentifiedItemTier >= {t}', 'Rarity Rare', *high_enough]
            if g in resale.ON_BEST: bases(True, why, what, top(resale.GROUPS[g][1]), look('rare', 3 if t == 5 else 2))
            elif ks := [k for k in resale.GROUPS[g][1] if k in classes]: add(True, why, [*what, f'Class == {names(ks)}'], look('rare', 3 if t == 5 else 2))
    for g, low in d['magic'].items():
        if not low: continue
        why, what = f'magic {g.lower()} that sell', [f'UnidentifiedItemTier >= {low}', 'Rarity Magic', *high_enough]
        if g in resale.ON_BEST: bases(True, why, what, top(resale.GROUPS[g][1]), look('plain', 2))
        elif ks := [k for k in resale.GROUPS[g][1] if k in classes]: add(True, why, [*what, f'Class == {names(ks)}'], look('plain', 2))
    for b in resale.JEWELS:
        kinds = [r.capitalize() for r in ('magic', 'rare') if d['jewels'].get((b, r))]
        if kinds: bases(True, 'jewels that sell', [f"Rarity {' '.join(kinds)}"], [b], look('rare', 2))
    # plain ones to craft on: a socket or quality more than usual, and what NeverSink's filter rates by its price
    for x in seldom(text):
        for l, s in ((82, 3), (resale.FROM, 2)): add(True, 'seldom: a socket or quality hardly any has, on a base crafters look for', [*x, 'Mirrored False', 'Rarity Normal', f'ItemLevel >= {l}'], look('plain', s))
    whole = ['Corrupted False', 'Mirrored False']; kinds_of = (('Normal', 'plain'),) if sure else (('Rare', 'rare'), ('Normal Magic', 'plain'))
    for k, (_, holes, kinds) in resale.SOCKETS.items():
        if d['sockets'][k] is False: continue
        for r, f in kinds_of: bases(True, 'a socket more than usual on the best bases', [*whole, f'Sockets >= {holes}', f'Rarity {r}'], top(kinds), look(f, 2))
    for k, q in d['quality'].items():
        if q is None and any(f'kind={resale.QUALITY[k]}|' in x and '|quality=' in x for x in bar.open): q = 21
        for r, f in kinds_of if q else (): bases(True, 'more quality than usual on the best bases', [*whole, f'Quality >= {q}', f'Rarity {r}'], top(resale.GROUPS[k][1]), look(f, 2))
    wanted, odd = rated_bases(text)[0], {b: ['Normal', 'Magic', 'Rare'] for b in special_bases(text)}
    if sure: odd = bar.special([b for b in odd if b in names_known])
    by = collections.defaultdict(list)
    for b, l in bar.plain({b: x for b, x in wanted.items() if b in names_known}).items():
        if l is not None: by[l].append(b)
    for l, x in sorted(by.items(), reverse=True): bases(True, 'plain bases people craft on', [*whole, *([f'ItemLevel >= {l}'] if l else []), 'Rarity Normal'], x, look('plain', 2))
    bases(True, 'drops of a special kind', ['Rarity Rare'], [b for b, r in odd.items() if 'Rare' in r], look('rare', 2)); bases(True, 'drops of a special kind', ['Rarity Normal Magic'], [b for b, r in odd.items() if 'Magic' in r], look('plain', 2)); bases(True, 'drops of a special kind', ['Rarity Normal'], [b for b, r in odd.items() if 'Normal' in r and 'Magic' not in r], look('plain', 2))
    bases(True, 'yours to craft on, with strong lines already', [*whole, 'UnidentifiedItemTier >= 4', 'Rarity Magic'], mine['craft'], look('plain', 2))
    bases(True, 'yours to craft on', [*whole, 'Rarity Normal Magic'], mine['craft'], look('plain', 1, 'coin', volume=looks.SOFT))
    # what this character looks for
    add(True, 'what the game itself says to show', ['AlwaysShow True', 'Rarity Normal Magic Rare', f'Class == {names(classes)}'], look('plain', 1))
    if n['points'] < 8 and not n.get('ascend_muted'):
        for b, l in (('Djinn Barya', next(t[1] for t in todo.TRIALS if t[0] > n['points'])), ('Inscribed Ultimatum', 60 if n['points'] < 4 else 75)): bases(True, 'yours: a trial that gives ascension points', [f'ItemLevel >= {l}'], [b], look('yours', 2))
    bases(True, 'a bigger flask than the one in use', ['Rarity Normal Magic'], n['flasks'], look('yours', 1))
    bases(True, 'yours: replaces an old rune', [], n['runes'], look('yours', 2)); bases(True, 'yours: finishes a quality', [], n['polish'], look('yours', 1))
    # gems by their price, and by what can be used
    for name, (ex, volume, _) in sorted(book['stack'].items(), key=lambda x: -x[1][0]):
        g = re.fullmatch(r'Uncut (\w+) Gem \(Level (\d+)\)', name)
        if g and (s := step_of(ex, line, book['divine'])) > 1:
            if volume < .5: s = min(s, 2)
            add(True, 'an uncut gem that sells', [f'GemLevel {g[2]}', f'BaseType "Uncut {g[1]} Gem"'], look('socket', s))
    for kind, levels in n['gems'].items():
        if not levels or not n['usable']: continue
        low = max(min(levels), n['usable'] - 2)  # what is far behind takes the best gem at once
        if low < n['usable']: add(True, f'yours: a {kind.lower()} gem level that can be used now', [f"GemLevel {n['usable']}", f'BaseType "Uncut {kind} Gem"'], look('yours', 2))
        if low + 1 < n['usable']: add(True, 'yours: a better gem level than one in use', [f'GemLevel > {low}', f"GemLevel < {n['usable']}", f'BaseType "Uncut {kind} Gem"'], look('yours', 1))
        add(False, 'gem levels that are outgrown', [f'GemLevel <= {low}', f'BaseType "Uncut {kind} Gem"', maps])
    # everything that stacks, by its price. What NeverSink hides stays hidden, unless it sells
    there = blocks_of(text); piles = {x for b in there if any(c.startswith('StackSize') for c in b[2]) for x in based('\n'.join(b[2]))}  # these drop in stacks
    steps, heaps = collections.defaultdict(list), collections.defaultdict(list)
    for name, (ex, volume, kind) in book['stack'].items():
        if name not in names_known or kind == 'UncutGems' or ex <= 0: continue
        s = step_of(ex, line, book['divine'])
        if volume < .5: s = min(s, 2)  # hardly any trade: the price is a guess
        if s < 2:
            who = next((b for b in there if name in based('\n'.join(b[2])) and not any(x.startswith(('StackSize', 'AreaLevel')) for x in b[2])), None)
            if name in mine['hide'] or who and not who[0] and name not in mine['show'] and name not in n['orbs']: continue
            need = math.ceil(round(line / ex, 6))
            if need <= 20 or name in piles: heaps[need, ORB.get(kind, 'orb')].append(name)
            if name in small: continue
        steps[max(s, 1) if name in piles or name in wished else s, ORB.get(kind, 'orb')].append(name)
    for (s, f), x in sorted(steps.items(), key=lambda x: (-x[0][0], x[0][1])):
        if s < 2: continue
        bases(True, f'sells, step {s}', [], x, look(f, s))
    for (need, f), x in sorted(heaps.items(), reverse=True): bases(True, f'a stack of that many brings {said}', [f'StackSize >= {need:d}'], x, look(f, 2))
    bases(False, 'never shown, because the build profile says so', [], [*hide_other_bases, *(x for x in small if step_of(book['stack'][x][0], line, book['divine']) < 2)])
    for (s, f), x in sorted(steps.items(), key=lambda x: (-x[0][0], x[0][1])):
        if s < 2: bases(True, f'brings less, step {s}', [], x, look(f, s))
    bases(True, 'every orb shows, because the build profile says so', [], n['orbs'] - set(book['stack']), look('orb', 0))
    out += waystones()
    classes_no = [k for k in classes if sure or k not in ('Charms', 'Life Flasks', 'Mana Flasks')]
    no = ['Rarity Normal Magic Rare', 'Identified False', f'Class == {names(classes_no)}', maps]
    if bar.asked and classes_no: add(False, f'gear nobody pays {asks} for', no)
    return '\n'.join(out)


def waystones():
    """Bright when it is higher than the map around, away when it is far below. The frame says how rare it is."""
    kind, look, out = 'Class == "Waystones"', looks.look, []
    add = lambda *x: out.append(block(*x))
    for r, c in (('Rare', looks.FAMILIES['rare'][2]), ('Magic', looks.FAMILIES['socket'][2]), ('Normal', looks.dim(looks.WHITE, .45))): add(True, 'the frame says how rare it is', [f'Rarity {r}', kind], [f'SetBorderColor {looks.rgb(c)}', 'Continue'])
    add(True, 'waystones with something special', ['AnyEnchantment True', 'WaystoneTier >= 11', kind], look('map', 3, 'map', frame=False))
    add(True, 'the highest waystones', ['WaystoneTier >= 16', kind], look('map', 3, 'map', frame=False))
    for t in range(15, 0, -1):
        add(True, 'a waystone higher than this map', [f'WaystoneTier {t}', kind, f'AreaLevel < {64 + t}'], look('map', 2, 'map', frame=False))
        if t < 11: add(False, 'waystones far below this map', ['Corrupted False', f'WaystoneTier {t}', kind, f'AreaLevel >= {64 + t + 5}'])
    add(True, 'other waystones', ['WaystoneTier >= 15', kind], look('map', 2, 'map', frame=False)); add(True, 'other waystones', ['Rarity Normal Magic Rare', kind], look('map', 1, frame=False))
    return out


def paint(text, less=0):
    """NeverSink's own blocks in our colours, section by section."""
    out, section = [], ''
    for p in re.split(r'(?m)^(?=(?:Show|Hide)\b|#\s*\[+\d{4}\]+)', text):
        m = re.match(r'#\s*\[+(\d{4})\]+', p)
        if m: section = m[1]
        elif p.startswith('Hide') and 'DisableDropSound' not in p:
            lines = p.split('\n'); end = next((k for k, x in enumerate(lines) if k and (not x.strip() or x.lstrip().startswith('#'))), len(lines))
            p = '\n'.join([*lines[:end], '\tDisableDropSound True', *lines[end:]])  # hidden drops make no sound either
        out.append(p if m else looks.dress(p, section, less))
    return ''.join(out)


def compose(s=None, book=None):
    """(the whole filter as text, what the character needs, strictness, NeverSink's version). book: the prices, without it those of the installed filter."""
    n = needs(s); k = strictness(n['level'], n['act']); text = original(k); words = known(text) | unique_bases(book or made_with()); n['orbs'] = orbs_hidden(text)
    if n['act'] >= core.ENDGAME and not core.profile()['filter']['own_gear']: n.update(armour={}, weapons={}, hands=[], rings=[], jewel=None)
    selling = bool((core.profile()['filter']['least'] or core.profile()['filter']['least_gear']) and n['act'] >= core.ENDGAME and not prices.solo())
    mine = ground(n, words, text, book) if selling else layer(n, money(words, *rated(text), book), words, known_classes(text))
    odd = sorted({x for line in re.findall(r'(?:BaseType|Class) == ([^\n]+)', mine) for x in re.findall(r'"([^"]+)"', line)} - words)
    if odd: raise SystemExit(f"NeverSink's filter does not know these names, and the game refuses a filter with a wrong name: {', '.join(odd)}")
    # In front of the ordinary gear, behind gold, exotic and exceptional items. When only what sells may show it decides about those too. The table of contents has the same heading, without a line under it
    place = re.search(r'(?m)^#=+\n(?=# \[\[' + ('0200' if selling else '0500') + r'\]\][^\n]*\n#=)', text)
    if not place: raise SystemExit("NeverSink's filter looks different now: the place for your layer is gone. Nothing was written.")
    bar = '#' + '=' * 111
    less = int(selling)
    full = paint(text[:place.start()], less) + f'{bar}\n# [[YOURS]] The layer for {core.character()}, written by Wraeclastr. Green is yours.\n{bar}\n\n{mine}\n' + paint(text[place.start():], less)
    head = f"# {title()}, level {n['level']}. NeverSink's filter {version_of(text)} {VERSIONS[k]} (MIT licence, github.com/NeverSinkDev) with a personal layer. Run \"coach.py filter\" again after big changes.\n"
    return head + full, n, k, version_of(text)


def title(): return core.profile()['filter']['name'] or f'Wraeclastr {os.path.basename(core.hero())}'
def target():
    folder = core.settings()['game']['filters']
    if not folder: raise SystemExit(f'I do not know where the game looks for filters. Put the folder in player/settings.toml, or run setup again: {core.CMD} setup')
    return os.path.join(os.path.expanduser(folder), title() + '.filter')


def write(path, full):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = core.temp_path(path, '.new')
    with open(tmp, 'w', encoding='utf-8', newline='\r\n') as f: f.write(full)
    core.replace(tmp, path)


def brightness(text):
    """{base: how much it stands out where the filter names it first}, 0 for hidden. A sound counts more than any size."""
    out = {}
    for show, _, conditions, look in blocks_of(text):
        if 'Continue' in look: continue
        size = next((int(x.split()[1]) for x in look if x.startswith('SetFontSize')), 32); sound = any('AlertSound' in x for x in look)
        for x in (x for c in conditions if c.startswith('BaseType') for x in re.findall(r'"([^"]+)"', c)): out.setdefault(x, (size + 100 * sound) if show else 0)
    return out


def check(s=None):
    """Would a new filter differ from the installed one? A dict for the page: key and what changes. None when it is up to date."""
    try: path = target()
    except SystemExit: return None
    if not os.path.exists(path): return None
    sounds_dir = os.path.dirname(path)
    missing_sound = next((x for x in (*looks.STEP.values(), 'yours', 'map')
                          if not os.path.exists(os.path.join(sounds_dir, looks.file_of(x)))
                          or os.path.getsize(os.path.join(sounds_dir, looks.file_of(x))) != os.path.getsize(os.path.join(looks.SOUNDS, x + '.mp3'))), None)
    if missing_sound: return dict(key=f'head:filter:sound:{missing_sound}', b='A sound file next to the filter is missing or out of date')
    with open(path, encoding='utf-8-sig') as f: old = f.read().split('\n')[1:]  # the first line only names the level
    new = compose(s)[0].split('\n')[1:]
    if new == old: return None
    a, b = brightness('\n'.join(old)), brightness('\n'.join(new)); more, less = [x for x in b if b[x] > a.get(x, 0)], [x for x in a if a[x] > b.get(x, 0)]
    say = lambda x: x[0] if len(x) == 1 else f'{x[0]} and {len(x) - 1} more'
    return dict(key='head:filter:' + hashlib.sha256('\n'.join(new).encode()).hexdigest()[:10], b=f'It would light up {say(more)}' if more else f'It would calm down {say(less)}' if less else 'Your level or gems changed since it was made')


def install():
    """Write it into the game's folder. Only after the player said yes. The one before is kept in auto/ of the character."""
    path = target(); book = prices.load(); made = compose(book=book)
    if os.path.exists(path): shutil.copy2(path, core.Mine('auto', 'before.filter'))
    write(path, made[0])
    if book['stack'] or book['uniques']: core.write_json(PRICES, book)  # these very prices, and only once the filter is written
    for x in (*looks.STEP.values(), 'yours', 'map'): shutil.copy2(os.path.join(looks.SOUNDS, x + '.mp3'), os.path.join(os.path.dirname(path), looks.file_of(x)))  # the game wants them next to the filter
    return path, made


def talked():
    """Has anybody spoken with the player about the filter? Who set something in the profile has."""
    f = core.profile()['filter']; return bool(f['asked']) or any(f[k] != v[0] for k, v in core.PROFILE_SHAPE['filter'].items() if k != 'name')


def question():
    """What the coach has to ask the player about the filter, None when there is nothing to ask. Setup only asks whether there should be one."""
    try: path = target()
    except SystemExit: return None
    if core.profile()['filter']['asked'] == 'no': return None
    if not talked():
        maps = now.where()[0] >= core.ENDGAME; have = os.path.exists(path)
        return ('talk', f"Nobody asked {core.name()} yet how their loot filter should be" + ('' if have else ', and there is none') + ". Ask at a quiet moment, one question at a time, and write each answer down: "
                f"Do they pick up their own gear or buy it ({core.CMD} filter --set own_gear yes, or no)? See everything, the usual, or only what is worth something (--set strictness 0, auto or 4)? "
                + ('From which price on is gear worth a stop (--set least_gear "5 chaos")? ' if maps else '') + f"Anything they never want to see (--set hide \"Belts\")? Then ask whether to write it:  {core.CMD} filter" + ('' if os.path.exists(os.path.join(STORE, file_of(0))) else f"  (after a yes to a download of 2 MB:  {core.CMD} filter --get)")
                + f". They want none?  {core.CMD} filter --set asked no")
    offer = core.read_json(now.FILTER, None)
    if offer and offer.get('key'): return offer['key'], f"The loot filter no longer fits the character: {offer['b'][0].lower() + offer['b'][1:]}. Ask whether to write it again. After a yes:  {core.CMD} filter,  then the reload button in Options, Game, Item Filter"
    return None


def change(key, words, back=False):
    """One answer of the player into the build profile."""
    shape = {k: v[0] for k, v in core.PROFILE_SHAPE['filter'].items()}
    if key not in shape: raise SystemExit(f"The filter has no \"{key}\". It has: {', '.join(shape)}.")
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); f = p['filter']; old = shape[key]; words = words.strip()
    if back and not isinstance(old, list): f[key] = old
    elif not words: raise SystemExit(f'What should {key} be?')
    elif isinstance(old, list):
        left = [x for x in f[key] if x.lower() != words.lower()]
        if back and len(left) == len(f[key]): raise SystemExit(f"That is not under {key}. There is: {', '.join(f[key]) or 'nothing'}.")
        if not back and key == 'hide' and words.lower() in (x.lower() for x in f['show']): f['show'] = [x for x in f['show'] if x.lower() != words.lower()]
        f[key] = left + ([] if back else [words])
    elif isinstance(old, bool):
        if words.lower() not in ('yes', 'no', 'true', 'false'): raise SystemExit(f'{key} is yes or no.')
        f[key] = words.lower() in ('yes', 'true')
    elif key == 'strictness' and words.lower() != 'auto' and not (words.isdigit() and int(words) < len(VERSIONS)): raise SystemExit(f'strictness is auto, or a number from 0 (soft) to {len(VERSIONS) - 1} (very strict).')
    elif key == 'asked' and words.lower() not in ('yes', 'no'): raise SystemExit('asked is yes or no.')
    elif key in ('least', 'least_gear') and not re.fullmatch(r'[\d.]+ *(ex|exalted|chaos|divines?)', words.lower()): raise SystemExit(f'{key} is a price, for example "1 chaos".')
    else: f[key] = words.lower() if key in ('strictness', 'asked') else words
    if key != 'asked' and not back: f['asked'] = 'yes'
    core.save_profile(p); v = f[key]
    return f"{key} is {', '.join(v) or 'empty' if isinstance(v, list) else ('yes' if v else 'no') if isinstance(v, bool) else v or 'empty'} now." + ('' if key == 'asked' else f' It counts from the next  {core.CMD} filter  on, which needs a yes.')


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py filter', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry', action='store_true'); ap.add_argument('--get', action='store_true'); ap.add_argument('--set', nargs='+', metavar=('KEY', 'WORDS')); ap.add_argument('--unset', nargs='+', metavar=('KEY', 'WORDS')); a = ap.parse_args(argv)
    if a.set or a.unset: return print(change((a.set or a.unset)[0], ' '.join((a.set or a.unset)[1:]), not a.set))
    if a.get: return get()
    if not a.dry and not prices.solo():
        try: prices.fetch()
        except (SystemExit, OSError, ValueError, KeyError) as e: print(f'No new prices ({e}), so the saved ones count.')
    path, (_, n, k, version) = (None, compose(book=prices.load())) if a.dry else install()
    print(('Would write' if a.dry else 'Written') + f": {title()}, on top of NeverSink {version} {VERSIONS[k]}.")
    print(f"Skill gems: level {n['usable']} is the highest you can use. Lights up for the to-do list: {', '.join(n['polish'] + n['runes'] + n['flasks']) or 'nothing'}. Rings: {', '.join(n['rings']) or 'no element is short'}. Ascension points: {n['points']} of 8.")
    print(f"Weapons: {', '.join(x for _, g, _ in n['weapons'].values() for x in g) or ', '.join(n['weapons']) or 'none'}. Armour: {gear.kinds() or 'the profile names no kind'}.")
    print(f'In the game: Options, Game, Item Filter: pick {title()}, or press the reload button next to it when it is already on.')


if __name__ == '__main__': main()
