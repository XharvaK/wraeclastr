"""Which slot to replace first. For each slot the engine puts on an ordinary good item, one that somebody of this level can find or buy
for little, and says what it would do. The slot where that helps most is the one to look at. The same for a better weapon base.
"""
import os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character, core, facts, gear, market, pretend, reference, tables, totals, worth  # noqa: E402

LOOK = ('weapon', 'offhand', 'helmet', 'body armour', 'gloves', 'boots', 'belt', 'amulet', 'ring', 'second ring')
CLEAR = 6  # percent from which a slot is worth a line of its own


def worn_in(c, slot): return place(c)[0] if slot == 'jewel' else next((i for i in c.get('equipment') or [] if i.get('inventoryId') == gear.SLOTS[slot][0]), None)


def place(c):
    """(the jewel a new one takes the place of, the number of its socket). An allocated socket that is still empty comes first: (None, its number).
    Otherwise the jewel that does least. (None, None) when there is no Jewel Socket on the tree of this character yet."""
    mine, full = character.allocated(c), {j.get('x'): j for j in c.get('jewels') or []}
    empty = [x for x, node in enumerate(tables.load()['sockets']) if node in mine and x not in full and reference.nodes().get(node, {}).get('name') == 'Jewel Socket']
    if empty: return None, empty[0]
    normal = [j for j in full.values() if j.get('rarity') != 'Unique' and not any(worth.RADIUS.search(x) for x in character.lines_of(j))]
    least = min(normal or full.values(), key=lambda j: worth.total(*(s := worth.score(j))[:2]) + s[2], default=None)
    return least, least and least.get('x')
def name_of(it): return (it.get('name') or it.get('typeLine') or '').strip()


def base_for(c, slot, have):
    """The base an ordinary item in that slot would have, or None when nothing is known about it."""
    worn, level = worn_in(c, slot), c.get('level') or 1
    now = gear.base_of(worn) if worn else None
    if slot == 'jewel': return now or min((b for b in gear.in_category('jewel') if b.get('subtype') != 'Radius'), key=lambda b: b['name'])  # the colour changes nothing
    if slot in ('weapon', 'offhand'):
        kind = gear.weapon_type(now)
        if kind and gear.dps(now): return next((b for b, _ in gear.weapon_bases(worn, level, have) if b['level'] <= level), now)
        if now: return gear.best_base(now['type'], level, have, now.get('subtype') if now['type'] == 'Shield' else None) or now
        if slot == 'weapon':  # bare hands: the first type of the build
            kind = next((gear.WEAPONS[w] for w in core.profile()['build']['weapon'] if w in gear.WEAPONS), None)
            return max((b for b in gear.bases().values() if kind and b['type'] == kind[0] and (b.get('subtype') == kind[1] or not kind[1] and not b.get('subtype')) and not b['hidden'] and not gear.SPECIAL.search(b['name']) and gear.can_wear(b, level, have)), key=lambda b: (gear.dps(b), b['level']), default=None)
        return None
    if slot in ('helmet', 'body armour', 'gloves', 'boots'): return gear.best_base(gear.SLOTS[slot][1], level, have, gear.kinds() or (now or {}).get('subtype'))
    if now: return now if not gear.SPECIAL.search(now['name']) else gear.best_base(now['type'], level, have)
    return gear.best_base(gear.SLOTS[slot][1], level, have)


def key_of(slot, gains):
    """The test of that slot that did most. A weapon is tried on several bases, with physical and with elemental damage: which one a build wants, nobody can say before."""
    return max((k for k in gains if (k + ':').startswith(f'slot:{slot}:')), key=lambda k: worth.total(*gains[k][:2]), default='slot:' + slot)


def ordinary(c, slot, have, short=(), elemental=False, base=None):
    """A made-up good rare for that slot: its base and the four lines that help this character most, two in front and two behind. short: the
    elements still under the goal, those come before anything else that is measured. elemental: a weapon that hits with the elements. A
    weapon that hits gets one line behind: both damage lines and two good ones behind are for sale for many Divines, never for little."""
    base = base or base_for(c, slot, have)
    if not base: return None
    level, worn = c.get('level') or 1, worn_in(c, slot)
    lines, groups, room, kind = [], set(), dict(prefix=2, suffix=2), gear.weapon_type(base)
    wish = worth.best_lines(base, level)
    rolls = {t: (r, k, g) for t, k, g, r in gear.rolls(base, level)}
    first = []
    if kind and gear.dps(base):
        room['suffix'] = 1; speed = '#% increased Attack Speed'
        behind = [speed] if speed in rolls and rolls[speed][0] * core.profile()['fight']['damage_weight'] > next((x for x, _, _, k, _ in wish if k == 'suffix'), 0) else []  # one percent of it is about one percent of damage
        first = [t for t in ('#% increased Physical Damage', 'Adds # to # Physical Damage', *behind) if t in rolls]
        if elemental: first = sorted((t for t in (f'Adds # to # {e} Damage' for e in totals.ELEMENTS[:3]) if t in rolls), key=lambda t: -rolls[t][0])[:2] + behind
    if slot == 'boots' and worn and any('Movement Speed' in x for x in character.lines_of(worn)) and '#% increased Movement Speed' in rolls: first.append('#% increased Movement Speed')
    first += [f'+#% to {e} Resistance' for e in short if f'+#% to {e} Resistance' in rolls]
    for text in first + [t for _, t, *_ in wish if not (elemental and 'Physical' in t)]:
        roll, side, group = rolls[text]
        if group in groups or not room.get(side): continue
        lines.append(gear.text_with(text, roll)); groups.add(group); room[side] -= 1
    implicit = [re.sub(r'\((\d+)-(\d+)\)', lambda m: str((int(m[1]) + int(m[2])) // 2), x) for x in (base.get('implicit') or '').split('\n') if x and 'Grants Skill' not in x]
    it = pretend.item(base['name'], gear.SLOTS[slot][0], lines, level=base['level'], implicit=implicit, name='Ordinary', needs=gear.needs(base), quality=character.quality(worn) if worn else 0, sockets=market.sockets(worn))  # as many as now, so the engine puts the same runes in
    if worn and worn.get('grantedSkills'): it['grantedSkills'] = worn['grantedSkills']  # a wand or sceptre keeps the skill it gives
    return it


def tests(c, have, later):
    """What the engine has to try: [[key, 'wear', item]], one for each slot, and the two best weapon bases with the lines of today."""
    short = [r['element'] for r in sorted(later['resistances'][:3], key=lambda r: -r['under']) if r['under'] >= 5]
    out, slots = [], [s for s in LOOK if s != 'offhand' or worn_in(c, s)]
    for s in slots:
        it = ordinary(c, s, have, short)
        if it: out.append(['slot:' + s, 'wear', it])
        if it and s == 'weapon' and (b := gear.base_of(it)) and gear.weapon_type(b) and gear.dps(b): 
            out.append([f'slot:{s}:elemental', 'wear', ordinary(c, s, have, short, True)])
            other = [x for x, _ in gear.weapon_bases(worn_in(c, s), c.get('level') or 1, have) if x['level'] <= (c.get('level') or 1) and x['name'] != b['name']][:3] if worn_in(c, s) else []
            out += [[f"slot:{s}:{x['name']}", 'wear', ordinary(c, s, have, short, base=x)] for x in other]
    w = worn_in(c, 'weapon')
    if w and w.get('rarity') != 'Unique':
        now = gear.base_of(w)
        for b, _ in [x for x in gear.weapon_bases(w, c.get('level') or 1, have) if x[0]['level'] > now['level']][:3]:
            name = (w.get('typeLine') or '').replace(now['name'], b['name'])
            out.append(['base:' + b['name'], 'wear', pretend.edited(w, typeLine=name, baseType=b['name'], implicitMods=[])])
    return out


def order(c, later, cls, act, gains, new=(), seen=None):
    """(slots, the one that gains most first, and slots to leave alone with the reason). later: the totals as the next act sees them."""
    rated, kept, wants, keep = [], [], totals.gem_wants(c), {gear.OTHER_WORDS.get(k.lower(), k.lower()) for k in core.profile()['gear']['keep']}
    for slot in LOOK:
        it, g = worn_in(c, slot), gains.get(key_of(slot, gains))
        if not it:
            if g and slot != 'offhand': rated.append(dict(slot=slot, at=gear.SLOTS[slot][0], empty=True, gain=round(worth.total(*g[:2]), 1), gives='nothing, it is empty', keep=[], needs=[], gems=None, name='', life=0, new=False))
            continue
        after = totals.numbers({**c, 'equipment': [x for x in c['equipment'] if x is not it]}, cls, act)
        had = totals.shortages(later)
        spirit = after['spirit']['spare'] < min(0, later['spirit']['spare']) and slot not in ('weapon', 'offhand')
        why = ('you said so' if slot in keep else 'a unique, worn for what it does' if it.get('rarity') == 'Unique' else 'its Spirit keeps your buffs on' if spirit else None)
        if why: kept.append(dict(slot=slot, why=why)); continue
        short = {a: x for a, x in totals.shortages(after).items() if x > had.get(a, 0)}
        soon = totals.closes(later, after, wants)
        bring = {a: max(short.get(a, 0), soon.get(a, 0)) for a in totals.SHORT.values() if a in short or a in soon}
        hold = [f"{y['under']}% {y['element']}" for x, y in zip(later['resistances'][:3], after['resistances']) if not x['under'] and y['under']]
        feel = worth.comfort(it) - (sum(worth.general(line) or 0 for _, _, line in worth.pieces(it) if 'Movement Speed' in line) if slot == 'boots' else 0)
        rated.append(dict(slot=slot, at=it['inventoryId'], empty=False, name=name_of(it), gain=round(worth.total(*g[:2]) - feel * .5, 1) if g else None, gives=gives(it), keep=hold, life=life(it),
                          needs=[f'{x} {a}' for a, x in bring.items()], gems=wants[1] if any(a not in short for a in bring) else None, new=name_of(it) in new))
    for r in rated: k = key_of(r['slot'], gains); r['facts'] = facts.told(gains.get(k), (seen or {}).get(k))  # the percent above only sorts
    return sorted(rated, key=lambda r: (r['new'], -(r['gain'] if r['gain'] is not None else -99))), kept


def life(it): return round(sum(n for t, n, _ in worth.pieces(it) if t == '+# to maximum Life'))


def gives(it):
    """One short line: what a piece brings."""
    res = {}
    for t, n, _ in worth.pieces(it):
        for e in worth.resist_of(t): res[e] = res.get(e, 0) + round(n)
    return ', '.join([f"{life(it) or 'no'} Life"] + ([f'{n}% {e}' for e, n in res.items()] or ['no resistance']))


def plain(pattern):
    """A line as people say it: '#% increased Cast Speed' is Cast Speed."""
    m = re.fullmatch(r'Adds # to # (\w+) [Dd]amage(?: to Attacks)?', pattern)
    if m: return f'added {m[1]} Damage'
    if pattern.startswith('Gain #% of Damage as Extra'): return pattern.replace('Gain #% of Damage as Extra', 'Extra').strip()
    return re.sub(r'^\+?#%? (?:to |increased |more |of )?(?:maximum (?=Life|Mana|Energy))?', '', pattern)


def wish(c, slot, have, most=2):
    """What to look for in that slot, in words: the lines that do most for this character there."""
    base = base_for(c, slot, have)
    if not base: return []
    if gear.weapon_type(base) and gear.dps(base) and gear.weapon_type(base) not in gear.CASTING: return ['more damage a second']
    return [plain(t) for _, t, *_ in worth.best_lines(base, c.get('level') or 1)[:most]]


def just_bought(snaps, c, hours=6):
    """Names of what is worn now and was not that many hours ago. Nobody wants to hear that yesterday's money was wasted."""
    names = lambda x: {name_of(i) for i in x.get('equipment') or []}
    before = [p for p in snaps if os.path.getmtime(p) < time.time() - hours * 3600]
    return names(c) - names(character.load(before[-1])) if before else set()


def better(slot): return ('Better ' if slot.endswith('s') else 'A better ') + slot



def headline(slot, cards, choice):
    """What a market hunt says over its cards. Only a clear upgrade is called better: one that costs something else is just another one."""
    if not cards: return 'No better ' + slot
    return ('Other ' if slot.endswith('s') else 'Another ') + slot if choice else better(slot)


def weakest(rated, c=None):
    """The one slot worth a line of its own: an ordinary item would clearly help there. Never something that was just bought."""
    low = next((r for r in rated if not r['new'] and not r['empty']), None)
    if not low or low['gain'] is None or low['gain'] < CLEAR: return None
    return dict(low, wish=wish(c, low['slot'], {k: 999 for k in totals.SHORT}) if c else [])


def new_base(c, gains):
    """The better weapon base, as (base name, percent, usable now): exactly this weapon on another base, by the engine."""
    lv = c.get('level') or 1
    found = [(worth.total(*g[:2]), k[5:]) for k, g in gains.items() if k.startswith('base:') and k[5:] in gear.bases()]
    now = max(((x, n) for x, n in found if gear.bases()[n]['level'] <= lv), default=(0, ''))
    soon = max(((x, n) for x, n in found if gear.bases()[n]['level'] == lv + 1), default=(0, ''))
    best = now if now[0] >= 5 else soon if soon[0] >= 5 else None
    return (best[1], round(best[0]), best is now) if best else None
