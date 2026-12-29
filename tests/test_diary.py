"""The diary of the maps, what killed somebody, and the verdict about a copied item."""
import time

import pytest

import adapt, bag, core, diary, gamelog, now, verdict, waystone


@pytest.fixture
def book(monkeypatch, tmp_path):
    """Three maps: 10 minutes each, one an hour. The second one killed them."""
    for m, names in ((diary, ('RUNS', 'BAGS', 'WHY')), (now, ('COPIED', 'BAG')), (verdict, ('PICTURES',))):
        for n in names: monkeypatch.setattr(m, n, str(tmp_path / f'{n}.json'))
    t = round(time.time()) - 4 * 3600; at = lambda n: t + n * 3600
    maps = {f'Map{n}:1': dict(name=f'Kind {n}', code=f'Map{n}', level=79, at=at(n), end=at(n) + 600, seconds=600, deaths=int(n == 1), over=True) for n in range(3)}
    monkeypatch.setattr(gamelog, 'update', lambda: []); monkeypatch.setattr(gamelog, 'run_times', lambda stays, keyed=False: maps); monkeypatch.setattr(gamelog, 'visits', lambda e: [])
    monkeypatch.setattr(gamelog, 'session', lambda: dict(start=t, deaths=[dict(at=at(1) + 500, where='Kind 1', map=True), dict(at=at(1) + 550, where='Kind 1', map=True)]))
    monkeypatch.setattr(diary.prices, 'load', lambda: dict(at=time.time(), divine=300, stack={'Orb': [10, 1, ''], 'Shard': [1, 1, '']}, uniques=[]))
    return dict(at=at, maps=maps)


def looks(*rows): core.write_json(diary.BAGS, [dict(at=at, have={}, new=new) for at, new in rows])


def test_what_is_new_in_the_bag_counts_and_an_emptied_one_starts_again(book):
    assert diary.note_bag([('Orb', 2, True), ('Hat', 1, True)]) is None, 'nobody knows how old the first one is'
    assert diary.note_bag([('Orb', 3, True), ('Shard', 4, True)]) == 14 and diary.note_bag([('Orb', 1, True)]) == 10, 'two orbs went to the stash, so this one is new'


def test_the_loot_goes_to_the_maps_between_two_looks(book):
    looks((book['at'](0) - 60, None), (book['at'](0) + 700, 100), (book['at'](2) + 700, 60)); d = diary.look(book['at'](0) - 100); by = {x['name']: x for x in d['kinds']}
    assert (d['maps'], d['deaths'], d['priced'], round(d['loot'])) == (3, 1, 3, 160) and round(by['Kind 0']['hour']) == 600 and round(by['Kind 2']['hour']) == 180 and d['kinds'][0]['name'] == 'Kind 0'
    assert '3 maps, about 10 minutes each, 1 death' in diary.said(d)[0]


def test_nobody_guesses_where_the_loot_of_many_maps_came_from(book, monkeypatch):
    monkeypatch.setattr(diary, 'TOO_MANY', 2); looks((book['at'](0) - 60, None), (book['at'](2) + 700, 60)); assert diary.look(book['at'](0) - 100)['hour'] is None


def test_half_a_map_in_the_log_does_not_replace_a_whole_one(book):
    diary.runs(); book['maps']['Map0:1'] = dict(book['maps']['Map0:1'], seconds=50); book['maps'].pop('Map2:1'); assert diary.runs()['Map0:1']['seconds'] == 600 and 'Map2:1' in diary.runs()


def test_two_of_a_kind_make_a_habit(book):
    first, second = (round(book['at'](1) + n) for n in (500, 550)); profile = core.profile()
    assert 'One alone' in diary.died('frozen', first) and 'Nobody said' in (diary.to_ask() or 'Nobody said') and waystone.watching()[0][1].startswith('Frozen') is False
    assert 'weigh more now' in diary.died('frozen') and diary.answers() == {first: 'frozen', second: 'frozen'} and diary.habits() == {'frozen': 2}
    assert any('killed you 2 times' in words for _, words, _ in waystone.watching()) and ('plan protect' in (diary.to_ask() or '')) == (not profile['gear']['protect'])
    with pytest.raises(SystemExit): diary.died('frozen', first + 7)
    with pytest.raises(SystemExit): diary.died('boredom')


def test_the_page_takes_the_four_answers_and_no_other():
    import server
    ok = server.POST.fullmatch; assert ok('died/1798381936/swarm')[8] == 'swarm' and not ok('died/1798381936/boredom') and not ok('died/x/swarm') and set(diary.CAUSES) == {'frozen', 'hit', 'swarm', 'ground'}


def test_a_death_on_bad_ground_is_no_reason_for_armour(book, monkeypatch):
    now_ = time.time(); stays = [dict(code='MapA', name='A', level=79, seed='1', start=book['at'](1), end=book['at'](1) + 600, away=0, away_spans=[], deaths=2)]; states = [dict(at=book['at'](0), survival=100)]
    monkeypatch.setattr(gamelog, 'played', lambda stays, a, b: 600); assert adapt.times(states, stays)[0]['deaths'] == 2
    diary.died('ground'); assert adapt.times(states, stays)[0]['deaths'] == 1


# ---------- a copied item ----------

X = dict(name='Gale Hold', base='Embroidered Gloves', rarity='Rare', corrupted=False)
W = lambda v, **m: dict(dict(verdict=v, facts='Against Old Hold: +9% damage. More', numbers=[], catch='', table=['Flicker Strike 100 to 109'], before=dict(Cold=[90, 75]), after=dict(Cold=[50, 75])), **m)


def test_the_verdict_says_one_thing(book):
    said = lambda v, *price: verdict.summed(X, W(v), ['t', *price] + ['FACTS: 3 for sale with all of that. The cheapest: 9 Chaos'] * ('OR MORE' in price[0])); is_ = lambda c: (c['word'], c['price'], c['why'])
    c = said('WEAR IT.', 'VERDICT: ASK 2 Divine'); assert is_(c) == ('Wear it', '2 Divine', '') and c['facts'] == ['Flicker Strike 100 to 109'] and c['after']['Cold'][0] == 50
    c = said('SELL IT: Old Hold is better for this character.', 'VERDICT: ASK 10 Chaos OR MORE, and go down when nobody comes'); assert is_(c) == ('Sell it', '10 Chaos', 'Yours is better') and c['more'] and c['note'] == '3 for sale'
    junk = 'VERDICT: NOT WORTH A LISTING, the likes of it start at 3 Exalted. A vendor or a Salvage Bench'; c = said('SELL IT: Old Hold is better.', junk); assert is_(c)[:2] == ('Vendor it', '3 Exalted') and c['tone'] == 'junk'
    assert is_(said('STASH IT: better than what is worn, but not yet: 8 Dexterity short.', 'VERDICT: ASK 1 Chaos')) == ('Stash it', '1 Chaos', '8 Dexterity short')
    assert verdict.summed(X, W('SELL IT: x'), None)['word'] == 'One moment' and is_(verdict.summed(X, None, ['t', 'VERDICT: ASK 5 Chaos'])) == ('Sell it', '5 Chaos', '')
    c = verdict.summed(X, W('SELL IT: Old Hold is better.'), ['t', junk, 'CATCH: runeforged ones ask 6 Chaos, 100 for sale. The Verisium Anvil shows what it costs']); assert (c['word'], c['price'], c['watch']) == ('Forge it?', '6 Chaos', [])


def test_a_picture_the_market_showed_is_kept(book, monkeypatch):
    x = verdict.appraise.read('Item Class: Gloves\nRarity: Rare\nGale Hold\nEmbroidered Gloves\n')[0]; monkeypatch.setattr(verdict.hunt, 'remembered', dict); assert verdict.picture(x) is None
    monkeypatch.setattr(verdict.appraise, 'PICTURES', {'Embroidered Gloves': 'https://web.poecdn.com/a.png'}); assert verdict.picture(x) == 'https://web.poecdn.com/a.png'
    assert not verdict.appraise.PICTURES and verdict.picture(x) == 'https://web.poecdn.com/a.png', 'it is there the next time too, before anybody asked the market'


def test_a_catch_on_the_page_is_one_short_line(book):
    c = verdict.summed(X, W('WEAR IT.', catch='Old Hold is a unique, worn for what it does. Its special line goes'), ['t', 'VERDICT: ASK 2 Divine', 'CATCH: only 6 for sale, so that is what sellers hope for, and nobody knows what one went for'])
    assert c['watch'] == ['Old Hold is a unique, worn for what it does', 'Only 6 for sale']
    assert not verdict.summed(X, W('WEAR IT.', catch='Cold drops to 50%, 75% is what the endgame asks for'), None)['watch'], 'the table has that already'


def test_orbs_are_never_priced_in_themselves(book, monkeypatch):
    """The first item anybody copied were two Chaos Orbs. "Sell it, 2 Chaos for 2", said the page, and then "One moment" for minutes (Dec 28, 2026)."""
    monkeypatch.setattr(verdict.prices, 'load', lambda: dict(at=time.time(), divine=300, stack={'Chaos Orb': [15, 900, ''], 'Exalted Orb': [1, 900, ''], 'Divine Orb': [300, 900, ''], 'Odd Rune': [4, 2, '']}))
    week = dict(n=[1, 1, 1, 1, 1, 1, 1.1]); monkeypatch.setattr(verdict.trends, 'week_of', lambda name: week['n']); monkeypatch.setattr(verdict.trends, 'signal', lambda w: 'buy')
    said = lambda name, n: verdict.orb(dict(name=name, stack=n, rarity='Currency'))
    c = said('Chaos Orb', 2); assert (c['name'], c['price'], c['note'], c['why']) == ('2 x Chaos Orb', '30 Exalted', '15 Exalted each', 'Up 10% against the Divine in a week, so keep it for now') and said('Chaos Orb', 40)['price'] == '2 Divine'
    assert said('Exalted Orb', 60)['price'] == '4 Chaos' and (said('Divine Orb', 1)['price'], said('Divine Orb', 1)['note']) == ('300 Exalted', 'On the currency exchange')
    week['n'] = [None] * 7; assert (said('Odd Rune', 1)['price'], said('Odd Rune', 1)['note']) == ('4 Exalted', 'Hardly anybody buys it, so it may take a while') and said('Waystone', 1) is None
    seen = []; verdict.look('Item Class: Stackable Currency\nRarity: Currency\nChaos Orb\n--------\nStack Size: 2/20\n', lambda *a: seen.append(a)); assert len(seen) == 1 and seen[0][0]['price'] == '30 Exalted'


def test_a_copied_item_is_on_the_page_for_a_minute(book, monkeypatch):
    monkeypatch.setattr(verdict.card, 'Hero', lambda: None); monkeypatch.setattr(verdict, 'wear', lambda h, x: W('WEAR IT.')); monkeypatch.setattr(verdict.appraise, 'judge', lambda x: ['t', 'VERDICT: ASK 2 Divine'])
    seen = []; verdict.look('Item Class: Gloves\nRarity: Rare\nGale Hold\nEmbroidered Gloves\n', lambda *a: seen.append(a[0]['word']) or verdict.show(*a)); assert seen == ['One moment', 'Wear it', 'Wear it']
    b = now.board({}, []); assert (b['kind'], b['name'], b['word']) == ('item', 'Gale Hold', 'Wear it') and b['quiet']; core.write_json(now.COPIED, dict(core.read_json(now.COPIED, {}), at=time.time() - 61)); assert (now.board({}, []) or {}).get('kind') != 'item'
    core.write_json(now.COPIED, {}); verdict.look('just some text'); assert not core.read_json(now.COPIED, {})
