"""Reads an import: the character as GGG's server hands it to Path of Building. Skills, supports, items, passives, and what changed
between two of them. There are no sheet totals in it (Life, Spirit, resistances): totals.py and engine.py work those out.
"""
import functools, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reference  # noqa: E402

FIRST = ('implicit', 'rune', 'enchant', 'explicit')  # the order lines are read in, any other kind comes after these
SOMETIMES = ('utilityMods', 'bondedMods')  # what a charm or flask does while it runs, and what a rune would do for a Shaman
SLOT_NAMES = {'Weapon2': 'Weapon set 2', 'Offhand2': 'Offhand set 2', 'BodyArmour': 'Body armour', 'Helm': 'Helmet', 'Ring2': 'Second ring', 'PassiveJewels': 'Jewel'}


@functools.lru_cache(20000)
def clean(s): return re.sub(r'\[([^\]|]*\|)?([^\]]*)\]', r'\2', s or '')  # the same lines come again in every import and every count


def load(path):
    with open(path, encoding='utf-8-sig') as f: d = json.load(f)
    return d.get('character', d)


def class_of(c): return re.sub(r'\d+[a-z]?$', '', c.get('class') or '')  # Monk3 is a Monk
def ascendancy_of(c): return reference.ascendancy(c.get('class'))


def bonded(c):
    """Lines that start with "Bonded:" only work for a Shaman."""
    return ascendancy_of(c) == 'Shaman'


def text_of(m): return clean(m if isinstance(m, str) else m.get('description'))


def lines(it):
    """[(kind, words)] of every stat line on an item. The game files them by where they came from (implicit, explicit, rune, enchant), and a patch
    can add a kind. So whatever it calls a list of lines is read here, and nothing else picks its own kinds."""
    kinds = [k[:-4] for k in it if k.endswith('Mods') and k not in SOMETIMES]
    return [(k, x.strip()) for k in sorted(kinds, key=lambda k: FIRST.index(k) if k in FIRST else len(FIRST)) for m in it[k + 'Mods'] or [] for x in text_of(m).split('\n') if x.strip()]


def lines_of(it): return [x for _, x in lines(it)]


def grants(it):
    """[(skill, level)] an item brings along."""
    found = [re.fullmatch(r'(?:Level (\d+) )?(.+)', clean(str(s['values'][0][0]))) for s in it.get('grantedSkills') or [] if s.get('values') and s['values'][0]]
    return [(m[2], int(m[1] or 0)) for m in found if m]


def weapon_sets(c):
    """{1: passives only that weapon set uses, 2: ...}"""
    out = {1: set(), 2: set()}
    for k, v in ((c.get('passives') or {}).get('specialisations') or {}).items():
        n = re.match(r'set(\d)', k)
        if n: out.setdefault(int(n[1]), set()).update(v)
    return out


def allocated(c, weapon_set=None):
    """The ids of all passives, or only those that count with one weapon set."""
    both = set((c.get('passives') or {}).get('hashes') or [])
    return both.union(*(s for n, s in weapon_sets(c).items() if weapon_set in (None, n)))


def gem_level(g):
    v = next((p['values'][0][0] for p in g.get('properties') or [] if clean(p.get('name')) == 'Level' and p.get('values') and p['values'][0]), '?')
    return re.sub(r'\D*(\d+).*', r'\1', str(v))


def quality(x):
    """Quality of a gem or item, 0 when it has none."""
    for p in x.get('properties') or []:
        if clean(p.get('name')) == 'Quality' and p.get('values') and p['values'][0]:
            m = re.search(r'\d+', str(p['values'][0][0]))
            return int(m[0]) if m else 0
    return 0


def skills(c):
    return [dict(where=g.get('inventoryId') or 'item-granted', name=g.get('typeLine'), level=gem_level(g), quality=quality(g), sockets=[x.get('typeLine') for x in g.get('socketedItems') or []], total=len(g.get('gemSockets') or []))
            for g in c.get('skills') or []]


def items(c):
    # Jewels sit in a list of their own. Flasks and charms share one slot name, so pos keeps them apart.
    out = []
    for it in (c.get('equipment') or []) + (c.get('jewels') or []):
        props = [clean(p['name']) + ' ' + '/'.join(str(v[0]) for v in p['values'] if v) for p in it.get('properties') or [] if p.get('values')]
        out.append(dict(slot=it.get('inventoryId'), pos=it.get('x') or 0, quality=quality(it), name=it.get('name'), base=it.get('typeLine'), rarity=it.get('rarity'), ilvl=it.get('ilvl'), props=props,
                        mods=lines_of(it) + [text_of(m) for m in it.get('utilityMods') or []], runes=[x.get('typeLine') for x in it.get('socketedItems') or []],
                        granted=[clean(str(x['values'][0][0])) for x in it.get('grantedSkills') or [] if x.get('values') and x['values'][0]]))
    return out


def passives(c, cls, weapon_set=None):
    """[(id, name, stats)] as this class sees them, with the choice that was made where there is one."""
    chosen, out = (c.get('passives') or {}).get('skill_overrides') or {}, []
    for h in sorted(allocated(c, weapon_set)):
        o = chosen.get(str(h))
        if o: out.append((h, o.get('name'), o.get('stats') or []))
        elif h in reference.nodes(): out.append((h, *reference.display(h, cls)))
        else: out.append((h, f'a passive the database does not know ({h})', []))
    return out


def slot_label(it):
    s = it['slot'] or 'Item'
    return ('Charm' if 'Charm' in (it['base'] or '') else 'Flask') if s == 'Flask' else SLOT_NAMES.get(s, s)


def item_label(it): return ' '.join(x for x in ((it['name'] or '').strip(), (it['base'] or '').strip()) if x)


def changes(a, b):
    """Every difference between an older and a newer import, as [{kind, text}]."""
    cls, out = class_of(b), []
    add = lambda kind, text, **k: out.append(dict(kind=kind, text=text, **k))
    if a.get('name') != b.get('name'): add('character', f"Different character: {a.get('name')}, now {b.get('name')}")
    if a.get('class') != b.get('class'): add('character', f"Ascended: {ascendancy_of(b)}" if ascendancy_of(b) and not ascendancy_of(a) else f"Class changed from {a.get('class')} to {b.get('class')}")
    if a.get('level') != b.get('level'): add('level', f"Level {a.get('level')} to {b.get('level')}")
    elif a.get('experience') != b.get('experience'): add('xp', f"{(b.get('experience') or 0) - (a.get('experience') or 0):+,} XP")
    pa, pb = ({r[0]: r for r in passives(c, cls)} for c in (a, b))
    quest = lambda h: (reference.nodes().get(h) or {}).get('quest')
    for h in sorted(set(pb) - set(pa)): add('quest reward' if quest(h) else 'passive', f"{'Quest reward' if quest(h) else 'Allocated'}: {pb[h][1]}" if quest(h) else f'Allocated {pb[h][1]}', id=h)
    for h in sorted(set(pa) - set(pb)): add('passive', f'Refunded {pa[h][1]}', id=h)
    for h in sorted(set(pa) & set(pb)):
        if pa[h][1] != pb[h][1]: add('passive', f'Switched {pa[h][1]} to {pb[h][1]}', id=h)
    sa, sb = ({s['name']: s for s in skills(c)} for c in (a, b))
    for n in sorted(set(sa) | set(sb), key=str):
        x, y = sa.get(n), sb.get(n)
        if x is None: add('skill', f"New skill {n} (level {y['level']})"); continue
        if y is None: add('skill', f'Removed skill {n}'); continue
        if x['level'] != y['level']: add('skill', f"{n} level {x['level']} to {y['level']}")
        if x['quality'] != y['quality']: add('quality', f"{n} quality {x['quality']}% to {y['quality']}%")
        if x['total'] != y['total']: add('socket', f"{n} support sockets {x['total']} to {y['total']}")
        gone, new = [s for s in x['sockets'] if s not in y['sockets']], [s for s in y['sockets'] if s not in x['sockets']]
        if new and gone: add('support', f"{n}: {', '.join(new)} in, {', '.join(gone)} out")
        elif new: add('support', f"{n}: added {', '.join(new)}")
        elif gone: add('support', f"{n}: removed {', '.join(gone)}")
    ia, ib = ({(i['slot'], i['pos']): i for i in items(c)} for c in (a, b))
    for k in sorted(set(ia) | set(ib), key=str):
        x, y = ia.get(k), ib.get(k)
        if x is None: add('item', f'{slot_label(y)}: equipped {item_label(y)}'); continue
        if y is None: add('item', f'{slot_label(x)}: took off {item_label(x)}'); continue
        if (x['name'], x['base']) != (y['name'], y['base']): add('item', f'{slot_label(y)}: {item_label(y)} replaced {item_label(x)}'); continue
        if x['quality'] != y['quality']: add('item', f"{item_label(y)} quality {x['quality']}% to {y['quality']}%")
        if x['runes'] != y['runes']: add('item', f"{item_label(y)} sockets now {', '.join(y['runes']) or 'empty'}")
        elif x['mods'] != y['mods']:
            new, gone = [m for m in y['mods'] if m not in x['mods']], [m for m in x['mods'] if m not in y['mods']]
            add('item', f'{item_label(y)} mods changed' + (f", now has {'; '.join(new)}" if new else '') + (f", lost {'; '.join(gone)}" if gone else ''))
    return out
