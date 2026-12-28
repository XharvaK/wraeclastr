"""What Path of Building is told about a fight, and what its answers mean. Each test here was a wrong answer once. The characters are made up."""
import json, os, threading

import facts


def ask(who, tests=(), switches=(), skills=None, act=7):
    """One run of the engine for a made-up character: its name, or a whole import."""
    import characters, core, engine
    from conftest import DATA
    folder = os.path.join(DATA, 'facts'); os.makedirs(folder, exist_ok=True); source = os.path.join(folder, f'engine-{os.getpid()}-{threading.get_ident()}.json')
    if isinstance(who, str): skills = skills or characters.BUILD[who]['main_skills']; who = characters.made(who)
    with open(source, 'w', encoding='utf-8') as f: json.dump(who, f)
    profile = core.load_toml(os.devnull, core.PROFILE_SHAPE); profile['fight']['switches'] = list(switches); profile['build']['main_skills'] = list(skills or [])
    try: return engine.run(source, act, [['line:' + x, 'stat', x] for x in tests], profile=profile)
    finally: os.remove(source)


def asks(*calls):
    """Several of them side by side, a start of the engine takes three seconds: each is a tuple of what ask() wants."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(int(os.environ.get('TEST_JOBS', 3))) as pool: return list(pool.map(lambda a: ask(*a), calls))


def told(r, line):
    gain = r['gains'].get('line:' + line)
    return facts.answer([100 * x for x in gain[:2]] if gain else None, r['seen'].get('line:' + line))


SHOCKED, FULL, SHIELD = '20% increased Damage against Shocked Enemies', '15% increased Damage while not on Full Life', '20% increased Damage while you have Energy Shield'


# ---------- immune to Chaos ----------

def test_somebody_immune_to_chaos_is_measured(data):
    """The biggest Chaos hit survived was endless then, so every single number of such a character was thrown away."""
    import characters
    r = ask(characters.with_road('witch', 'Chaos Inoculation'), ['+30 to maximum Energy Shield', '+20 to maximum Life', '+10% to Chaos Resistance'], skills=['Skeletal Sniper'])
    assert r['stats']['life'] == 1 and r['stats']['chaos'] == facts.IMMUNE and 0 < r['stats']['survival'] < 1e9
    assert 'hits survived' in told(r, '+30 to maximum Energy Shield') and 'survived' not in told(r, '+20 to maximum Life') and 'Chaos' not in told(r, '+10% to Chaos Resistance')
    assert facts.weakest(r['now']) != 'chaos'


def test_immune_to_chaos_in_what_is_added_up(data):
    import character, characters, totals
    chaos = lambda c: totals.numbers(c, character.class_of(c), 7)['resistances'][3]
    assert chaos(characters.with_road('witch', 'Chaos Inoculation')['character']) == dict(element='Chaos', gear=0, real=100, shown=100, cap=100, short=0, goal=100, under=0, immune=True)
    assert not chaos(characters.made('witch')['character'])['immune']


def test_a_map_with_chaos_does_not_scare_somebody_immune():
    import waystone
    res = lambda chaos, immune: [dict(element=e, real=75, cap=75, immune=False) for e in ('Fire', 'Cold', 'Lightning')] + [dict(element='Chaos', real=chaos, cap=100 if immune else 75, immune=immune)]
    line = ['Monsters deal 40% of Damage as Extra Chaos', 'Monster Damage Penetrates 20% Chaos Resistance', 'Players have -20% to Chaos Resistance']
    harder, danger, *_ = waystone.read(line, res(100, True), 2); hurt, risk, *_ = waystone.read(line, res(0, False), 2)
    assert max(harder.values()) < .01 and max(danger.values()) < .1 and hurt['Chaos'] > .5 and risk['Chaos'] > 2


def test_a_curse_on_the_whole_map_is_not_an_area_to_leave(data):
    import waystone
    res = [dict(element=e, real=r, shown=r, cap=75, immune=False) for e, r in (('Fire', 75), ('Cold', 75), ('Lightning', 75), ('Chaos', 0))]
    whole, area = (waystone.read([line], res, 1) for line in ('Players are Cursed with Elemental Weakness', 'Monsters Curse you with Elemental Weakness on Hit'))
    assert any('whole map' in str(x) for x in whole) and not any('whole map' in str(x) for x in area)


# ---------- the switches of a fight ----------

def test_a_switch_is_read_or_told(data):
    plain, fine, odd = asks(('ranger',), ('ranger', (), ['multiplierRage=10.5', 'enemyIsBoss=Pinnacle', 'multiplierCombo=max']), ('ranger', (), ['conditionHitRecently=perhaps', 'multiplierRage', 'enemyIsBoss=Dragon', 'useMoonCheese']))
    assert plain['strange'] == fine['strange'] == [] and fine['stats']['damage'] < .8 * plain['stats']['damage']
    assert odd['strange'] == ['conditionHitRecently=perhaps', 'multiplierRage', 'enemyIsBoss=Dragon', 'useMoonCheese'], 'a number is missing, and yes is no number'
    assert odd['stats']['damage'] == plain['stats']['damage'], 'what it cannot use changes nothing'


def test_no_is_not_yes(data):
    line = "20% increased Damage if you've Killed Recently"
    no, yes = asks(('ranger', [line], ['conditionKilledRecently=no']), ('ranger', [line], ['conditionKilledRecently'])); assert 'cannot tell' in told(no, line) and '% damage' in told(yes, line)


# ---------- what counts by itself, and is said ----------

def test_energy_shield_counts_for_who_has_it(data):
    has, without, ruled_out = asks(('sorceress', [SHIELD]), ('warrior', [SHIELD]), ('sorceress', [SHIELD], ['-conditionHaveEnergyShield']))
    assert [x['switch'] for x in has['assumed']] == ['conditionHaveEnergyShield'] and 'you have Energy Shield' in facts.assumed(has['assumed']) and '% damage' in told(has, SHIELD)
    assert not without['assumed'] and told(without, SHIELD).startswith('DOES NOTHING') and not ruled_out['assumed'] and 'cannot tell' in told(ruled_out, SHIELD)


def test_an_ailment_counts_when_the_hits_bring_it_often_enough(data):
    import characters
    often = characters.with_lines('sorceress', 'Weapon', '400% increased chance to Shock')
    r, seldom, ruled_out = asks((often, [SHOCKED], (), ['Spark']), ('sorceress', [SHOCKED]), (often, [SHOCKED], ['-conditionEnemyShocked'], ['Spark'])); mine = next(x for x in r['assumed'] if x['switch'] == 'conditionEnemyShocked')
    assert mine['by'] == 'Spark' and .5 <= mine['often'] <= 1 and '% damage' in told(r, SHOCKED) and 'the enemy is Shocked (Spark' in facts.assumed(r['assumed'])
    assert 'cannot tell' in told(seldom, SHOCKED), 'too seldom to count on'
    assert 'cannot tell' in told(ruled_out, SHOCKED), 'the player ruled it out'


def test_what_counts_as_true_from_the_start_is_said(data):
    """Nobody told Path of Building about Full Life, so "not on Full Life" is true there. The player has to hear that."""
    import characters
    r, immune = asks(('warrior', [FULL, '10% increased Damage']), (characters.with_road('warrior', 'Chaos Inoculation'), [FULL], (), ['Boneshatter']))
    assert r['seen']['line:' + FULL]['line']['given'][0][0] == 'FullLife' and 'counted as true: you are not on "Full Life"' in told(r, FULL) and 'counted' not in told(r, '10% increased Damage')
    assert r['seen']['line:' + FULL]['line']['given'][0][4] == 'conditionFullLife', 'the switch about the player, not the one about the enemy'
    assert told(immune, FULL).startswith('DOES NOTHING'), 'with one Life it is always full'


# ---------- the profile, the weights, the slots ----------

def test_a_switch_set_by_hand_survives_a_new_draft():
    import draft
    p = lambda *s: dict(character={}, build=dict(ignore=[]), fight=dict(switches=list(s)))
    merged = draft.merge(p('conditionHitRecently', 'conditionHitMeleeRecently', 'conditionEnemyDazed', 'multiplierRage=10', 'usePowerCharges'), p('conditionHitRecently', 'conditionHitSpellRecently', 'multiplierRage=max'))['fight']['switches']
    assert merged == ['conditionHitRecently', 'conditionHitSpellRecently', 'multiplierRage=10', 'conditionEnemyDazed', 'usePowerCharges'], 'the melee one came from the last draft, the others from the player'


def test_new_supports_and_keystones_weigh_every_line_again(data):
    """A line that did nothing was not tried again before the next act, also when a support had changed all of it."""
    import characters, worth
    c = characters.made('warrior')['character']; at = lambda x: worth.stage(x, 7, 7)
    more = characters.made('warrior')['character'] | dict(skills=[dict(g, socketedItems=[dict(typeLine='Brutality I')]) for g in c['skills']])
    assert at(c) != at(more) and at(c) != at(characters.with_road('warrior', 'Chaos Inoculation')['character']) and at(c) == at(dict(c, experience=5))
    bare = dict(c, equipment=[i for i in c['equipment'] if i['inventoryId'] in ('Weapon', 'Weapon2', 'Offhand', 'Offhand2')]); assert at(c)['standing'] != at(bare)['standing'], 'other armour, other resistances'


def test_a_skill_of_an_item_does_not_push_the_others_away(data):
    """A belt with a skill came off, every skill behind it moved up by one, and the same belt back on was worth 40% more damage."""
    import characters, copy, core, engine
    from conftest import DATA
    who = copy.deepcopy(characters.made('sorceress')); skills = ['Spark', 'Frost Bomb', 'Bone Blast']; source = os.path.join(DATA, f'granted-{os.getpid()}.json')
    granted = {k: v for k, v in characters.gem('Bone Blast', 0, 3, (), 1).items() if k not in ('inventoryId', 'x', 'y')}; who['character']['skills'].insert(0, granted)  # the game lists the skills of items first, and says of none where it sits
    again = [[f"again:{i['inventoryId']}", 'wear', dict(copy.deepcopy(i), id='another ' + i['id']), True] for i in who['character']['equipment'] if i['inventoryId'] != 'Flask']
    tests = [['off', 'off', 'Weapon 1'], *again, *[['level:' + s, 'gemlevel', s, 5] for s in skills]]
    profile = core.load_toml(os.devnull, core.PROFILE_SHAPE); profile['build']['main_skills'] = skills
    with open(source, 'w', encoding='utf-8') as f: json.dump(who, f)
    try: one, other = (engine.run(source, 1, t, profile=profile) for t in (tests, tests[::-1]))
    finally: os.remove(source)
    assert not one['trouble'] and not other['trouble'] and set(one['gains']) == set(other['gains']) == {t[0] for t in tests}, 'the skill of an item is there again right after it'
    for k in one['gains']: assert all(abs(a - b) < .002 for a, b in zip(one['gains'][k][:7], other['gains'][k][:7])), f'{k} depends on what was asked before'
    for t in again:
        assert all(abs(x) < .002 for x in one['gains'][t[0]][:7]), f'{t[0]}: what is worn already changes nothing'
        assert {s['name'] for s in one['seen'][t[0]]['skills']} == set(skills) and all(abs(s['gain']) < .002 for s in one['seen'][t[0]]['skills']), t[0]


def test_a_weapon_is_tried_with_more_than_physical_damage(data):
    import character, characters, now, slots, totals
    c = characters.made('ranger')['character']; n = totals.numbers(c, character.class_of(c), 5); tried = {k: it for k, _, it in slots.tests(c, now.attributes_short(c, n), n)}
    text = lambda k: ' '.join(m['description'] for m in tried[k]['explicitMods'])
    assert 'Physical' in text('slot:weapon') and 'Physical' not in text('slot:weapon:elemental') and 'Lightning' in text('slot:weapon:elemental')
    assert len(tried['slot:weapon']['explicitMods']) == 3 and len(tried['slot:weapon']['sockets']) == len(slots.worn_in(c, 'weapon')['sockets']), 'both damage lines and one more, and room for the runes it has now'
    early = dict(c, equipment=[characters.worn('Crude Bow', 'Weapon') if i['inventoryId'] == 'Weapon' else i for i in c['equipment']]); more = {k: it['baseType'] for k, _, it in slots.tests(early, now.attributes_short(early, n), n) if k.startswith('slot:weapon') and 'elemental' not in k}
    assert len(more) > 1 and len(set(more.values())) == len(more), 'the base with the most damage is not the best for every build'
    gains = {'slot:weapon': [10, 0], 'slot:weapon:elemental': [25, 0]}; rated, _ = slots.order(c, n, 'Ranger', 5, gains)
    assert next(r for r in rated if r['slot'] == 'weapon')['gain'] >= 24 and slots.key_of('weapon', gains) == 'slot:weapon:elemental' and slots.key_of('ring', gains) == 'slot:ring'


# ---------- small things that can go wrong ----------

def test_the_list_of_bases_is_whole_or_not_there(data, monkeypatch):
    """Two threads asked at the same time, and the second one got the first half of the list."""
    import threading, time
    import gear, reference
    full = len(gear.bases()); monkeypatch.setattr(gear, '_bases', {}); rows = reference.rows
    def slow(sql, *a):
        for k, row in enumerate(rows(sql, *a)):
            if k == 5: time.sleep(.4)
            yield row
    monkeypatch.setattr(reference, 'rows', slow); first = threading.Thread(target=gear.bases); first.start(); time.sleep(.15)
    got = len(gear.bases()); first.join(); assert got == full


def test_the_rewards_of_the_campaign_are_where_the_tree_has_them(data):
    """A patch can move them. Then this fails before a player is sent back for something that is there already."""
    import acts, reference
    words = {'Spirit': 'Spirit', 'Resistance': 'Resistance', 'Life': 'Life', 'Charm': 'Charm', 'Mana': 'Mana', 'flasks': 'Flask'}
    for act, _, area, _, gives, ids in acts.REWARDS:
        for i in ids:
            n = reference.nodes().get(i); assert n and n['quest'], f'{area}: passive {i} is no quest reward any more'
            said = ' '.join(n['stats'] + [s for c in n['choices'] for s in c['stats']])
            for w, there in words.items(): assert w not in gives.split(' or ')[0] or there in said, (area, gives, said)
