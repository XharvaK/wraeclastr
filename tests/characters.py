"""Made-up characters in the shape of a real import, one for each kind of build and each part of the game. Nobody plays them.

    made('witch')   the import of the Witch
    ALL             what the tests go through

Their passives are roads to real notables of their class, their gems and bases come from the reference database, so they are characters
the game would allow. Names, items and choices are invented.
"""
import copy, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), 'tools'), os.path.join(os.path.dirname(HERE), 'db')]
import acts, gear, pretend, reference, tables, totals  # noqa: E402

LEAGUE = 'Test League'
SPIRIT = 'Spirit'


def gem(name, slot, level, supports=(), sockets=None, spirit=0, support_spirit=0):
    """A skill gem with its supports. level is the gem's own level."""
    t = tables.load(); asks = t['levels'][level - 1]; share = t['gems'].get(name, {})
    needs = {k: totals.attribute_need(asks, share.get(k, 0)) for k in ('Str', 'Dex', 'Int')}
    def support(s, k):
        return dict(id=f'{name}-{s}', name='', typeLine=s, baseType=s, support=True, ilvl=0, frameType=4, frameTypeId='Gem', socket=k, inventoryId=None, properties=[pretend.prop('Reservation', f'{support_spirit} Spirit')] if support_spirit else [])
    return dict(id=f'gem-{name}', name='', typeLine=name, baseType=name, support=False, ilvl=0, frameType=4, frameTypeId='Gem', inventoryId='SkillSlots', x=slot, y=0, identified=True,
                properties=[pretend.prop('Level', level)] + ([pretend.prop('Reservation', f'{spirit} [Spirit]')] if spirit else []), requirements=[pretend.prop('Level', asks)] + [pretend.prop(k, v) for k, v in needs.items() if v],
                gemSockets=['W'] * (sockets or max(len(supports), 2)), socketedItems=[support(s, k) for k, s in enumerate(supports)])


def worn(base, slot, lines=(), rarity='Rare', name='Some Thing', quality=0, sockets=0, runes=(), skill=None, x=0):
    """A piece of gear on a real base, with the numbers in its head that the game would print."""
    b = gear.bases()[base]; more = []
    a, w = b.get('armour') or {}, b.get('weapon') or {}
    for key, head in (('Armour', 'Armour'), ('Evasion', 'Evasion Rating'), ('EnergyShield', 'Energy Shield'), ('Ward', 'Runic Ward')):
        if a.get(key): more.append((head, a[key]))
    if a.get('BlockChance'): more.append(('Block chance', f"{a['BlockChance']}%"))
    if w: more += [(f'{t} Damage', f"{w[t + 'Min']}-{w[t + 'Max']}") for t in ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos') if w.get(t + 'Min')] + [('Critical Hit Chance', f"{w.get('CritChanceBase', 0)}%"), ('Attacks per Second', w['AttackRateBase'])]
    if b.get('spirit'): more.append((SPIRIT, b['spirit']))
    it = pretend.item(base, slot, lines, rarity, name, quality, b['level'], needs=gear.needs(b), sockets=sockets, runes=runes, more=more, x=x)
    if skill: it['grantedSkills'] = [dict(name='Grants Skill', values=[[f'Level {skill[1]} {skill[0]}', 25]], displayMode=0)]
    return it


def tree(cls, level, act, attribute, left=(), short=0):
    """(passives, choices) of somebody who spent every point: roads to the nearest notables, one after the other, and the quest rewards of the
    acts before. attribute is chosen on every travel passive. left: areas whose reward was walked past. short: points not spent."""
    have = {i for i, n in reference.nodes().items() if cls in n['start']}
    points = level - 1 + acts.owed_points(act) - short
    while points > 0:
        ways = reference.near(have, cls, 14).values()
        way = min(ways, key=lambda v: (len(v[1]), v[0]))[1][:points]
        have |= set(way); points -= len(way)
    choice = {str(i): dict(name=attribute, stats=[f'+5 to {attribute}']) for i in have if reference.nodes()[i]['attribute']}
    have |= {i for r in acts.REWARDS if r[0] < act and r[2] not in left for i in r[5]}
    return sorted(have), choice


def character(name, cls, level, passives, equipment, skills, code=None, xp=0):
    passives, choices = passives
    t = totals.xp_table()
    return dict(character=dict(id='test-' + name, name=name, realm='poe2', **{'class': code or cls}, league=LEAGUE, level=level, experience=t.get(level, 0) + xp, equipment=equipment, skills=skills, jewels=[],
                               passives=dict(hashes=passives, specialisations={}, skill_overrides=choices, jewel_data={}, quest_stats=[]), metadata=dict(version='1.0.0')))


def flasks(life, mana): return [worn(life, 'Flask', (), 'Magic', x=0), worn(mana, 'Flask', (), 'Magic', x=1)]


def sorceress():
    """Level 11 in Act 1: a caster with a wand and little else. One quest reward left behind, one empty socket."""
    return character('Testa', 'Sorceress', 11, tree('Sorceress', 11, 1, 'Intelligence'), [
        worn('Bone Wand', 'Weapon', ('24% increased Spell Damage',), 'Magic', skill=('Bone Blast', 3)), worn('Twig Focus', 'Offhand', (), 'Normal'), worn('Tattered Robe', 'BodyArmour', ('+15 to maximum Life',), 'Magic'),
        worn('Iron Ring', 'Ring', ('+8% to Fire Resistance', '+12 to maximum Mana')), *flasks('Lesser Life Flask', 'Lesser Mana Flask')], [gem('Spark', 0, 3, (), 2), gem('Frost Bomb', 1, 2, (), 1)], xp=900)


def witch():
    """Level 36 in Act 3: minions with a sceptre, buffs that eat Spirit, no Fire Resistance, The King in the Mists never visited."""
    return character('Testor', 'Witch', 36, tree('Witch', 36, 3, 'Intelligence', left=('Freythorn',)), [
        worn('Rattling Sceptre', 'Weapon', ('Allies in your Presence deal 41% increased Damage', '+1 to Level of all Minion Skills'), skill=('Skeletal Warrior Minion', 9)), worn('Plated Raven Crest Shield' if 'Plated Raven Crest Shield' in gear.bases() else SHIELD, 'Offhand', ('+22 to maximum Life',)),
        worn(gear.best_base('Body Armour', 30, dict(Str=20, Dex=20, Int=90), 'Energy Shield')['name'], 'BodyArmour', ('+44 to maximum Life', '+18% to Cold Resistance'), sockets=1), worn(gear.best_base('Helmet', 26, dict(Str=20, Dex=20, Int=90), 'Energy Shield')['name'], 'Helm', ('+21 to maximum Life', '+1 to Level of all Minion Skills')),
        worn(gear.best_base('Boots', 20, dict(Str=20, Dex=20, Int=90), 'Energy Shield')['name'], 'Boots', ('10% increased Movement Speed', '+14% to Lightning Resistance')), worn('Rawhide Belt', 'Belt', ('+25 to maximum Life',)),
        worn('Lapis Amulet' if 'Lapis Amulet' in gear.bases() else 'Azure Amulet', 'Amulet', ('+16 to Intelligence', '+20 to maximum Mana')), worn('Sapphire Ring', 'Ring', ('+14 to maximum Life', '+11% to Cold Resistance')), *flasks('Greater Life Flask', 'Greater Mana Flask')],
        [gem('Skeletal Sniper', 0, 8, ('Minion Mastery',) if 'Minion Mastery' in SUPPORTS else (), 3), gem('Raise Zombie', 1, 7, (), 2), gem('Skeletal Arsonist', 2, 7, (), 2)], xp=30000)


def ranger():
    """Level 57 in Act 5: a bow, Evasion, ascended, resistances that will not do for Act 6."""
    return character('Testine', 'Ranger', 57, tree('Ranger', 57, 5, 'Dexterity', short=2), [
        worn(best('Bow', 45), 'Weapon', ('88% increased Physical Damage', 'Adds 11 to 21 Physical Damage'), quality=10), worn('Broadhead Quiver', 'Offhand', ('Adds 6 to 10 Physical Damage to Attacks', '+31 to maximum Life')),
        worn(gear.best_base('Body Armour', 50, dict(Str=20, Dex=130, Int=20), 'Evasion')['name'], 'BodyArmour', ('+80 to maximum Life', '+24% to Fire Resistance'), sockets=2, runes=('Lesser Iron Rune', 'Lesser Iron Rune')),
        worn(gear.best_base('Helmet', 50, dict(Str=20, Dex=130, Int=20), 'Evasion')['name'], 'Helm', ('+50 to maximum Life', '+22% to Cold Resistance')), worn(gear.best_base('Gloves', 50, dict(Str=20, Dex=130, Int=20), 'Evasion')['name'], 'Gloves', ('+41 to maximum Life', '9% increased Attack Speed')),
        worn(gear.best_base('Boots', 50, dict(Str=20, Dex=130, Int=20), 'Evasion')['name'], 'Boots', ('20% increased Movement Speed', '+26% to Lightning Resistance')), worn('Ruby Ring', 'Ring', ('+20% to Cold Resistance', '+28 to maximum Life'), name='One'), worn('Topaz Ring', 'Ring2', ('+18% to Fire Resistance',), name='Two'),
        worn('Rawhide Belt', 'Belt', ('+60 to maximum Life',)), worn('Jade Amulet', 'Amulet', ('+22 to Dexterity', '+30 to maximum Life')), *flasks('Grand Life Flask', 'Grand Mana Flask')],
        [gem('Lightning Arrow', 0, 11, (), 3), gem('Snipe', 1, 10, (), 2), gem("Sniper's Mark", 2, 9, (), 2)], code='Ranger1', xp=200000)


def warrior():
    """Level 78 in maps: a two-handed mace, Armour and Life, capped Fire and Cold, Lightning far under, a Spirit limit that is broken."""
    have = dict(Str=230, Dex=30, Int=30)
    piece = lambda kind: gear.best_base(kind, 70, have, 'Armour')['name']
    return character('Testus', 'Warrior', 78, tree('Warrior', 78, 7, 'Strength'), [
        worn(best('Two Hand Mace', 70), 'Weapon', ('140% increased Physical Damage', 'Adds 30 to 55 Physical Damage'), quality=20), worn(piece('Body Armour'), 'BodyArmour', ('+120 to maximum Life', '+38% to Fire Resistance', '+31% to Cold Resistance'), quality=20),
        worn(piece('Helmet'), 'Helm', ('+90 to maximum Life', '+35% to Fire Resistance', '+22% to Cold Resistance')), worn(piece('Gloves'), 'Gloves', ('+80 to maximum Life', '+36% to Cold Resistance', '+12 to Strength')), worn(piece('Boots'), 'Boots', ('30% increased Movement Speed', '+75 to maximum Life', '+36% to Fire Resistance')),
        worn('Plate Belt', 'Belt', ('+110 to maximum Life', '+33% to Cold Resistance')), worn('Crimson Amulet' if 'Crimson Amulet' in gear.bases() else 'Amber Amulet', 'Amulet', ('+22 to Strength', '+70 to maximum Life')), worn('Ruby Ring', 'Ring', ('+60 to maximum Life', '+30% to Fire Resistance'), name='One'),
        worn('Sapphire Ring', 'Ring2', ('+55 to maximum Life', '+14% to Lightning Resistance'), name='Two'), *flasks('Ultimate Life Flask', 'Ultimate Mana Flask')],
        [gem('Boneshatter', 0, 16, (), 4), gem('Earthquake', 1, 15, (), 3), gem('Scavenged Plating', 2, 14, (), 2, spirit=130)], code='Warrior1', xp=9000000)


def best(kind, level): return max((b for b in gear.bases().values() if b['type'] == kind and not b['hidden'] and b['level'] <= level and not gear.SPECIAL.search(b['name'])), key=lambda b: (b['level'], b['name']))['name']


MAKE = dict(sorceress=sorceress, witch=witch, ranger=ranger, warrior=warrior)
ALL = tuple(MAKE)
ACT = dict(sorceress=1, witch=3, ranger=5, warrior=7)
BUILD = dict(sorceress=dict(style=['spell'], main_skills=['Spark'], weapon=['Wand'], offhand=['Focus'], defences=['energy shield'], damage=['lightning']),
             witch=dict(style=['minion'], main_skills=['Skeletal Sniper'], weapon=['Sceptre'], offhand=['Shield'], defences=['energy shield'], damage=['physical']),
             ranger=dict(style=['ranged'], main_skills=['Lightning Arrow'], weapon=['Bow'], offhand=['Quiver'], defences=['evasion'], damage=['physical', 'lightning']),
             warrior=dict(style=['melee'], main_skills=['Boneshatter'], weapon=['Two Hand Mace'], defences=['armour'], damage=['physical']))
_made = {}


def made(kind):
    if not _made:
        global SUPPORTS, SHIELD
        SUPPORTS = {n for n, in reference.rows("SELECT name FROM gems WHERE kind = 'support'")}
        SHIELD = gear.best_base('Shield', 24, dict(Str=60, Dex=30, Int=60), 'Armour/Energy Shield')['name']
        _made.update({k: f() for k, f in MAKE.items()})
    return _made[kind]


def with_road(kind, name):
    """That character with the way to a notable or keystone taken as well, however many points it costs."""
    c = copy.deepcopy(made(kind)); me = c['character']; cls = character_class(me)
    goal = next(i for i in reference.nodes() if reference.display(i, cls)[0] == name)
    me['passives']['hashes'] = sorted({*me['passives']['hashes'], *reference.path(set(me['passives']['hashes']), goal, cls)})
    return c


def with_lines(kind, slot, *lines):
    """That character with more stat lines on what it wears in a slot."""
    c = copy.deepcopy(made(kind)); it = next(i for i in c['character']['equipment'] if i['inventoryId'] == slot)
    it['explicitMods'] = it['explicitMods'] + [dict(description=x) for x in lines]
    return c


def character_class(c): return ''.join(x for x in c['class'] if not x.isdigit())
