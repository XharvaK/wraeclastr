"""The three Attributes as traffic lights: red is too little or nearly enough for the next gem level, yellow is enough but full, green has room."""
import pytest


@pytest.fixture
def lamp(data):
    """lamp(have, need, ...) gives {Attribute: (light, more)}. The skill is a Fireball of gem level 10, which asks for Intelligence only."""
    import now, tables, totals
    t = tables.load(); gem = t['gems']['Fireball']; assert gem['Int'] and not gem['Str'] and not gem['Dex']
    need_at = lambda k: totals.attribute_need(t['levels'][k - 1], gem['Int'])

    def lamp(*sets, level=90, cap=None, hidden=()):
        full = lambda d: dict(dict.fromkeys(totals.SHORT.values(), 0), **d)
        n = dict(attributes=[dict(have=full(have) if have else None, need=full(need)) for have, need in sets])
        skill = dict(name='Fireball', kind='skill', corrupted=False, asks=t['levels'][9])
        return {x['name']: (x['light'], x['more']) for x in now.lights(n, [skill], level, cap, hidden)}
    lamp.next, lamp.levels = need_at(11), t['levels']
    return lamp


def test_room_full_and_too_little(lamp):
    said = lamp((dict(Strength=60, Dexterity=62, Intelligence=300), dict(Strength=70, Dexterity=60, Intelligence=100)))
    assert said == dict(Str=('up', 10), Dex=('ok', 0), Int=('well', 0))
    assert lamp((dict(Strength=65, Dexterity=64), dict(Strength=60, Dexterity=60)))['Str'] == ('well', 0), 'one more support takes 5'


def test_a_few_more_would_open_the_next_gem_level(lamp):
    have = lambda short: (dict(Intelligence=lamp.next - short), {})
    assert lamp(have(7))['Int'] == ('up', 7) and lamp(have(10))['Int'] == ('up', 10)
    assert lamp(have(11))['Int'][0] != 'up', 'more than ten is a plan and not a step'
    assert lamp(have(7), cap=10)['Int'][0] != 'up', 'that gem does not drop where the character plays'
    assert lamp(have(7), level=lamp.levels[10] - 1)['Int'][0] != 'up', 'the character is too low for it'
    assert lamp(have(7), hidden=['attribute:Int'])['Int'][0] != 'up', 'the player said not now'
    assert lamp((dict(Intelligence=lamp.next - 7), dict(Intelligence=lamp.next - 7)), hidden=['attribute:Int'])['Int'] == ('ok', 0)


def test_the_worse_weapon_set_counts(lamp):
    assert lamp((dict(Dexterity=90), dict(Dexterity=60)), (dict(Dexterity=58), dict(Dexterity=60)))['Dex'] == ('up', 2)


def test_unknown_attributes_show_nothing(lamp): assert lamp((None, dict(Strength=10))) == {}


def test_every_made_up_character_has_three(reports):
    for kind, r in reports.items():
        s = r['state']['lights']; sets = [x for x in r['state']['attributes'] if x['have']]
        assert [x['name'] for x in s] == ['Str', 'Dex', 'Int'], kind
        for x, a in zip(s, ('Strength', 'Dexterity', 'Intelligence')): assert x['room'] == min(y['have'][a] - y['need'][a] for y in sets) and (x['room'] >= 0 or x['more'] == -x['room'])
