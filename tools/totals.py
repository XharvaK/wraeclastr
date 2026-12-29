"""What adds up from the parts of an import: resistances, Spirit, Attributes and what asks for them, XP. The import has no character
sheet, so this is the quick way, good for judging a hundred market listings. Life, hits and damage come from engine.py.
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acts, character, core, gamelog, reference, tables  # noqa: E402
from character import clean, lines_of  # noqa: E402

ELEMENTS = ('Fire', 'Cold', 'Lightning', 'Chaos')
SHORT = {'Str': 'Strength', 'Dex': 'Dexterity', 'Int': 'Intelligence'}
CAP = 75
SETS = {1: ('Weapon', 'Offhand'), 2: ('Weapon2', 'Offhand2')}
TATTOOS = ('Helmet', 'Body Armour', 'Body Armour', 'Glove', 'Boot')  # the places on the skin, in the order of the import and of Path of Building
XP = os.path.join(core.ROOT, 'display', 'xp_table.json')


def worn_items(c, weapon_set=1):
    """Gear and jewels that count with that weapon set. Charms and flasks only work for moments, so they are left out."""
    idle = SETS[3 - weapon_set]
    return [i for i in (c.get('equipment') or []) + (c.get('jewels') or []) if i.get('inventoryId') not in (*idle, 'Flask')]


def by_level(line, level):
    """"-1 to Spirit per 2 Levels" at level 89 is "-44 to Spirit". Every other line stays as it is."""
    m = re.fullmatch(r'([+-])(\d+) to (.+?) per (?:(\d+) )?Levels?', line.strip())
    return f'{m[1]}{int(m[2]) * (level // int(m[4] or 1))} to {m[3]}' if m else line


def tattooed(it):
    """What a rune on the skin of a Martial Artist gives. The import keeps all it could do, "Armour: +18% to Cold Resistance" next to what it does in a
    weapon. Until Dec 29, 2026 those lines were passed over here, so a character with 90% Cold counted as 3% short, and the hunts looked for Cold."""
    kinds = ('Armour', TATTOOS[it['x']]) if it.get('x', 9) < len(TATTOOS) else ('Armour',)
    return [text for where, _, text in (x.partition(': ') for x in lines_of(it)) if text and where.removesuffix('s') in kinds]


def mod_lines(c, cls, weapon_set=1):
    """Every stat line that counts on that weapon set: gear, jewels, passives."""
    out, shaman = [], character.bonded(c)
    for it in worn_items(c, weapon_set):
        if it.get('inventoryId') == 'Chakra': out += tattooed(it); continue
        for line in lines_of(it):
            if not line.startswith('Bonded'): out.append(line)
            elif shaman: out.append(line.partition(':')[2].strip())
    for _, _, stats in character.passives(c, cls, weapon_set):
        for s in stats: out += clean(s).split('\n')
    return [by_level(x, c.get('level') or 1) for x in out]


def resistances(lines, act):
    total, cap = dict.fromkeys(ELEMENTS, 0), dict.fromkeys(ELEMENTS, CAP)
    for line in lines:
        m = re.fullmatch(r'([+-]\d+)% to (.+?) Resistances?', line.strip())
        if not m: continue
        what = m[2]
        hit = [e for e in ELEMENTS if e in what]
        if 'Elemental' in what: hit = list(ELEMENTS[:3])
        elif what in ('all', 'all Maximum'): hit = list(ELEMENTS)
        for e in hit: (cap if 'aximum' in what else total)[e] += int(m[1])
    out, less = [], acts.penalty(act)
    immune = {e for e in ELEMENTS if any(re.match(rf'Immune to {e} Damage\b', x) for x in lines)}
    for e in ELEMENTS:
        if e in immune: out.append(dict(element=e, gear=total[e], real=100, shown=100, cap=100, short=0, goal=100, under=0, immune=True)); continue
        real, goal = total[e] + (0 if e == 'Chaos' else less), cap[e] if e == 'Chaos' else min(acts.goal(act), cap[e]) if act < core.ENDGAME else cap[e]
        out.append(dict(element=e, gear=total[e], real=real, shown=min(real, cap[e]), cap=cap[e], short=max(cap[e] - real, 0), goal=goal, under=max(goal - real, 0), immune=False))
    return out, less


def said(r, key='real'): return f"{r['element']} immune" if r['immune'] else f"{r['element']} {r[key]}%"


def number_of(it, name):
    """A number from the head of an item: Spirit, Armour, Evasion Rating, Energy Shield."""
    p = next((p for p in it.get('properties') or [] if clean(p.get('name')) == name and p.get('values')), None)
    return int(re.sub(r'\D', '', p['values'][0][0]) or 0) if p else 0


def spirit(c, cls, weapon_set=1):
    """Sceptres carry Spirit in their head, with everything on them counted in. Everywhere else it is a line."""
    flat = inc = 0
    sceptre = [i for i in worn_items(c, weapon_set) if number_of(i, 'Spirit')]
    lines = mod_lines({**c, 'equipment': [i for i in c.get('equipment') or [] if i not in sceptre]}, cls, weapon_set)
    for line in lines:
        m = re.fullmatch(r'([+-]\d+) to Spirit', line.strip())
        if m: flat += int(m[1])
        m = re.fullmatch(r'(\d+)% (increased|reduced) Spirit', line.strip())
        if m: inc += int(m[1]) * (1 if m[2] == 'increased' else -1)
    total = (flat + sum(number_of(i, 'Spirit') for i in sceptre)) * (100 + inc) // 100
    better = sum(int(m[1]) for m in (re.fullmatch(r'(\d+)% increased (?:Spirit )?Reservation Efficiency(?: of Skills)?', l.strip()) for l in lines) if m)
    used = sum(reserved(g, better) for g in c.get('skills') or [])
    return dict(total=total, reserved=used, spare=total - used)


def reserved(g, better=0):
    """The Spirit a skill and its supports take. The gem prints it without its quality, which makes some of them cheaper. better: efficiency from elsewhere, in percent."""
    n = 0
    for x in [g] + (g.get('socketedItems') or []):
        for p in x.get('properties') or []:
            if 'Reservation' in clean(p.get('name')) and p.get('values'):
                m = re.search(r'\d+', p['values'][0][0])
                if m and 'Spirit' in p['values'][0][0]: n += int(m[0])
    better += character.quality(g) * (tables.load().get('efficiency') or {}).get(g.get('typeLine'), 0)
    return int(n / (1 + better / 100) + .5)


def attributes(lines, cls):
    base = reference.classes().get(cls)
    if not base: return None
    total = dict(Strength=base['str'], Dexterity=base['dex'], Intelligence=base['int'])
    more = dict.fromkeys(total, 0)
    for line in lines:
        m = re.fullmatch(r'([+-]\d+) to (.+)', line.strip())
        n = m or re.fullmatch(r'(\d+)% (increased|reduced) (.+)', line.strip())
        if not n: continue
        target, val = (m[2], int(m[1])) if m else (n[3], int(n[1]) * (1 if n[2] == 'increased' else -1))
        for k in total:
            if target in ('all Attributes', 'Attributes') or re.fullmatch(r'(?:\w+(?:, | and ))*' + k + r'(?:(?:, | and )\w+)*', target): (total if m else more)[k] += val
    return {k: int(v * (100 + more[k]) / 100 + .5) for k, v in total.items()}  # rounded the way Path of Building does


def required(x):
    """{attribute: amount} an item or gem asks for, as the import states it."""
    r = {clean(p.get('name')): p['values'][0][0] for p in x.get('requirements') or [] if p.get('values')}
    return {full: int(re.sub(r'\D', '', r.get(k) or r.get(full) or '') or 0) for k, full in SHORT.items()}


def asks_level(x):
    """The character level an item or gem asks for. For a gem it says how high the gem itself is, without the bonus from gear."""
    for r in x.get('requirements') or []:
        if clean(r.get('name')) == 'Level' and r.get('values'): return int(re.search(r'\d+', str(r['values'][0][0]))[0])
    return 0


def attribute_needs(c, weapon_set=1):
    """What each Attribute has to reach on that weapon set, and for what. Supports cost 5 each, added up per Attribute (Path of Building, 1.0)."""
    idle, asks = SETS[3 - weapon_set], []
    for it in c.get('equipment') or []:
        if it.get('inventoryId') in idle: continue
        asks.append((it.get('name') or it.get('typeLine'), required(it)))
        asks += [(s.get('typeLine'), required(s)) for s in it.get('socketedItems') or [] if s.get('gemSockets') is not None]
    granted = {s.get('typeLine') for it in c.get('equipment') or [] for s in it.get('socketedItems') or []}
    asks += [(g.get('typeLine'), required(g)) for g in c.get('skills') or [] if g.get('typeLine') not in granted]
    supports, colour = dict.fromkeys(SHORT.values(), 0), tables.load()['colour']
    for g in c.get('skills') or []:
        for s in g.get('socketedItems') or []:
            a = colour.get(s.get('typeLine'))
            if a: supports[a] += 5
    asks.append(('your support gems', supports))
    return {a: max(((r[a], who) for who, r in asks), default=(0, ''), key=lambda x: x[0]) for a in SHORT.values()}, supports


def numbers(c, cls, act):
    """Everything that is added up from the parts, for one character state."""
    lines = mod_lines(c, cls)
    res, less = resistances(lines, act)
    sets = []
    for n in (1, 2):
        if n == 2 and not any(i.get('inventoryId') in SETS[2] for i in c.get('equipment') or []): break
        have = attributes(lines if n == 1 else mod_lines(c, cls, 2), cls)
        need, supports = attribute_needs(c, n)
        sets.append(dict(set=n, have=have, need={a: v[0] for a, v in need.items()}, why={a: v[1] for a, v in need.items()}, supports=supports))
    return dict(resistances=res, penalty=less, spirit=spirit(c, cls), attributes=sets)


def number_traps(n):
    """Things that are broken or one step from it, in plain words."""
    out = []
    if n['spirit']['spare'] < 0: out.append(f"Spirit is {-n['spirit']['spare']} over the limit, so a buff will switch off")
    for s in n['attributes']:
        for a, need in s['need'].items() if s['have'] else ():
            if s['have'][a] < need: out.append(f"{a} on weapon set {s['set']}: {s['have'][a]}, but {s['why'][a]} needs {need}")
    return out


def shortages(n):
    """{attribute: how many points are missing, on the worse of the two weapon sets}"""
    out = {}
    for s in n['attributes']:
        for a, need in s['need'].items() if s['have'] else ():
            if need > s['have'][a]: out[a] = max(out.get(a, 0), need - s['have'][a])
    return out


def least(n, attribute): return min((s['have'].get(attribute, 0) for s in n['attributes'] if s['have']), default=0)


def attribute_need(level, share):
    """What a skill gem asks of one Attribute (Path of Building's formula)."""
    n = int((5 + (level - 3) * 1.7) * (share / 100) ** 0.9 + 0.5) + 4 if share else 0
    return n if n >= 8 else 0


def gem_wants(c):
    """What the gems in use will ask of each Attribute at the highest level this character can use, and that gem level: ({attribute: points}, level).

    Taking off a piece that carries an Attribute can close that door without anything turning off today."""
    t, lv, out = tables.load(), c.get('level') or 1, dict.fromkeys(SHORT.values(), 0)
    best = max((k for k, x in enumerate(t['levels'], 1) if x <= lv), default=0)
    if not best: return out, 0
    for g in c.get('skills') or []:
        row = t['gems'].get(g.get('typeLine'))
        if not row or not g.get('inventoryId') or g.get('corrupted'): continue
        for a, full in SHORT.items(): out[full] = max(out[full], attribute_need(t['levels'][best - 1], row[a]))
    return out, best


def closes(before, after, wants):
    """{attribute: points} a change of gear takes away that the next gem level needs. What is short already does not count."""
    return {a: need - least(after, a) for a, need in wants[0].items() if least(after, a) < need <= least(before, a)} if wants[1] else {}


def tight(n):
    """Where the next support gem of that colour would not fit."""
    s = n['attributes'][0]
    return [f"{a}: supports use {s['supports'][a]} of {s['have'][a]}, so no room for another {a} support" for a in SHORT.values() if s['supports'][a] and s['have'][a] < s['supports'][a] + 5] if s['have'] else []


def effects(old, new):
    """What a change did to the totals, in plain words. "Under" always means under the goal of the act."""
    out = []
    for a, b in zip(old['resistances'], new['resistances']):
        if a['immune'] != b['immune']: out.append(f"{'now' if b['immune'] else 'no longer'} immune to {b['element']}")
        elif a['real'] != b['real']:
            fell = b['under'] and not a['under'] and b['element'] != 'Chaos'
            out.append(f"{b['element']} {a['real']}% to {b['real']}%" + (f", now UNDER the {b['goal']}% this act asks for" if fell and b['goal'] < b['cap'] else ', now UNDER the cap' if fell else ' (capped)' if not b['short'] else f" ({b['under']} short of {b['goal']})" if b['under'] else ''))
    if old['spirit']['spare'] != new['spirit']['spare']: out.append(f"Spirit left {old['spirit']['spare']} to {new['spirit']['spare']}")
    x, y = old['attributes'][0]['have'], new['attributes'][0]['have']
    return out + [f'{a} {x[a]} to {y[a]}' for a in SHORT.values() if x[a] != y[a]] if x and y else out


# ---------- XP and points ----------

_xp = {}


def xp_table():
    if not _xp: _xp.update({int(k): v for k, v in core.read_json(XP, {}).get('total_xp_at_level', {}).items()})
    return _xp


def xp(level, experience):
    """How far into the level, in percent."""
    t = xp_table()
    if level not in t or level + 1 not in t: return None
    return round(100 * (experience - t[level]) / (t[level + 1] - t[level]), 1) if t[level] <= (experience or 0) < t[level + 1] else None


def ahead(c):
    """The character with the level from the game's own log, while the import is still behind.

    GGG's server hands out a new level minutes late, the log has it at once. Only for the level, the XP bar and the pace: points, gear and passives stay with the import."""
    gamelog.update()
    up = next((e for e in reversed(gamelog._state['events']) if e[1] == 'level'), None)
    start = xp_table().get(int(up[2])) if up else None
    return dict(c, level=int(up[2]), experience=start, logged=up[0]) if start is not None and int(up[2]) > (c.get('level') or 1) else c


def spent_points(c):
    """Passive points on the tree. With two weapon sets some points count twice in the import but cost once: each set has points of its own."""
    walked = lambda ids: [i for i in ids if reference.adj().get(i) and not reference.nodes()[i]['ascendancy_id'] and not reference.nodes()[i]['quest'] and not reference.nodes()[i]['start']]
    sets = character.weapon_sets(c)
    own = set().union(*sets.values())
    return len(walked(character.allocated(c) - own)) + max(len(walked(s)) for s in sets.values())


def points_over_level(c):
    """Points on the tree more than one for each level. Below zero: that many of the levels were never spent."""
    return spent_points(c) - ((c.get('level') or 1) - 1)


def quest_points(c):
    """Passive points from quests that are on the tree already: everything walked, minus one per level."""
    return min(max(points_over_level(c), 0), acts.QUEST_POINTS[-1])


def ascension_points(c): return sum(1 for i in character.allocated(c) if (reference.nodes().get(i) or {}).get('ascendancy_id') and not reference.nodes()[i]['start'] and reference.nodes()[i]['stats'])
