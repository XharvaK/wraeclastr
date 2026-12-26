"""One stat line at a time: what it does for a character, that it does nothing, or that nobody can tell. The characters are made up."""
import json, os, threading

import pytest

import facts


def said(kind, *lines):
    """{line: (verdict, reason, text)} by Path of Building, for a made-up character."""
    import characters, core, engine
    from conftest import DATA
    folder = os.path.join(DATA, 'facts'); os.makedirs(folder, exist_ok=True); source = os.path.join(folder, f'{kind}-{os.getpid()}-{threading.get_ident()}.json')
    with open(source, 'w', encoding='utf-8') as f: json.dump(characters.made(kind), f)
    try: r = engine.run(source, core.ENDGAME, [['line:' + x, 'stat', x] for x in lines])
    finally: os.remove(source)
    out = {}
    for x in lines:
        gain, seen = engine.percent(r['gains']['line:' + x][:2]), r['seen']['line:' + x]
        out[x] = (*facts.judged(gain, seen), facts.answer(gain, seen), seen)
    return out


CHAOS, BOWS, SPELLS, MINIONS = '15% increased Chaos Damage', '20% increased Damage with Bows', '10% increased Spell Damage', 'Minions deal 12% increased Damage'
PIERCE = 'Damage Penetrates 15% Lightning Resistance'
NOBODY = '20% increased Moon Cheese'  # a line of a later patch
OPEN, CHARGE, STUNNED = '30% increased Damage while on Low Life', '8% increased Damage per Power Charge', '15% increased Damage against Stunned Enemies'
EVERY = (CHAOS, BOWS, SPELLS, MINIONS, NOBODY, OPEN, CHARGE, STUNNED, '20% increased Stun Buildup', '+60% to Fire Resistance', '100% increased Evasion Rating from Equipped Body Armour', '10% increased Damage while wielding a Quarterstaff', PIERCE, '+1% to maximum Fire Resistance')
# what each of them must have as an answer. The ranger fights with a bow, the warrior with a mace, the sorceress with spells, the witch with minions
WORKS = dict(ranger={BOWS}, warrior=set(), sorceress={SPELLS}, witch={MINIONS})


@pytest.fixture(scope='module')
def by(data):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(int(os.environ.get('TEST_JOBS', 2))) as pool: return dict(zip(WORKS, pool.map(lambda k: said(k, *EVERY), WORKS)))


@pytest.mark.parametrize('kind', WORKS)
def test_a_line_about_damage_the_character_does_not_deal_is_dead(by, kind):
    got = by[kind]
    assert got[CHAOS][0] == 'dead' and 'DOES NOTHING' in got[CHAOS][2]
    for x in (BOWS, SPELLS, MINIONS):
        assert (got[x][0] == 'works') == (x in WORKS[kind]), (x, got[x])
        if x not in WORKS[kind]: assert got[x][0] in ('dead', 'side'), (x, got[x])
    assert got['10% increased Damage while wielding a Quarterstaff'][0] == 'dead', 'the weapon in hand is no open question'


@pytest.mark.parametrize('kind', WORKS)
def test_a_line_nobody_can_read_is_never_called_useless(by, kind):
    assert by[kind][NOBODY][:2] == ('unsure', 'Path of Building cannot read it')
    assert by[kind]['20% increased Stun Buildup'][0] == 'unsure', 'read, but there is no number that could move'


@pytest.mark.parametrize('kind', WORKS)
def test_a_line_with_an_open_condition_names_it(by, kind):
    what, why, text, _ = by[kind][OPEN]
    assert what == 'unsure' and '"Low Life"' in why and 'cannot tell' in text
    assert by[kind][CHARGE][0] == 'unsure' and 'per "Power Charge"' in by[kind][CHARGE][1]
    assert by[kind][STUNNED][0] == 'unsure' and 'the enemy is "Stunned"' in by[kind][STUNNED][1]


def test_penetration_counts_against_a_boss(by):
    """The enemy of every other test has no resistance, so Path of Building shows nothing for it. That is not a dead line for who deals that damage."""
    what, why, text, _ = by['sorceress'][PIERCE]
    assert what == 'works' and 'against a boss' in text and by['warrior'][PIERCE][0] == 'dead', (text, by['warrior'][PIERCE])


def test_a_higher_cap_is_not_dead_below_the_cap(by):
    assert by['ranger']['+1% to maximum Fire Resistance'][:2] == ('unsure', 'it only helps once that resistance is at its cap') and by['warrior']['+1% to maximum Fire Resistance'][0] == 'works'


def test_what_goes_over_the_cap_is_told(by):
    """The warrior wears more Fire Resistance than the cap lets through, the others are under it."""
    _, _, text, seen = by['warrior']['+60% to Fire Resistance']
    assert 'wasted' in text and facts.wasted(seen) == ['60% Fire']
    _, _, text, seen = by['ranger']['+60% to Fire Resistance']
    assert 'Fire' in text and ' to ' in text and not facts.wasted(seen)


def test_a_body_armour_without_evasion_makes_the_evasion_line_dead(by):
    x = '100% increased Evasion Rating from Equipped Body Armour'
    assert by['ranger'][x][0] == 'works' and 'evade' in by['ranger'][x][2] and by['warrior'][x][0] == 'dead'


def test_charges_and_rage_count_as_full_once_they_are_switched_on(data, monkeypatch):
    """One more Power Charge measured as worth nothing for as long as nobody had told Path of Building that the character uses them."""
    import core
    lines = (CHARGE, '+1 to Maximum Power Charges', "20% increased Damage if you've gained a Power Charge Recently", '8% increased Damage per 10 Rage'); profile = core.profile()
    def on(*switches): monkeypatch.setattr(core, 'profile', lambda: {**profile, 'fight': {**profile['fight'], 'switches': list(switches)}}); return said('warrior', *lines)
    off = on('-usePowerCharges'); assert all(off[x][0] == 'unsure' for x in lines), {x: off[x][:3] for x in lines}
    full = on('usePowerCharges', 'conditionGainedPowerChargeRecently', 'multiplierRage=max'); assert full[CHARGE][0] == 'works' and '% damage' in full[CHARGE][2] and full[lines[2]][0] == 'works', {x: full[x][:3] for x in lines}
    assert facts.best(CHARGE) == ' (at best, with full Power Charges)' and facts.best(lines[3]) == ' (at best, with full Rage)' and not facts.best(CHAOS)


# ---------- the words, without Path of Building ----------

def seen(land=(60, 60), **moved): return dict(moved=moved, land=list(land))


def test_evading_more_is_not_called_a_bigger_hit():
    s = seen((70, 65), evade=(30, 35))
    assert facts.told((0, 10), s) == ['evade 30% to 35%'] and facts.less_often(s) == 5 and not any(facts.hits(facts.moved(s)).values())


def test_a_resistance_is_told_from_and_to_with_what_is_lost():
    s = seen(cold_res=(62, 75), cold_over=(0, 4), cold=(1000, 1500))
    assert facts.told(None, s) == ['Cold 62% to 75% (4% wasted)'] and facts.wasted(s) == ['4% Cold']
    assert facts.told(None, seen(fire_over=(10, 16))) == ['Fire is at its cap already (6% wasted)']


def test_life_makes_every_hit_bigger_and_armour_only_one_kind():
    every = {k: (1000, 1100) for k in facts.HITS}
    assert facts.told((4.2,), seen(**every)) == ['+4% damage', '10% bigger hits survived']
    assert facts.told((-3,), seen(physical=(1000, 1200))) == ['-3% damage', '20% bigger physical hit survived']
    assert facts.told(None, seen(**{**every, 'physical': (1000, 900)})) == ['10% bigger fire, cold, lightning and chaos hits survived', '10% smaller physical hit survived']


def test_nothing_moved_and_nothing_known_say_nothing():
    assert facts.told(None, None) == [] and facts.wasted(None) == [] and facts.less_often(None) == 0
    assert facts.judged(None, None)[0] == 'unsure', 'a line that was never counted is not useless'
    assert facts.dead(['x'], {}, {}) == ([], [])


def test_the_weakest_side_is_the_smallest_hit():
    assert facts.weakest(dict(physical=900, fire=4000, cold=3000, lightning=950, chaos=1200)) == 'physical'


def test_dead_lines_of_a_way_are_counted():
    nothing = dict(moved={}, land=[60, 60], line=dict(read=1, open=[], kind=['Bow'], names=['Damage'], other=None))
    assert facts.dead(['a', 'b', 'a'], {'line:a': (0, 0), 'line:b': (5, 0)}, {'line:a': nothing, 'line:b': dict(nothing, moved={})}) == (['a (2 times)'], [])


def test_a_line_only_a_side_skill_uses_is_told_apart(monkeypatch):
    import core
    s = dict(moved={}, land=[60, 60], line=dict(read=1, open=[], kind=[], names=['Damage'], other=['Raise Shield', .12]))
    monkeypatch.setattr(core, 'profile', lambda: dict(build=dict(main_skills=['Skeletal Sniper'])))
    assert facts.judged((0, 0), s)[0] == 'side' and facts.dead(['a'], {}, {'line:a': s}) == ([], ['a: only for Raise Shield, +12% damage'])
    monkeypatch.setattr(core, 'profile', lambda: dict(build=dict(main_skills=['Skeletal Sniper', 'Raise Shield'])))
    assert facts.judged((0, 0), s)[0] == 'works'


def test_a_piece_of_gear_is_judged_by_all_main_skills_and_by_the_mana():
    """A staff that is good for one skill is not a good staff, and one that leaves no Mana is not either (Dec 24, 2026)."""
    skill = lambda leech, cost=100, uses=2: dict(cost=cost, uses=uses, mana_regen=60, mana_leech=leech, mana_recoup=0)
    rich, poor = facts.flow([skill(200), skill(150)]), facts.flow([skill(60), skill(40)])
    assert rich > 1 > poor > .5 and facts.flow([skill(0, cost=0)]) > 1
    assert facts.whole(6, {'A': 5, 'B': 7}, rich, rich) == (6, []), 'nothing to say'
    damage, words = facts.whole(6, {'A': 16, 'B': -4}, rich, poor)
    assert damage < 0 and 'Mana no longer holds' in words[0] and words[1:] == ['A +16%', 'B -4%']
    assert facts.whole(6, {'A': 6}, .3, .25) == (6, []), 'who lives from flasks and pauses anyway does not lose by that'
    assert facts.whole(6, {'A': 6}, .5, 1.1) == (6, ['Mana holds in a fight'])


def test_empty_detail_formats_suggestions_and_truncates():
    import todo
    assert todo.empty_detail(1, []) == '1 empty support socket'
    assert todo.empty_detail(2, []) == '2 empty support sockets'
    assert todo.empty_detail(2, ['Second Wind III']) == '2 empty: Second Wind III'
    assert todo.empty_detail(1, ['Culmination II', 'Heavy Swing', 'Heft']) == '1 empty: Culmination II, Heavy Swing'
    assert todo.empty_detail(2, ['Very Long Support Name One', 'Very Long Support Name Two']) == '2 empty: Very Long Support Name One'
    assert todo.empty_detail(3, ['One', 'Two', 'Three', 'Four']) == '3 empty: One, Two, Three'


def test_room_deduplicates_and_filters_supports(monkeypatch):
    import todo
    fake = dict(
        fits={'My Buff': ['Alpha I', 'Alpha II', 'Alpha III', 'Beta I', 'Gamma I', 'Delta I', 'Costly']},
        supports={
            'Alpha I': [0, 'Alpha', 1],
            'Alpha II': [0, 'Alpha', 3],
            'Alpha III': [0, 'Alpha', 5],   # tier 5 too high when level=40
            'Beta I': [0, 'Beta', 2],       # rejected
            'Gamma I': [0, 'Gamma', 2],     # blocked by attr_room Strength < 5
            'Delta I': [10, 'Delta', 2],    # affordable when spare=10
            'Costly': [30, 'Costly', 1],    # too much Spirit
        },
        colour={'Alpha I': 'Dexterity', 'Alpha II': 'Dexterity', 'Alpha III': 'Dexterity', 'Beta I': 'Dexterity', 'Gamma I': 'Strength', 'Delta I': 'Intelligence', 'Costly': 'Strength'},
    )
    monkeypatch.setattr(todo.tables, 'load', lambda: fake)
    picks, cheapest = todo.room(dict(name='My Buff', kind='buff', supports=[]), spare=10, level=40, attr_room={'Strength': 3, 'Dexterity': 10, 'Intelligence': 10}, rejected={'beta i'})
    assert picks == ['Alpha II', 'Delta I'] and cheapest == 0
    picks_hi, _ = todo.room(dict(name='My Buff', kind='buff', supports=[dict(name='Alpha I')]), spare=10, level=90, attr_room={'Strength': 10, 'Dexterity': 10, 'Intelligence': 10})
    assert picks_hi == ['Beta I', 'Gamma I', 'Delta I']


def test_picks_from_filters_and_deduplicates():
    from types import SimpleNamespace
    import card
    h = SimpleNamespace(no={'rejected gem'}, n=dict(attributes=[dict(have={})], spirit=dict(spare=50)), drops=lambda: 4, profile=dict(build=dict(openers=[]), fight=dict(full=[])))
    row = lambda name, gain, tier=3, **kw: dict(dict(name=name, gain=[gain, 0, 0, 0], tier=tier, lineage=False, only=False, cooldown=False, full=False, grown=None, open=[], heavy=[], helps=[], text='', colour=None, spirit=0, over=None), **kw)
    r = dict(damage=100, now=[], new=[
        row('Rejected Gem', 40),
        row('High Tier', 39, tier=5),
        row('Lineage Gem', 38, lineage=True),
        row('Conditional Gem', 37, only=True),
        row('Heavy Gem', 36, heavy=['-50% area']),
        row('Alpha II', 30, tier=4),
        row('Alpha I', 25, tier=2),
        row('Beta', 20, tier=3),
        row('Tiny', 1.5, tier=1),
    ])
    assert card.picks_from(h, 'Wind Blast', r) == ['Alpha II', 'Beta']
    assert card.picks_from(h, 'Wind Blast', dict(damage=100, now=[], new=[row('Heavy Gem', 20, heavy=['-50% area'])])) == ['Heavy Gem']
    assert card.picks_from(h, 'Wind Blast', dict(damage=0, now=[], new=[row('Beta', 20)])) == []
