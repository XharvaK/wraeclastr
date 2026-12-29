"""The market hunt measures and the coach decides. So nothing here may weigh: what is thrown out is worse in every number, and nothing reaches the page unasked."""
import json, time

import pytest

RING = 'accessory.ring'
C = dict(level=60, equipment=[])


@pytest.fixture(scope='module')
def f(data):
    import characters, core, gear, hunt, now, prices, scout, stall, totals
    class F: pass
    F.characters, F.core, F.gear, F.hunt, F.now, F.prices, F.scout, F.stall, F.totals = characters, core, gear, hunt, now, prices, scout, stall, totals
    characters.made('witch')
    return F


@pytest.fixture(autouse=True)
def book(f, monkeypatch, tmp_path):
    monkeypatch.setattr(f.prices, 'load', lambda: dict(at=time.time(), divine=370, stack={'Chaos Orb': [15, 9, 'Currency']}, uniques=[])); monkeypatch.setattr(f.prices, 'league', lambda: 'Test League')
    monkeypatch.setattr(f.hunt, 'SEEN', str(tmp_path / 'seen.json')); monkeypatch.setattr(f.scout, 'MEASURED', str(tmp_path / 'measured.json'))


def row(n, cost, also=(), gap=0, **numbers):
    """A find that was measured. Every number of the character was 100 before."""
    kinds = dict(damage=100, physical=100, evade=100) | numbers
    return dict(id=f'id{n}', tag=str(n), cost=cost, n=[(k, 100, v) for k, v in kinds.items()], j=dict(also=list(also), unsure=[], lost=[], gap=gap))


tags = lambda rows: [x['tag'] for x in rows]


# ---------- what is left out ----------

def test_only_what_is_worse_in_every_number_is_left_out(f):
    rows = [row(1, 10, damage=120, physical=80), row(2, 10, physical=103, damage=60), row(3, 5, damage=90), row(4, 500, damage=119, physical=79), row(5, 1, damage=80, evade=99)]
    front, worse, dear = f.scout.sifted(rows); assert tags(front) == ['1', '2'], 'much damage for little defence and the other way around are for the coach to judge'
    assert (worse, dear) == (2, 1), 'the dear one does no more than the cheap one'


def test_a_line_that_no_number_has_keeps_a_find_in(f):
    assert tags(f.scout.sifted([row(1, 5, damage=90, also=['20% increased Rarity of Items found'])])[0]) == ['1']
    assert not f.scout.beaten(row(1, 9, damage=110, also=['Grants Something']), row(2, 1, damage=120)) and f.scout.beaten(row(1, 9, damage=110), row(2, 1, damage=120))
    assert not f.scout.beaten(row(1, 9, damage=110), row(2, 1, damage=120, gap=4)), 'one that cannot be put on at once beats nothing'


def test_the_cheaper_one_that_comes_close_is_named(f):
    """On Dec 28, 2026 the player paid 5 Divine Orbs for gloves without a word about the ones for 1 that hit 1.5% less hard."""
    dear = row(1, 1850, damage=120); rows = [dear, row(2, 370, damage=118), row(3, 200, damage=105), row(4, 1800, damage=120), row(5, 100, damage=119, physical=90)]
    assert tags(f.scout.close(dear, rows)) == ['2'], 'not the one that is far behind in one number, nor the one that saves nothing'


# ---------- asking ----------

def test_the_words_of_a_search(f):
    spec = dict(category='armour.gloves'); g = lambda *a, some=(): f.scout.wanted(spec, a, some)
    assert g('energy shield=150', 'life') == {'energy shield': 150, 'life': 1} and g('increased attack speed=7.5') == {'#% increased Attack Speed': 7.5}
    assert g(some=['2: life=60, chaos=15,fire']) == {(('life', 60), ('chaos', 15), ('fire', 1)): 2}
    for wrong in (['life=much'], ['=20']):
        with pytest.raises(f.hunt.Stop, match='not understood'): g(*wrong)
    for wrong in ('life=60, chaos=15', '3: life, chaos', 'x: life'):
        with pytest.raises(f.hunt.Stop, match='not understood'): g(some=[wrong])
    with pytest.raises(f.hunt.Stop, match='only with --ask'): g(some=['1: energy shield=100, life=20'])


def test_the_command_says_which_part_is_meant(f):
    a = f.scout.arguments; assert a(['gloves']).what == 'brief' and a(['gloves', '--ask', 'life=60']).what == a(['body', 'armour', '--known']).what == 'search' and a(['body', 'armour']).slot == 'body armour'
    x = a(['show', 'a3f1', '77b2', '--why', 'Hits harder', 'Safer']); assert (x.what, x.ids, x.why) == ('show', ['a3f1', '77b2'], ['Hits harder', 'Safer'])
    with pytest.raises(f.hunt.Stop, match='no slot'): a(['elbow'])
    with pytest.raises(f.hunt.Stop, match='Which one'): a(['look'])
    assert a(['ring', '--ask', 'life', '--read', '500']).read == 60


def test_the_dear_end_is_read_when_the_coach_asks_for_it(f, monkeypatch):
    """With 10 Divine to spend, the old hunt read the cheapest 20 of 10,000, and all of them were junk (Dec 29, 2026)."""
    stock = [f.stall.listing(n, RING, 'Iron Ring', 'Ring', (f'+{20 + n} to maximum Life',), n) for n in range(1, 81)]; s = f.stall.Stall(*stock); monkeypatch.setattr(f.hunt, 'call', s); spec = dict(category=RING, ask=100)
    read = lambda sort=None, most=10, **k: [r['item']['name'] for r, _ in f.scout.read({**spec, **{x: k.pop(x) for x in ('low',) if x in k}}, C, {'life': 1}, sort, most, **k)[0]]
    assert read()[0] == 'Find 1' and read('dearest')[0] == 'Find 80' and read('life')[0] == 'Find 80' and read(low=50)[0] == 'Find 50' and read(skip=10)[0] == 'Find 11'
    fetched = [p for m, p, _ in s.calls if m == 'GET']; read(); assert [p for m, p, _ in s.calls if m == 'GET'] == fetched, 'what was read is not asked for again'


def test_a_price_in_words(f):
    assert f.hunt.money_of('2 divine') == (740, '2 Divine') and f.hunt.money_of('10 chaos') == (150, '10 Chaos') and f.hunt.money_of(25) == (25, '25 Exalted')
    for wrong in ('much', '0', '-3', '1.2.3 divine'):
        with pytest.raises(f.hunt.Stop, match='is no price'): f.hunt.money_of(wrong)


# ---------- the right numbers ----------

def test_a_tattoo_counts_where_it_sits(f):
    """The import keeps all a rune could do, and the quick sums passed over that: 90% Cold counted as 72%, and every hunt went looking for Cold (Dec 29, 2026)."""
    said = ['[MartialWeapon|Martial Weapon]: Adds 9 to 15 [Cold|Cold] Damage', 'Wand or Staff: Gain 16% of Damage as Extra Cold Damage', 'Armour: +18% to [Resistances|Cold Resistance]', 'Boots: +10% to Fire Resistance', 'Body Armours: +7 to Spirit']
    rune = lambda x: dict(inventoryId='Chakra', x=x, typeLine='Greater Glacial Rune', explicitMods=said)
    assert f.totals.tattooed(rune(0)) == ['+18% to Cold Resistance'] and f.totals.tattooed(rune(4)) == ['+18% to Cold Resistance', '+10% to Fire Resistance'] and f.totals.tattooed(rune(2))[-1] == '+7 to Spirit'
    c = f.characters.made('ranger')['character']; cold = lambda c: next(r['real'] for r in f.totals.numbers(c, 'Ranger', 7)['resistances'] if r['element'] == 'Cold')
    assert cold({**c, 'equipment': [*c['equipment'], rune(0)]}) == cold(c) + 18


def test_two_runes_are_not_told_as_one(f):
    """A chest measured with two runes swapped spoke of one, so its numbers looked wrong (Dec 29, 2026)."""
    import mend
    assert mend.said(dict(runes=[('Greater Storm Rune', 'BodyArmour')] * 2)) == '2 Greater Storm Runes in the body armour'
    assert mend.said(dict(runes=[('Greater Storm Rune', 'Gloves')])) == 'Greater Storm Rune in the gloves'


def test_two_ways_of_counting_that_disagree_are_said(f):
    class Me: pass
    me = Me(); me.before = dict(resistances=[dict(element='Cold', shown=72, immune=False)], attributes=[dict(have=dict(Strength=60, Dexterity=140, Intelligence=100))]); me.stats = dict(now=dict(cold_res=75, str=60, dex=140, int=100))
    assert f.scout.doubts(me) == ['Cold 72% here, 75% there']; me.stats['now']['cold_res'] = 72; assert not f.scout.doubts(me)


# ---------- the page ----------

def test_the_card_says_what_gets_better_and_what_gets_worse(f, monkeypatch):
    class Me: pass
    me = Me(); me.stats = dict(first='Hit', damage=1000, now={}); rows = [('Hit', 1000, 1000), ('physical hit', 8829, 9474), ('elemental hit', 35231, 37811), ('chaos hit', 15815, 14924), ('Energy Shield', 7176, 7860), ('Life', 1592, 1592), ('Runic Ward', 39, 0), ('evade', 53, 45), ('deflect', 23, 17), ('Movement Speed', 1, 1.05), ('Mana back', 100, 100)]
    monkeypatch.setattr(f.scout, 'numbers', lambda me, m: rows); monkeypatch.setattr(f.scout, 'totals_of', lambda me: [])
    assert sorted(f.scout.card_facts(me, None)) == sorted(['physical hit 8,829 to 9,474', 'Energy Shield 7,176 to 7,860', '+5% Movement Speed', 'evade 53% to 45%', 'deflect 23% to 17%'])
    rows[-1] = ('Mana back', 100, 52); assert 'Mana back 100% to 52%' in f.scout.card_facts(me, None), 'a build that runs dry comes before all'


def test_nothing_is_shown_without_a_reason(f, monkeypatch):
    monkeypatch.setattr(f.hunt, 'allowed', lambda: None); monkeypatch.setattr(f.scout, 'taken', lambda me, ids, *a: [('ring', {}, None, {})] * len(ids))
    with pytest.raises(f.hunt.Stop, match='why it is there'): f.scout.show(None, f.scout.arguments(['show', 'a3f1']))
    with pytest.raises(f.hunt.Stop, match='One to three'): f.scout.show(None, f.scout.arguments(['show', *'abcd', '--why', 'x']))


def test_the_button_asks_the_coach_once(f, monkeypatch, tmp_path):
    monkeypatch.setattr(f.now, 'WISH', str(tmp_path / 'wish.json')); assert f.now.wished() is None
    (tmp_path / 'wish.json').write_text(json.dumps(dict(slot='gloves', at=time.time(), told=False)), encoding='utf-8')
    assert 'hunt gloves' in f.now.wished() and f.now.wished() is None
    (tmp_path / 'wish.json').write_text(json.dumps(dict(slot='gloves', at=time.time() - 7200, told=False)), encoding='utf-8'); assert f.now.wished() is None, 'nobody waits for that any more'
