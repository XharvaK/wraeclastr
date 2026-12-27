"""Skills that items bring: what they do to an enemy is in the numbers for as long as the item is worn, and what no number has is said."""
import copy, json

import pytest

import characters


@pytest.fixture(scope='module')
def tried(pob, tmp_path_factory):
    """A Ranger of nobody with a belt that blinds, and the same with a plain belt put on."""
    import engine, core, pretend
    c = copy.deepcopy(characters.made('ranger')); who = c.get('character', c)
    who['equipment'] = [x for x in who['equipment'] if x['inventoryId'] != 'Belt'] + [characters.worn('Plate Belt', 'Belt', (), 'Unique', "Solerai's Radiance", skill=('Blazing Glare', 18))]
    f = tmp_path_factory.mktemp('blind') / 'c.json'; f.write_text(json.dumps(c), encoding='utf-8')
    plain = pretend.item('Plate Belt', 'Belt')
    def run(*switches): p = copy.deepcopy(core.profile()); p['fight']['switches'] = list(switches); return engine.run(str(f), 7, [['plain', 'wear', plain, True], ['line', 'line', '+10 to maximum Life'], ['again', 'wear', plain, True]], profile=p)
    return run


@pytest.fixture(scope='module')
def seen(tried): return tried()


def test_a_belt_that_blinds_is_counted_by_itself(seen):
    mine = [x for x in seen['assumed'] if x['switch'] == 'conditionEnemyBlinded']
    assert len(mine) == 1 and mine[0]['by'] == 'Blazing Glare' and mine[0]['struck'] == 1 and mine[0]['effect'] == 100
    a, b = seen['seen']['plain']['moved']['evade']; assert b < a  # the blind goes with the belt
    assert seen['gains']['plain'][1] < -.02


def test_the_belt_back_on_brings_the_blind_back(seen):
    assert seen['gains']['again'] == pytest.approx(seen['gains']['plain'], abs=1e-6) and seen['gains']['line'][1] > 0


def test_the_skill_that_goes_is_named_with_its_worth(seen):
    import facts
    (name, words, counted), = facts.skills_of(seen['seen']['plain'])[0]
    assert name == 'Blazing Glare' and counted and 'survival, counted' in words and not facts.skills_of(seen['seen']['plain'])[1]


def test_the_player_knows_better(tried):
    import facts
    r = tried('-conditionEnemyBlinded'); assert not [x for x in r['assumed'] if x['switch'] == 'conditionEnemyBlinded'] and 'evade' not in r['seen']['plain']['moved']
    assert not facts.skills_of(r['seen']['plain'])[0][0][2]  # then no number has the skill, and that is said


def test_what_no_number_has_is_said():
    import facts
    gone, new = facts.skills_of(dict(gone=[dict(name='Moon Dance', damage=0, survival=0, does='Dance  under the moon.')], brought=[dict(name='Sun Dance', damage=.1, survival=-.02, does='')]))
    assert gone == [('Moon Dance', 'Moon Dance (NOT counted: Dance under the moon.)', False)] and new == [('Sun Dance', 'Sun Dance (worth 10% damage and -2% survival, counted)', True)]
    assert facts.skills_of(None) == ([], [])


def test_weights_with_a_word_of_the_player_are_remembered(monkeypatch):
    """What came back out of the file never was the same as before, so every card weighed every line again."""
    import core, worth
    p = copy.deepcopy(core.profile()); p['worth'] = {'movement speed': .4, 'maximum mana': .03}; monkeypatch.setattr(core, 'profile', lambda *a: p)
    c = characters.made('ranger'); at = worth.stage(c.get('character', c), 7, 7); assert json.loads(json.dumps(at)) == at
