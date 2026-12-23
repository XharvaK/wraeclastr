#!/usr/bin/env python3
"""A loot filter for this character: NeverSink's filter with a layer on top that knows the build, the level and the act.

  coach.py filter           writes it into the game's folder and says what is in it
  coach.py filter --dry     only says what would be in it
  coach.py filter --get     downloads NeverSink's filter again (7 files, about 2 MB, from github.com/NeverSinkDev/NeverSink-Filter-for-PoE2)

NeverSink's part follows the game: soft in the acts, stricter in maps ("strictness" under [filter] in build.toml overrules that).
Its colours and sounds stay as they are. Pink means "this one is for you": better bases for the build, a gem level that can be used now, a
rune that replaces an old one, a trial that gives ascension points. In a trade league, what sells well by today's prices lights up too.

After bigger changes on the character the page says when a new filter would fit better. Nothing is written without a yes.
NeverSink's filter is under the MIT licence. The files are kept in data/filter and never changed.
"""
import argparse, collections, hashlib, os, re, shutil, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, core, gear, imports, now, prices, slots, tables, todo, totals, worth  # noqa: E402

STORE = os.path.join(core.DATA, 'filter')
PRICES = core.Mine('auto', 'prices_filter.json')  # the prices the filter was made with. The daily ones change without a new filter
VERSIONS = ('0-SOFT', '1-REGULAR', '2-SEMI-STRICT', '3-STRICT', '4-VERY-STRICT', '5-UBER-STRICT', '6-UBER-PLUS-STRICT')
SITE = 'https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main/'
SOUND = 8   # NeverSink uses 1 to 6, so this one always means "yours"
STEP = 4    # levels the layer looks ahead, and how often it changes in the acts
SPAN = 65   # area level from which it is a map

# The looks. Pink means "yours": the frame of a piece of gear, the whole label of a gem, a trial or something from the to-do list.
BEAM = [f'PlayAlertSound {SOUND} 180', 'PlayEffect Pink', 'MinimapIcon 1 Pink Star']
TOP = ['SetFontSize 45', 'SetTextColor 0 0 0 255', 'SetBorderColor 255 0 150 255', 'SetBackgroundColor 255 225 50 255', f'PlayAlertSound {SOUND} 300', 'PlayEffect Pink', 'MinimapIcon 0 Pink Star']
GOOD = ['SetFontSize 42', 'SetTextColor 255 240 60 255', 'SetBorderColor 255 60 170 255', 'SetBackgroundColor 70 40 10 255', *BEAM]
QUIET = [x for x in GOOD if not x.startswith('PlayAlert')]
FINE = ['SetFontSize 38', 'SetBorderColor 170 50 120 255', 'SetBackgroundColor 25 18 8 240']  # letters in the colour of its rarity
PINK = ['SetFontSize 42', 'SetTextColor 255 215 240 255', 'SetBorderColor 255 110 200 255', 'SetBackgroundColor 105 12 72 255', f'PlayAlertSound {SOUND} 180', 'PlayEffect Pink Temp', 'MinimapIcon 1 Pink Star']
PINK_QUIET = [x for x in PINK if not x.startswith('PlayAlert')]
TODO = ['SetFontSize 42', 'SetTextColor 255 215 240 255', 'SetBorderColor 255 110 200 255', 'SetBackgroundColor 60 10 45 255', 'PlayEffect Pink Temp', 'MinimapIcon 1 Pink Circle']
# What sells, by its price in Exalted
LOUD, WELL = 40, 8
SELLS = {LOUD: ['SetFontSize 45', 'SetTextColor 0 110 108 255', 'SetBorderColor 0 210 195 255', 'SetBackgroundColor 255 255 255 255', f'PlayAlertSound {SOUND} 300', 'PlayEffect Cyan', 'MinimapIcon 0 Cyan Star'],
         WELL: ['SetFontSize 42', 'SetTextColor 0 0 0 255', 'SetBorderColor 0 0 0 255', 'SetBackgroundColor 50 240 222 255', 'PlayEffect Cyan', 'MinimapIcon 1 Cyan Circle']}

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
        with open(os.path.join(STORE, file_of(k) + '.new'), 'wb') as f: f.write(raw)
        os.replace(os.path.join(STORE, file_of(k) + '.new'), os.path.join(STORE, file_of(k)))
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


def based(text): return {x for line in re.findall(r'(?m)^\s*BaseType([^\n]*)', text) for x in re.findall(r'"([^"]+)"', line)}


def rated(text):
    """(names the filter gives a sound already, bases of uniques it rates). Those keep the look NeverSink gave them."""
    loud, tiered = set(), set()
    said = lambda key, p: {x for line in re.findall(rf'(?m)^\s*{key} ([^\n]*)', p) for x in re.findall(r'"([^"]+)"', line)}
    for p in re.split(r'(?m)^(?=(?:Show|Hide)\b|#\s*\[+\d{4}\]+)', text):
        if re.search(r'(?m)^\s*Rarity Unique\s*$', p): tiered |= said('BaseType', p)
        if p.startswith('Show') and 'PlayAlertSound' in p and not re.search(r'(?m)^\s*(StackSize|ItemLevel|Quality|Sockets|UnidentifiedItemTier|Rarity (?!.*(?:Unique|Normal)))', p): loud |= said('BaseType', p) | said('Class', p)
    return loud, tiered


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
    types = list(dict.fromkeys([gear.weapon_type(worn.get(x)) for x in ('Weapon', 'Weapon2', 'Offhand', 'Offhand2') if gear.weapon_type(worn.get(x))] or [w for w in core.profile()['build']['weapon'] if w in gear.WEAPONS]))
    weapons = {}
    for t in types:
        fit = [b for b in gear.bases().values() if gear.weapon_type(b) == t and not b['hidden'] and not gear.SPECIAL.search(b['name']) and b['level'] <= top]
        if not fit: continue
        hits, best = t not in gear.CASTING, max(map(gear.dps, fit)); mine_now = next((gear.dps(b) for b in worn.values() if gear.weapon_type(b) == t), 0)
        weapons[t] = class_of(fit[0]), [b['name'] for b in fit if hits and gear.dps(b) >= .88 * best], [b['name'] for b in fit if hits and gear.dps(b) > 1.03 * mine_now and gear.dps(b) >= .88 * best]
    hands = list(dict.fromkeys(class_of(b) for x in ('Offhand', 'Offhand2') if (b := worn.get(x)) and not gear.weapon_type(b) and class_of(b)))
    res = s['later'] or s['resistances']
    return dict(level=level, act=act, top=top, usable=usable, gems=mine, polish=polish, runes=sorted(runes), flasks=flasks, points=totals.ascension_points(c), armour=armour, weapons=weapons, hands=hands, jewel=jewel() if act >= core.ENDGAME else None,
                rings=[RINGS[r['element']] for r in res if r['under'] >= 5 and r['element'] in RINGS and (act >= core.ENDGAME or r['element'] != 'Chaos')], loud={r['slot'] for r in s['swaps'] if r['gain'] is not None and r['gain'] >= slots.CLEAR and not r['new']})


def money(known_, loud, tiered):
    """What sells well, by the saved prices: {'stack': {step: names}, 'unique': {step: bases}, 'gem': {kind: levels}}.

    Only names NeverSink's filter knows, because the game refuses a filter with a wrong one, and nothing it already gives a sound.
    A unique counts by the cheapest one its base can be, because an unidentified one shows only the base."""
    out = dict(stack=collections.defaultdict(list), unique=collections.defaultdict(list), gem=collections.defaultdict(list))
    d = core.read_json(PRICES, {})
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
        if step and base in tiered and base not in loud: out['unique'][step].append(base)
    return out


# ---------- the layer ----------

def layer(n, sells, names_known):
    """The blocks for this character, in the order the game reads them."""
    out, maps, mine = [], n['act'] >= core.ENDGAME, core.profile()['filter']
    add = lambda *a, **k: out.append(block(*a, **k))
    real = lambda x: sorted(b for b in x if b in names_known)  # a wrong name makes the game refuse the whole filter
    def bases(show, why, conditions, x, look):
        if real(x): add(show, why, [*conditions, f'BaseType == {names(real(x))}'], look)
    bases(True, 'always shown, because the build profile says so', [], mine['show'], TODO)
    hide = [k for k in mine['hide'] if k in names_known]
    if hide: add(False, 'never shown, because the build profile says so', ['Rarity Normal Magic Rare', f'Class == {names(hide)}'])
    for step in (LOUD, WELL): bases(True, f'uniques that sell for {step} Exalted or more', ['Rarity Unique'], sells['unique'][step], SELLS[step])
    for kind, levels in sorted(sells['gem'].items()):
        for k in sorted(levels): add(True, 'an uncut gem that sells very well', [f'GemLevel {k}', f'BaseType "Uncut {kind} Gem"'], PINK)
    rare, clean = 'Rarity Rare', 'Corrupted False'
    strong = [x for _, good, _ in n['weapons'].values() for x in good]
    if maps: bases(True, 'the best bases for this build with strong unidentified modifiers', ['UnidentifiedItemTier >= 3', rare], strong, TOP)
    for word, (kind, least) in n['armour'].items():
        # Pieces of the right kind only: what the build does not use has to be 0
        at = lambda share: [f'Class == "{kind}"'] + [f'{h} >= {int(share * v)}' if v else f'{h} 0' for h, v in least.items()]
        if maps: add(True, f'{word}: the best bases with strong unidentified modifiers', ['UnidentifiedItemTier >= 3', rare, *at(.88)], TOP)
        add(True, f'{word}: a good base' + (', and an upgrade helps now' if word in n['loud'] else ''), [rare, clean, *at(.88 if maps else .7)], GOOD if word in n['loud'] else QUIET)
        add(True, f'{word}: a weaker base', [rare, *at(.72 if maps else .45)], FINE)
        if not maps: add(True, f'{word}: a good base with fewer modifiers', ['Rarity Magic', *at(.8)], FINE)
    for t, (kind, good, better) in n['weapons'].items():
        bases(True, f'{t}: a good base', [rare, clean], good, GOOD if 'weapon' in n['loud'] else QUIET)
        if not maps: bases(True, f'{t}: hits harder than the one in use, even plain', ['Rarity Normal Magic'], better, TODO)
        if kind in names_known: add(True, f'{t}: any rare one', [rare, f'Class == "{kind}"'] + ([f"ItemLevel >= {n['top'] - 12}"] if maps else []), (GOOD if 'weapon' in n['loud'] and t in gear.CASTING and not maps else FINE))
    hands = [h for h in n['hands'] if h in names_known]
    if hands: add(True, 'the kind of offhand this build uses', [rare, clean, f'Class == {names(hands)}'], QUIET if 'offhand' in n['loud'] else FINE)
    bases(True, 'rings for the resistance that is short', [rare if maps else 'Rarity Magic Rare', clean], n['rings'], GOOD if maps else TODO)
    if not maps: add(True, 'rare jewellery and belts', [rare, f'Class == {names(JEWELLERY)}'], QUIET)
    if n['jewel']: bases(True, 'the jewel whose modifiers do most for this build', [rare], [n['jewel']], QUIET)
    bases(True, 'a bigger flask than the one in use', ['Rarity Normal Magic'], n['flasks'], TODO)
    # The levels are from wiki pages last edited before 1.0, so a trial shows a little too often rather than not at all
    if n['points'] < 8:
        points = n['points']
        add(True, 'a trial that gives ascension points', [f'ItemLevel >= {next(t[1] for t in todo.TRIALS if t[0] > points)}', 'BaseType == "Djinn Barya"'], PINK)
        add(True, 'a trial that gives ascension points', [f'ItemLevel >= {38 if points < 4 and not maps else 60 if points < 4 else 75}', 'BaseType == "Inscribed Ultimatum"'], PINK)
    for kind, levels in n['gems'].items():
        if not levels or not n['usable']: continue
        low = min(levels)
        if low < n['usable']: add(True, f"{kind.lower()} gem level that can be used now", [f"GemLevel {n['usable']}", f'BaseType "Uncut {kind} Gem"'], PINK)
        add(True, 'a better gem level than one in use, or one for later', [f'GemLevel > {low}', 'GemLevel <= 18', f'BaseType "Uncut {kind} Gem"'], PINK_QUIET)
        if maps: add(False, 'gem levels that are outgrown', [f'GemLevel <= {low}', f'BaseType "Uncut {kind} Gem"', f'AreaLevel >= {SPAN}'])
    bases(True, 'finishes a quality on the to-do list', [], n['polish'], TODO)
    bases(True, 'replaces an old rune', [], n['runes'], PINK_QUIET)
    for step in (LOUD, WELL): bases(True, f'sells for {step} Exalted or more', [], sells['stack'][step], SELLS[step])
    if maps and mine['only_mine']:
        others = [k for k in {*CLASSES.values(), *SHIELDS.values(), *(k + 's' for k in gear.WEAPONS if k not in CLASSES)} if k in names_known]
        add(True, 'what the game itself says to show', ['AlwaysShow True', 'Rarity Normal Magic Rare', f'Class == {names(sorted(others))}'], ['SetFontSize 40', 'PlayEffect Cyan', 'MinimapIcon 1 Cyan Triangle'])
        add(False, 'rare gear for other classes', ['UnidentifiedItemTier <= 3', rare, f'Class == {names(sorted(others))}', f'AreaLevel >= {SPAN}'])
    return '\n'.join(out)


def compose(s=None):
    """(the whole filter as text, what the character needs, strictness, NeverSink's version)."""
    n = needs(s); k = strictness(n['level'], n['act']); text = original(k); words = known(text)
    mine = layer(n, money(words, *rated(text)), words)
    odd = sorted({x for line in re.findall(r'(?:BaseType|Class) == ([^\n]+)', mine) for x in re.findall(r'"([^"]+)"', line)} - words)
    if odd: raise SystemExit(f"NeverSink's filter does not know these names, and the game refuses a filter with a wrong name: {', '.join(odd)}")
    # In front of the ordinary gear, behind gold, exotic and exceptional items. The table of contents has the same heading, without a line under it
    place = re.search(r'(?m)^#=+\n(?=# \[\[0500\]\][^\n]*\n#=)', text)
    if not place: raise SystemExit("NeverSink's filter looks different now: the place for your layer is gone. Nothing was written.")
    bar = '#' + '=' * 111
    full = text[:place.start()] + f'{bar}\n# [[YOURS]] The layer for {core.character()}, written by Wraeclastr. Pink is yours.\n{bar}\n\n{mine}\n' + text[place.start():]
    head = f"# {title()}, level {n['level']}. NeverSink's filter {version_of(text)} {VERSIONS[k]} (MIT licence, github.com/NeverSinkDev) with a personal layer. Run \"coach.py filter\" again after big changes.\n"
    return head + full, n, k, version_of(text)


def title(): return f'Wraeclastr {os.path.basename(core.hero())}'
def target():
    folder = core.settings()['game']['filters']
    if not folder: raise SystemExit(f'I do not know where the game looks for filters. Put the folder in player/settings.toml, or run setup again: {core.CMD} setup')
    return os.path.join(os.path.expanduser(folder), title() + '.filter')


def write(path, full):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w', encoding='utf-8', newline='\r\n') as f: f.write(full)
    os.replace(path + '.new', path)


def check(s=None):
    """Would a new filter differ from the installed one? A dict for the page: key and what changes. None when it is up to date."""
    try: path = target()
    except SystemExit: return None
    if not os.path.exists(path): return None
    with open(path, encoding='utf-8-sig') as f: old = f.read().split('\n')[1:]  # the first line only names the level
    new = compose(s)[0].split('\n')[1:]
    if new == old: return None
    count = lambda lines: collections.Counter(x for line in lines if 'BaseType' in line for x in re.findall(r'"([^"]+)"', line))
    a, b = count(old), count(new); more, less = [x for x in b if b[x] > a[x]], [x for x in a if a[x] > b[x]]
    say = lambda x: x[0] if len(x) == 1 else f'{x[0]} and {len(x) - 1} more'
    return dict(key='head:filter:' + hashlib.sha256('\n'.join(new).encode()).hexdigest()[:10], b=f'It would light up {say(more)}' if more else f'It would calm down {say(less)}' if less else 'Your level or gems changed since it was made')


def install():
    """Write it into the game's folder. Only after the player said yes. The one before is kept in auto/ of the character."""
    if os.path.exists(prices.FILE): os.makedirs(os.path.dirname(PRICES), exist_ok=True); shutil.copy2(prices.FILE, PRICES)
    path = target(); made = compose()
    if os.path.exists(path): shutil.copy2(path, core.Mine('auto', 'before.filter'))
    write(path, made[0])
    return path, made


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py filter', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry', action='store_true'); ap.add_argument('--get', action='store_true'); a = ap.parse_args(argv)
    if a.get: return get()
    if not a.dry and not prices.solo():
        try: prices.fetch()
        except (SystemExit, OSError, ValueError, KeyError) as e: print(f'No new prices ({e}), so the saved ones count.')
    path, (_, n, k, version) = (None, compose()) if a.dry else install()
    print(('Would write' if a.dry else 'Written') + f": {title()}, on top of NeverSink {version} {VERSIONS[k]}.")
    print(f"Skill gems: level {n['usable']} is the highest you can use. Lights up for the to-do list: {', '.join(n['polish'] + n['runes'] + n['flasks']) or 'nothing'}. Rings: {', '.join(n['rings']) or 'no element is short'}. Ascension points: {n['points']} of 8.")
    print(f"Weapons: {', '.join(x for _, g, _ in n['weapons'].values() for x in g) or ', '.join(n['weapons']) or 'none'}. Armour: {gear.kinds() or 'the profile names no kind'}.")
    print(f'In the game: Options, Game, Item Filter: pick {title()}, or press the reload button next to it when it is already on.')


if __name__ == '__main__': main()
