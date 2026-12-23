"""Where the market keeps a stat, for every kind of item and class, against a pretend market (stall.py) that finds nothing in the wrong place."""
import copy, json

import pytest

C = dict(level=60, equipment=[])


@pytest.fixture(scope='module')
def m(data):
    """The tools and the pretend market, once the tables are there."""
    import characters, gear, hunt, market, stall, totals
    class M: pass
    M.characters, M.gear, M.hunt, M.market, M.stall, M.totals = characters, gear, hunt, market, stall, totals
    characters.made('witch')
    M.chest = gear.best_base('Body Armour', 60, dict(Str=20, Dex=20, Int=150), 'Energy Shield')['name']
    M.gloves = gear.best_base('Gloves', 60, dict(Str=20, Dex=150, Int=20), 'Evasion')['name']
    return M


@pytest.fixture
def at(m, monkeypatch, tmp_path):
    """at(stock, slot, category, ...) is what a hunt reads from a market with that stock: (names in the order they came, the first search, the stall)."""
    monkeypatch.setattr(m.market, 'FILE', str(tmp_path / 'lines.json')); monkeypatch.setattr(m.market, '_book', {})
    def go(stock, category, want=(), must=None, worn=None, lines=()):
        s = m.stall.Stall(*stock, lines=lines); monkeypatch.setattr(m.hunt, 'call', s)
        spec = dict(category=category, ask=100, want=[m.hunt.understood(w, category) for w in want])
        found, *_ = m.hunt.gather(spec, C, {m.hunt.understood(k, category): v for k, v in (must or {}).items()}, worn)
        return [r['item']['name'] for r, _ in found], (s.searches() or [None])[0], s
    return go


# ---------- the three places ----------

@pytest.mark.parametrize('word, category, place, ask', [
    ('fire', 'accessory.ring', 'total', 'pseudo.pseudo_total_fire_resistance'), ('strength', 'armour.shield', 'total', 'pseudo.pseudo_total_strength'), ('life', 'jewel', 'total', 'pseudo.pseudo_total_life'),
    ('evasion', 'armour.gloves', 'printed', 'ev'), ('energy shield', 'armour.focus', 'printed', 'es'), ('block', 'armour.shield', 'printed', 'block'), ('runic ward', 'armour.helmet', 'printed', 'ward'),
    ('spirit', 'weapon.sceptre', 'printed', 'spirit'), ('dps', 'weapon.bow', 'printed', 'dps'), ('physical dps', 'weapon.twomace', 'printed', 'pdps'), ('sockets', 'weapon.wand', 'printed', 'rune_sockets'),
    ('spirit', 'armour.chest', 'line', 'explicit.stat_3981240776'), ('spirit', 'accessory.amulet', 'line', 'explicit.stat_3981240776'), ('evasion', 'accessory.ring', 'line', 'explicit.stat_2144192055'),
    ('energy shield', 'accessory.amulet', 'line', 'explicit.stat_3489782002'), ('armour', 'accessory.belt', 'line', 'explicit.stat_809229260'), ('rarity', 'accessory.ring', 'line', 'explicit.stat_3917489142')])
def test_each_stat_has_its_place(m, word, category, place, ask):
    got = m.market.where(word, category)
    assert got[0] == place and (got[1] if place != 'line' else got[1][0][0]) == ask


def test_spirit_on_a_body_armour_is_found(m, at):
    """The search that came back empty for weeks: Spirit is printed on a sceptre, on a body armour it is a line."""
    stock = [m.stall.listing(1, 'armour.chest', m.chest, 'BodyArmour', ('+48 to Spirit', '+60 to maximum Life')), m.stall.listing(2, 'armour.chest', m.chest, 'BodyArmour', ('+90 to maximum Life',))]
    names, first, s = at(stock, 'armour.chest', ['spirit'], {'spirit': 40})
    assert names == ['Find 1'] and 'equipment_filters' not in first['query']['filters']
    wrong = copy.deepcopy(first); wrong['query']['stats'] = []; wrong['query']['filters']['equipment_filters'] = {'filters': {'spirit': {'min': 40}}}
    assert s('POST', '/x', wrong)['total'] == 0, 'the pretend market is as silent about it as the real one'


def test_a_sceptre_and_a_shield(m, at):
    """A Witch with minions: Spirit from the head of a sceptre, Block and Energy Shield from the head of a shield."""
    stock = [m.stall.listing(1, 'weapon.sceptre', 'Rattling Sceptre', 'Weapon', ('+1 to Level of all Minion Skills',)), m.stall.listing(2, 'weapon.wand', 'Bone Wand', 'Weapon')]
    names, first, _ = at(stock, 'weapon.sceptre', ['spirit', 'level of all minion skills'], {'spirit': 100})
    assert names == ['Find 1'] and first['query']['filters']['equipment_filters']['filters']['spirit']['min'] >= 100
    names, first, _ = at([m.stall.listing(3, 'armour.shield', m.characters.SHIELD, 'Offhand', ('+20% to Fire Resistance',))], 'armour.shield', ['fire'], {'block': 20})
    assert names == ['Find 3'] and first['query']['filters']['equipment_filters']['filters'] == {'block': {'min': 20}}


def test_a_line_from_another_origin_counts(m, at):
    """The same words as an implicit, a rune or a fractured line have ids of their own. One of them has to reach the number."""
    fractured = m.stall.listing(3, 'accessory.amulet', 'Jade Amulet', 'Amulet', [('+35 to Spirit', 'fractured.stat_3981240776')])
    stock = [m.stall.listing(1, 'accessory.amulet', 'Jade Amulet', 'Amulet', implicit=('+12 to Spirit',)), m.stall.listing(2, 'accessory.amulet', 'Jade Amulet', 'Amulet', ('+30 to Spirit',)), fractured]
    assert set(at(stock, 'accessory.amulet', ['spirit'], {'spirit': 10})[0]) == {'Find 1', 'Find 2', 'Find 3'}
    assert set(at(stock, 'accessory.amulet', ['spirit'], {'spirit': 25})[0]) == {'Find 2', 'Find 3'}


# ---------- lines that are filed in an odd way ----------

def test_a_line_the_other_way_around(m, at):
    """ "20% reduced" of something is "-20% increased" to the market: a most, on a number below zero, smallest first."""
    line = 'reduced Slowing Potency of Debuffs on You'; boots = m.gear.best_base('Boots', 60, dict(Str=20, Dex=20, Int=150), 'Energy Shield')['name']
    stock = [m.stall.listing(n, 'armour.boots', boots, 'Boots', (f'{k}% {line}',)) for n, k in ((1, 12), (2, 31), (3, 22))]
    names, first, s = at(stock, 'armour.boots', [line], {line: 20})
    assert set(names) == {'Find 2', 'Find 3'}
    asked = [x for g in first['query']['stats'] for x in g['filters']]
    assert asked and all(x['value'] == {'max': -20} for x in asked)
    assert s.searches()[1]['sort'] == {'stat.explicit.stat_924253255': 'asc'} and s('POST', '/x', s.searches()[1])['result'][0] == 'id2', 'the most of it first'
    assert m.market.has(stock[1]['item'], line, 'armour.boots') == 31 and m.market.amount(stock[1]['item'], line.replace('reduced', 'increased')) == -31


@pytest.mark.parametrize('line, category, right, wrong', [
    ('increased Attack Speed', 'weapon.warstaff', '210067635', '681332047'), ('increased Attack Speed', 'weapon.bow', '210067635', '681332047'),
    ('increased Attack Speed', 'armour.gloves', '681332047', '210067635'), ('increased Attack Speed', 'armour.quiver', '681332047', '210067635'),
    ('to Accuracy Rating', 'weapon.spear', '691932474', '803737631'), ('to Accuracy Rating', 'accessory.ring', '803737631', '691932474'),
    ('increased Critical Hit Chance', 'weapon.dagger', '2375316951', '587431675'), ('increased Critical Hit Chance', 'armour.helmet', '587431675', '2375316951'),  # twins the market does not mark
    ('more Spell Damage', 'weapon.staff', '2886964002', '586295982'), ('more Spell Damage', 'weapon.wand', '586295982', '3217704906'), ('more Spell Damage', 'armour.focus', '3217704906', '2886964002')])
def test_twins(m, line, category, right, wrong):
    """Some lines have a twin with the same words that sits on other items. Sorting only works by the one that is really there."""
    ids = [i for i, _ in m.market.where(line, category)[1]]
    assert ids[0] == f'explicit.stat_{right}' and not any(i.endswith(wrong) for i in ids)


def test_the_fastest_gloves_come_first(m, at):
    plain, own = 'explicit.stat_681332047', 'explicit.stat_210067635'
    stock = [m.stall.listing(n, 'armour.gloves', m.gloves, 'Gloves', [(f'{k}% increased Attack Speed', plain)], price=n) for n, k in ((1, 5), (2, 14), (3, 9))]
    _, _, s = at(stock, 'armour.gloves', ['increased Attack Speed'])
    assert s('POST', '/x', s.searches()[1])['result'] == ['id2', 'id3', 'id1'] and own not in json.dumps(s.searches())


# ---------- words ----------

def test_a_part_of_a_line_will_do(m):
    f = m.market.meaning
    assert f('cast speed', 'weapon.wand') == '#% increased Cast Speed' and f('level of all minion skills', 'weapon.sceptre') == '+# to Level of all Minion Skills'
    assert f('spell damage', 'weapon.wand') == '#% more Spell Damage' and f('spell damage', 'accessory.amulet') == '#% increased Spell Damage', 'the one that rolls there'
    assert f('spirit', 'armour.chest') == 'spirit' and f('Increased MANA regeneration rate', 'accessory.ring') == '#% increased Mana Regeneration Rate'
    assert f('reduced slowing potency of debuffs on you', 'armour.boots') == '#% reduced Slowing Potency of Debuffs on You'


def test_every_modifier_on_every_kind_of_item_is_understood(m):
    """What rolls on a crossbow, a focus or a belt can be asked for there."""
    import tables
    kinds, bad = {v[2] for v in (*m.gear.SLOTS.values(), *m.gear.WEAPONS.values()) if v[2]} | set(m.gear.OFFHANDS.values()), []
    for category in kinds:
        tags = m.gear.tags_in(category)
        for text, x in tables.load()['mods'].items():
            if not tags & {t for tier in x['tiers'] for t in tier[3]}: continue
            word = m.market.meaning(m.market.SHORT.get(text, text).lower(), category)
            if not word or not m.market.where(word, category): bad.append((category, text))
    assert len(kinds) > 25 and not bad


@pytest.mark.parametrize('word, category, words', [('block', 'accessory.ring', 'No ring can have block'), ('dps', 'weapon.wand', 'No wand can have dps'), ('sockets', 'accessory.belt', 'No belt can have sockets'), ('physical dps', 'armour.focus', 'No focus can have physical dps')])
def test_an_impossible_word_stops_the_hunt(m, at, word, category, words):
    with pytest.raises(m.hunt.Stop, match=words): at([], category, [word])


def test_an_unknown_word_stops_the_hunt_with_close_ones(m, at):
    with pytest.raises(m.hunt.Stop, match='knows no line "increased manna regenration rate".*Close to it: .*Mana Regeneration Rate'): at([], 'accessory.ring', ['increased manna regenration rate'])


def test_a_line_from_a_new_patch(m, at):
    """Path of Building does not have it yet, so the market is asked for its own list. Once a day at most."""
    new = [dict(id='explicit', entries=[dict(id='explicit.stat_77', text='#% increased Moon Cheese', type='explicit')])]
    m.stall.known()['explicit.stat_77'] = '#% increased Moon Cheese'
    item = m.stall.listing(1, 'accessory.ring', 'Iron Ring', 'Ring', [('8% increased Moon Cheese', 'explicit.stat_77')])
    names, _, s = at([item], 'accessory.ring', ['increased Moon Cheese'], lines=new)
    assert names == ['Find 1'] and [p for _, p, _ in s.calls].count('/api/trade2/data/stats') == 1
    assert json.load(open(m.market.FILE, encoding='utf-8'))['asked'] and not m.market.can_learn()


# ---------- several Attributes at once ----------

def needy(m):
    """A Witch whose ring holds up three things: her belt needs its Strength, her boots its Dexterity, her helmet its Intelligence."""
    c = copy.deepcopy(m.characters.made('witch')['character']); piece = {i['inventoryId']: i for i in c['equipment']}
    piece['Ring']['explicitMods'] = [dict(description=x) for x in ('+15 to Strength', '+14 to Dexterity', '+13 to Intelligence')]
    have = m.totals.numbers(c, 'Witch', 3)['attributes'][0]['have']
    for slot, a in (('Belt', 'Strength'), ('Boots', 'Dexterity'), ('Helm', 'Intelligence')): piece[slot]['requirements'] = [r for r in piece[slot]['requirements'] if r['name'] == 'Level'] + [m.characters.pretend.prop(a, have[a])]
    return c, piece['Ring']


def test_several_attributes_at_once(m, at, monkeypatch):
    """A ring that carries only one of the three cannot be worn. So the search asks how many of them it has to have, and nothing useless is read."""
    c, ring = needy(m); before = m.totals.numbers(c, 'Witch', 3)
    least = m.hunt.floors(c, 'Witch', 3, before, ring, 'Ring', 'accessory.ring')
    several = next(k for k in least if isinstance(k, tuple))
    assert set(several) == {'strength', 'dexterity', 'intelligence'} and least[several] == 3
    make = lambda n, *lines: m.stall.listing(n, 'accessory.ring', 'Iron Ring', 'Ring', lines)
    stock = [make(1, '+30 to Strength'), make(2, '+30 to Dexterity', '+30 to Intelligence'), make(3, '+12 to Strength', '+12 to Dexterity', '+12 to Intelligence'), make(4, '+14 to all Attributes')]
    s = m.stall.Stall(*stock); body = m.hunt.query(dict(category='accessory.ring', ask=100), C, {several: least[several]})
    assert s('POST', '/x', body)['result'] == ['id3', 'id4']
    assert s('POST', '/x', m.hunt.query(dict(category='accessory.ring', ask=100), C, least))['result'] == ['id3', 'id4']


def test_only_what_can_be_worn_is_asked_for(m):
    """A Witch gets no plate armour to read, and still what asks for no Attribute at all."""
    c, _ = needy(m); chest = next(i for i in c['equipment'] if i['inventoryId'] == 'BodyArmour'); before = m.totals.numbers(c, 'Witch', 3)
    can = m.hunt.can_carry(c, 'Witch', 3, before, chest); have = before['attributes'][0]['have']
    assert have['Strength'] <= can['str'] <= have['Strength'] + 10 and set(can) == {'str', 'dex', 'int'}
    plate = m.gear.best_base('Body Armour', 60, dict(Str=300, Dex=0, Int=0), 'Armour')['name']; assert m.gear.needs(m.gear.bases()[plate])['Str'] > can['str']
    make = lambda n, base, **more: m.stall.listing(n, 'armour.chest', base, 'BodyArmour', ('+48 to Spirit',), **more)
    stock = [make(1, plate), make(2, chest['baseType']), make(3, chest['baseType'], requirements=[]), make(4, chest['baseType'], requirements=[m.characters.pretend.prop('Level', 99)])]
    body = m.hunt.query(dict(category='armour.chest', ask=100, can=can), c, {'spirit': 40})
    assert m.stall.Stall(*stock)('POST', '/x', body)['result'] == ['id2', 'id3']


# ---------- reading an item ----------

def test_every_line_of_an_item_counts(m):
    """Whatever a patch calls a new kind of line. Only what a charm does while it runs and what a rune does for a Shaman stay out."""
    import character
    it = dict(m.stall.listing(1, 'armour.chest', m.chest, 'BodyArmour', ('+48 to Spirit',), runes=('+20 to maximum Life',), sockets=2)['item'], moonMods=['+5 to [Spirit|Spirit]', 'First\nSecond'], utilityMods=['+99 to Spirit'], bondedMods=['+99 to Spirit'], grantedSkills=[dict(name='Grants Skill', values=[['Level 7 Moon Dance', 25]])])
    lines = character.lines(it)
    assert ('moon', '+5 to Spirit') in lines and ('moon', 'Second') in lines and ('rune', '+20 to maximum Life') in lines and '+99 to Spirit' not in character.lines_of(it)
    assert m.market.has(it, 'spirit', 'armour.chest') == 53 and m.market.sockets(it) == 2 and character.grants(it) == [('Moon Dance', 7)]


def test_has_counts_where_the_search_asks(m):
    """The same number twice: what the pretend market compares, and what the hunt thinks the item has."""
    items = {'armour.chest': m.stall.listing(1, 'armour.chest', m.chest, 'BodyArmour', ('+48 to Spirit', '+31 to maximum Energy Shield', '+12% to Fire Resistance', '+9 to Strength'), sockets=2), 'accessory.ring': m.stall.listing(2, 'accessory.ring', 'Iron Ring', 'Ring', ('+90 to Evasion Rating', '+7 to all Attributes', '15% increased Rarity of Items found')),
             'weapon.sceptre': m.stall.listing(3, 'weapon.sceptre', 'Rattling Sceptre', 'Weapon'), 'weapon.bow': m.stall.listing(4, 'weapon.bow', m.characters.best('Bow', 45), 'Weapon', [('12% increased Attack Speed', 'explicit.stat_210067635')])}
    for category, x in items.items():
        for word in (*m.market.WORDS, 'increased attack speed'):
            asks = m.market.where(word, category)
            if not asks: continue
            there = m.stall.printed(x['item'], asks[1]) if asks[0] == 'printed' else m.stall.number(x['item'], asks[1]) if asks[0] == 'total' else next((n for i, _ in asks[1] for n in [m.stall.number(x['item'], i)] if n), 0)
            assert m.market.has(x['item'], word, category) == pytest.approx(there or 0, abs=.1), (word, category)
