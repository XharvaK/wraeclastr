"""The loot filter: what shows, how bright, and where the bar for gear is. With a small filter in the shape of NeverSink's and made up prices."""
import os, re

import pytest

import core, gear, hunt, looks, loot_filter as lf, prices, resale

LINE = 12
NS = '''#===
# [[0200]] Exotic Bases
#===

Show # $type->exoticbases $tier->superexoticbases !exotics_btier
	Rarity Normal Magic Rare
	BaseType == "Dusk Ring"
	SetFontSize 42
	SetTextColor 0 240 190 255
	PlayAlertSound 3 300

Show # $type->endgame->normalcraft->economy $tier->group1t1 !itemproperty_aecocraft
	ItemLevel >= 82
	Rarity Normal
	BaseType == "Gold Ring"
	SetFontSize 42

Show # $type->currency $tier->a !currency_a
	Class == "Stackable Currency"
	BaseType == "Divine Orb" "Chaos Orb" "Exalted Orb" "Orb of Alchemy" "Unpriced Orb"
	SetTextColor 255 255 255 255
	PlayAlertSound 1 300

Show # $type->currency $tier->verisium !xeno_c
	StackSize >= 150
	BaseType == "Verisium"
	SetFontSize 42

Hide # $type->currency $tier->supply !currency_supply4
	BaseType == "Scroll of Wisdom" "Chance Shard"
	SetFontSize 30

Show # $type->rest !utility_unknownitem
	SetFontSize 45
	SetTextColor 0 255 255 255
'''
NAMES = {'Heavy Belt', 'Silk Robe', 'Iron Ring', 'Leather Vest', 'Waystones', 'Life Flasks', 'Jewels', 'Emerald', 'Iron Rune'} | set(resale.CLASSES) | lf.known(NS)
STACK = {'Divine Orb': 300, 'Chaos Orb': 12, 'Exalted Orb': 1, 'Orb of Alchemy': 1.3, 'Iron Rune': 70, 'Verisium': .05, 'Scroll of Wisdom': .01, 'Chance Shard': .2, 'Uncut Skill Gem (Level 19)': 20}
UNIQUE = [['Headhunter', 'Heavy Belt', 90000, 30], ['Waistgate', 'Heavy Belt', 1, 970], ['Temporalis', 'Silk Robe', 600000, 5], ['Bristleboar', 'Leather Vest', 1, 900]]
NEED = dict(level=83, act=7, top=84, usable=18, gems={'Skill': [18, 16], 'Spirit': []}, polish=[], runes=[], flasks=[], points=8, armour={'gloves': ('Gloves', {'BaseArmour': 0, 'BaseEvasion': 100, 'BaseEnergyShield': 30})},
            weapons={}, hands=[], jewel=None, rings=[], loud=set(), orbs=set())


@pytest.fixture
def world(data, monkeypatch, tmp_path):
    p = core.load_toml(str(tmp_path / 'none.toml'), core.PROFILE_SHAPE); p['filter'].update(least='1 chaos', show=['Chance Shard'], hide=['Life Flasks', 'Scroll of Wisdom']); p['character']['league'] = 'Somewhere'
    monkeypatch.setattr(core, 'profile', lambda: p); monkeypatch.setattr(prices, 'FILE', str(tmp_path / 'prices.json')); monkeypatch.setattr(lf, 'PRICES', str(tmp_path / 'none.json')); monkeypatch.setattr(resale, 'FILE', str(tmp_path / 'resale.json'))
    core.write_json(prices.FILE, dict(at=1, league='Somewhere', divine=300, uniques=UNIQUE, stack={k: [v, 100, 'Runes' if 'Rune' in k else 'UncutGems' if 'Uncut' in k else 'Currency'] for k, v in STACK.items()}))
    return p


def answers(world, no, nobody=()):
    """The market as somebody who has many cheap ones of whatever has these words in it, none at all of what is in nobody, and only dear ones of the rest."""
    seen = []; has = lambda said, words: any(all(w in said for w in x) for x in words)
    def search(q):
        said = str(q); seen.append(q); return dict(total=0 if has(said, nobody) else 50 if has(said, no) or "'price': {'min'" in said else 2)
    hunt.search, back = search, hunt.search
    try: b = resale.Bar(LINE, online=True); d = b.everything()
    finally: hunt.search = back
    return b, d, seen


@pytest.fixture
def quick(monkeypatch): monkeypatch.setattr(resale, 'APART', 0); monkeypatch.setattr(hunt, 'wait_for', lambda n: 0); monkeypatch.setattr(core, 'read_json', (lambda real: lambda f, d=None: {} if f == hunt.CALLS else real(f, d))(core.read_json))


def test_conditions():
    B = lf.blocks_of(NS)
    assert lf.first(B, BaseType='Gold Ring', Class='Rings', ItemLevel=82)[0] and 'economy' in lf.first(B, BaseType='Gold Ring', Class='Rings', ItemLevel=82)[1]
    assert 'rest' in lf.first(B, BaseType='Gold Ring', Class='Rings', ItemLevel=81)[1] and not lf.first(B, BaseType='Scroll of Wisdom', Class='Stackable Currency')[0]
    for line, item, want in (('Rarity Normal Magic', dict(Rarity='Magic'), True), ('Rarity >= Rare', dict(Rarity='Unique'), True), ('Rarity Rare', dict(Rarity='Unique'), False), ('Sockets >= 3', dict(Sockets=2), False), ('AreaLevel < 70', {}, False),
                             ('BaseType "Uncut Skill Gem"', dict(BaseType='Uncut Skill Gem (Level 3)'), True), ('BaseType == "Uncut Skill Gem"', dict(BaseType='Uncut Skill Gem (Level 3)'), False), ('Corrupted False', {}, True), ('WaystoneTier 15', {}, False)):
        assert lf.fits(line, item) is want, line


def test_the_bar_asks_little_and_stops_early(world, quick):
    b, d, seen = answers(world, [("accessory.ring", "'min': 2, 'max': 2"), ("'armour'", 'unidentified_tier'), ('weapon.caster', "'min': 4"), ('Emerald',)])
    assert d['rare']['Rings'] == 3 and d['rare']['Armour'] is None and d['rare']['Casting weapons'] == 5 and d['rare']['Amulets'] == 2 and not d['jewels']['Emerald', 'rare'] and d['jewels']['Ruby', 'rare']
    assert len(seen) < 120 and len({str(q) for q in seen}) == len(seen) and not b.open, 'never the same question twice'
    again = resale.Bar(LINE); assert again.everything() == d and not again.open, 'the answers are kept'
    assert not resale.Bar(LINE * 3).asked, 'another least price, other answers'
    assert 'Rings: rare from tier 3' in resale.told(d, '1 chaos') and any('Armour: no rare one' in x for x in resale.told(d, '1 chaos'))


def test_both_sides_of_the_market(world):
    b = resale.Bar(LINE); q = lambda t: resale.key(dict(rarity='rare', kind='accessory.ring', tier=t, ilvl=resale.FROM))
    for t, under, over in ((5, 0, 2), (4, 1, 4), (3, 9, 24), (2, 9, 6)): b.d['known'][q(t)] = dict(under=under, over=over)
    assert [b.sells(rarity='rare', kind='accessory.ring', tier=t, ilvl=resale.FROM) for t in (5, 4, 3, 2)] == ['few', 'few', 'yes', 'no']
    assert b.ladder('rare', (5, 4, 3, 2))['Rings'] == 3, 'too few strong ones to tell, but the weaker ones sell'
    b.d['known'][q(3)] = dict(under=9); assert b.sells(rarity='rare', kind='accessory.ring', tier=3, ilvl=resale.FROM) is None and b.open


def test_nobody_trades_it(world, quick):
    b, d, _ = answers(world, [], [("'armour.quiver'",), ('Time-Lost Ruby',)])
    assert d['rare']['Quivers'] is None and d['magic']['Quivers'] is None and not d['jewels']['Time-Lost Ruby', 'rare'], 'none for less and none for more is no market'
    assert d['rare']['Rings'] == 2 and d['jewels']['Ruby', 'rare'] and not b.open


def test_only_what_sells(world, quick):
    answers(world, [("accessory.ring", "'min': 2, 'max': 2"), ("'armour'", 'unidentified_tier'), ('Emerald',), ('armour.gloves',)])
    B = lf.blocks_of(lf.ground(NEED, NAMES, NS) + '\n' + lf.paint(NS, 1))
    def step(**i):
        b = lf.first(B, **i); size = next((x for x in b[3] if x.startswith('SetFontSize')), '')
        return 'hidden' if not b[0] else 'yours' if 'yours' in b[1] else {'45': 'jackpot' if 'PlayEffect Red' in b[3] else 'great', '42': 'good', '37': 'small', '32': 'tiny'}[size.split()[1]]
    unique, orb = dict(Rarity='Unique', Class='Belts'), dict(Class='Stackable Currency')
    assert step(BaseType='Heavy Belt', **unique) == 'great', 'mostly junk with a jackpot in it'
    assert step(BaseType='Silk Robe', **unique) == 'jackpot' and step(BaseType='Leather Vest', **unique) == 'hidden'
    assert [step(BaseType='Iron Ring', Class='Rings', Rarity='Rare', UnidentifiedItemTier=t) for t in (0, 2, 3, 5)] == ['hidden', 'hidden', 'good', 'great']
    assert step(BaseType='Some Gloves', Class='Gloves', Rarity='Rare', UnidentifiedItemTier=5) == 'hidden' and step(BaseType='Some Gloves', Class='Gloves', Rarity='Rare', UnidentifiedItemTier=4, BaseEvasion=100, BaseEnergyShield=30) == 'yours'
    assert step(BaseType='Gold Ring', Class='Rings', ItemLevel=82) == 'good' and step(BaseType='Gold Ring', Class='Rings', ItemLevel=81) == 'hidden' and step(BaseType='Emerald', Class='Jewels', Rarity='Rare') == 'hidden'
    assert step(BaseType='Iron Ring', Class='Rings', Rarity='Rare', AreaLevel=30) != 'hidden', 'the acts are not maps'
    assert [step(BaseType=x, **orb) for x in ('Divine Orb', 'Chaos Orb', 'Exalted Orb', 'Chance Shard', 'Scroll of Wisdom')] == ['jackpot', 'good', 'small', 'tiny', 'hidden']
    assert step(BaseType='Exalted Orb', StackSize=12, **orb) == 'good' and step(BaseType='Exalted Orb', StackSize=11, **orb) == 'small' and step(BaseType='Verisium', StackSize=300, **orb) == 'good'
    assert step(BaseType='Unpriced Orb', **orb) == 'good', 'without a price nothing gets the full colour'
    assert step(BaseType='Iron Rune', Class='Augment') == 'great' and step(BaseType='Uncut Skill Gem', GemLevel=19) == 'good' and step(BaseType='Uncut Skill Gem', GemLevel=18) == 'yours' and step(BaseType='Uncut Skill Gem', GemLevel=10) == 'hidden'
    w = lambda t, a: step(BaseType=f'Waystone (Tier {t})', Class='Waystones', WaystoneTier=t, AreaLevel=a)
    assert (w(12, 70), w(12, 78), w(5, 74), w(16, 80), w(15, 79)) == ('good', 'small', 'hidden', 'great', 'good')


def test_every_orb(world):
    text = NS + '\nHide # $type->currency $tier->supply !x\n\tClass == "Stackable Currency"\n\tBaseType == "Dull Orb" "Alchemy Shard"\n'
    assert lf.orbs_hidden(text) == set(); world['filter']['show'] = ['Stackable Currency']
    n = {**NEED, 'orbs': lf.orbs_hidden(text)}; assert n['orbs'] == {'Dull Orb', 'Alchemy Shard', 'Chance Shard'}, 'what the player hides stays hidden'
    for made in (lf.ground(n, NAMES | lf.known(text), text), lf.layer({**n, 'act': 2}, dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}), NAMES | lf.known(text))):
        B = lf.blocks_of(made + '\n' + text); assert 'BaseType == "Stackable Currency"' not in made
        for x in ('Dull Orb', 'Alchemy Shard', 'Chance Shard'): assert lf.first(B, BaseType=x, Class='Stackable Currency', AreaLevel=80)[0], x


def test_gear_is_bought(world, monkeypatch):
    monkeypatch.setattr(lf, 'needs', lambda s=None: dict(NEED)); monkeypatch.setattr(lf, 'original', lambda k: NS + '\nShow # x\n\tClass == ' + ' '.join(f'"{x}"' for x in sorted(NAMES)) + '\n'); world['filter']['least'] = '1 chaos'
    lit = lambda: 'yours: gloves' in lf.compose()[0]
    assert lit(); world['filter']['own_gear'] = False; assert not lit()


def test_nothing_is_hidden_before_somebody_asked(world):
    B = lf.blocks_of(lf.ground(NEED, NAMES, NS) + '\n' + lf.paint(NS, 1))
    assert lf.first(B, BaseType='Iron Ring', Class='Rings', Rarity='Rare')[0] and not lf.first(B, BaseType='Leather Vest', Class='Body Armours', Rarity='Unique')[0]


def test_looks():
    lum = lambda c: sum(k * (x / 255 / 12.92 if x / 255 <= .03928 else ((x / 255 + .055) / 1.055) ** 2.4) for k, x in zip((.2126, .7152, .0722), c))
    get = lambda lines, key: next(tuple(map(int, x.split()[1:4])) for x in lines if x.startswith(key))
    for f in looks.FAMILIES:
        for s in range(5):
            l = looks.look(f, s); a, b = sorted((lum(get(l, 'SetTextColor')), lum(get(l, 'SetBackgroundColor'))), reverse=True)
            assert (a + .05) / (b + .05) >= 4.4, (f, s); assert any('PlayEffect' in x for x in l) == (s > 1) == any('Sound' in x for x in l), (f, s)
    for s in looks.GAME: assert os.path.getsize(os.path.join(looks.SOUNDS, s + '.mp3')) < 300000 and 1 <= looks.GAME[s] <= 16 and looks.VOLUME[s] <= 300
    two = looks.dress('Show # !exotics_btier\n\tRarity Normal Magic Rare\n\tClass == "Rings"\n\tSetFontSize 42\n\n', '0200')
    assert [m for m in re.findall(r'Rarity ([^\n]+)', two)] == ['Rare', 'Normal Magic'] and two.count('Class == "Rings"') == 2
    assert looks.dress('Show # !x\n\tClass == "Rings"\n\tSetBorderColor 0 0 0 255\n\tContinue\n', '0500').count('SetBorderColor') == 1, 'decorators stay as they are'
    ru = looks.dress('Show # !x\n\tRarity Rare Unique\n\tClass == "Rings"\n\tSetFontSize 42\n\n', '0500')
    assert re.findall(r'Rarity ([^\n]+)', ru) == ['Rare', 'Unique']
    gem_mix = looks.dress('Show # !gems1\n\tRarity Normal Magic Rare\n\tClass == "Skill Gems"\n\tSetFontSize 42\n\n', '2200')
    assert re.findall(r'Rarity ([^\n]+)', gem_mix) == ['Normal Magic Rare']


def test_filter_regressions(world, quick, tmp_path, monkeypatch):
    world['filter']['least'] = '2 chaos orbs'
    assert resale.least() == (24.0, '2 chaos orbs')
    for bad in ('0 chaos', '2', '2 unknownorb'):
        world['filter']['least'] = bad
        with pytest.raises(SystemExit): resale.least()
    world['filter']['least'] = '1 chaos'
    world['filter']['hide'] = ['Scroll of Wisdom', 'Iron Ring']
    # Wide Belt has mostly cheap drops plus a jackpot unique: must stay visible
    book = dict(at=1, league='Somewhere', divine=300, uniques=[*UNIQUE, ['Magebelt', 'Wide Belt', 400, 1], ['Cheap Belt', 'Wide Belt', 1, 999]],
                stack={k: [v, 100, 'UncutGems' if 'Uncut' in k else 'Currency'] for k, v in STACK.items()})
    assert lf.unique_steps(book, LINE)['Wide Belt'] == 3
    answers(world, [('accessory.ring', "'min': 2, 'max': 2")])
    extra = NAMES | {'Charms', 'Mana Flasks', 'Golden Charm', 'Ultimate Life Flask', 'Wide Belt'}
    B = lf.blocks_of(lf.ground(NEED, extra, NS) + '\n' + lf.paint(NS, 1))
    assert lf.first(B, BaseType='Golden Charm', Class='Charms', Rarity='Rare', AreaLevel=80)[0]
    assert lf.first(B, BaseType='Ultimate Life Flask', Class='Life Flasks', Rarity='Magic', AreaLevel=80)[0]
    assert not lf.first(B, BaseType='Scroll of Wisdom', Class='Stackable Currency', AreaLevel=80)[0]
    assert lf.first(B, BaseType='Iron Ring', Class='Rings', Rarity='Unique', AreaLevel=80)[0], 'hiding a gear base keeps uniques'
    sells = dict(unique={lf.LOUD: [], lf.WELL: []}, gem={'Skill': [19]}, stack={lf.LOUD: [], lf.WELL: []})
    lay = lf.layer({**NEED, 'act': 2, 'points': 2, 'ascend_muted': True}, sells, extra)
    assert 'Djinn Barya' not in lay and 'Inscribed Ultimatum' not in lay
    monkeypatch.setattr(lf.now, 'load_plan', lambda: (dict(muted=['Ascend again']), None))
    monkeypatch.setattr(lf.imports, 'newest', lambda: 'fake.json')
    monkeypatch.setattr(lf.character, 'load', lambda _: dict(level=80, equipment=[], skills=[], passives=dict(hashes=[])))
    assert lf.needs(dict(act=7, skills=[], gear=[], later=[], resistances=[], swaps=[]))['ascend_muted'] is True
    gem_b = lf.first(lf.blocks_of(lay), BaseType='Uncut Skill Gem (Level 19)', GemLevel=19)
    assert gem_b and any('Blue' in x for x in gem_b[3])
    # check() catches missing sound file next to filter
    filt = tmp_path / 'x.filter'; monkeypatch.setattr(lf, 'target', lambda: str(filt))
    filt.write_text('head\nbody\n', encoding='utf-8')
    assert 'sound' in (lf.check() or {}).get('key', '')


def test_only_mine_in_the_acts(world, monkeypatch):
    """Gear for other classes stays away from the first area on. What the build wears shows, plain pieces too while half of the slots are empty."""
    world['filter'].update(only_mine=True, least='', hide=[], show=[]); world['build'].update(defences=['evasion', 'energy shield'], weapon=['Dagger'], offhand=['Dagger'])
    sells = dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}); known = NAMES | {'Daggers', 'Traps', 'Spears', 'Gloves', 'Tower Shields'}
    need = {**NEED, 'act': 1, 'level': 3, 'top': 4, 'armour': {'gloves': ('Gloves', {'BaseArmour': 0, 'BaseEvasion': 9, 'BaseEnergyShield': 6})}, 'weapons': {'Dagger': ('Daggers', [], [])}}
    def shows(n, area=2, **item):
        b = lf.first(lf.blocks_of(lf.layer(n, sells, known)), AreaLevel=area, ItemLevel=area, **item); return None if b is None else b[0]
    for rarity in ('Normal', 'Magic', 'Rare'):
        for kind in ('Traps', 'Spears', 'Tower Shields'): assert shows(need, Class=kind, BaseType='x', Rarity=rarity) is False, (kind, rarity)
        assert shows(need, Class='Gloves', BaseType='x', Rarity=rarity, BaseArmour=15) is False
        for heads in (dict(BaseEvasion=9), dict(BaseEnergyShield=7), dict(BaseEvasion=5, BaseEnergyShield=4)): assert shows(need, Class='Gloves', BaseType='x', Rarity=rarity, **heads), (rarity, heads)
    assert shows(need, Class='Daggers', BaseType='x', Rarity='Magic') and shows(need, Class='Daggers', BaseType='x', Rarity='Rare') and shows(need, Class='Daggers', BaseType='x') is False
    assert shows({**need, 'top': 40}, Class='Gloves', BaseType='x', BaseEvasion=9) is False, 'later a plain one is junk'
    assert shows(need, Class='Spears', BaseType='x', Rarity='Unique') is None and shows(need, Class='Rings', BaseType='x') is None, "uniques and rings are NeverSink's"
    assert shows(need, area=70, Class='Spears', BaseType='x', Rarity='Rare') is None, 'a filter from the acts hides nothing in maps'
    world['filter']['only_mine'] = False; assert shows(need, Class='Spears', BaseType='x', Rarity='Rare') is None
    # The trap that a new Shadow carries in the second weapon set is not the build
    by = {gear.weapon_type(b): b['name'] for b in gear.bases().values() if gear.weapon_type(b) in ('Dagger', 'Trap') and b['level'] <= 1 and not b['hidden']}
    worn = [dict(inventoryId=slot, typeLine=by[t], baseType=by[t]) for slot, t in (('Weapon', 'Dagger'), ('Weapon2', 'Trap'))]
    monkeypatch.setattr(lf.imports, 'newest', lambda: 'fake.json'); monkeypatch.setattr(lf.character, 'load', lambda _: dict(level=3, equipment=worn, skills=[], passives=dict(hashes=[])))
    now_ = dict(act=1, skills=[], gear=[], later=[], resistances=[], swaps=[])
    assert list(lf.needs(now_)['weapons']) == ['Dagger']
    world['build'].update(weapon=[], offhand=[]); assert set(lf.needs(now_)['weapons']) == {'Dagger', 'Trap'}


def test_one_list_of_prices(world, monkeypatch, tmp_path):
    """Yesterday's prices against today's Chaos Orb took the sound off the Chaos Orb and hid good uniques. One filter counts with one list."""
    saved = str(tmp_path / 'auto' / 'saved.json'); monkeypatch.setattr(lf, 'PRICES', saved); today = prices.load()
    old = {**today, 'stack': {**today['stack'], 'Chaos Orb': [6, 100, 'Currency'], 'Iron Rune': [6.1, 100, 'Runes']}}
    core.write_json(saved, old); answers(world, [])
    def loud(name, **k): return any('AlertSound' in x for x in lf.first(lf.blocks_of(lf.ground(NEED, NAMES, NS, **k) + '\n' + lf.paint(NS, 1)), BaseType=name, Class='Stackable Currency', AreaLevel=80)[3])
    assert loud('Chaos Orb') and loud('Iron Rune'), 'the old prices with the old Chaos Orb'
    assert loud('Chaos Orb', book=today), "today's with today's"
    core.write_json(saved, {**old, 'league': 'Elsewhere'}); assert lf.made_with() == today
    # An update counts with today's prices, also the very first time, and the page is quiet right after it
    core.write_json(saved, old); path = str(tmp_path / 'game' / 'x.filter'); asked = []
    monkeypatch.setattr(lf, 'target', lambda: path); monkeypatch.setattr(core, 'Mine', lambda *p: str(tmp_path.joinpath(*p)))
    def compose(s=None, book=None): b = book or lf.made_with(); asked.append(b['stack']['Chaos Orb'][0]); return f"head\n{lf.ground(NEED, NAMES, NS, b)}", NEED, '3', '1'
    monkeypatch.setattr(lf, 'compose', compose); lf.install()
    assert asked == [12] and lf.made_with()['stack'] == today['stack'] and lf.check() is None


def test_the_note_says_what_changes(monkeypatch, tmp_path):
    """A thing that gets quieter is not one that lights up."""
    path = tmp_path / 'x.filter'; monkeypatch.setattr(lf, 'target', lambda: str(path)); monkeypatch.setattr(lf.looks, 'STEP', {}); monkeypatch.setattr(lf.os.path, 'getsize', lambda _: 1)
    monkeypatch.setattr(lf.os.path, 'exists', lambda p: True)
    block = lambda name, size, sound=False, show='Show': f'{show}\n\tBaseType == "{name}"\n\tSetFontSize {size}\n' + ('\tPlayAlertSound 1 300\n' if sound else '')
    def note(old, new): path.write_text('head\n' + old, encoding='utf-8'); monkeypatch.setattr(lf, 'compose', lambda s=None, book=None: ('head\n' + new,)); return lf.check()['b']
    assert note(block('Soul Core', 42, True), block('Soul Core', 37) + block('Soul Core', 30)) == 'It would calm down Soul Core'
    assert note(block('Soul Core', 42), block('Soul Core', 37, True)) == 'It would light up Soul Core'
    assert note(block('Soul Core', 42), block('Soul Core', 42, show='Hide')) == 'It would calm down Soul Core'
    assert note('', block('Soul Core', 42)) == 'It would light up Soul Core'
    assert note(block('Soul Core', 42), block('Soul Core', 42) + '\n').startswith('Your level or gems changed')


def test_plain_bases_have_to_sell(world):
    """A white Sacred Focus lay there lit up for days: NeverSink's list said it sells, the market had thousands of them for next to nothing."""
    text = NS.replace('BaseType == "Gold Ring"', 'BaseType == "Gold Ring" "Iron Ring"') + '\nShow # $type->endgame->normalcraft->economy $tier->group2 !x\n\tItemLevel >= 79\n\tRarity Normal\n\tBaseType == "Gold Ring" "Leather Vest"\n'
    b = resale.Bar(LINE); said = lambda base, il, under, over: b.d['known'].update({resale.key(dict(rarity='normal', base=base, ilvl=il)): dict(under=under, over=over)})
    said('Gold Ring', 79, 2815, 0); said('Gold Ring', 82, 6, 90); said('Leather Vest', 79, 0, 2)
    rated = lf.rated_bases(text)[0]; assert rated['Gold Ring'] == [79, 82]
    assert b.plain(rated) == {'Gold Ring': 82, 'Iron Ring': 82, 'Leather Vest': None}, 'only the high ones sell, nobody asked, too few to tell'
    core.write_json(resale.FILE, b.d); B = lf.blocks_of(lf.ground(NEED, NAMES, text) + '\n' + lf.paint(text, 1))
    lit = lambda base, il: lf.first(B, BaseType=base, Class='Rings', ItemLevel=il, AreaLevel=80)[0]
    assert lit('Gold Ring', 82) and not lit('Gold Ring', 81) and lit('Iron Ring', 82) and not lit('Leather Vest', 84)


def test_the_sound_and_the_page_say_the_same(world, quick, monkeypatch):
    """Edge of Confluence rang like something great and the page called it junk: NeverSink had no block for its base, so it was "unknown"."""
    import appraise
    b = dict(at=9e9, league='Somewhere', divine=300, stack={k: [v, 100, 'Currency'] for k, v in STACK.items()}, uniques=[*UNIQUE, ['Edge', 'Arced Blade', .9, 6962], ['Edge', 'Runeforged Arced Blade', 134, 43], ['Benevolence', 'Commander Sword', 481, 6895], ['No Such', 'Base Nobody Knows', 900, 50]])
    core.write_json(prices.FILE, b); text = NS + '\nShow # $type->uniques $tier->restex !utility_unknownitem\n\tRarity Unique\n\tSetFontSize 45\n\tPlayAlertSound 1 300\n'
    there = lf.unique_bases(b); assert {'Arced Blade', 'Commander Sword'} <= there and not there & {'Runeforged Arced Blade', 'Base Nobody Knows'}, 'only names of the game, or it refuses the filter'
    item = lambda name, base: appraise.read(f'Item Class: Swords\nRarity: Unique\n{name}\n{base}\n--------\nItem Level: 79\n')[0]; words = NAMES | there; loud, tiered = lf.rated(text)
    for made in (lf.ground(NEED, words, text, b), lf.layer({**NEED, 'act': 2}, lf.money(words, loud, tiered, b), words)):
        B = lf.blocks_of(made + '\n' + lf.paint(text, 1))
        for name, base, rings in (('Edge', 'Arced Blade', False), ('Benevolence', 'Commander Sword', True)):
            hit = lf.first(B, BaseType=base, Rarity='Unique', AreaLevel=80, Class='Swords'); said = appraise.judge(item(name, base))
            assert 'unknown' not in hit[1] and any('AlertSound' in x for x in hit[3]) == rings == ('ASK' in said[1]), (name, hit, said)
    assert 'runeforged ones ask 11 Chaos, 43 for sale' in appraise.judge(item('Edge', 'Arced Blade'))[-1]
    assert 'can also be Headhunter' in appraise.judge(item('Waistgate', 'Heavy Belt'))[-1], 'the sound was for the other one on that base'


def test_gear_has_a_bar_of_its_own(world, quick):
    """Orbs from 1 Chaos on, gear only from 5, and only what sells for that the way it drops."""
    world['filter']['least_gear'] = '5 chaos'; high = 5 * LINE
    assert resale.least() == (LINE, '1 chaos') and resale.least(gear=True) == (high, '5 chaos')
    book = dict(divine=300, uniques=[['Fine', 'Wide Belt', 80, 90], ['Dull', 'Wide Belt', 1, 10], ['Luck', 'Iron Ring', 280, 40], ['Junk', 'Iron Ring', 1, 60], ['Mage', 'Heavy Belt', 90000, 1], ['Waist', 'Heavy Belt', 1, 99], ['Cheap', 'Silk Robe', 20, 9]])
    assert lf.unique_steps(book, high, True) == {'Wide Belt': 2, 'Iron Ring': None, 'Heavy Belt': 3, 'Silk Robe': None}, 'four out of five, or a jackpot worth the gamble'
    assert lf.unique_steps(book, high)['Iron Ring'], 'without a bar of its own the average counts'
    rare = dict(divine=300, uniques=[['Astra', 'Stellar Amulet', 400, 13], ['Dud', 'Stellar Amulet', 1, 87], ['Gnash', 'Wide Belt', 60000, 1], ['Buckle', 'Wide Belt', 1, 999], ['Sin', 'Amethyst Ring', 170, 50], ['Flame', 'Amethyst Ring', 1, 50],
                                     ['Once', 'Iron Ring', 400, 1], ['Often', 'Iron Ring', 1, 99]])
    assert lf.unique_steps(rare, high, True) == {'Stellar Amulet': 2, 'Wide Belt': 2, 'Amethyst Ring': None, 'Iron Ring': None}, 'a big winner behind a cheap base shows, one that hardly ever comes does not'
    text = NS + '\nShow # $type->exoticbases $tier->x !x\n\tRarity Normal Magic Rare\n\tBaseType == "Dusk Ring" "Gloam Ring"\n'
    b = resale.Bar(high); key = lambda **q: resale.key(q)
    for t, under, over in ((5, 0, 30), (4, 2, 30), (3, 8, 12)): b.d['known'][key(rarity='rare', kind='accessory.ring', tier=t, ilvl=resale.FROM)] = dict(under=under, over=over)
    for r in ('normal', 'rare'): x = dict(any=1) if r == 'rare' else {}; b.d['known'][key(rarity=r, base='Dusk Ring', **x)] = dict(under=500 if x else 0, over=0); b.d['known'][key(rarity=r, base='Gloam Ring', **x)] = dict(under=0)
    assert b.sells(rarity='rare', kind='accessory.ring', tier=3, ilvl=resale.FROM) == 'yes', 'half of them for less is enough without a bar of its own'
    core.write_json(resale.FILE, b.d); names = NAMES | lf.known(text) | {'Charms', 'Golden Charm'}
    B = lf.blocks_of(lf.ground(NEED, names, text) + '\n' + lf.paint(text, 1)); lit = lambda **i: lf.first(B, AreaLevel=80, **i)[0]
    ring = lambda t, il=80: lit(BaseType='Iron Ring', Class='Rings', Rarity='Rare', UnidentifiedItemTier=t, ItemLevel=il)
    assert ring(4) and not ring(3) and not ring(5, 70), 'only the strong ones, from the item level that was asked about'
    assert lit(BaseType='Gloam Ring', Class='Rings') and not lit(BaseType='Dusk Ring', Class='Rings') and not lit(BaseType='Dusk Ring', Class='Rings', Rarity='Magic') and not lit(BaseType='Golden Charm', Class='Charms', Rarity='Magic')
    assert lit(BaseType='Chaos Orb', Class='Stackable Currency') and any('PlayEffect' in x for x in lf.first(B, BaseType='Chaos Orb', Class='Stackable Currency')[3]), 'a Chaos Orb keeps its beam'


def test_a_no_counts_for_a_higher_bar(world, quick):
    b, _, seen = answers(world, [("'armour'", 'unidentified_tier')]); first = len(seen); low = b.d['known']; back = hunt.search; seen = []
    hunt.search = lambda q: (seen.append(q), dict(total=0))[1]
    try: c = resale.Bar(LINE * 5, online=True); d = c.everything()
    finally: hunt.search = back
    assert d['rare']['Armour'] is None and not any("'armour'" in str(q) and 'unidentified_tier' in str(q) for q in seen), 'many for less than 1 are many for less than 5'
    assert resale.Bar(LINE).d['known'] == low and resale.Bar(LINE * 5).asked and first, 'every least price keeps its answers'


def test_runes_and_essences_hide_until_they_sell(world):
    """Dec 30, 2026: "they drop too much and some of them wont even sell for an ex", and a day later the same for essences. The word is no list: one that gets dear shows again."""
    answers(world, []); book = prices.load()
    for word, name, kind in (('Runes', 'Iron Rune', 'Augment'), ('Essences', 'Greater Essence of Ice', 'Stackable Currency')):
        def shows(price):
            b = {**book, 'stack': {**book['stack'], name: [price, 100, word]}}
            return lf.first(lf.blocks_of(lf.ground(NEED, NAMES | {name}, NS, book=b) + '\n' + lf.paint(NS, 1)), BaseType=name, Class=kind, AreaLevel=80, StackSize=1)[0]
        world['filter']['hide'] = [word]; assert shows(70) and not shows(3) and not shows(.5), word
        world['filter']['hide'] = []; assert shows(3), word


def test_only_the_white_ones_of_a_base(world):
    """Jan 1, 2027: people buy white Utility Belts for their Orbs of Chance, while belts as such stay hidden."""
    answers(world, []); item = dict(BaseType='Heavy Belt', Class='Belts', AreaLevel=80); world['filter']['hide'] = ['Belts']; names = NAMES | {'Belts'}
    shows = lambda blocks, rarity: (lambda b: bool(b and b[0]))(lf.first(lf.blocks_of(blocks), Rarity=rarity, **item))
    made = lambda: (lf.ground(NEED, names, NS), lf.layer(NEED, dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}), names))
    for x in made(): assert not shows(x, 'Normal')
    world['filter']['show'] = ['Normal Heavy Belt']
    for x in made():
        assert shows(x, 'Normal') and not shows(x, 'Magic') and not shows(x, 'Rare')
        look = lf.first(lf.blocks_of(x), Rarity='Normal', **item)[3]; assert not any('Sound' in l or 'PlayEffect' in l for l in look)


def test_every_yellow_and_orange_one_of_a_class(world):
    """Jan 1, 2027: a Wraeclast Besieged asked 2 Exalted on average and 17 Chaos with its best lines, and the filter hid every one of them."""
    answers(world, []); world['filter']['least_gear'] = '5 chaos'; names, text = NAMES | {'Breach Tablet', 'Abyss Tablet', 'Tablet'}, NS + '\nShow # $type->fragments->generic $tier->b !fragments_b\n\tClass == "Tablet"\n\tSetFontSize 40\n'
    b = prices.load(); b = {**b, 'uniques': [*b['uniques'], ['Wraeclast Besieged', 'Breach Tablet', 2, 15796], ['Unforeseen Consequences', 'Abyss Tablet', 510, 2709]]}
    def first(rarity, base='Breach Tablet'): return lf.first(lf.blocks_of(lf.ground(NEED, names, text, book=b) + '\n' + lf.paint(text, 1)), Rarity=rarity, BaseType=base, Class='Tablet', AreaLevel=80)
    assert not first('Unique')[0]; blue, dear = first('Magic'), first('Unique', 'Abyss Tablet')
    for wish in ('Tablet', 'Breach Tablet'):
        world['filter']['show'] = [f'Rare {wish}', f'Unique {wish}']
        for r, f in (('Rare', 'rare'), ('Unique', 'unique')): it = first(r); assert it[0] and it[3] == lf.looks.look(f, 2), (wish, r)
        assert first('Magic') == blue and first('Unique', 'Abyss Tablet') == dear, 'the others stay, and a dear one keeps its light'
    acts = lf.layer(NEED, dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}), names); assert 'Breach Tablet' in acts


def test_every_unique_for_its_chance_shard(world):
    """Jan 2, 2027: a player turns every unique into a Chance Shard, so the cheap ones have to show, and quietly."""
    answers(world, []); world['filter']['least_gear'] = '5 chaos'; names = NAMES | {'Breach Tablet', 'Abyss Tablet', 'Tablet', 'Rawhide Belt', 'Belts'}; world['filter']['hide'] = ['Belts']
    text = NS + '\nHide # %H4 $type->uniques $tier->hideable !uniques_c\n\tRarity Unique\n\tBaseType == "Rusted Cuirass"\n'; names |= {'Rusted Cuirass'}  # the stricter ones hide some without a price
    b = prices.load(); b = {**b, 'uniques': [*b['uniques'], ['Wraeclast Besieged', 'Breach Tablet', 2, 15796], ['Unforeseen Consequences', 'Abyss Tablet', 510, 2709], ['Bijouborne', 'Rawhide Belt', 1, 9000]]}
    def first(base, cls='Tablet', rarity='Unique'): return lf.first(lf.blocks_of(lf.ground(NEED, names, text, book=b)), Rarity=rarity, BaseType=base, Class=cls, AreaLevel=80)
    dear = first('Abyss Tablet'); assert dear[0] and not first('Breach Tablet')[0] and not first('Rawhide Belt', 'Belts')[0]
    world['filter']['show'] = ['Uniques']
    for base, cls in (('Breach Tablet', 'Tablet'), ('Rawhide Belt', 'Belts'), ('Rusted Cuirass', 'Body Armours')):
        it = first(base, cls); assert it[0] and it[3] == lf.looks.look('unique', 1) and not any('Sound' in x and 'Disable' not in x or 'PlayEffect' in x for x in it[3]), base
    world['filter']['least'] = '1 chaos'; chaos = b['stack']['Chaos Orb'][0]; b = {**b, 'uniques': [*b['uniques'], ['A Better Belt', 'Rawhide Belt', 1.2 * chaos, 30]]}  # seldom, but one of that base brings a Chaos Orb
    it = first('Rawhide Belt', 'Belts'); assert it[0] and it[3] == lf.looks.look('unique', 1, 'coin', volume=lf.looks.SOFT) and f'PlayAlertSound 2 {lf.looks.SOFT}' in it[3] and 'SetFontSize 37' in it[3]
    assert first('Breach Tablet')[3] == lf.looks.look('unique', 1), 'the others stay silent'
    assert first('Abyss Tablet') == dear and not first('Rawhide Belt', 'Belts', 'Rare')[0], 'a dear one keeps its light, and the yellow belts stay hidden'
    assert '"Uniques"' not in lf.ground(NEED, names, NS, book=b) + lf.layer(NEED, dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}), names), 'the word is no base: the game would refuse the filter'


def test_every_perfect_essence(world):
    """Jan 2, 2027: "I want to see all perfect essences", while the other cheap ones stay away."""
    answers(world, []); names = NAMES | {'Perfect Essence of Ice', 'Greater Essence of Ice'}; b = prices.load(); b = {**b, 'stack': {**b['stack'], 'Perfect Essence of Ice': [.01, 5, 'Essences'], 'Greater Essence of Ice': [.01, 5, 'Essences']}}
    first = lambda name: lf.first(lf.blocks_of(lf.ground(NEED, names, NS, book=b)), Rarity='Normal', BaseType=name, Class='Stackable Currency', AreaLevel=80, StackSize=1)
    world['filter']['hide'] = ['Essences']; assert not first('Perfect Essence of Ice')[0] and not first('Greater Essence of Ice')[0]
    world['filter']['show'] = ['Perfect Essence']; it = first('Perfect Essence of Ice'); assert it[0] and it[3] == lf.looks.look('orb', 1) and not first('Greater Essence of Ice')[0]


def test_a_white_one_with_a_socket_too_many(world):
    """Jan 2, 2027: two sockets on a white Ancestral Tiara asked 50 Divine, and the filter hid it, because most helmets with two sockets are worth nothing."""
    answers(world, [("'sockets'", 'armour.helmet')]); world['filter']['least_gear'] = '5 chaos'; names = NAMES | {'Helmets', 'Ancestral Tiara', 'Iron Crown'}
    text = NS + '\nShow # %D9 $type->exotic->exceptional $tier->oversockt1s2 !exotics_artifacthigh\n\tCorrupted False\n\tSockets >= 2\n\tRarity Normal Magic Rare\n\tClass == "Helmets"\n\tBaseType == "Ancestral Tiara"\n'
    first = lambda base='Ancestral Tiara', holes=2, level=82, rarity='Normal': lf.first(lf.blocks_of(lf.ground(NEED, names, text)), Rarity=rarity, BaseType=base, Class='Helmets', AreaLevel=80, ItemLevel=level, Sockets=holes)
    assert first()[0] and first()[3] == lf.looks.look('plain', 3) and first(level=79)[0] and first(level=79)[3] == lf.looks.look('plain', 2), 'the level of the piece decides how loud'
    for x in (first(holes=1), first(base='Iron Crown'), first(rarity='Rare')): assert not x or not x[0] or 'seldom' not in x[1]


def test_a_base_the_player_crafts_on(world):
    """Jan 2, 2027: a white Gold Ring is worth one cheap orb, so it has to show, although nobody pays 5 Chaos for it as it drops."""
    answers(world, [("'type'",), ("'category'",)]); world['filter']['least_gear'] = '5 chaos'; names = NAMES | {'Gold Ring', 'Rings'}
    first = lambda rarity='Normal', tier=0, base='Gold Ring', **k: lf.first(lf.blocks_of(lf.ground(NEED, names, NS)), Rarity=rarity, BaseType=base, Class='Rings', AreaLevel=80, UnidentifiedItemTier=tier, **k) or (False, '', [], [])
    assert not first()[0] and not first('Magic', 5)[0]
    world['filter']['craft'] = ['Gold Ring']; soft = lf.looks.look('plain', 1, 'coin', volume=lf.looks.SOFT)
    assert first()[0] and first()[3] == soft and first('Magic', 3)[3] == soft and first('Magic', 4)[3] == lf.looks.look('plain', 2)
    assert not first('Rare')[0] and not first(Corrupted=True)[0], 'a yellow one has to sell by itself, and a corrupted one takes no orb'
    assert 'yours to craft on' in lf.layer(NEED, dict(unique={lf.LOUD: [], lf.WELL: []}, gem={}, stack={lf.LOUD: [], lf.WELL: []}), names)


def test_small_change_of_one_kind(world):
    """Jan 2, 2027: "so i dont grab trash": a Wolf Idol of 1 Exalted stays away, one of 6 shows, and a stack that brings a Chaos Orb does too."""
    answers(world, []); names = NAMES | {'Wolf Idol', 'Boar Idol'}; b = prices.load(); b = {**b, 'stack': {**b['stack'], 'Wolf Idol': [1, 50, 'Idols'], 'Boar Idol': [6, 50, 'Idols']}}; world['filter']['least'] = '10 exalted'
    def first(name, n=1): return lf.first(lf.blocks_of(lf.ground(NEED, names, NS, book=b)), Rarity='Normal', BaseType=name, Class='Augment', AreaLevel=80, StackSize=n)
    assert first('Wolf Idol')[0]
    world['filter']['hide'] = ['Idols under 3 exalted']
    assert not first('Wolf Idol')[0] and first('Boar Idol')[0] and first('Wolf Idol', 10)[0]
    world['filter']['show'] = ['Wolf Idol']; assert first('Wolf Idol')[0], 'what the player asked for shows'
