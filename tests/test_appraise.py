"""What an item sells for: made up items and listings, no internet."""
import pytest

import appraise, hunt, market, prices

GLOVES = '''Item Class: Gloves
Rarity: Rare
Gale Hold
Embroidered Gloves
--------
Energy Shield: 39
--------
Requires: Level 54, 67 Int
--------
Sockets: S 
--------
Item Level: 67
--------
+14% to Lightning Resistance (rune)
--------
{ Prefix Modifier "Teal" (Tier: 6) — Mana }
+38(35-54) to maximum Mana
{ Prefix Modifier "Tempered" (Tier: 2) — Damage, Physical, Attack }
Adds 14(10-15) to 23(18-26) Physical Damage to Attacks
{ Suffix Modifier "of Dueling" (Tier: 1) — Attack }
+2 to Level of all Melee Skills
{ Suffix Modifier "of the Furnace" (Tier: 4) — Elemental, Fire, Resistance }
+30(26-30)% to Fire Resistance
{ Suffix Modifier "of Valour" (Tier: 1) — Life }
Gain 43(41-53) Life per enemy killed
'''
VERTEX = '''Item Class: Helmets
Rarity: Unique
The Vertex
Tribal Mask
--------
Evasion Rating: 212 (augmented)
--------
Item Level: 79
--------
{ Unique Modifier — Critical }
25(20-30)% increased Critical Hit Chance
{ Unique Modifier }
Skill Gems have no Attribute Requirements — Unscalable Value
'''
OMENS = 'Item Class: Omen\nRarity: Currency\nOmen of Bartering\n--------\nStack Size: 3/10\n'


@pytest.fixture
def asked(monkeypatch):
    out = dict(all=[], answers=[])
    def listed(q): out['all'].append(q); return out['answers'].pop(0)
    monkeypatch.setattr(appraise, 'listed', listed)
    monkeypatch.setattr(prices, 'load', lambda: dict(at=9e9, divine=300, stack={'Chaos Orb': [15, 1, 'Currency'], 'Omen of Bartering': [10, 400, 'Ritual']}, uniques=[['The Vertex', 'Tribal Mask', 3000, 900], ['Plain Hat', 'Felt Cap', 1, 9]]))
    return out


def test_what_the_game_copies_is_read():
    a, b, c = appraise.read(GLOVES + VERTEX.replace('\n', '\r\n') + OMENS); assert (a['name'], a['base'], a['sockets'], c['stack']) == ('Gale Hold', 'Embroidered Gloves', 1, 3)
    assert [(x['text'], x['tier']) for x in a['lines']][:2] == [('+38 to maximum Mana', 6), ('Adds 14 to 23 Physical Damage to Attacks', 2)] and len(a['lines']) == 5, 'what a rune brings is not part of the item'
    assert a['lines'][1]['low'] == 14 and a['lines'][2]['low'] == 2 and b['lines'][1]['text'] == 'Skill Gems have no Attribute Requirements'


def test_only_what_buyers_look_for_is_asked():
    x = appraise.read(GLOVES)[0]; head, lines = appraise.points(x, 'armour.gloves')
    assert not head, 'the defences of a bare base and its one socket are nothing special'
    assert [w for w, _, _ in lines] == ['30 Elemental Resistance', 'Adds 14 to 23 Physical Damage to Attacks', '+2 to Level of all Melee Skills']


AMULET = '''Item Class: Amulets
Rarity: Rare
Test Scarab
Lapis Amulet
--------
Item Level: 79
--------
+11 to Intelligence (implicit)
--------
48% increased Evasion Rating
+88 to maximum Energy Shield
44% increased maximum Energy Shield
+345 to Armour
'''


def test_energy_shield_on_an_amulet_counts():
    """On Jan 1, 2027 an amulet with 88 Energy Shield was held against all that have its Mana, because only the head of armour was looked at."""
    head, lines = appraise.points(appraise.read(AMULET)[0], 'accessory.amulet')
    assert not head and [w for w, _, _ in lines] == ['48% increased Evasion Rating', '+88 to maximum Energy Shield', '44% increased maximum Energy Shield', '+345 to Armour']


SWORD = '''Item Class: Two Hand Swords
Rarity: Rare
Test Saw
Greatsword
--------
Quality: +20% (augmented)
Physical Damage: 360-834 (augmented)
Critical Hit Chance: 11.40% (augmented)
Attacks per Second: 1.00
--------
Item Level: 80
--------
{ Prefix Modifier "Vicious" (Tier: 5) — Damage, Physical, Attack }
105(85-109)% increased Physical Damage
{ Suffix Modifier "of Ruin" (Tier: 2) — Attack, Critical }
52(47-56)% increased Critical Hit Chance
{ Crafted Suffix Modifier "of the Essence" (Tier: 1) — Attack }
+3 to Level of all Attack Skills
'''


def test_a_weapon_that_crits_is_held_against_those_that_crit():
    """Without it one that sells for 5 Divine was held against 4000 that never crit, and called 10 Chaos."""
    head, lines = appraise.points(appraise.read(SWORD)[0], 'weapon.twosword'); assert head == {'dps': 537, 'pdps': 537, 'crit': 10.3} and [w for w, _, _ in lines] == ['+3 to Level of all Attack Skills']
    plain = SWORD.replace('11.40% (augmented)', '7.50%').replace('{ Suffix Modifier "of Ruin" (Tier: 2) — Attack, Critical }\n52(47-56)% increased Critical Hit Chance\n', '')
    assert 'crit' not in appraise.points(appraise.read(plain)[0], 'weapon.twosword')[0], 'what every base has is nothing special'


def test_many_that_ask_little_make_it_worthless(asked):
    asked['answers'] = [(900, [(1, 0), (1, 0), (2, 5)])]; assert 'NOT WORTH A LISTING' in appraise.judge(appraise.read(GLOVES)[0])[1] and len(asked['all']) == 1


def test_a_rare_one_is_asked_about_again_with_one_line_less(asked):
    asked['answers'] = [(1, [(900, 0)]), (40, [(300, 3), (320, 3), (330, 3)])]; card = appraise.judge(appraise.read(GLOVES)[0])
    assert 'ASK 1.1 Divine OR MORE' in card[1] and 'all but 1 of that, 1 with all of it' in card[2] and any('waited for 3 days' in l for l in card)
    assert [q['query']['stats'][0]['value']['min'] for q in asked['all']] == [3, 2]


def test_strong_armour_and_resistances_are_two_things(asked):
    """Three high resistances are one total. A helmet with those and with strong Armour was called worthless without a question."""
    head = lambda *more: 'Item Class: Helmets\nRarity: Rare\nSome Visor\nImperial Greathelm\n--------\nArmour: 882 (augmented)\n--------\nItem Level: 82\n--------\n' + '\n'.join(more)
    fire = '{ Suffix Modifier "of Tzteosh" (Tier: 1) }\n+45(41-45)% to Fire Resistance'; asked['answers'] = [(500, [(40, 0)] * 6)] * 3
    assert 'ASK' in appraise.judge(appraise.read(head('{ Prefix Modifier "Plated" (Tier: 4) }\n+127(99-127) to Armour', fire))[0])[1] and 'WORTH A LISTING' in appraise.judge(appraise.read(head(fire))[0])[1]


def test_three_big_resistances_sell_alone(asked):
    """Jan 2, 2027: a belt with Fire 25, Cold 35 and Lightning 30 was "not worth a listing", unasked, while those as good started at 4 Chaos."""
    belt = lambda fire: appraise.read(f'Item Class: Belts\nRarity: Rare\nTest Girdle\nDouble Belt\n--------\nItem Level: 79\n--------\n+{fire}% to Fire Resistance\n+35% to Cold Resistance\n+30% to Lightning Resistance\n')[0]
    asked['answers'] = [(7446, [(58, 0), (60, 0), (61, 0)])]; assert 'ASK 4 Chaos' in appraise.judge(belt(25))[1] and [f['value']['min'] for f in asked['all'][0]['query']['stats'][0]['filters']] == [22, 32, 27]
    asked['answers'] = []; assert 'NOT WORTH A LISTING' in appraise.judge(belt(8))[1], 'two middling ones do not'


def test_a_blue_ring_is_held_against_blue_ones_on_its_base(asked):
    """Jan 2, 2027: the page said "too dear, similar ones 1 Exalted" about one for 45 Chaos. Blue ones like it asked 3 Divine."""
    ring = """Item Class: Rings\nRarity: Magic\nRobust Gold Ring of the Rainbow\n--------\nItem Level: 79\n--------\n{ Implicit Modifier }\n7(6-15)% increased Rarity of Items found\n--------
{ Prefix Modifier "Robust" (Tier: 3) \u2014 Life }\n+96(80-99) to maximum Life\n{ Suffix Modifier "of the Rainbow" (Tier: 1) \u2014 Elemental, Fire, Cold, Lightning, Resistance }\n+16(15-16)% to all Elemental Resistances\n"""
    asked['answers'] = [(93, [(900, 0)] * 6)]; assert 'ASK 3 Divine' in appraise.judge(appraise.read(ring)[0])[1]; q = asked['all'][0]['query']
    assert q['type'] == 'Gold Ring' and q['filters']['type_filters']['filters']['rarity'] == dict(option='magic') and sorted(f['value']['min'] for f in q['stats'][0]['filters']) == [15, 80]
    alone = ring.replace('{ Prefix Modifier "Robust" (Tier: 3) \u2014 Life }\n+96(80-99) to maximum Life\n', ''); asked['answers'] = [(50, [(600, 0)] * 6)]; assert 'ASK 2 Divine' in appraise.judge(appraise.read(alone)[0])[1], 'one line of the best tier is enough'


def test_nothing_like_it(asked): asked['answers'] = [(0, []), (0, [])]; assert 'nobody sells anything like it' in appraise.judge(appraise.read(GLOVES)[0])[1]


def test_a_clean_unique_is_held_against_clean_ones_with_the_same_lines(asked):
    asked['answers'] = [(60, [(2800, 0), (2900, 0), (3100, 0)])]; card = appraise.judge(appraise.read(VERTEX)[0]); q = asked['all'][0]['query']
    assert 'ASK 10.3 Divine' in card[1] and q['filters']['misc_filters']['filters']['corrupted']['option'] == 'false' and q['name'] == 'The Vertex'
    f = q['stats'][0]['filters']; assert len(f) == 2 and 'value' not in f[1], 'a line without a number only has to be there'
    asked['answers'] = [(60, [(100, 0)] * 3)]; assert 'far apart' in appraise.judge(appraise.read(VERTEX)[0])[-1]
    asked['answers'] = [(60, [(100, 0)] * 3)]; appraise.judge(appraise.read(VERTEX + '--------\nCorrupted\n')[0]); assert not asked['all'][-1]['query']['filters']


def test_no_question_for_what_has_a_price(asked):
    assert 'EXCHANGE, 2 Chaos for 3' in appraise.judge(appraise.read(OMENS)[0])[1]
    assert 'NOT WORTH' in appraise.judge(appraise.read(VERTEX.replace('The Vertex', 'Plain Hat').replace('Tribal Mask', 'Felt Cap'))[0])[1] and not asked['all']
    assert 'IDENTIFY' in appraise.judge(appraise.read(GLOVES + '--------\nUnidentified\n')[0])[1]


def test_a_cheap_unique_with_a_top_roll_is_asked_about(asked, monkeypatch):
    """Jan 1, 2027: 2 Exalted on the list, and "not worth a listing" for one that sold for 17 Chaos."""
    monkeypatch.setattr(prices, 'load', lambda: dict(at=9e9, divine=300, stack={'Chaos Orb': [15, 1, 'Currency']}, uniques=[['Wraeclast Besieged', 'Breach Tablet', 2, 15796]]))
    text = lambda rares, pack: f"""Item Class: Tablet\nRarity: Unique\nWraeclast Besieged\nBreach Tablet\n--------\n{{ Unique Modifier }}\nBreaches in Map have {pack}% increased Pack Size
{{ Unique Modifier }}\nUnstable Breaches in Map spawn {rares}(2-5) additional Rare Monsters when Stabilised\n"""
    assert 'NOT WORTH' in appraise.judge(appraise.read(text(4, '3(-20-10)'))[0])[1] and not asked['all'], 'no question for a middling one'
    assert 'Ctrl+Alt+C' in appraise.judge(appraise.read(text(5, 3).replace('(2-5)', ''))[0])[-1] and not asked['all'], 'without the ranges nobody can tell, so it says so'
    asked['answers'] = [(900, [(255, 0)] * 3)]; card = appraise.judge(appraise.read(text(5, '3(-20-10)'))[0])
    assert 'ASK 17 Chaos' in card[1] and [f['id'] for f in asked['all'][0]['query']['stats'][0]['filters']] == ['explicit.stat_1210760818', 'explicit.stat_3762913035']


def test_a_pause_of_the_market_says_what_is_left(asked, monkeypatch, tmp_path, capsys):
    def stop(q): raise hunt.Stop('A pause.')
    monkeypatch.setattr(appraise, 'listed', stop); p = tmp_path / 'x.txt'; p.write_text(OMENS + GLOVES + VERTEX, encoding='utf-8'); appraise.main([str(p)])
    assert 'Gale Hold: A pause. 2 of 3 are still open.' in capsys.readouterr().out
    with pytest.raises(SystemExit): p.write_text('hello'); appraise.main([str(p)])


def test_a_key_to_a_trial_is_priced_by_its_level(asked):
    key = lambda n: appraise.read(f'Item Class: Trial Coins\nRarity: Normal\nDjinn Barya\n--------\nArea Level: {n}\nNumber of Trials: 4\n--------\nItem Level: {n}\n')[0]
    x = key(60); asked['answers'] = [(53, [(780, 0), (800, 0), (800, 0)])]; card = appraise.judge(x); q = asked['all'][0]['query']
    assert x['name'] == card[0] == 'Djinn Barya (Level 60)' and card[1].startswith('VERDICT: ASK') and x['found'] == dict(ex=800, sure=True)
    assert q['type'] == 'Djinn Barya' and q['filters']['type_filters']['filters']['ilvl'] == dict(min=60, max=60)
    asked['answers'] = [(10000, [(1, 0)] * 10)]; assert 'NOT WORTH A LISTING' in appraise.judge(key(80))[1]


def test_what_is_dear_is_held_against_those_every_bit_as_good(asked):
    """A sword went for 5 Divine because weaker ones asked that. Those as good as it asked 15 and more."""
    item = lambda: appraise.read(GLOVES)[0]; weak = (40, [(900, 0)] * 6); x = item()
    asked['answers'] = [weak, (30, [(4500, 0), (5400, 0), (6000, 0)])]; card = appraise.judge(x)
    assert x['found'] == dict(ex=6000, sure=True) and card[1].startswith(f'VERDICT: ASK {appraise.money(6000)}') and 'as good in everything' in card[2] and any('a tenth weaker' in l for l in card)
    x = item(); asked['answers'] = [weak, (0, [])]; assert 'OR MORE' in appraise.judge(x)[1] and not x['found']['sure']
    x = item(); asked['answers'] = [weak, (9, [(950, 0)] * 4)]; appraise.judge(x); assert x['found'] == dict(ex=900, sure=True)


def test_a_special_base_is_held_against_its_own_kind(asked, monkeypatch):
    """Jan 2, 2027: a Grasping Ring was told at 1 Divine, like any ring. Those on the same base asked 9, 20 and 55."""
    item = lambda: appraise.read(GLOVES)[0]; monkeypatch.setattr(appraise, 'seldom', lambda: ['Embroidered Gloves']); plain = (900, [(40, 0)] * 6)
    x = item(); asked['answers'] = [plain, (17, [(2700, 0), (3000, 0), (6000, 0)])]; card = appraise.judge(x); q = asked['all'][-1]['query']
    assert x['found'] == dict(ex=6000, sure=True) and q['type'] == 'Embroidered Gloves' and q['stats'][0]['value'] == dict(min=3) and card[1] == f'VERDICT: ASK {appraise.money(6000)}' and any(appraise.money(40) in l and 'any other' in l for l in card)
    x = item(); asked['answers'] = [plain, (5, [(2700, 0), (3000, 0), (6000, 0)])]; card = appraise.judge(x); assert x['found']['ex'] == 2700 and any('only 5 for sale' in l for l in card), 'of a handful the cheapest counts'
    x = item(); asked['answers'] = [plain, (0, [])]; card = appraise.judge(x); assert 'OR MORE' in card[1] and 'start clearly higher' in card[-1] and not x['found']['sure']
    x = item(); asked['answers'] = [plain, (500, [(30, 0)] * 6)]; assert appraise.judge(x)[1] == f'VERDICT: ASK {appraise.money(40)}', 'a base that changes nothing changes nothing'
    monkeypatch.setattr(appraise, 'seldom', lambda: []); asked['answers'] = [plain]; appraise.judge(item())  # and no question is spent on a plain one


def test_what_is_listed_already_is_no_rival_of_its_own(monkeypatch, asked):
    """Jan 2, 2027: Empyrean Coil stood in the shop for 10 Divine, and the only one as good asked 10 Divine: itself."""
    monkeypatch.undo(); monkeypatch.setattr(appraise, 'strict', [0]); monkeypatch.setattr(hunt, 'search', lambda q: dict(id='x', result=['a', 'b', 'c'], total=3)); monkeypatch.setattr(hunt, 'in_exalted', lambda p: p['amount'])
    monkeypatch.setattr(hunt, 'fetch', lambda ids, q: [dict(item=dict(name=n), listing=dict(price=dict(amount=a), indexed='')) for n, a in (('Gale Hold', 10), ('Loath Grip', 30), ('', 40))])
    monkeypatch.setattr(appraise, 'itself', ['Gale Hold']); n, rows = appraise.listed({}); assert n == 2 and [e for e, _ in rows] == [30, 40]
    monkeypatch.setattr(appraise, 'itself', ['']); assert appraise.listed({})[0] == 3, 'a magic one has no name, and uniques share theirs'


JEWEL = '''Item Class: Jewels
Rarity: Rare
Viper Scar
Emerald
--------
Item Level: 54
--------
{ Prefix Modifier "Overgrown" (Tier: 1) — Damage }
7(5-15)% increased Damage with Plant Skills
{ Prefix Modifier "Monk's" (Tier: 1) — Damage, Attack }
9(9-12)% increased Damage with Quarterstaves
{ Suffix Modifier "of Alacrity" (Tier: 1) — Attack, Speed }
3(2-4)% increased Attack Speed
{ Suffix Modifier "of Thirsting" (Tier: 1) — Mana }
9(8-12)% increased amount of Mana Leeched
'''


def test_a_mix_that_nobody_plays_is_priced_for_each_of_its_buyers(asked):
    """Six jewels with Plant Skills and Quarterstaves asked 2 Divine, and so should this one. Without the plants 378 asked 1 Exalted (Dec 29, 2026)."""
    x = appraise.read(JEWEL)[0]; asked['answers'] = [(6, [(200, 0), (600, 0), (600, 0)]), (900, [(1, 0)] * 6), (378, [(2, 0)] * 6)]; card = appraise.judge(x)
    assert 'NOT WORTH A LISTING' in card[1] and 'Quarterstaves' in card[2] and '378' in card[2] and 'Plant Skills and Quarterstaves' in card[3] and '2 Divine' in card[3] and x['found'] == dict(ex=2, sure=False)
    assert len(asked['all']) == 3 and [len(q['query']['stats'][0]['filters']) for q in asked['all']] == [4, 3, 3], 'each buyer is asked for without what only the other one uses'
    asked['answers'] = [(6, [(2, 0)] * 6)]; appraise.judge(appraise.read(JEWEL)[0]); assert not asked['answers'], 'what costs nothing anyway needs no second look'


def test_who_can_use_which_lines():
    kinds = lambda *texts: [(k, len(l)) for k, l in appraise.buyers([(t, t, 1) for t in texts])]; staff, plant, speed = '9% increased Damage with Quarterstaves', '7% increased Damage with Plant Skills', '3% increased Attack Speed'
    assert not kinds(staff, speed, '12% increased Melee Damage', '15% increased Critical Damage Bonus') and not kinds(plant, '10% increased Spell Damage') and not kinds('5% increased Attack and Cast Speed', staff)
    assert kinds(plant, staff, speed) == [('Plant Skills', 2), ('Quarterstaves', 2)] and kinds(staff, '10% increased Spell Damage') == [('Quarterstaves', 1), ('Spells', 1)]
    assert kinds('12% increased Damage with Bows', '12% increased Damage with Crossbows') == [('Bows', 1), ('Crossbows', 1)]


def test_a_handful_of_sellers_is_no_price(asked):
    asked['answers'] = [(6, [(40, 0)] * 6)]; assert any('only 6 for sale' in l for l in appraise.judge(appraise.read(GLOVES)[0]))


def test_a_handful_with_an_odd_mix_is_priced_by_those_with_one_line_less(asked):
    """Jan 2, 2027: "ask 22 Divine" for a ring, because four with the same five lines asked 5 Chaos, 20, 22 and 25 Divine. Nobody pays for the mix."""
    hope = (4, [(75, 0), (6000, 0), (6600, 0), (7500, 0)]); less = (900, [(8, 0), (9, 0), (10, 0), (12, 0)]); x = appraise.read(GLOVES)[0]
    asked['answers'] = [hope, hope, less]; card = appraise.judge(x); assert 'ASK 2 Chaos' in card[1] and '900 for sale have all but one' in card[2] and 'hope for 22 Divine' in card[-1], card
    assert x['found'] == dict(ex=30, sure=False) and asked['all'][-1]['query']['stats'][0]['value']['min'] == len(asked['all'][-1]['query']['stats'][0]['filters']) - 1
    asked['answers'] = [hope, hope, (900, [(2, 0)] * 4)]; assert 'ASK 1 Chaos' in appraise.judge(appraise.read(GLOVES)[0])[1], 'the few hope for Divines, so it is no junk'
    asked['answers'] = [hope, hope, (900, [(3000, 0)] * 4)]; assert 'ASK 22 Divine' in appraise.judge(appraise.read(GLOVES)[0])[1], 'those with one line less are dear too'


def test_a_strict_market_gets_a_shorter_question(monkeypatch, asked):
    """Dec 30, 2026: from one minute to the next it refused every search with more than three conditions. The price is then the least, and says so."""
    monkeypatch.undo(); asks = []
    def search(q):
        asks.append(q)
        if len(asks) == 1: raise hunt.Stop('The market refused the search (400): Query is too complex.')
        return dict(id='x', result=['a'] * 5, total=900)
    monkeypatch.setattr(appraise, 'strict', [0]); monkeypatch.setattr(hunt, 'search', search); monkeypatch.setattr(hunt, 'in_exalted', lambda p: p['amount'])
    monkeypatch.setattr(hunt, 'fetch', lambda ids, q: [dict(item={}, listing=dict(price=dict(amount=n), indexed='')) for n in (20, 30, 40, 50, 60)])
    monkeypatch.setattr(prices, 'load', lambda: dict(at=9e9, divine=300, stack={'Chaos Orb': [15, 1, 'Currency']}, uniques=[]))
    x = appraise.read(GLOVES)[0]; said = '\n'.join(appraise.judge(x)); short = asks[1]['query']
    assert len(asks) == 2 and len(short['stats'][0]['filters']) == 3 and short['stats'][0]['type'] == 'and' and 'misc_filters' not in short['filters'] and list(short['filters']['type_filters']['filters']) == ['category']
    assert 'OR MORE' in said and 'the least it is worth' in said and 'with all of that' not in said and x['found'] == dict(ex=40, sure=False)
