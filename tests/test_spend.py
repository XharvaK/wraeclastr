"""Where the next Divine goes, and what the coach asks about the loot filter."""
import pytest

from test_finder import book, dressed, f, profile  # noqa: F401  (f and book are fixtures)


def step(place, what, cost, total): return dict(place=place, what=what, cost=cost, total=total, facts=[], numbers=[], warn=[])


def test_one_step_for_each_place_and_the_best_for_its_price_first(f):
    import spend
    rows = [step('rune boots', 'cheap rune', 1, 2), step('rune boots', 'dear rune', 600, 3), step('anoint', 'small anoint', 20, 4), step('anoint', 'big anoint', 1500, 12), step('gem A', 'nothing', 1, .5)]
    out = spend.best_of(rows); assert [r['what'] for r in out] == ['cheap rune', 'small anoint'] and out[1]['or']['what'] == 'big anoint' and 'or' not in out[0]


def test_every_rune_that_can_be_paid_is_tried_and_none_that_tears_a_hole(f, monkeypatch):
    import spend
    profile(f, monkeypatch); c = dressed(f); cls = f.hunt.character.class_of(c); before = f.totals.numbers(c, cls, 7)
    found = spend.runes(c, cls, 7, before, 100); places = {p for p, *_ in found}
    assert {'rune gloves', 'rune boots'} <= places and all(cost <= 100 for *_, cost, _ in found) and not any('Perfect' in what for _, what, *_ in found), 'a Perfect one is 600 here'
    assert all('in the empty socket' in what for p, what, *_ in found if p == 'rune gloves')
    worn = next(x for x in c['equipment'] if x['inventoryId'] == 'Gloves'); worn['corrupted'] = True; assert 'rune gloves' not in {p for p, *_ in spend.runes(c, cls, 7, before, 100)}


def test_the_notable_with_the_recipe_is_meant_when_two_have_one_name(f, monkeypatch):
    """Marked for Death is an ascendancy passive too, and that one cannot be anointed."""
    import spend
    nodes = {'1': dict(name='Twin', skill=1, isNotable=True), '2': dict(name='Twin', skill=2, isNotable=True, recipe=['Envy', 'Envy', 'Envy']), '3': dict(name='Dear', skill=3, isNotable=True, recipe=['Fear', 'Fear', 'Fear']), '4': dict(name='Small', skill=4, recipe=['Envy'] * 3)}
    profile(f, monkeypatch); monkeypatch.setattr(spend.core, 'pob_file', lambda *a: 'x'); monkeypatch.setattr(spend.core, 'tree_version', lambda: 'x'); monkeypatch.setattr(spend.core, 'read_json', lambda *a: dict(nodes=nodes))
    monkeypatch.setattr(spend.prices, 'load', lambda: dict(divine=370, stack={'Liquid Envy': [5, 1, ''], 'Concentrated Liquid Fear': [200, 1, '']})); asked = []
    monkeypatch.setattr(spend.engine, 'measure', lambda s, a, tests, **k: asked.extend(tests) or dict(gains={t[0]: [.1, 0] for t in tests}))
    c = dict(equipment=[dict(inventoryId='Amulet', typeLine='Azure Amulet', enchantMods=['Allocates Old One'])], passives=[]); monkeypatch.setattr(spend.character, 'allocated', lambda c: set())
    out = spend.anoints('', c, 7, 100); assert [t[0] for t in asked] == ['2'] and out[0][1:3] == ('Anoint Twin in the place of Old One', 15) and out[0][3][0]['enchantMods'] == ['Allocates Twin']
    c['equipment'][0]['corrupted'] = True; assert spend.anoints('', c, 7, 100) == []


def test_culling_counts_as_against_somebody_who_has_to_be_fought(f, tmp_path):
    import json
    at = tmp_path / 'c.json'; at.write_text(json.dumps(f.characters.made('ranger')), encoding='utf-8')
    r = f.engine.run(str(at), 7, [['cull', 'stat', 'Culling Strike'], ['more', 'stat', '30% increased Attack Speed']]); assert .09 < r['gains']['cull'][0] < .13, r['gains']


# ---------- the loot filter ----------

@pytest.fixture
def filter_(f, monkeypatch, tmp_path):
    import loot_filter
    p = profile(f, monkeypatch); monkeypatch.setattr(f.core, 'load_toml', lambda *a: p); monkeypatch.setattr(f.core, 'save_profile', lambda p: None)
    monkeypatch.setattr(loot_filter, 'target', lambda: str(tmp_path / 'mine.filter')); monkeypatch.setattr(f.now, 'FILTER', str(tmp_path / 'offer.json')); monkeypatch.setattr(f.now, 'FILTER_ASKED', str(tmp_path / 'asked.json')); monkeypatch.setattr(f.now, 'where', lambda *a: (7, 7))
    return loot_filter


def test_the_coach_asks_once_how_the_filter_should_be(f, filter_):
    q = f.now.about_the_filter(); assert 'pick up their own gear or buy it' in q and 'least_gear' in q and f.now.about_the_filter() is None, 'not with every card'
    assert 'own_gear is no now' in filter_.change('own_gear', 'no') and filter_.talked() and filter_.question() is None
    f.core.write_json(f.now.FILTER, dict(key='head:filter:1', b='It would light up Ruby Ring')); assert 'it would light up Ruby Ring' in f.now.about_the_filter() and f.now.about_the_filter() is None


def test_who_wants_no_filter_is_left_alone(f, filter_):
    filter_.change('asked', 'no'); f.core.write_json(f.now.FILTER, dict(key='x', b='It would')); assert filter_.question() is None


def test_an_answer_goes_into_the_profile_or_says_what_is_wrong(f, filter_):
    p = f.core.profile()['filter']; filter_.change('hide', 'Belts'); filter_.change('hide', 'Life Flasks'); assert p['hide'] == ['Belts', 'Life Flasks']
    filter_.change('hide', 'belts', True); assert p['hide'] == ['Life Flasks']; filter_.change('strictness', '4'); filter_.change('least_gear', '5 chaos'); assert (p['strictness'], p['least_gear']) == ('4', '5 chaos')
    for key, words in (('strictness', '9'), ('least', 'a lot'), ('own_gear', 'maybe'), ('colour', 'red'), ('hide', '')):
        with pytest.raises(SystemExit): filter_.change(key, words)
    with pytest.raises(SystemExit): filter_.change('hide', 'Rings', True)
