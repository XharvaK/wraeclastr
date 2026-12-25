"""What makes a weapon better for this build, and which searches find one.

The market sorts weapons by damage a second. That counts neither critical hits nor levels of skills, and the most of it for the least money is on
bases that cannot crit at all. So the engine first says what each of those is worth on the weapon that is worn, and then every search asks for a
damage a second that is enough together with its levels and its critical hits. Tried on the real market on Dec 24, 2026: the old search read 40
quarterstaves for a crit build and the best of them lost 12% damage, most were Dreaming Quarterstaves (0% Critical Hit Chance).
"""
import re, statistics

import character, engine, gear, market, pretend, tables, totals

LEVELS = re.compile(r'^\+?# to Level of all (?:\w+ )?(?:Attack|Melee|Projectile|Physical|Elemental|Fire|Cold|Lightning|Chaos)?\s?Skills$')
ADD = 20       # damage added to each hit, to see what each kind is worth
MATTERS = 10   # percent of the damage that critical hits have to bring before a search asks for them


def printed(it, name): return next((float(m[1]) for p in it.get('properties') or [] if character.clean(p.get('name')) == name and p.get('values') and (m := re.match(r'([\d.]+)', str(p['values'][0][0])))), 0)


def level_lines(category, level):
    """{line: the levels it can have} for the skill levels a weapon of that kind rolls. The one for all Attack Skills comes from an Essence."""
    mine = gear.tags_in(category)
    out = {t: sorted({int(x[1]) for x in m['tiers'] if x[0] <= level and mine & set(x[3])}) for t, m in tables.load()['mods'].items() if LEVELS.match(t)}
    return {**{t: n for t, n in out.items() if n}, '+# to Level of all Attack Skills': [2, 3, 4]}


def without(it, lines):
    """A copy without those lines."""
    out = pretend.edited(it)
    text = lambda m: character.clean(m if isinstance(m, str) else m.get('description') or '')
    for k in ('explicitMods', 'craftedMods', 'fracturedMods', 'desecratedMods', 'implicitMods', 'enchantMods'):
        if out.get(k): out[k] = [m for m in out[k] if re.sub(r'\d+', '#', text(m)) not in lines]
    return out


def weigh(source, act, worn, slot, category, level):
    """What counts on a weapon for this character, for all main skills together. None when there is nothing to compare with.

    kind: the damage a second the market is asked for. need(levels, crit): how much of it is as good as what is worn. levels: {how many: damage
    against none}. crit: the least Critical Hit Chance to ask for, and a good one. (0,) when they do not matter."""
    v = market.value(worn) if worn else {}
    rate = printed(worn, 'Attacks per Second') if worn else 0
    if not v or not v['dps'] or not rate or worn.get('rarity') == 'Unique': return None
    base, lines = gear.base_of(worn), level_lines(category, level); worn = dict(worn, inventoryId=slot)
    if not base: return None
    more = lambda x, on: pretend.edited(on, explicitMods=[*(on.get('explicitMods') or []), dict(description=x)])
    count = lambda kinds: sum(int(m[0]) for x in character.lines_of(worn) if re.sub(r'\d+', '#', x) in kinds and (m := re.findall(r'\d+', x)))
    has, bare = count(lines), without(worn, lines)
    hit = base.get('weapon') or {}
    usual = [x['weapon']['CritChanceBase'] for x in gear.in_category(category) if (x.get('weapon') or {}).get('CritChanceBase')]
    low = statistics.mode(usual) if usual else 0
    crit_line, step = ('50% increased Critical Hit Chance', .5 * hit.get('CritChanceBase', 0)) if hit.get('CritChanceBase', 0) else (f'+{low:g}% to Critical Hit Chance', low)
    asks = {t: {count({t}), *(n[-3:-1] or n)} - {0} for t, n in lines.items()}  # the very best roll costs a fortune, the search for one less finds it too
    tries = {'bare': bare, 'crit': more(crit_line, bare) if step else bare, 'Physical': more(f'Adds {ADD} to {ADD} Physical Damage', bare),
             **{e: more(f'Adds {ADD} to {ADD} {e} Damage', bare) for e in totals.ELEMENTS[:3]}, **{(t, n): more(t.replace('#', str(n)), bare) for t, ns in asks.items() for n in ns | {1}}}
    got = {k: 1 + m['hits'] / 100 for k, m in zip(tries, engine.try_on(source, act, list(tries.values()), True)) if m}
    if set(got) != set(tries) or got['bare'] <= 0: return None
    one = {k: x / got['bare'] for k, x in got.items()}  # against the weapon without any levels
    lines = {t: n for t, n in lines.items() if one[t, 1] > 1.005}  # Projectile Skills do nothing for who hits with the staff
    has = count(lines); word = max(lines, key=lambda t: len(lines[t]), default=None)
    by_level = {0: 1, **({n: one[word, n] for n in asks[word]} if word else {})}
    flat = [sum(map(float, re.findall(r'\d+', x))) / 2 for x in character.lines_of(worn) if re.fullmatch(r'Adds \d+ to \d+ Physical Damage', x)]
    plain = (hit.get('PhysicalMin', 0) + hit.get('PhysicalMax', 0)) / 2 + sum(flat)
    # What a point of physical and of elemental damage a second brings. Physical grows with the quality and the percentages of the weapon.
    a = (one['Physical'] - 1) / (ADD * v['physical dps'] / plain) if plain and v['physical dps'] else 0
    b = max(one[e] - 1 for e in totals.ELEMENTS[:3]) / (ADD * rate)
    if max(a, b) <= 0: return None
    if v.get('chaos dps', 0) > .1 * v['dps']:
        kind, enough = 'dps', v['dps']
    else:
        kind, unit = ('physical dps', a) if b < .8 * a else ('elemental dps', b) if a < .8 * b else ('dps', max(a, b))
        enough = (a * v['physical dps'] + b * v['elemental dps']) / unit
    c = printed(worn, 'Critical Hit Chance')
    slope = max(one['crit'] - 1, 0) / step if step else 0  # damage for one more percent of Critical Hit Chance
    ask = (low, round(1.3 * low)) if low and 100 * slope * c >= MATTERS else (0,)
    need = lambda n, x: enough * by_level.get(has, 1) / by_level[n] / max(1 + slope * ((x or c) - c), .1)
    return dict(kind=kind, enough=round(enough), has=has, levels=by_level, crit=ask, need=need, lines=list(lines), worth=dict(physical=a, elemental=b, crit=slope))


def corners(w):
    """[(levels, Critical Hit Chance, damage a second)]: each is a search of its own, and what fits one of them is about as good as what is worn or better."""
    (low, *high), ns = w['crit'], [0, *sorted(n for n in w['levels'] if n)[-2:]]
    out = [(n, low) for n in ns] + [(n, high[0]) for n in ns[:2] if high]
    return [(n, x, round(w['need'](n, x))) for n, x in out]


def said(ways, kind): return 'or '.join(f"{much} {kind.replace('dps', 'DPS')}{f' with {n} skill levels' if n else ''}{f' and {x}% Critical Hit Chance' if x else ''} " for n, x, much in ways).strip()
