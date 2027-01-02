"""The shop book and the goodnight card."""
import time

import pytest

import appraise, core, diary, gamelog, hunt, night, now, shop

ITEM = 'Item Class: Gloves\nRarity: Rare\nGale Hold\nEmbroidered Gloves\n--------\nItem Level: 67\n'


@pytest.fixture
def market(monkeypatch, tmp_path):
    for m, n in ((shop, 'FILE'), (night, 'FILE'), (now, 'MAPCARD'), (diary, 'RUNS'), (diary, 'BAGS'), (diary, 'WHY')): monkeypatch.setattr(m, n, str(tmp_path / f'{m.__name__}_{n}.json'))
    monkeypatch.setattr(shop.prices, 'load', lambda: dict(at=time.time(), divine=300, stack={'Chaos Orb': [15, 1, '']}, uniques=[])); monkeypatch.setattr(shop.prices, 'solo', lambda: False)
    monkeypatch.setattr(core, 'market_on', lambda: True); monkeypatch.setattr(hunt, 'wait_for', lambda n: 0); (tmp_path / 'item.txt').write_text(ITEM, encoding='utf-8')
    found = dict(ex=300, sure=True); monkeypatch.setattr(appraise, 'judge', lambda x: x.update(found=dict(found)) or [])
    return dict(file=str(tmp_path / 'item.txt'), found=found)


def later(hours):
    """As if everything in the book had happened that long ago."""
    rows = shop.book()
    for x in rows:
        for k in ('since', 'changed'): x[k] -= hours * 3600
        if x['seen']: x['seen']['at'] -= hours * 3600
        if x.get('first'): x['first'] -= hours * 3600
        if x['gone']: x['gone']['at'] -= hours * 3600
        for l in x.get('looks') or []:
            for k in ('at', 'made'): l[k] -= hours * 3600
    shop.save(rows)


def test_from_the_shelf_to_the_buyer(market):
    assert shop.add(market['file'], '2 divine') == 'Gale Hold is in the book for 2 Divine.' and shop.ask('gale', '40 chaos') == 'Gale Hold: 2 Divine before, 40 Chaos now.'
    later(5); assert shop.close('Gale Hold') == 'Gale Hold: sold for 40 Chaos after 5 hours.' and not shop.open_()
    with pytest.raises(SystemExit): shop.close('Gale Hold')
    with pytest.raises(SystemExit): shop.add('Something', 'a lot')


def test_it_says_when_similar_ones_got_cheaper(market):
    shop.add(market['file'], '2 divine'); x = shop.due(); assert x['name'] == 'Gale Hold', 'at once: what is too cheap is gone in minutes'; shop.check(x)
    n = shop.nudges()[0]; assert n['a'] == 'Gale Hold is too dear now' and n['b'] == 'You ask 2 Divine, similar ones 1 Divine' and shop.due() is None
    shop.ask('Gale Hold', '1 divine'); assert not shop.nudges(), 'the player has done it'


def test_it_says_when_it_could_bring_more_and_when_nobody_comes(market):
    shop.add(market['file'], '10 chaos'); later(2); shop.check(shop.due()); assert 'could bring more' in shop.nudges()[0]['a']
    market['found'].update(ex=150); later(30); shop.check(shop.due()); assert shop.nudges()[0]['a'] == 'Nobody bought Gale Hold yet' and '32 hours at 10 Chaos' in shop.nudges()[0]['b']
    market['found'].update(ex=60, sure=False); shop.check(shop.open_()[0]); assert 'too dear' not in str(shop.nudges()), 'three listings are no market'


@pytest.fixture
def dear(market, monkeypatch):
    """A market that answers with listings: on[id] is what one of them asks now."""
    on = {f'i{n}': 300 * n for n in (1, 9, 10, 12, 14, 15, 16, 18, 20, 30)}; asked = []
    def listed(q):
        asked.append(q); rows = sorted(on.items(), key=lambda x: x[1])[:10]; appraise.last[0] = dict(q='the question', query='x', ids=[[i, ex] for i, ex in rows], total=out['many']); return 40, [(ex, 0) for _, ex in rows]
    def judge(x): _, cheap = listed('full'); x.update(found=dict(ex=cheap[2][0], sure=True), asked=appraise.last[0]); return []
    monkeypatch.setattr(appraise, 'listed', listed); monkeypatch.setattr(appraise, 'judge', judge); monkeypatch.setattr(core, 'ready', lambda: True)
    monkeypatch.setattr(hunt, 'fetch', lambda ids, q: [dict(id=i, listing=dict(price=dict(amount=on[i], currency='exalted'))) for i in ids if i in on]); monkeypatch.setattr(hunt, 'in_exalted', lambda p: p['amount'] * {'divine': 300, 'chaos': 15}.get(p['currency'], 1))
    out = dict(market, on=on, asked=asked, many=19); return out


def test_what_is_far_too_cheap_is_said_at_once(dear, capsys):
    """Jan 2, 2027: an amulet was listed for 2 Divine and gone in minutes. Those as good as it asked 9 to 15."""
    dear['many'] = 19; shop.main(['add', dear['file'], '2 divine']); out = capsys.readouterr().out; assert 'GALE HOLD IS TOO CHEAP' in out and 'Start at 15 Divine' in out, 'in the middle, not at the one for 1 Divine that nobody can have'
    shop.ask('Gale Hold', '14 divine'); assert not shop.nudges() and shop.verdicts() == [] and shop.pause() == 600 and shop.due() is None
    later(1); assert shop.due() is None; later(1.1); assert shop.due()['name'] == 'Gale Hold', 'the second look comes after two hours'


def test_three_looks_say_what_buyers_pay(dear):
    shop.add(dear['file'], '14 divine'); shop.check(shop.due()); later(2.1); del dear['on']['i9']; dear['on']['new'] = 3300; shop.check(shop.due())
    assert dear['asked'] == ['full', 'the question'] and not shop.nudges(), 'after the second look the price stays up'
    later(6); del dear['on']['i10']; x = shop.check(shop.due()); w = shop.weigh(x); assert (w['sold'], w['hours'], w['ex']) == (2, 8, 3135), 'two went, for 9 and 10. The cheapest that stayed asks 11, so a little less than that'
    told = shop.verdicts(); assert told == ['Gale Hold: go down to 10 Divine. 2 of 10 like it went in 8 hours'] and shop.verdicts() == [], told
    shop.ask('Gale Hold', '10 divine'); assert shop.nudges()[0]['a'] == 'Gale Hold: keep 10 Divine' and shop.due() is None and shop.pause() == 1800


def test_a_cheap_one_that_nobody_takes_is_a_price(dear):
    """Jan 2, 2027: rings like Tempest Hold asked 1 Chaos, then 3.6, 14, 15, 18, 20 Divine. One oddly cheap one says little, the second one counts."""
    dear['on'].clear(); dear['on'].update(a=15, b=1080, c=4200, d=4500, e=5400, f=6000); shop.add(dear['file'], '5 divine'); x = shop.check(shop.due()); assert shop.start(x) == 3240
    later(2.1); shop.check(shop.due()); later(6); x = shop.check(shop.due()); assert shop.weigh(x)['ex'] == 1080 * .95 and 'go down to 3 Divine' in shop.nudges()[0]['a']
    assert shop.real([15, 20, 4200]) == [15, 20, 4200], 'two of them are a price'


def test_nobody_bought_any_and_all_were_bought(dear):
    shop.add(dear['file'], '14 divine'); shop.check(shop.due()); later(2.1); shop.check(shop.due()); later(6); x = shop.check(shop.due())
    assert shop.weigh(x)['ex'] == 2700 * .95 and 'buyers wait for less' in shop.nudges()[0]['b']
    shop.add(dear['file'], '9 divine'); shop.check(shop.due()); later(2.1); [dear['on'].pop(k) for k in list(dear['on'])]; dear['on'].update(a=9000, b=9600, c=9900); x = shop.check(shop.due())
    assert shop.weigh(x)['ex'] == 4500 and 'could bring more' in shop.nudges()[0]['a'], 'they went for up to 30, half of them for 15 and more'


def test_where_many_are_for_sale_the_price_is_known(dear):
    """Jan 2, 2027: a blue Gold Ring at 45 Chaos was to go up to 6 Divine, with 107 like it for sale from 2.5, 3, 3 and 3. It had waited for two hours."""
    dear['many'] = 107; shop.add(dear['file'], '2 divine'); x = shop.check(shop.due()); assert shop.start(x) == 3000 and 'too cheap' in shop.nudges()[0]['a']
    later(2.1); assert shop.due() and not shop.nudges(), 'nobody took it in two hours, so it is not too cheap'


def test_what_went_within_the_hour_lifts_the_next_one(dear):
    shop.add(dear['file'], '2 divine'); assert 'too cheap' in shop.close('Gale Hold'); shop.add(dear['file'], '2 divine'); x = shop.check(shop.due())
    assert shop.start(x) == 4500 * 1.25 and shop.tag(4500 * 1.25) == '19 Divine'; later(5); assert 'too cheap' not in shop.close('Gale Hold') and shop.lift(x) == 1.25
    assert [shop.tag(n) for n in (20, 290, 470, 600, 7)] == ['1 Chaos', '1 Divine', '31 Chaos', '2 Divine', '7 Exalted']


def test_the_coach_is_not_woken_for_small_change(dear):
    dear['on'].clear(); dear['on'].update(a=20, b=21, c=22); shop.add(dear['file'], '1 chaos'); shop.check(shop.due()); later(40); shop.check(shop.due()); assert shop.nudges() and shop.verdicts() == []
    shop.ask('Gale Hold', '9 chaos'); later(3); shop.ask('Gale Hold', '8 chaos'); assert 'too cheap' not in shop.close('Gale Hold'), 'a lower price that sells at once was right'
    shop.add(dear['file'], '1 chaos'); later(3); shop.ask('Gale Hold', '9 chaos'); assert 'too cheap' in shop.close('Gale Hold'), 'a higher one that sells at once was still too low'


def test_a_name_alone_is_kept_but_never_asked_about(market):
    shop.add('Spirit Spire', '2 divine'); later(40); assert shop.due() is None and not shop.nudges() and len(shop.open_()) == 1


def test_good_night_and_good_morning(market, monkeypatch):
    t = time.time(); monkeypatch.setattr(gamelog, 'update', lambda: []); monkeypatch.setitem(gamelog._state, 'events', [(t - 20 * 3600, 'x'), (t - 9 * 3600, 'x'), (t - 7 * 3600, 'x'), (t - 60, 'x')][:3]); assert round((t - diary.today()) / 3600) == 9
    monkeypatch.setattr(diary, 'runs', lambda: {'a': dict(name='A', at=t - 8 * 3600, end=t - 7 * 3600, seconds=900, deaths=0), 'old': dict(name='B', at=t - 19 * 3600, end=t - 18 * 3600, seconds=900, deaths=3)})
    shop.add('Hat', '1 divine'); shop.close('Hat'); monkeypatch.setattr(now, 'build', lambda: dict(jobs=[dict(key='x', kind='gem', a='Raise a gem', b='')], routes=[]))
    lines, first = night.card(); assert lines == ['1 map, about 15 minutes each', 'Not one death', 'Sold: Hat, 1.0 Divine', 'First tomorrow: Raise a gem'] and night.card('Buy the ring.')[1] == 'Buy the ring'
    core.write_json(night.FILE, dict(at=t - 60, first='x')); assert night.morning() is None
    core.write_json(night.FILE, dict(at=t - 9 * 3600, first='Buy the ring')); assert 'Buy the ring' in night.morning() and night.morning() is None
