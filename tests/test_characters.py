"""Every tool on four made-up characters: a caster in Act 1, a minion build in Act 3, a bow in Act 5 and a melee build in maps."""
import re

import pytest

import acts, characters
from conftest import KINDS

each = pytest.mark.parametrize('kind', KINDS)


@each
def test_totals_agree_with_path_of_building(reports, kind):
    r = reports[kind]; e, t = r['engine'], r['totals']
    assert t['res'] == [e['fire_res'], e['cold_res'], e['lightning_res'], e['chaos_res']]
    assert t['spirit']['total'] == e['spirit']
    assert t['attributes'] == dict(Strength=e['str'], Dexterity=e['dex'], Intelligence=e['int'])


@each
def test_damage_is_measured_on_the_main_skill(reports, kind):
    r = reports[kind]
    assert r['trouble'] is None
    assert r['first'] == characters.BUILD[kind]['main_skills'][0] and r['engine']['damage'] > 0
    assert (r['engine']['minions'] > 0) == (kind == 'witch')


@each
def test_the_act_is_known(reports, kind):
    s = reports[kind]['state']
    assert s['act'] == characters.ACT[kind] and s['ahead'] >= s['act']
    goals = {x['element']: x['goal'] for x in s['resistances']}
    assert goals['Fire'] == (0, 30, 45, 60, 65, 75, 75)[s['act'] - 1], 'a resistance goal that fits the act'


def test_campaign_and_maps_get_different_advice(reports):
    text = lambda k: ' '.join(reports[k]['state']['todo'])
    assert 'The King in the Mists' in text('witch'), 'a reward of Act 1 that was left behind'
    assert 'slots are empty' in text('sorceress')
    assert any('takes 10% off' in h['a'] for h in reports['ranger']['state']['heads'] + reports['sorceress']['state']['heads']), 'the act ahead'
    assert not re.search(r'\bmaps?\b', text('sorceress') + text('witch')), 'no talk of maps in the campaign'
    assert '75%' in text('warrior') and 'Spirit is 30 over' in text('warrior')
    assert not re.search(r'Act \d', text('warrior')), 'no talk of acts in maps'


def test_traps(reports):
    traps = {k: ' '.join(r['state']['traps']) for k, r in reports.items()}
    assert 'Strength' in traps['witch'] and 'passive points missing' in traps['ranger'] and re.search(r'\d+ empty:', traps['warrior'])


@each
def test_somebody_without_a_target_gets_a_suggestion(reports, kind):
    routes = reports[kind]['state']['routes']
    assert routes and all(r['suggested'] and r['points'] and r['gain'] and r['where'] for r in routes)


@each
def test_now(reports, kind):
    r = reports[kind]; name = r['state']['character']['name']
    assert name in r['now_md'] and 'TRAPS' in r['now'] and 'TO DO' in r['now']
    assert not re.search(r'\b(he|his|him|she|her)\b', r['now'] + r['now_md'], re.I), 'the player is "you" or a name'


@each
def test_draft_finds_the_build(reports, kind):
    b, want = reports[kind]['draft']['profile']['build'], characters.BUILD[kind]
    assert b['style'][0] == want['style'][0] and b['main_skills'][0] == want['main_skills'][0]
    assert set(want['weapon']) <= set(b['weapon']) and b['defences'] == want['defences']


@each
def test_stat_weights_fit_the_build(reports, kind):
    weapon = next(x for x in reports[kind]['worth'].splitlines() if x.strip().startswith('weapon:'))
    first = weapon.split(':', 1)[1].split(',')[0]
    assert re.search(dict(sorceress='Spell', witch='Minion|Allies', ranger='Physical|Lightning|Attack|Damage|Projectile', warrior='Physical|Attack|Damage|Melee')[kind], first), first


@each
def test_hunt(reports, kind):
    h = reports[kind]['hunt']; assert 'Find 1' in h['names'] and 'Find 1' in h['text'][h['names'].index('Find 1')], 'what helps is measured and told'
    search = h['calls'][0][2]['query']; assert search['status']['option'] == 'securable', 'instant buyout only'
    assert search['filters']['trade_filters']['filters']['price']['max'] == 21, 'no dearer than what was said, and a crumb for the rounding'
    assert all(method in ('GET', 'POST') and '/api/trade2/' in path for method, path, _ in h['calls'])
    assert not reports[kind]['doubts'], 'the quick sums and Path of Building say the same'


@each
def test_hunt_for_a_line(reports, kind):
    """A caster and a wand, minions and Spirit on a body armour, a quiver, boots against slows: the wish is looked for where that item has it."""
    h = reports[kind]['wish']; assert h['names'] == ['Find 1'] and not any('id3' in x[1] for x in h['calls']), 'the one with the wish that can be worn, the other one is not even read'
    asked = [s for x in h['calls'] if x[0] == 'POST' for g in x[2]['query']['stats'] for s in g['filters']]
    assert any(s['id'].startswith('explicit.stat_') for s in asked) and 'spirit' not in str([x[2]['query']['filters'].get('equipment_filters') for x in h['calls'] if x[0] == 'POST'])
    wish = dict(sorceress='45% more Spell Damage', witch='48 to Spirit', ranger='250 to Accuracy Rating', warrior='22% reduced Slowing Potency of Debuffs on You')[kind]
    assert wish in h['text'][0] and '9% increased Moon Cheese' in h['unsure'][0], 'what Path of Building cannot read is named'
    assert ('(rune)' in h['text'][0]) == (kind == 'warrior')


@each
def test_the_first_look_measures_and_decides_nothing(reports, kind):
    b = reports[kind]['brief']; name = characters.BUILD[kind]['main_skills'][0]
    assert f'{name} ' in b and 'WHAT ONE MORE LINE WOULD DO' in b and 'NOW YOU DECIDE' in b and 'CAREFUL' not in b
    assert re.search(r': [A-Z]?[a-z ]*[A-Za-z ]+ [\d,]+ to [\d,]+', b), 'in the numbers of the character, before and after'


@each
def test_what_counts_on_a_weapon(reports, kind):
    """Damage a second says nothing of skill levels and critical hits, so the engine says what those are worth before the market is searched."""
    a = reports[kind]['aim']
    if kind in ('sorceress', 'witch'): assert a is None, 'nobody hits with a wand'; return
    mine, other = ('Projectile', 'Melee') if kind == 'ranger' else ('Melee', 'Projectile')
    assert any(mine in x for x in a['lines']) and not any(other in x for x in a['lines']) and a['enough'] > 0
    plain = [much for n, crit, much in a['ways'] if crit == a['crit'][0]]
    assert len(plain) > 1 and plain == sorted(plain, reverse=True) and plain[-1] < plain[0], 'with more levels less damage a second is enough'
    if kind == 'warrior': assert a['kind'] == 'physical dps'


@each
def test_filter(reports, kind):
    f = reports[kind]['filter']
    if isinstance(f, dict):
        import os
        if os.environ.get('CI'): pytest.fail(f['missing'])
        pytest.skip('NeverSink\'s filter is not here')
    text, _, strict, _ = f
    assert "NeverSink's filter" in text[:400] and 'MIT' in text[:400]
    assert int(strict) == (0 if characters.ACT[kind] < 7 else 2)
    blocks = re.findall(r'(?m)^(Show|Hide)\b', text); assert len(blocks) > 300
    assert text.count('"') % 2 == 0


@each
def test_waystone(reports, kind):
    w = reports[kind]['waystone']
    assert re.match(r'(RUN IT|CAREFUL|CHANGE IT)', w) and 'Something nobody has ever read' in w and 'Lightning +' in w


@each
def test_tree_scan(reports, kind):
    said = reports[kind]['tree']
    assert all(x in said for x in ('MOST DAMAGE PER POINT', 'HIT LESS OFTEN', 'the weakest side')) and not re.search(r'\d% survival', said), 'facts, no blended percent'


@each
def test_every_line_on_the_way_gets_an_answer(reports, kind):
    said = reports[kind]['lines']; rows = re.findall(r'^  - .+?: (.+)$', said, re.M)
    assert len(rows) >= 4 and not re.search(r'\d% survival', said), said
    assert all(re.search(r'\d|DOES NOTHING|cannot tell: |only for |yours to choose', r) for r in rows), rows


@each
def test_share(reports, kind):
    import base64, zlib
    xml = zlib.decompress(base64.urlsafe_b64decode(reports[kind]['share'])).decode('utf-8')
    assert '<PathOfBuilding2' in xml and '<Tree' in xml and '<Items' in xml


def test_a_rune_that_takes_spirit_with_every_level():
    """Rune of the Blossom: 50 Spirit, and one less for every 2 levels. At level 90 only 5 are left, and a hunt called such a chest a clear upgrade."""
    import copy, character, totals
    assert [totals.by_level('-1 to Spirit per 2 Levels', n) for n in (1, 89, 90)] == ['-0 to Spirit', '-44 to Spirit', '-45 to Spirit']
    assert totals.by_level('+1 to all Attributes per Level', 40) == '+40 to all Attributes' and totals.by_level('+48 to Spirit', 90) == '+48 to Spirit'
    c = copy.deepcopy(characters.made('sorceress')); c = c.get('character', c); cls = character.class_of(c); before = totals.spirit(c, cls)['total']
    piece = next(x for x in c['equipment'] if x['inventoryId'] == 'BodyArmour'); piece['runeMods'] = [*(piece.get('runeMods') or []), dict(description='+50 to Spirit'), dict(description='-1 to Spirit per 2 Levels')]
    assert totals.spirit(c, cls)['total'] == before + 50 - c['level'] // 2


def test_quality_that_makes_a_buff_cheaper_counts_in_its_spirit(data):
    """The gem prints its Spirit without the quality. Ghost Dance with 15% takes 39 with Warm Blooded in it, not 45, and Wind Dancer gets nothing from quality."""
    import totals
    def g(name, q): x = characters.gem(name, 1, 18, ('Warm Blooded',), 2, spirit=30, support_spirit=15); x['properties'].append(dict(name='Quality', values=[[f'+{q}%', 1]])); return x
    assert [totals.reserved(g('Ghost Dance', q)) for q in (0, 10, 15, 20)] == [45, 41, 39, 38]
    assert totals.reserved(g('Wind Dancer', 20)) == 45


@each
def test_nothing_for_sale_is_said_with_what_was_asked(reports, kind):
    h = reports[kind]['nothing']; assert not h['names'] and not h['total'] and h['asked']
