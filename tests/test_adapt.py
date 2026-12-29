"""How safety is weighed after what the deaths in the log say, and the search for two pieces at once."""
import pytest

from test_finder import SPEC, dressed, f, book, find, profile  # noqa: F401  (f and book are fixtures)

HOUR = 3600


@pytest.fixture
def adapt(data, monkeypatch, tmp_path):
    import adapt, core
    monkeypatch.setattr(adapt, 'STATES', str(tmp_path / 't.json')); monkeypatch.setattr(adapt, 'FILE', str(tmp_path / 'a.json')); p = core.load_toml('none', core.PROFILE_SHAPE)
    monkeypatch.setattr(core, 'profile', lambda: p); return adapt


def row(survival, hours, deaths): return dict(at=0, survival=survival, hours=hours, deaths=deaths)
def stay(start, level, deaths=0, code='MapSlash', hours=.25): return dict(code=code, level=level, start=start * HOUR, end=(start + hours) * HOUR, away=0, away_spans=[], deaths=deaths)
def learned(f, monkeypatch, **what): monkeypatch.setattr(f.hunt.adapt, 'now', lambda: dict(safety=1, room=0, why='') | what)


# ---------- what the deaths say ----------

def test_without_history_nothing_changes(adapt):
    assert adapt.now() == adapt.NOTHING == adapt.learn([]) and adapt.refresh() == adapt.NOTHING
    for rows in ([row(1000, 5, 0)], [row(1000, 5, 9)], [row(1000, .1, 1)]): assert adapt.learn(rows)['safety'] == 1, 'there is nothing to compare with'


def test_who_stops_dying_after_new_armour_gets_damage(adapt):
    r = adapt.learn([row(30000, 8, 14), row(38000, 8, 11), row(46000, 4, 2)])
    assert r['safety'] < .8 and 3 < r['room'] <= adapt.WIDEST and '2 deaths in 4.0 hours' in r['why'] and 'damage counts more' in r['why']


def test_who_dies_more_gets_safety(adapt):
    r = adapt.learn([row(40000, 8, 4), row(33000, 1.5, 5)]); assert r['safety'] > 1.25 and r['room'] == 0 and 'safety counts more' in r['why']


def test_one_death_alone_changes_little(adapt):
    calm = [row(40000, 8, 10), row(50000, 4, 1)]; a, b = adapt.learn(calm), adapt.learn(calm[:1] + [row(50000, 4, 2)]); assert a['safety'] < b['safety'] < 1
    assert adapt.learn([row(40000, 8, 4), row(50000, .1, 1)])['safety'] == 1, 'the first death with new gear is no trend'
    assert adapt.learn([row(40000, 8, 14), row(50000, .5, 0)])['safety'] == 1, 'and half an hour without one is none either'


def test_small_losses_do_not_add_up(adapt):
    """What may still be given away is counted from the best of this time, not from what is left of it."""
    before = [row(30000, 10, 20)]; full = adapt.learn(before + [row(46000, 4, 1)])['room']; less = adapt.learn(before + [row(46000, 4, 1), row(43500, 2, 0)])['room']; assert 0 < less < full - 3


def test_easy_maps_and_bosses_say_nothing(adapt):
    states = [dict(at=0, survival=100), dict(at=10 * HOUR, survival=200)]
    hard, easy = [stay(k, 80, 1) for k in range(3)], [stay(10 + k, 74) for k in range(3)]
    assert [(r['hours'], r['deaths']) for r in adapt.times(states, hard + easy)] == [(.75, 3), (0, 0)] and adapt.learn(adapt.times(states, hard + easy))['safety'] == 1
    assert adapt.times(states, hard + [stay(11, 80, 7, 'MapUberBoss_Monolith')])[1]['deaths'] == 0


def test_what_the_log_has_forgotten_stays_counted(adapt):
    states = [dict(at=0, survival=100, hours=5, deaths=9), dict(at=10 * HOUR, survival=200)]; r = adapt.times(states, [stay(11, 80, 2)]); assert (r[0]['hours'], r[0]['deaths'], r[1]['deaths']) == (5, 9, 2)


def test_only_a_real_change_is_a_new_state(adapt):
    assert adapt.note(dict(survival=1000.4), 1) and not adapt.note(dict(survival=1010), 2) and adapt.note(dict(survival=1100), 3) and not adapt.note({}, 4)
    assert [s['survival'] for s in adapt.core.read_json(adapt.STATES, [])] == [1000, 1100]


def test_it_can_be_switched_off(adapt):
    adapt.core.write_json(adapt.FILE, dict(safety=.5, room=9, why='x')); assert adapt.now()['safety'] == .5
    adapt.core.profile()['fight']['adapt'] = False; assert adapt.now() == adapt.NOTHING


def test_the_word_of_the_player_goes_over_it(adapt):
    adapt.core.write_json(adapt.FILE, dict(safety=1.8, room=0, why='x')); fight = adapt.core.profile()['fight']
    fight['stance'] = 'damage'; r = adapt.now(); assert r['safety'] < 1 and r['room'] and 'asked for damage' in r['why']
    fight['stance'] = 'safety'; assert adapt.now()['safety'] == 1.8 and adapt.now()['room'] == 0
    fight['stance'] = 'auto'; assert adapt.now()['why'] == 'x'


def test_a_stance_and_a_budget_are_said_in_words(f, monkeypatch):
    import plan
    saved = []; p = profile(f, monkeypatch); monkeypatch.setattr(f.core, 'load_toml', lambda *a: p); monkeypatch.setattr(f.core, 'save_profile', saved.append)
    assert 'Damage counts more' in plan.stance('damage') and saved[0]['fight']['stance'] == 'damage'
    with pytest.raises(SystemExit): plan.stance('yolo')
    assert plan.change({}, 'budget', ['2 Divine'], False, False)[0]['budget'] == 740 and plan.change({}, 'budget', ['5 chaos'], False, False)[0]['budget'] == 75 and plan.change({}, 'budget', ['10'], False, False)[0]['budget'] == 10


# ---------- the same find for another player ----------

def test_the_same_gloves_are_right_for_one_and_wrong_for_another(f, monkeypatch):
    """The case of Dec 28, 2026: about 15% more damage for 9% survival, for next to nothing."""
    profile(f, monkeypatch); j = find(f, 0, 15, -9, 10)[1]
    learned(f, monkeypatch); assert not f.hunt.real(j, 10, 3700)
    learned(f, monkeypatch, safety=.66, room=9.4); assert f.hunt.real(j, 10, 3700)
    learned(f, monkeypatch, safety=1.5); assert not f.hunt.real(j, 10, 3700)
    learned(f, monkeypatch, safety=.66, room=9.4); assert not f.hunt.real(find(f, 1, 20, -14, 10)[1], 10, 3700), 'more than there is to spare'
    j['lost'] = ['50% increased Freeze Duration']; assert not f.hunt.real(j, 10, 3700), 'a line that has to stay is no matter of weight'


def test_a_real_choice_is_named_when_nothing_is_clearly_better(f, monkeypatch):
    profile(f, monkeypatch); learned(f, monkeypatch); rated = [find(f, 0, 14, -9, 10), find(f, 1, -6, 9, 10), find(f, 2, 3, -20, 10)]
    assert [(w, x[0]['id']) for w, x in f.hunt.trades(rated)] == [('for more damage', rated[0][0]['id']), ('for more safety', rated[1][0]['id'])]


def test_a_choice_goes_on_the_page_and_says_that_it_is_none_better(f, monkeypatch):
    monkeypatch.setattr(f.hunt, 'exact_link', lambda r: ('link', 1)); profile(f, monkeypatch); learned(f, monkeypatch)
    out = f.hunt.settle(SPEC, None, None, [find(f, 0, 14, -9, 10), find(f, 1, -6, 9, 10)]); assert out['choice'] and [k['why'] for k in out['cards']] == ['More damage', 'More safety'] and 'No clear upgrade' in out['note']
    assert not f.hunt.settle(SPEC, None, None, [find(f, 0, 14, 0, 10), find(f, 1, 14, -9, 10)])['choice'], 'where there is an upgrade, that is the answer'


def test_the_second_piece_stays_on_the_page_when_the_first_is_worn(f, monkeypatch):
    import time
    card = lambda name: dict(name=name, state='open'); m = dict(id='m', at=time.time(), cards=[card('A'), card('B')], pair=dict(price='1 Divine'))
    monkeypatch.setattr(f.now, 'read_json', lambda path, other=None: m if path == f.now.MARKET else other)
    gear = lambda *names: [dict(name=n, base='x') for n in names]; states = lambda b: b and b['kind'] == 'market' and [k['state'] for k in b['cards']]
    assert states(f.now.board({}, gear('A'))) == ['worn', 'open'] and not states(f.now.board({}, gear('A', 'B')))
    m.pop('pair'); assert not states(f.now.board({}, gear('A')))


# ---------- two at once ----------

def piece(f, n, damage, survival, cost, slot='Gloves', **more):
    r, j, q, cost = find(f, n, damage, survival, cost, **more); return dict(r=r, q=q, j=j, slot=slot, price=cost, cost=cost, fit=r['item'], extra=0, plain=damage + survival)


def pair_of(f, a, b, damage, survival): return dict(a=a, b=b, cost=a['cost'] + b['cost'], j=find(f, 99, damage, survival, 0)[1])


def test_a_pair_has_to_beat_each_piece_alone(f, monkeypatch):
    import pair
    profile(f, monkeypatch); learned(f, monkeypatch); a, b = piece(f, 0, 14, 0, 100), piece(f, 1, 1, 1, 1500, 'Boots')
    assert pair.good([pair_of(f, a, b, 15, 1)], [a, b], 3700) == [], 'the boots only ride along'
    x, y = piece(f, 2, 4, 0, 100), piece(f, 3, 0, 4, 100, 'Boots'); assert not f.hunt.real(x['j'], 100, 3700) and pair.good([p := pair_of(f, x, y, 9, 5)], [x, y], 3700) == [p], 'two small steps add up'
    assert pair.good([pair_of(f, x, y, 30, -15)], [x, y], 3700) == [], 'and do not hide a hole'


def test_the_piece_that_is_harder_to_replace_is_bought_first(f):
    import pair
    a, b = piece(f, 0, 9, 0, 100), piece(f, 1, 9, 0, 100, 'Boots'); others = [piece(f, 10 + k, 9, 0, 110) for k in range(4)]
    assert [(x['slot'], n) for x, n in pair.order(dict(a=a, b=b), dict(Gloves=[a, *others], Boots=[b]))] == [('Boots', 0), ('Gloves', 4)]


def test_one_piece_brings_back_what_the_other_takes(f, monkeypatch):
    import pair
    profile(f, monkeypatch); c = dressed(f, ('+38% to Lightning Resistance',)); cls = f.hunt.character.class_of(c); of = lambda c: f.totals.numbers(c, cls, 7)
    short = next(r['under'] for r in of(c)['resistances'] if r['element'] == 'Lightning'); worn = next(x for x in c['equipment'] if x['name'] == 'Old Hands')
    worn['explicitMods'].append(dict(description=f'+{short}% to Lightning Resistance')); before = of(c); make = lambda kind, name, *lines: f.characters.worn(f.base(kind), kind, lines, name=name)
    a = dict(piece(f, 0, 0, 0, 10), fit=make('Gloves', 'New Hands', '+50 to maximum Life')); b = dict(piece(f, 1, 0, 0, 10, 'Boots'), fit=make('Boots', 'New Feet', f'+{short + 38}% to Lightning Resistance')); plain = dict(b, fit=make('Boots', 'Bare Feet'))
    monkeypatch.setattr(f.hunt, 'spare_money', lambda s: .1); p = pair.together(c, cls, 7, before, a, b, SPEC); assert p and p['cost'] == 20 and not p['j']['gap']
    assert pair.together(c, cls, 7, before, a, plain, SPEC) is None and pair.together(c, cls, 7, before, a, b, dict(SPEC, max=15)) is None and pair.together(c, cls, 7, before, a, a, SPEC) is None


def test_a_small_gap_may_not_become_a_big_one(f):
    n = lambda cold: dict(resistances=[dict(element='Cold', under=cold), dict(element='Chaos', under=40)])
    assert f.mend.gaps(n(0), n(3)) == dict(Cold=3) and f.mend.gaps(n(3), n(6)) == {} and f.mend.gaps(n(3), n(41)) == dict(Cold=38)


def test_only_a_clear_upgrade_is_called_better_in_the_headline(f):
    import slots
    assert slots.headline('helmet', ['one'], False) == 'A better helmet' and slots.headline('boots', ['one'], False) == 'Better boots'
    assert slots.headline('helmet', ['one'], True) == 'Another helmet' and slots.headline('gloves', ['one'], True) == 'Other gloves', 'a choice costs something else'
    assert slots.headline('belt', [], False) == 'No better belt'
