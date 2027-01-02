"""Does a craft pay? Made up prices and a made up market, no internet. The odds of db/crafts.json are the real ones."""
import json, time

import pytest

import card, core, craft, farm, hunt, prices

D = 340


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A market that answers every question out of the dict it returns: {sale or 'base': [(amount, currency), ...]}."""
    stack = {k: [v, 99, 'Currency'] for k, v in {'Divine Orb': D, 'Chaos Orb': 18, 'Greater Orb of Transmutation': .2, 'Greater Orb of Augmentation': .4, 'Greater Exalted Orb': 8, 'Preserved Rib': 3, 'Greater Essence of Enhancement': .6,
                                                 'Greater Essence of Insulation': 1.4, "Armourer's Scrap": 2.3, 'Greater Iron Rune': 4}.items()}
    monkeypatch.setattr(prices, 'load', lambda: dict(at=time.time(), divine=D, stack=stack, uniques=[])); monkeypatch.setattr(prices, 'league', lambda: 'Some League'); monkeypatch.setattr(prices, 'solo', lambda: False)
    monkeypatch.setattr(craft, 'SEEN', str(tmp_path / 'seen.json')); monkeypatch.setattr(craft, 'TALLY', str(tmp_path / 'tally.json')); monkeypatch.setattr(farm, 'STASH', str(tmp_path / 'stash.json')); monkeypatch.setattr(core, 'DATA', str(tmp_path))
    w = dict(asks={}, calls=0, room=99, gone=set()); by = {json.dumps(craft.question(c, k)['query'], sort_keys=True): k or 'base' for c in craft.crafts() for k in [*c['sales'], None]}
    def search(q): w['calls'] += 1; k = by[json.dumps(q['query'], sort_keys=True)]; a = w['asks'].get(k, []); w['now'] = k; return dict(id='q', total=len(a) * 20, result=[f'{k}/{i}' for i in range(len(a))])
    def fetch(ids, q): w['calls'] += 1; return [dict(id=i, listing=dict(price=dict(amount=a[0], currency=a[1]))) for i in ids if i not in w['gone'] for a in [w['asks'][i.rsplit('/', 1)[0]][int(i.rsplit('/', 1)[1])]]]
    monkeypatch.setattr(hunt, 'search', search); monkeypatch.setattr(hunt, 'fetch', fetch); monkeypatch.setattr(hunt, 'wait_for', lambda n: 0 if w['calls'] + n <= w['room'] else 240)
    return w


RINGS = {'rarity+res': [(6, 'divine')] * 10, 'all': [(1, 'exalted'), (2, 'divine')] + [(3, 'divine')] * 8, 'rarity': [(3, 'divine')] * 10, 'rarity+all': [(18, 'divine')] * 10, 'rarity+rarity': [(6, 'divine')] * 10, 'fire+all': [(10, 'divine')] * 10, 'base': [(1, 'exalted')] * 10}


def make(name='ring', again=False): c = craft.find(name); return c, craft.text(c, craft.refresh(c, again))


def test_the_book_of_crafts_holds_together():
    for c in craft.crafts():
        for x in c['lines']: assert 0 < x['p'] < 1 and set(x.get('then', {})) <= set(c['sales']) and x.get('sells', next(iter(c['sales']))) in c['sales'] and sum(x.get('then', {}).values()) < 1
        assert sum(x['p'] for x in c['lines']) < 1 and {*c['orbs'], *c.get('second', {})} and {y for x in c['lines'] for y in [x.get('sells'), *x.get('then', {})] if y} == set(c['sales'])
    assert craft.find('gold ring')['name'] == craft.find('rings')['name'] == 'Gold Ring' and craft.find('helmet')['base']['type'] == 'Ancestral Tiara'
    with pytest.raises(SystemExit, match='More than one'): craft.find('energy shield')
    with pytest.raises(SystemExit, match='No craft is known'): craft.find('mirror')


def test_a_craft_that_pays_says_when_to_stop_and_when_to_go_on(world):
    world['asks'] = RINGS; c, out = make()
    assert 'VERDICT: WORTH IT TODAY' in out and 'One try costs about 1.2 Exalted, 0.2 Exalted when the base dropped' in out
    assert '15 to 16% all Elemental Resistances, as a suffix (1 in 80): STOP, and sell it. The cheap ones ask 3 Divine, 200 for sale' in out, 'one odd listing for 1 Exalted does not make the price'
    assert '36% or more Fire, Cold or Lightning Resistance, as a suffix (1 in 21): ONE MORE, Greater Orb of Augmentation. Best is 16% Rarity with 36% of one resistance or 20% Chaos, 6 Divine' in out
    assert 'not paid' in out and 'measured by players' in out and '—' not in out


def test_the_sum_counts_on_half_of_what_they_ask(world):
    world['asks'] = RINGS; c, _ = make(); s = craft.state(c); x = next(x for x in s['half']['lines'] if x.get('sells') == 'all')
    assert x['now'] == 1.5 * D and s['full']['value'] > 2 * s['half']['value'] > 20 and s['cost'] == pytest.approx(1.2) and s['ratio'] > craft.GOOD


def test_a_craft_that_lost_its_price_is_no_craft(world):
    world['asks'] = {'450': [(1, 'chaos')] * 10, '400': [(1, 'exalted')] * 10, 'base': [(2, 'exalted')] * 10}; _, out = make('helmet')
    assert 'VERDICT: NOT TODAY' in out and 'STOP' not in out and 'Ask again another day' in out
    world['asks'] = {'450': [(4, 'divine')] * 10, '400': [(1, 'divine')] * 10, 'base': [(2, 'exalted')] * 10}; _, out = make('helmet', True)
    assert 'NOT TODAY' in out, 'asked a moment ago'
    old = craft.seen(); core.write_json(craft.SEEN, dict(league='Some League', at={k: dict(v, at=time.time() - 7 * 3600) for k, v in old.items()})); _, out = make('helmet')
    assert 'WORTH IT TODAY' in out and '1. Greater Transmutation' in out


def test_it_uses_what_it_knows_when_the_market_has_no_room(world):
    world.update(asks=RINGS, room=4); c, out = make()
    assert world['calls'] == 4 and 'counted as nothing: 15% all Elemental Resistances alone;' in out and 'Ask again in 4 minutes.' in out and 'WORTH IT TODAY' in out, 'what is known pays already'
    nothing = make('gloves')[1]; assert world['calls'] == 4 and 'NOT SURE YET: not every price is known. The market needs a pause. Ask again in 4 minutes.' in nothing and 'FACTS' not in nothing and 'Ask once more when the market has room' in nothing
    world['room'] = 99; _, out = make(); assert world['calls'] == 14 and 'WORTH IT' in out, 'only what was missing is asked'
    make(); assert world['calls'] == 14, 'and then nothing for some hours'
    assert craft.calls(c, 'base', {}) == 2


def test_the_stash_says_how_many_tries_there_are(world):
    world['asks'] = RINGS; core.write_json(farm.STASH, {'Greater Orb of Transmutation': 19, 'Vaal Orb': 3}); assert 'COUNTED AS TRUE: the stash holds 19 Greater Orb of Transmutation, by the last pictures of it' in make()[1]


def test_it_looks_whether_the_cheap_ones_sell(world):
    world['asks'] = RINGS; make(); old = craft.seen(); back = 13 * 3600
    core.write_json(craft.SEEN, dict(league='Some League', at={k: dict(v, at=time.time() - back) for k, v in old.items()})); world['gone'] = {'all/1', 'all/4'}; _, out = make()
    assert '15% all Elemental Resistances alone: 2 of the 10 cheapest were gone after 13 hours' in out and '10 cheapest were gone' not in out.split('CATCH')[1]
    assert '16% Rarity with 36% of one resistance or 20% Chaos: none of the cheapest went in 13 hours, so that price is a hope' in out


def test_the_odds_follow_what_the_player_rolled(world):
    world['asks'] = RINGS; c, _ = make(); before = craft.state(c)['half']['value']
    assert craft.note(c, 20, 2) == 'Gold Ring: 20 rolled, 2 hits by now, 2.3 were to be expected.' and craft.state(c)['half']['value'] == pytest.approx(before, rel=.05), 'a few rings say nothing'
    craft.note(c, 280, 4); out = make()[1]; assert craft.state(c)['half']['value'] < before / 2 and '300 rolled, 6 hits' in out and 'worse odds than the book' in out
    with pytest.raises(SystemExit, match='cannot be'): craft.note(c, 0, 999)
    craft.note(c, -999, -999); assert craft.luck(c) == (1, 0, 0, 0), 'a slip of the finger can be taken back'


def test_a_new_patch_puts_the_odds_in_doubt(world, tmp_path):
    world['asks'] = RINGS; (tmp_path / 'patch.json').write_text(json.dumps({'game': {'label': craft.book()['patch'] + ' Hotfix 9'}})); assert craft.new_patch() is None and 'the game is at' not in make()[1]
    (tmp_path / 'patch.json').write_text(json.dumps({'game': {'label': '9.9.9'}})); assert 'and the game is at 9.9.9' in make()[1]


def test_prices_of_another_league_count_for_nothing(world, monkeypatch):
    world['asks'] = RINGS; make(); assert 'WORTH IT TODAY' in craft.every()
    monkeypatch.setattr(prices, 'league', lambda: 'Next League'); assert craft.every().count('never asked') == len(craft.crafts())


def test_the_card_command_knows_it(monkeypatch):
    got = []; monkeypatch.setattr(craft, 'main', got.append); card.main(['craft', 'Gold Ring', '--again']); assert got == [['Gold Ring', '--again']]
