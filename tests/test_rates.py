"""What the orbs are worth against each other: made up answers of poe.ninja, no internet."""
import time

import pytest

import core, now, prices, server


@pytest.fixture
def world(monkeypatch, tmp_path):
    day = lambda n: time.strftime('%Y-%m-%dT00:00:00Z', time.gmtime(time.time() - n * 86400)); asked = []
    def ask(path):
        asked.append(path)
        if '/overview' in path: return dict(core=dict(rates=dict(exalted=360, chaos=24)))
        return dict(pairs=[dict(id=k, history=[dict(timestamp=day(n), rate=r * (10 - n) / 10) for n in range(9)]) for k, r in (('exalted', 400), ('chaos', 20), ('annul', 3))])
    monkeypatch.setattr(prices, 'RATES', str(tmp_path / 'rates.json')); monkeypatch.setattr(prices, 'ask', ask)
    monkeypatch.setattr(prices, 'league', lambda: 'Somewhere'); monkeypatch.setattr(prices, 'solo', lambda: False); monkeypatch.setattr(prices, 'fetch', lambda: None)
    return asked


def test_the_rates_and_the_days_before(world):
    prices.fetch_rates(); divine, chaos, both = prices.rates()['lines']
    assert (divine['rate'], chaos['rate'], both['rate']) == (360, 15, 24)
    assert divine['days'][-2:] == [360, 360] and len(divine['days']) == 8 and divine['change'] == 0, 'today counts as now, not as a day before'
    dates = prices.rates()['dates']; assert len(dates) == 8 and dates == sorted(set(dates)) and dates[-1] == time.strftime('%Y-%m-%d', time.gmtime())
    assert both['change'] == 33 and chaos['change'] == -25


def test_no_rates_without_a_market_or_when_they_are_old(world, monkeypatch):
    assert prices.rates() is None
    d = prices.fetch_rates(); core.write_json(prices.RATES, dict(d, at=d['at'] - 7 * 3600)); assert prices.rates() is None
    core.write_json(prices.RATES, dict(d, league='Another')); assert prices.rates() is None
    core.write_json(prices.RATES, dict(d, days=[])); assert prices.rates()['lines'][0]['change'] is None
    core.write_json(prices.RATES, d); monkeypatch.setattr(prices, 'solo', lambda: True); assert prices.rates() is None


def look(monkeypatch):
    class Now:
        def __init__(self, target, daemon): self.start = target
    monkeypatch.setattr(server.threading, 'Thread', Now); server.look_at_rates()


def test_poe_ninja_is_asked_once_an_hour_and_only_in_maps(world, monkeypatch):
    monkeypatch.setattr(server, 'rates_due', 0); monkeypatch.setattr(now, 'where', lambda: (3, 3))
    look(monkeypatch); assert not world, 'nobody in the campaign needs that'
    monkeypatch.setattr(server, 'rates_due', 0); monkeypatch.setattr(now, 'where', lambda: (core.ENDGAME, core.ENDGAME))
    look(monkeypatch); look(monkeypatch); assert len(world) == 2, 'one look is two questions'
    monkeypatch.setattr(server, 'rates_due', 0); look(monkeypatch); assert len(world) == 2, 'a new page goes on with the rates that are there'
    assert server.rates_due > time.time() + 3500


def test_who_opens_them_gets_the_newest(world, monkeypatch):
    lists = []; monkeypatch.setattr(prices, 'fetch', lambda: lists.append(1)); monkeypatch.setattr(prices, 'load', lambda: dict(at=time.time() - 400)); monkeypatch.setattr(server, 'rates_due', 0)
    server.get_rates(60, 300); assert len(world) == 2 and len(lists) == 1 and server.rates_due > time.time() + 3500, 'the hour starts again'
    server.get_rates(60, 300); assert len(world) == 2, 'a second click in the same minute asks nobody'
    d = core.read_json(prices.RATES, {}); core.write_json(prices.RATES, dict(d, at=d['at'] - 61)); server.get_rates(60, 300); assert len(world) == 4
    monkeypatch.setattr(prices, 'solo', lambda: True); core.write_json(prices.RATES, dict(d, at=1)); server.get_rates(60, 300); assert len(world) == 4
    assert server.POST.fullmatch('rates')


def test_a_failed_look_tries_again_later(world, monkeypatch):
    def down(path): raise OSError('no internet')
    monkeypatch.setattr(prices, 'ask', down); monkeypatch.setattr(server, 'rates_due', 0); monkeypatch.setattr(server, 'log', lambda text: None)
    monkeypatch.setattr(now, 'where', lambda: (core.ENDGAME, core.ENDGAME)); look(monkeypatch)
    assert 500 < server.rates_due - time.time() < 700 and prices.rates() is None
