"""How safety is weighed after what the deaths in the log say, and the search for two pieces at once."""
import pytest

from test_finder import SPEC, dressed, f, book, profile  # noqa: F401  (f and book are fixtures)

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


def test_the_second_piece_stays_on_the_page_when_the_first_is_worn(f, monkeypatch):
    import time
    card = lambda name: dict(name=name, state='open'); m = dict(id='m', at=time.time(), cards=[card('A'), card('B')], pair=dict(price='1 Divine'))
    monkeypatch.setattr(f.now, 'read_json', lambda path, other=None: m if path == f.now.MARKET else other)
    gear = lambda *names: [dict(name=n, base='x') for n in names]; states = lambda b: b and b['kind'] == 'market' and [k['state'] for k in b['cards']]
    assert states(f.now.board({}, gear('A'))) == ['worn', 'open'] and not states(f.now.board({}, gear('A', 'B')))
    m.pop('pair'); assert not states(f.now.board({}, gear('A')))




def test_a_small_gap_may_not_become_a_big_one(f):
    n = lambda cold: dict(resistances=[dict(element='Cold', under=cold), dict(element='Chaos', under=40)])
    assert f.mend.gaps(n(0), n(3)) == dict(Cold=3) and f.mend.gaps(n(3), n(6)) == {} and f.mend.gaps(n(3), n(41)) == dict(Cold=38)
