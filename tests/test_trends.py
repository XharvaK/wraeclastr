"""The log of prices and its signals: made up prices, no internet."""
import time

import pytest

import core, farm, now, prices, server, trends

RISE, FALL = [10, 10, 11, 12, 13, 14, 15], [10, 9, 9, 8, 8, 7, 7]


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(trends, 'DAYS', str(tmp_path / 'prices')); monkeypatch.setattr(farm, 'STASH', str(tmp_path / 'stash.json')); monkeypatch.setattr(trends, '_cache', {})
    monkeypatch.setattr(prices, 'league', lambda: 'Some League'); monkeypatch.setattr(prices, 'solo', lambda: False)
    monkeypatch.setattr(prices, 'load', lambda: dict(at=time.time(), stack={'Orb of Chance': [1, 1, 'Currency'], 'Divine Orb': [1, 1, 'Currency']}))


def fill(name, line, volume=100, last=None):
    for back, price in enumerate(reversed(line)): trends.add(trends.before(last or trends.day(), back), {name: [price, volume]}, {}, exalted=300)


def test_what_a_signal_is():
    assert trends.signal(RISE) == 'buy' and trends.signal(FALL) == 'sell' and trends.signal([10] * 7) is None
    assert trends.signal([10, 5, 5, 5, 5, 5, 8]) is None, 'down in the week and back up again'
    assert trends.signal([None, *RISE[1:]]) is None and trends.signal(RISE[1:]) is None, 'a week with a hole says nothing'


def test_a_price_list_fills_the_days_nobody_played(world):
    trends.add(trends.before(trends.day(), 2), {'Rune': [7, 50]}, {})
    d = dict(at=time.time(), divine=300, stack={'Rune': [600, 80, 'Runes'], 'New Rune': [300, 9, 'Runes']}, uniques=[['Hat', 'Felt Cap', 30, 5]])
    trends.keep(d, dict(stack={'Rune': [0, 0, 0, 0, 0, 50, 100], 'New Rune': [None] * 7}, uniques={'Hat, Felt Cap': [0, 0, 0, 0, 0, 0, 0]}))
    assert trends.week_of('Rune') == [1, 1, 1, 1, 7, 1.5, 2], 'what was logged that day counts more than a line looked up later'
    assert trends.week_of('New Rune') == [None] * 6 + [1] and trends.log()[trends.day()]['uniques'] == {'Hat, Felt Cap': [.1, 5]}
    assert trends.log()[trends.day()]['exalted'] == 300


def test_one_odd_trade_makes_no_price(world):
    """On Dec 31 two Regal Shards were 66 Exalted, on the same page as a Regal Orb for 0.7."""
    book = lambda back=0: dict(at=time.time() - back * 86400, divine=300, uniques=[], stack={'Regal Shard': [33, .6, 'Currency'], 'Regal Orb': [.7, 100, 'Currency'], 'Rune': [27, .2, 'Runes'], 'Sold a lot': [27, 50, 'Runes'], 'New': [27, .2, 'Runes']})
    for name in ('Regal Shard', 'Rune', 'Sold a lot'): fill(name, [1 / 300] * 5, last=trends.before(trends.day(), 4))
    d = book(3); trends.steady(d); assert {n: x[0] for n, x in d['stack'].items()} == {'Regal Shard': .07, 'Regal Orb': .7, 'Rune': 1, 'Sold a lot': 27, 'New': 27}
    trends.keep(d, dict(stack={}, uniques={})); there = trends.log()[trends.before(trends.day(), 3)]['stack']['Rune']; assert there == [.0033333, .2, .09], 'the log has both'
    for back in (2, 1): d = book(back); trends.steady(d); trends.keep(d, dict(stack={}, uniques={}))
    d = book(); [trends.add(trends.before(trends.day(), n), {'Rune': [1 / 300, .2, .09]}, {}) for n in range(1, 5)]; trends.steady(d); assert d['stack']['Rune'][0] == 27, 'it stayed up, so it is the price now'
    assert d['stack']['Regal Shard'][0] == .07 and trends.signals() is not None and trends.score() is not None, 'never more than a tenth of its orb'


def test_sell_and_keep_are_about_the_stash_and_buy_is_what_one_can_afford(world):
    fill('Chaos Orb', [.04] * 7); fill('Falling', FALL); fill('Not Mine', FALL); fill('Rising', RISE); fill('Too Dear', RISE); fill('Cheap', [x / 100 for x in RISE]); fill('Rare', [x / 100 for x in RISE], volume=2)
    core.write_json(farm.STASH, {'Falling': 3, 'Rising': 1, 'Divine Orb': 9, 'Gone': 0}); s = trends.signals()
    assert [[x['name'] for x in s[k]] for k in ('sell', 'keep', 'buy')] == [['Falling'], ['Rising'], ['Cheap']]
    assert s['sell'][0]['worth'] == 6300 and s['sell'][0]['week'] == -30


def test_no_signals_without_a_market_or_fresh_prices(world, monkeypatch):
    assert trends.signals() is None
    fill('Rising', RISE, last=trends.before(trends.day(), 2)); assert trends.signals() is None
    fill('Rising', RISE); assert trends.signals(); monkeypatch.setattr(prices, 'solo', lambda: True); assert trends.signals() is None


def test_the_score_is_counted_and_not_claimed(world):
    fill('Right', [*RISE, 16, 17, 18, 18]); fill('Wrong', [*FALL, 9, 9, 12, 12]); s = trends.score()
    assert s['buy'] == [1, 1] and s['sell'] == [0, 1], s


def test_what_lies_in_the_stash(world, capsys):
    trends.have(['9 divine orb', '4 Orb of Chance', '2 Ritual Tablet']); trends.have(['0 Orb of Chance'])
    assert trends.stash() == {'Divine Orb': 9, 'Ritual Tablet': 2}
    for bad in ('Divine Orb', '3 Orb of Nothing'):
        with pytest.raises(SystemExit): trends.have([bad])


def test_the_whole_list_comes_every_hour(world, monkeypatch):
    got = []; monkeypatch.setattr(prices, 'fetch_rates', lambda: None); monkeypatch.setattr(prices, 'fetch', lambda: got.append(1)); monkeypatch.setattr(now, 'where', lambda: (core.ENDGAME, core.ENDGAME))
    monkeypatch.setattr(core, 'read_json', lambda *a: {})
    class Now:
        def __init__(self, target, daemon): self.start = target
    monkeypatch.setattr(server.threading, 'Thread', Now)
    for age, asked in ((.5, 0), (1, 1)):
        monkeypatch.setattr(server, 'rates_due', 0); monkeypatch.setattr(prices, 'load', lambda: dict(at=time.time() - age * 3600)); server.look_at_rates(); assert len(got) == asked
