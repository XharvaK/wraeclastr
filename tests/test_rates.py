"""What the orbs are worth against each other: made up answers of DivView and poe.ninja, no internet."""
import base64, gzip, io, json, time, urllib.error

import pytest

import core, divview, now, prices, server

HOUR = 3600


class World:
    """DivView with a price for every hour, and poe.ninja with one for every day."""
    def __init__(self): self.asked, self.ninja, self.last, self.down, self.league, self.gap = [], [], int(time.time()) // HOUR * HOUR - HOUR, False, 'somewhere', None

    def price(self, t, n): return None if t == self.gap else [300, 15, 20][n] + (t // HOUR) % 7

    def divview(self, path):
        self.asked.append(path)
        if self.down: raise OSError('no internet')
        kind, name = path.split('/')
        if not name.startswith(self.league): return None
        if kind == 'latest': return dict(hourId=self.last, anchors={k: dict(p=self.price(self.last, n), c24=1.5, spk=[self.price(self.last - (47 - i) * HOUR, n) for i in range(48)]) for n, (k, _) in enumerate(divview.PAIRS)})
        n = next(n for n, (_, x) in enumerate(divview.PAIRS) if x in name); today = self.last // 86400 * 86400
        return dict(hours={str(t): [self.price(t, n), 9] for t in range(today - 40 * 86400, today, HOUR) if time.strftime('%Y-%m', time.gmtime(t)) == name[-7:]})

    def poe_ninja(self, path):
        self.ninja.append(path)
        if self.down == 'both': raise OSError('no internet')
        if '/overview' in path: return dict(core=dict(rates=dict(exalted=360, chaos=24)))
        day = lambda n: time.strftime('%Y-%m-%dT00:00:00Z', time.gmtime(time.time() - n * 86400))
        return dict(pairs=[dict(id=k, history=[dict(timestamp=day(n), rate=r * (10 - n) / 10) for n in range(9) if n != 3]) for k, r in (('exalted', 400), ('chaos', 20), ('annul', 3))])


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World(); monkeypatch.setattr(prices, 'RATES', str(tmp_path / 'rates.json')); monkeypatch.setattr(prices, 'ask', w.poe_ninja); monkeypatch.setattr(divview, 'ask', w.divview)
    monkeypatch.setattr(prices, 'league', lambda: 'Somewhere'); monkeypatch.setattr(prices, 'solo', lambda: False); monkeypatch.setattr(prices, 'fetch', lambda: None)
    monkeypatch.setattr(server, 'log', lambda text: None); monkeypatch.setattr(server, 'rates_due', 0); monkeypatch.setattr(now, 'where', lambda: (core.ENDGAME, core.ENDGAME))
    return w


def change(**new): core.write_json(prices.RATES, dict(core.read_json(prices.RATES, {}), **new))


def test_the_week_hour_by_hour(world):
    prices.fetch_rates(); r = prices.rates(); assert r['source'] == 'DivView' and r['until'] == world.last + HOUR and r['start'] == world.last - 168 * HOUR and not world.ninja
    for n, l in enumerate(r['lines']):
        assert l['line'] == [world.price(t, n) for t in range(r['start'], world.last + 1, HOUR)] and l['rate'] == l['line'][-1] and l['day'] == 1.5
        assert l['week'] == round(100 * (l['line'][-1] / l['line'][0] - 1), 1)


def test_an_hour_nobody_traded_in_has_the_price_before_it(world):
    world.gap = world.last - 60 * HOUR; prices.fetch_rates(); line = prices.rates()['lines'][0]['line']
    assert len(line) == 169 and line[108] == line[107] == world.price(world.gap - HOUR, 0)


def test_the_week_is_asked_for_only_once(world):
    first = prices.fetch_rates(); assert len(world.asked) >= 4; world.asked.clear()
    change(at=first['at'] - 1000); again = prices.fetch_rates(); assert world.asked == ['latest/somewhere'] and again['at'] == first['at'] - 1000, 'the same hour is nothing new for the page'
    world.last += HOUR; world.asked.clear(); new = prices.fetch_rates()
    assert world.asked == ['latest/somewhere'] and new['at'] >= first['at'] and new['series'][0] == [world.price(t, 0) for t in range(new['start'], world.last + 1, HOUR)]
    change(until=world.last - 60 * HOUR); world.asked.clear(); prices.fetch_rates(); assert len(world.asked) >= 4, 'away for days'


@pytest.mark.parametrize('why', ['no answer', 'another league', 'hours late'])
def test_poe_ninja_helps_where_divview_does_not(world, why):
    world.down, world.league = why == 'no answer', 'elsewhere' if why == 'another league' else 'somewhere'
    if why == 'hours late': world.last -= 5 * HOUR
    prices.fetch_rates(); r = prices.rates(); divine, chaos, both = r['lines']
    assert r['source'] == 'poe.ninja' and r['step'] == 86400 and (divine['rate'], chaos['rate'], both['rate']) == (360, 15, 24)
    assert len(divine['line']) == 8 and divine['line'][4] == divine['line'][3], 'a day that is missing has the price before it'
    assert (divine['day'], chaos['day'], both['day']) == (0, -25, 33.3) and r['start'] == int(time.time()) // 86400 * 86400 - 7 * 86400


def test_one_failed_question_keeps_the_good_prices(world):
    prices.fetch_rates(); world.down = True
    with pytest.raises(OSError): prices.fetch_rates()
    assert prices.rates()['source'] == 'DivView' and not world.ninja


def test_no_rates_without_a_market_or_when_they_are_old(world, monkeypatch):
    assert prices.rates() is None
    d = prices.fetch_rates(); change(until=time.time() - 7 * HOUR); assert prices.rates() is None
    change(until=d['until'], league='Another'); assert prices.rates() is None
    core.write_json(prices.RATES, dict(at=time.time(), league='Somewhere', exalted=300, chaos=20, days=[])); assert prices.rates() is None, 'as an older version saved them'
    core.write_json(prices.RATES, d); assert prices.rates(); monkeypatch.setattr(prices, 'solo', lambda: True); assert prices.rates() is None


def look(monkeypatch):
    class Now:
        def __init__(self, target, daemon): self.start = target
    monkeypatch.setattr(server.threading, 'Thread', Now); server.look_at_rates()


def test_nobody_is_asked_before_there_is_something_new(world, monkeypatch):
    monkeypatch.setattr(now, 'where', lambda: (3, 3)); look(monkeypatch); assert not world.asked, 'nobody in the campaign needs that'
    monkeypatch.setattr(now, 'where', lambda: (core.ENDGAME, core.ENDGAME)); server.rates_due = 0; look(monkeypatch); n = len(world.asked); assert n
    look(monkeypatch); server.rates_due = 0; look(monkeypatch); assert len(world.asked) == n, 'a new page goes on with the rates that are there'
    assert server.rates_due >= max(world.last + 2 * HOUR + 720, time.time() + 290)


def test_who_opens_them_gets_the_newest(world, monkeypatch):
    lists = []; monkeypatch.setattr(prices, 'fetch', lambda: lists.append(1)); monkeypatch.setattr(prices, 'load', lambda: dict(at=time.time() - 400))
    server.get_rates(60, 300); n = len(world.asked); assert n and len(lists) == 1
    server.get_rates(60, 300); assert len(world.asked) == n, 'a second click in the same minute asks nobody'
    change(looked=time.time() - 61); server.get_rates(60, 300); assert len(world.asked) == n + 1
    monkeypatch.setattr(prices, 'solo', lambda: True); change(looked=1); server.get_rates(60, 300); assert len(world.asked) == n + 1
    assert server.POST.fullmatch('rates')


def test_a_failed_look_tries_again_later(world, monkeypatch):
    lists = []; monkeypatch.setattr(prices, 'fetch', lambda: lists.append(1)); monkeypatch.setattr(prices, 'load', lambda: dict(at=0)); world.down = 'both'; look(monkeypatch)
    assert 500 < server.rates_due - time.time() < 700 and prices.rates() is None and lists, 'the price list does not wait for the orbs'


def test_a_document_is_unpacked_and_a_missing_one_is_none(monkeypatch):
    body = json.dumps(dict(fields=dict(payloadGz=dict(bytesValue=base64.b64encode(gzip.compress(b'{"hourId": 5}')).decode())))).encode(); urls = []
    monkeypatch.setattr(divview.urllib.request, 'urlopen', lambda r, timeout: (urls.append(r.full_url), io.BytesIO(body))[1]); assert divview.ask('latest/x') == dict(hourId=5) and urls == [divview.BASE + 'latest/x']
    def gone(r, timeout): raise urllib.error.HTTPError(r.full_url, 404, 'no', {}, None)
    monkeypatch.setattr(divview.urllib.request, 'urlopen', gone); assert divview.ask('latest/x') is None
    assert divview.slug('HC Conquerors of Wraeclast') == 'hc-conquerors-of-wraeclast'
