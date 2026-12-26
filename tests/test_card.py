"""The cards a coach reads from: a verdict that fits the numbers, the catch with it, and nothing that has to be worked out. See cards.py for what is asked."""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import HERE
import mechanics


WHO = ('ranger', 'warrior', 'witch', 'sorceress')


@pytest.fixture(scope='module')
def cards(data, tmp_path_factory):
    base = tmp_path_factory.mktemp('cards')

    def run(kind):
        out = base / f'{kind}.json'
        r = subprocess.run([sys.executable, os.path.join(HERE, 'cards.py'), kind, str(base / kind), str(out)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONUTF8='1'), timeout=300)
        assert out.exists(), (r.stdout + r.stderr)[-3000:]
        return json.loads(out.read_text(encoding='utf-8'))
    with ThreadPoolExecutor(int(os.environ.get('TEST_JOBS', 2))) as pool: return dict(zip(WHO, pool.map(run, WHO)))


def row(card, name):
    """What stands behind a word like VERDICT, with the lines under it."""
    out, on = [], False
    for line in card.split('\n'):
        if line.startswith(name + ':'): on = True; out.append(line[len(name) + 1:].strip())
        elif on and line.startswith('  - '): out.append(line[4:])
        else: on = False
    return ' '.join(x for x in out if x)


def test_every_card_is_short_and_has_a_verdict(cards):
    for r in cards.values():
        for ask, said in r.items():
            if ask == 'times' or 'VERDICT' not in said: continue
            assert row(said, 'VERDICT') and len(said[said.index('VERDICT'):].partition('NOTES FOR YOU')[0].split()) < 230, ask
            assert not any(x in said for x in ('None', 'nan', 'inf ', '\u2014', '\u2192')), ask


def test_a_passive(cards):
    r, w = cards['ranger'], cards['warrior']
    assert 'has it already' in r['taken'] and 'Close to it: Prolonged Assault' in r['typo']
    assert row(w['good'], 'VERDICT').startswith('Take it') and '% damage' in row(w['good'], 'FACTS') and row(w['good'], 'COSTS').startswith('7 points')
    assert row(w['plants'], 'VERDICT').startswith('Skip it') and 'Plant' in row(w['plants'], 'CATCH') and 'Better for damage' in row(w['plants'], 'FACTS')
    assert 'keystone' in row(w['keystone'], 'VERDICT') and '0.0 Critical Hit Chance' in w['keystone'], 'both sides of a keystone'
    assert 'Never deal Critical Hits' in row(w['keystone'], 'FACTS'), 'its own words, so nobody has to look them up'
    assert not row(w['little'], 'VERDICT').startswith('Take it'), 'under one percent for a point is nothing to tell anybody about'


def test_a_support(cards):
    r = cards['ranger']
    assert row(r['best'], 'VERDICT').startswith('Lightning Attunement') and 'Hit and Run' in row(r['best'], 'CATCH') and 'Hit and Run' not in row(r['best'], 'FACTS'), 'what needs a condition is never the best one'
    assert row(r['condition'], 'VERDICT').startswith('Good only when') and 'moved a certain distance' in row(r['condition'], 'CATCH')
    assert 'does not fit' in r['minions'] and 'Close to it: Lightning Attunement' in r['no such gem'] and 'In use: Lightning Arrow' in r['no such skill']
    assert row(r['kept'], 'VERDICT') == 'Put it in.', 'and it was not measured again'


def test_a_support_that_costs_more_than_it_gives(cards):
    r, w = cards['ranger'], cards['warrior']; says = lambda x: row(x, 'VERDICT')
    assert says(r['worse']).startswith('Skip it: it cuts the damage of Lightning Arrow by'), 'worse is not the same as "not for damage"'
    assert not says(w['heavy']).startswith('Put it in') and '-50% area' in row(w['heavy'], 'CATCH') and 'area' in says(w['heavy'])
    assert not says(w['slam']).startswith('Concentrated Area') and 'but -50% area' in row(w['slam'], 'FACTS')


def test_what_builds_up_is_told_at_every_step(cards):
    w = cards['warrior']; facts_ = row(w['builds up'], 'FACTS')
    none, some, whole = [float(x) for x in re.search(r'([+-][\d.]+)% damage with no Combo, ([+-][\d.]+)% with 4, ([+-][\d.]+)% with all 10', facts_).groups()]
    assert none < some < whole and whole > 20, 'nobody walks into a fight with all of it'
    assert 'Every skill counts its own Combo' in row(w['builds up'], 'RULE OF THE GAME') and 'plan opener "Skill"' in row(w['builds up'], 'NEXT') and 'plan full "Combo"' in row(w['builds up'], 'NEXT')
    assert 'nothing built up' in w['opener'] and 'starts the fights' in row(w['as opener'], 'CATCH') and 'NEXT' not in w['as opener'], 'asked once, never again'
    assert not row(w['as opener'], 'VERDICT').startswith(('Put it in', 'Good only')) and 'does not start' in w['no opener']
    assert 'counts as full' in w['full'] and 'Combo is full by the time Earthquake hits' in row(w['when full'], 'COUNTED AS TRUE') and not row(w['when full'], 'VERDICT').startswith(('Skip', 'Good only')) and 'NEXT' not in w['when full'] and 'any more' in w['not full'], 'the player knows better than an average'


def test_a_boost_that_path_of_building_forgets_is_counted(cards):
    """Path of Building works out the boost of Fist of War and leaves it out of the damage of a weapon."""
    m = re.search(r'Fist of War II \(tier 3\): ([+-][\d.]+)% damage', row(cards['warrior']['boost'], 'FACTS')); said = cards['warrior']['boost']
    assert m and 'boosted slam deals 30% more' in row(said, 'RULE OF THE GAME'), said


def test_the_rules_of_the_game_are_short_and_from_this_version():
    for name, word, rule, source in mechanics.RULES:
        assert re.search('patch notes of 1|Path of Building', source) and 'wiki' not in source and len(rule.split()) <= 40 and rule[-1] != '.' and not set('\u2014\u2192') & set(rule), name
        assert mechanics.about(f'It has {name} in it') == [rule], name
    assert mechanics.about('Adds 5 to 9 Fire Damage', 'a courageous combination', None) == [] and len(mechanics.about('Rage and Combo and Exposure')) == 2
    assert mechanics.spoken_of('Fixed a bug where Rage was lost.\nCombo now lasts 8 seconds.') == ['Combo', 'Rage']


def test_what_cannot_drop_yet_is_for_later(cards):
    w = cards['witch']
    assert not row(w['early'], 'VERDICT').startswith('Feeding Frenzy II') and 'For later: Feeding Frenzy II' in row(w['early'], 'FACTS') and 'tier 4' not in row(w['early'], 'VERDICT')
    assert 'have to wait' in row(w['too early'], 'CATCH')


def test_what_was_turned_down_stays_away(cards):
    r = cards['ranger']
    assert 'Lightning Attunement' not in r['best then'] and 'turned this one down' in row(r['that one then'], 'VERDICT')
    assert r['times']['best then'] < 2, 'saying no is no reason to measure everything again'


def test_an_item(cards):
    r, w = cards['ranger'], cards['warrior']; says = lambda x: row(x, 'VERDICT')
    assert says(r['good bow']) == 'WEAR IT.' and says(r['later bow']).startswith('STASH IT') and 'level 70' in says(r['later bow']) and says(r['bad bow']).startswith('SELL IT')
    assert 'no base was given' in row(r['good bow'], 'COUNTED AS TRUE') and 'Close to it: Iron Ring' in r['no base'] and 'is no weapon' in r['wrong base']
    assert says(w['boots']).startswith('A REAL CHOICE') and 'Fire drops to 53%' in row(w['boots'], 'CATCH') and 'gets better: from a lightning hit' in row(w['boots'], 'FACTS')
    assert 'Fire drops to 53%' in says(w['boots']), 'the verdict names both sides, it is all some players hear'
    assert says(cards['witch']['boots']).startswith('STASH IT') and 'Dexterity short' in says(cards['witch']['boots']) and 'Lightning drops' in says(cards['witch']['boots'])
    assert 'for second ring' in cards['sorceress']['ring'] and says(cards['sorceress']['ring']) == 'WEAR IT.', 'the empty finger is the one to fill'
    assert 'Cold' in row(w['minus'], 'CATCH'), 'a line that starts with a minus is read'
    assert 'Type every line' in w['nothing said'] and 'has to be one of' in w['no such slot']


def test_an_item_as_the_game_copies_it():
    import card
    assert card.typed(['--------', '{ Prefix Modifier "Duchess\'" (Tier: 3) }', '+52(51-53) to Spirit', '-28(-30--15)% to Fire Resistance', 'Adds 27(17-27) to 32(30-45) Physical Damage', '32% increased Physical Damage (rune)', 'Leeches 8.76(8-8.9)% of Physical Damage as Mana']) \
        == ['+52 to Spirit', '-28% to Fire Resistance', 'Adds 27 to 32 Physical Damage', '32% increased Physical Damage', 'Leeches 8.76% of Physical Damage as Mana']


def test_empty_sockets_take_the_runes_of_the_old_one():
    import hunt
    rune = lambda *names: [dict(typeLine=n, socket=k) for k, n in enumerate(names)]; holes = lambda n: [dict(group=k, type='rune') for k in range(n)]
    old = dict(sockets=holes(2), socketedItems=rune('Glacial Rune', 'Glacial Rune'), runeMods=['+24% to Cold Resistance', 'Bonded: +20 to maximum Life'])
    said = lambda it, worn=old: [m['description'] if isinstance(m, dict) else m for m in hunt.with_runes(it, worn).get('runeMods') or []]
    assert said(dict(sockets=holes(2))) == ['+24% to Cold Resistance'] and said(dict(sockets=holes(1))) == ['+12% to Cold Resistance'] and said(dict(sockets=holes(3))) == ['+36% to Cold Resistance']
    assert said(dict(sockets=[])) == [] and said(dict(sockets=holes(1), socketedItems=rune('Iron Rune'), runeMods=['x'])) == ['x'], 'no empty socket, nothing to put in'
    assert said(dict(sockets=holes(2)), None) == [] and said(dict(sockets=holes(1)), dict(old, socketedItems=rune('Glacial Rune', 'Iron Rune'))) == [], 'nobody knows which of two it would be'


def test_now(cards):
    said = cards['warrior']['now']
    assert row(said, 'VERDICT').startswith('Fix this first: Spirit is 30 over') and 'weakest side is lightning' in row(said, 'FACTS') and 'card support "Boneshatter"' in said
    mine, _, private = said.partition('NOTES FOR YOU'); assert 'NOT COUNTED' in private and 'watcher' in private and not any(x in mine for x in ('NOT COUNTED', 'watcher', 'TRAPS')), 'what is for the coach alone stands apart'
    assert 'TO DO' not in said and said.count('NEXT PASSIVE') == 0, 'the card says it once'


# ---------- changing the plan and hunting by command ----------

def test_the_plan_by_command(data, monkeypatch):
    import plan
    monkeypatch.setattr(plan, 'passive', lambda name: name.title())
    p, _ = plan.change({}, 'say', ['Hello', 'there']); assert p == dict(say='Hello there')
    p, _ = plan.change(p, 'next', ['overwhelm', 'more damage']); p, said = plan.change(p, 'next', ['Heavy Blows'], first=True)
    assert [w['target'] for w in p['next_passives']] == ['Heavy Blows', 'Overwhelm'] and 'then Overwhelm' in said and p['next_passives'][1]['why'] == 'more damage'
    p, _ = plan.change(p, 'steps', ['Boss', 'Go left | with the stick', 'Hit it']); assert p['focus'] == dict(title='Boss', steps=[dict(do='Go left', how='with the stick'), dict(do='Hit it')])
    p, _ = plan.change(p, 'focus', ['Stash', 'one']); assert p['focus'] == dict(title='Stash', lines=['one']); p, _ = plan.change(p, 'focus', []); assert p['focus'] is None
    p, _ = plan.change(p, 'goal', ['Reach level 80']); p, said = plan.change(p, 'done', ['LEVEL 80']); assert p['goals'] == [] and 'Reach level 80' in said
    p, _ = plan.change(p, 'mute', ['Snipe']); assert p['muted'] == ['Snipe']; p, _ = plan.change(p, 'unmute', ['snipe']); assert p['muted'] == []
    p, _ = plan.change(p, 'act', ['4']); assert p['act'] == 4; p, _ = plan.change(p, 'act', ['auto']); assert 'act' not in p
    assert p['say'] == 'Hello there', 'the rest is left alone'


@pytest.mark.parametrize('what, words', [('say', ['x' * 91]), ('focus', ['Title only']), ('focus', ['T', *'12345678']), ('focus', ['T', 'x' * 51]), ('done', ['nothing like that']), ('act', ['9']), ('act', ['soon']), ('goal', []), ('budget', ['-2']), ('unmute', ['Snipe'])])
def test_a_plan_that_would_not_fit_is_refused(what, words):
    import plan
    with pytest.raises(SystemExit): plan.change({}, what, words)


def test_a_hunt_by_command():
    import hunt
    assert hunt.asked([]) is None, 'then hunt.json counts'
    assert hunt.asked(['body', 'armour', '--budget', '10', '--want', 'life', 'cast speed', '--must', 'movement=20', 'cast speed=7.5']) == dict(slot='body armour', budget=10, want=['life', 'cast speed'], must={'movement': 20, 'cast speed': 7.5})
    assert hunt.asked(['belt', '--unique', 'Headhunter', '--base', 'Heavy Belt']) == dict(slot='belt', unique='Headhunter', base='Heavy Belt')
    for wrong in ('movement', 'movement=fast', '=20'):
        with pytest.raises(hunt.Stop): hunt.asked(['boots', '--must', wrong])
