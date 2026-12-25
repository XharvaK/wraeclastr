"""Slots, item types and bases: what a slot is called in an import, on the trade site and in the database, which bases this character
can wear, and what an ordinary good item for a slot would look like right now.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, reference, tables  # noqa: E402

# weapon type as players say it: (type and subtype in the database, category on the trade site, two hands)
WEAPONS = {'Quarterstaff': ('Quarterstaff', None, 'weapon.warstaff', True), 'Staff': ('Staff', None, 'weapon.staff', True), 'Wand': ('Wand', None, 'weapon.wand', False), 'Sceptre': ('Sceptre', None, 'weapon.sceptre', False),
           'Bow': ('Bow', None, 'weapon.bow', True), 'Crossbow': ('Crossbow', None, 'weapon.crossbow', True), 'Spear': ('Spear', None, 'weapon.spear', False), 'Talisman': ('Talisman', None, 'weapon.talisman', True),
           'One Hand Mace': ('One Hand Mace', None, 'weapon.onemace', False), 'Two Hand Mace': ('Two Hand Mace', None, 'weapon.twomace', True), 'One Hand Axe': ('One Hand Axe', None, 'weapon.oneaxe', False), 'Two Hand Axe': ('Two Hand Axe', None, 'weapon.twoaxe', True),
           'One Hand Sword': ('One Hand Sword', None, 'weapon.onesword', False), 'Two Hand Sword': ('Two Hand Sword', None, 'weapon.twosword', True), 'Flail': ('Flail', None, 'weapon.flail', False), 'Claw': ('Claw', None, 'weapon.claw', False),
           'Dagger': ('Dagger', None, 'weapon.dagger', False), 'Trap': ('Trap', None, 'weapon.trap', True)}
CASTING = ('Staff', 'Wand', 'Sceptre')  # these hit nobody themselves
SHIELD_TYPES = ('Shield', 'Tower Shield', 'Targe', 'Crest Shield')
OFFHANDS = {'Shield': 'armour.shield', 'Tower Shield': 'armour.shield', 'Targe': 'armour.shield', 'Crest Shield': 'armour.shield', 'Buckler': 'armour.buckler', 'Focus': 'armour.focus', 'Quiver': 'armour.quiver'}
# word for a hunt: (slot in the import, type in the database, category on the trade site)
SLOTS = {'boots': ('Boots', 'Boots', 'armour.boots'), 'gloves': ('Gloves', 'Gloves', 'armour.gloves'), 'helmet': ('Helm', 'Helmet', 'armour.helmet'), 'body armour': ('BodyArmour', 'Body Armour', 'armour.chest'), 'belt': ('Belt', 'Belt', 'accessory.belt'),
         'amulet': ('Amulet', 'Amulet', 'accessory.amulet'), 'ring': ('Ring', 'Ring', 'accessory.ring'), 'second ring': ('Ring2', 'Ring', 'accessory.ring'), 'weapon': ('Weapon', None, None), 'offhand': ('Offhand', None, None), 'jewel': ('PassiveJewels', 'Jewel', 'jewel')}
OTHER_WORDS = {'body': 'body armour', 'chest': 'body armour', 'helm': 'helmet', 'ring 2': 'second ring', 'shield': 'offhand', 'buckler': 'offhand', 'focus': 'offhand', 'quiver': 'offhand', 'necklace': 'amulet'}
WORD = {v[0]: k for k, v in SLOTS.items()}
# type in the database: what the modifiers in tables.json call it
TAGS = {'Boots': 'boots', 'Gloves': 'gloves', 'Helmet': 'helmet', 'Body Armour': 'body_armour', 'Shield': 'shield', 'Tower Shield': 'shield', 'Targe': 'shield', 'Crest Shield': 'shield', 'Buckler': 'buckler', 'Belt': 'belt', 'Amulet': 'amulet', 'Ring': 'ring', 'Quiver': 'quiver', 'Focus': 'focus', 'Jewel': 'jewel'}
ARMOUR = ('Boots', 'Gloves', 'Helmet', 'Body Armour', 'Shield', 'Tower Shield', 'Targe', 'Crest Shield', 'Buckler')
SPECIAL = re.compile(r'^(Runeforged|Runemastered|Rune)\b|Breach|Unset')  # not what drops from an ordinary monster

_bases = {}


def bases():
    """{name: dict(name, type, subtype, level, hidden, and everything Path of Building knows)}"""
    if not _bases:  # filled in one step: the page asks from several threads, and nobody may get half of it
        found = {}
        for name, kind, sub, level, hidden, raw in reference.rows('SELECT name, type, subtype, level, hidden, json FROM bases'):
            if not hidden or name not in found: found[name] = dict(json.loads(raw), name=name, type=kind, subtype=sub, level=level, hidden=bool(hidden))
        _bases.update(found)
    return _bases


def base_of(it):
    """The base of an item from an import. Magic items carry their affixes in the name."""
    for name in (it.get('baseType'), it.get('typeLine')):
        if name in bases(): return bases()[name]
    line = it.get('typeLine') or ''
    return max((b for n, b in bases().items() if n in line), key=lambda b: len(b['name']), default=None)


def weapon_type(base):
    """'Quarterstaff' for a Razor Quarterstaff, None for what is no weapon."""
    if not base: return None
    return next((n for n, (kind, sub, *_) in WEAPONS.items() if base['type'] == kind and (base.get('subtype') == sub or sub is None and base.get('subtype') is None)), None)


def dps(base):
    """Damage a second of a plain weapon base, every damage type and its critical hits."""
    w = base.get('weapon') or {}
    hit = sum(v for k, v in w.items() if re.fullmatch(r'(Physical|Fire|Cold|Lightning|Chaos)(Min|Max)', k)) / 2
    return hit * w.get('AttackRateBase', 1) * (1 + w.get('CritChanceBase', 0) / 100)


def defence(base):
    a = base.get('armour') or {}
    return a.get('Armour', 0) + a.get('Evasion', 0) + 3 * a.get('EnergyShield', 0) + 3 * a.get('Ward', 0)  # an item carries about a third as much Energy Shield or Runic Ward


def needs(base): return {k: (base.get('req') or {}).get(k.lower(), 0) for k in ('Str', 'Dex', 'Int')}


def can_wear(base, level, have):
    """have: {'Str': 40, ...}. A few points short is one travel passive, not a reason to look away."""
    return base['level'] <= level and all(n <= have.get(k, 0) + 5 for k, n in needs(base).items())


def kinds():
    """The armour kinds of the build as the database writes them: 'Evasion/Energy Shield'."""
    mine = [d.lower() for d in core.profile()['build']['defences']]
    return '/'.join(w for w in ('Armour', 'Evasion', 'Energy Shield', 'Runic Ward') if w.lower() in mine)


def best_base(kind, level, have, sub=None):
    """The strongest ordinary base of that type somebody of this level can wear."""
    fit = [b for b in bases().values() if (b['type'] in SHIELD_TYPES if kind == 'Shield' else b['type'] == kind) and not b['hidden'] and not SPECIAL.search(b['name']) and can_wear(b, level, have) and (sub is None or (b.get('subtype') or '') == sub)]
    if not fit and sub and '/' in sub: return best_base(kind, level, have, sub.split('/')[0])  # mixed bases start a little later
    return max(fit, key=lambda b: (defence(b), b['level'], b['name']), default=None)


def weapon_bases(it, level, have):
    """Better bases for this weapon: same type, more damage, and at most one level away. [(base, damage against now in percent)], best first."""
    now = base_of(it); kind = weapon_type(now)
    if not kind or not dps(now): return []
    fit = [b for b in bases().values() if weapon_type(b) == kind and not b['hidden'] and not SPECIAL.search(b['name']) and b['level'] <= level + 1 and can_wear(dict(b, level=0), level, have) and dps(b) > 1.03 * dps(now)]
    return sorted(((b, round(100 * (dps(b) / dps(now) - 1))) for b in fit), key=lambda x: (-x[1], x[0]['name']))


def base_category(base):
    """The trade-site category for one base dict."""
    if not base: return None
    if base['type'] == 'Shield' and base.get('subtype') == 'Evasion': return 'armour.buckler'
    kind = weapon_type(base)
    return WEAPONS[kind][2] if kind else OFFHANDS.get(base['type']) or next((c for _, t, c in SLOTS.values() if t == base['type']), None)


def category(slot, c):
    """Where the trade site keeps things for that slot of this character."""
    if SLOTS[slot][2]: return SLOTS[slot][2]
    worn = next((i for i in c.get('equipment') or [] if i.get('inventoryId') == SLOTS[slot][0]), None)
    base = base_of(worn) if worn else None
    if slot == 'offhand':
        if base: return base_category(base)
        kind = next(iter(core.profile()['build']['offhand']), None)
        return OFFHANDS.get(kind) or (WEAPONS[kind][2] if kind in WEAPONS and not WEAPONS[kind][3] else None)
    kind = (weapon_type(base) if base else None) or next((w for w in core.profile()['build']['weapon'] if w in WEAPONS), None)
    return WEAPONS[kind][2] if kind else None


_kinds = {}


def in_category(category):
    """Every base the trade site files under that name."""
    if not _kinds:
        found = {}
        for b in bases().values():
            where = base_category(b)
            if where and not b['hidden']: found.setdefault(where, []).append(b)
        _kinds.update(found)
    return _kinds.get(category) or []


def tags_in(category): return set().union(*map(all_tags, in_category(category)))
def called(category): return next((n.lower() for n, w in WEAPONS.items() if w[2] == category), None) or next((n.lower() for n, c in OFFHANDS.items() if c == category), None) or next(n for n, v in SLOTS.items() if v[2] == category)  # 'wand', 'shield', 'ring'


def tag(base):
    """What the modifiers call this kind of item."""
    kind = weapon_type(base)
    return {'Quarterstaff': 'warstaff', 'One Hand Mace': 'mace', 'Two Hand Mace': 'mace', 'One Hand Axe': 'axe', 'Two Hand Axe': 'axe', 'One Hand Sword': 'sword', 'Two Hand Sword': 'sword'}.get(kind, (kind or '').lower()) if kind else TAGS.get(base['type'], '')


def all_tags(base):
    """Every tag a modifier may ask for. PoB keeps them with the base."""
    return {k for k, v in (base.get('tags') or {}).items() if v and k != 'default' and not k.startswith('genesis_tree')} | {tag(base)}  # those roll only on what a league crafts


def rolls(base, level):
    """[(pattern, prefix or suffix, group, an ordinary roll)] of the modifiers that can be on this base for somebody of this level.

    An ordinary roll is the low end of the tier that drops since a few levels: what a normal good item has, not what a dream item has. So never the
    very best tier there is: from level 85 on that would make four perfect lines, and such a quarterstaff cost 15 Divine (Dec 24, 2026)."""
    out, tags = [], all_tags(base)
    for text, m in tables.load()['mods'].items():
        fit = [t for t in m['tiers'] if t[0] <= max(level - 4, 1) and tags & set(t[3])]
        if not fit: continue
        lows = sorted({t[1] for t in m['tiers'] if tags & set(t[3])}); low = max(t[1] for t in fit)
        out.append((text, m['kind'], m['group'], lows[-2] if len(lows) > 1 and low == lows[-1] else low))
    return out


def text_with(pattern, *numbers):
    """The pattern with numbers in it: 'Adds # to # Fire damage to Attacks' and 9 is 'Adds 7 to 11 ...'."""
    n = pattern.count('#')
    if len(numbers) == 1 and n == 2 and pattern.startswith(('Adds', 'Allies')): numbers = (max(round(numbers[0] * .75), 1), max(round(numbers[0] * 1.25), 2))
    numbers = iter([*numbers, *[numbers[-1]] * n])
    return re.sub('#', lambda _: f'{next(numbers):g}', pattern)
