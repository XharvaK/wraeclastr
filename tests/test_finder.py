"""What the equipment finder got wrong on Dec 28, 2026, against a pretend market: runes that close a gap, the cheaper find that does nearly the same,
lines that have to stay, and what lies between the cheapest and the dearest of thousands."""
import time

import pytest

C = dict(level=60, equipment=[])
RING = 'accessory.ring'


@pytest.fixture(scope='module')
def f(data):
    import characters, core, engine, gear, hunt, market, mend, now, prices, stall, totals
    class F: pass
    F.characters, F.core, F.engine, F.gear, F.hunt, F.market, F.mend, F.now, F.prices, F.stall, F.totals = characters, core, engine, gear, hunt, market, mend, now, prices, stall, totals
    characters.made('witch')
    F.base = lambda kind, d='Evasion': gear.best_base(kind, 60, dict(Str=20, Dex=150, Int=20), d)['name']
    return F


@pytest.fixture(autouse=True)
def book(f, monkeypatch, tmp_path):
    """Prices nobody has to download, and no listings from the last test."""
    stack = {f'{t} {k} Rune'.strip(): [p, 9, 'Runes'] for k in ('Storm', 'Glacial', 'Desert', 'Iron') for t, p in (('Lesser', .5), ('', 2), ('Greater', 1), ('Perfect', 600))}
    monkeypatch.setattr(f.prices, 'load', lambda: dict(at=time.time(), divine=370, stack={**stack, "Artificer's Orb": [1, 9, 'Currency'], 'Chaos Orb': [15, 9, 'Currency']}, uniques=[]))
    monkeypatch.setattr(f.prices, 'league', lambda: 'Test League'); monkeypatch.setattr(f.hunt, 'SEEN', str(tmp_path / 'seen.json'))


def profile(f, monkeypatch, **gear):
    p = f.core.load_toml('none', f.core.PROFILE_SHAPE); p['gear'].update(gear); monkeypatch.setattr(f.core, 'profile', lambda: p); return p


def find(f, n, damage, survival, cost, **more):
    r = f.stall.listing(n, RING, 'Iron Ring', 'Ring', (), cost)
    j = dict(tried=dict.fromkeys(f.hunt.engine.TRIED, 0) | dict(damage=damage, survival=survival), facts=[], gap=0, liked=0, score=0, **{k: [] for k in ('warn', 'after', 'more', 'less', 'also', 'unsure', 'lost')})
    return r, {**j, **more}, 'q', cost


SPEC = dict(slot='ring', want=['life'], max=3700, top='10 Divine', budget=10)


# ---------- the cheaper one ----------

def test_the_cheaper_one_that_does_nearly_the_same_is_shown(f, monkeypatch):
    monkeypatch.setattr(f.hunt, 'exact_link', lambda r: ('link', 1)); profile(f, monkeypatch)
    dear = [find(f, n, 18 + n / 5, 2, 1850) for n in range(1, 6)]
    out = f.hunt.settle(SPEC, None, None, [*dear, find(f, 9, 17, 1, 370), find(f, 8, 9, 0, 20)])
    cards = {k['name']: k for k in out['cards']}
    assert cards['Find 9']['instead'] and not cards.get('Find 8', {}).get('instead'), 'half as good is not nearly the same'
    x = f.hunt.settle(SPEC, None, None, [find(f, 1, 20, 0, 1850), find(f, 2, 17, 0, 370), find(f, 3, 9, 8, 370)])
    assert not f.hunt.nearly(find(f, 3, 9, 8, 370), find(f, 1, 20, 0, 1850)), 'the same sum of other things is not the same'
    assert 'Find 2' in [k['name'] for k in x['cards']]


def test_a_cheap_one_that_is_no_clear_upgrade_alone_is_named_next_to_the_dear_one(f, monkeypatch):
    """5.2% for 1850 of 1900 Exalted would not pass, so the dear one is weighed against a small budget here."""
    monkeypatch.setattr(f.hunt, 'exact_link', lambda r: ('link', 1)); profile(f, monkeypatch)
    out = f.hunt.settle(dict(SPEC, max=100000), None, None, [find(f, 1, 6, 0, 1850), find(f, 2, 4.9, 0, 370)])
    assert [k['name'] for k in out['cards']] == ['Find 1', 'Find 2'] and 'Find 2 for 370 Exalted does nearly the same as Find 1 for 1850 Exalted' in out['note']
    assert out['cards'][1]['why'] == 'Nearly the same, for less'


def test_a_pause_of_the_market_does_not_throw_the_numbers_away(f, monkeypatch):
    def no(r): raise f.hunt.Stop('The market needs a pause.')
    monkeypatch.setattr(f.hunt, 'exact_link', no); profile(f, monkeypatch)
    out = f.hunt.settle(SPEC, None, None, [find(f, 1, 20, 0, 370)]); assert not out['cards'] and 'Find 1 for 370 Exalted' in out['note']


# ---------- what has to stay ----------

def test_a_line_the_player_wants_kept_is_not_given_away(f, monkeypatch):
    worn = f.characters.worn(f.base('Boots'), 'Boots', ('55% reduced Freeze Duration on you', '25% increased Movement Speed'))
    new = lambda *l: f.characters.worn(f.base('Boots'), 'Boots', l)
    profile(f, monkeypatch); assert not f.hunt.unprotected(worn, new('30% increased Movement Speed'))
    profile(f, monkeypatch, protect=['freeze duration'])
    assert f.hunt.unprotected(worn, new('30% increased Movement Speed')) == ['55% reduced Freeze Duration on you'] == f.hunt.unprotected(worn, new('20% reduced Freeze Duration on you'))
    assert not f.hunt.unprotected(worn, new('45% reduced Freeze Duration on you'))
    good = find(f, 1, 30, 10, 370)[1]; assert f.hunt.real(good, 370, 3700) and not f.hunt.real({**good, 'lost': ['55% reduced Freeze Duration on you']}, 370, 3700)


def test_a_line_that_holds_the_build_up_is_found_by_taking_it_away(f, monkeypatch):
    """Without the Mana Leech of its gloves a Monk had no Mana, and 59 of 60 gloves that a hunt had read were useless."""
    profile(f, monkeypatch); worn = f.characters.worn(f.base('Gloves'), 'Gloves', ('Leech 8% of Physical Attack Damage as Mana', '+34 to maximum Life'))
    def try_on(source, act, items, every): return [dict(damage=0 if any('Leech' in x for x in f.hunt.character.lines_of(i)) else -42, survival=-3) for i in items]
    monkeypatch.setattr(f.hunt.engine, 'try_on', try_on); held = f.hunt.held_up('', 7, worn, 'armour.gloves')
    assert list(held.values()) == [5.6] and 'Mana' in next(iter(held))


def test_protect_wants_words_that_exist(f, monkeypatch):
    import plan
    saved = []; p = profile(f, monkeypatch); monkeypatch.setattr(f.core, 'load_toml', lambda *a: p); monkeypatch.setattr(f.core, 'save_profile', saved.append)
    assert 'Freeze Duration' in plan.protect('Freeze Duration') and saved[-1]['gear']['protect'] == ['Freeze Duration']
    with pytest.raises(SystemExit, match='No line on gear'): plan.protect('being cold')
    plan.protect('freeze duration', back=True); assert saved[-1]['gear']['protect'] == []


# ---------- runes ----------

def dressed(f, gloves=(), boots=(), glove_sockets=1, boot_sockets=1, **more):
    """The Ranger in maps with those lines on gloves and boots."""
    c = f.hunt.character.load_text(f.characters.made('ranger')) if hasattr(f.hunt.character, 'load_text') else f.characters.made('ranger')['character']
    g, b = f.characters.worn(f.base('Gloves'), 'Gloves', gloves, name='Old Hands', sockets=glove_sockets, **more), f.characters.worn(f.base('Boots'), 'Boots', boots, name='Old Feet', sockets=boot_sockets)
    return {**c, 'level': 80, 'equipment': [x for x in c['equipment'] if x['inventoryId'] not in ('Gloves', 'Boots', 'Ring', 'Ring2', 'Belt')] + [g, b]}


def test_runes_close_the_gap_a_new_item_tears(f, monkeypatch):
    profile(f, monkeypatch); c = dressed(f, ('+38% to Lightning Resistance',)); cls = f.hunt.character.class_of(c)
    lightning = lambda n: next(r for r in n['resistances'] if r['element'] == 'Lightning')
    short = lightning(f.totals.numbers(c, cls, 7))['under']; worn = next(x for x in c['equipment'] if x['name'] == 'Old Hands')
    worn['explicitMods'].append(dict(description=f'+{short}% to Lightning Resistance')); before = f.totals.numbers(c, cls, 7); assert not lightning(before)['under']
    new = f.characters.worn(f.base('Gloves'), 'Gloves', (f'+{short + 38 - 28}% to Lightning Resistance',), name='New Hands', sockets=1); on = f.hunt.put_on(c, new, 'Gloves')
    found = f.mend.close(on, 'Gloves', before, f.totals.numbers(on, cls, 7), 100)
    assert [n for n, _ in found['runes']] == ['Greater Storm Rune'] * 2 and set(found['changed']) == {'Gloves', 'Boots'} and found['cost'] == 2
    assert not lightning(f.totals.numbers(f.hunt.with_change(on, found['changed']), cls, 7))['under']
    j = f.hunt.mended(c, cls, 7, before, worn, new, 'Gloves', dict(SPEC, slot='gloves', category='armour.gloves', want=[]))
    assert f.hunt.whole(j) and len(j['fit']) == 2 and any('Greater Storm Rune in the gloves and the boots' in w for w in j['warn'])
    assert f.mend.close(on, 'Gloves', before, f.totals.numbers(on, cls, 7), .5) is None, 'no money, no runes'


def test_the_search_asks_for_less_when_runes_can_bring_it(f, monkeypatch):
    profile(f, monkeypatch); c = dressed(f); reach = f.mend.reach(c, 'Gloves', 100)
    assert reach['Lightning'] == 36 and f.mend.reach(c, 'Gloves', 1.5)['Lightning'] == 20 and f.mend.reach(c, 'Gloves', .4)['Lightning'] == 0


def test_a_socket_is_added_only_where_an_orb_can(f, monkeypatch):
    worn = f.characters.worn(f.base('Gloves'), 'Gloves', (), sockets=1, runes=('Greater Iron Rune',)); bare = f.characters.worn(f.base('Gloves'), 'Gloves', ())
    it, cost, words = f.mend.with_sockets(bare, worn); assert f.market.sockets(it) == 1 and cost == 2 and words == '1 socket added'
    it, cost, words = f.mend.with_sockets(dict(bare, corrupted=True), worn); assert f.market.sockets(it) == 0 == cost and words is None


def test_pure_energy_shield_is_not_hidden_from_who_wears_both(f, monkeypatch):
    p = profile(f, monkeypatch); p['build']['defences'] = ['evasion', 'energy shield']; c = dressed(f); cls = f.hunt.character.class_of(c); before = f.totals.numbers(c, cls, 7)
    worn = f.characters.worn(next(b['name'] for b in f.gear.bases().values() if b['type'] == 'Boots' and (b.get('armour') or {}).get('Evasion') and b['armour'].get('EnergyShield')), 'Boots')
    least = f.hunt.floors(c, cls, 7, before, worn, 'Boots', 'armour.boots'); assert 'evasion' not in least and 'energy shield' not in least


def test_two_pieces_are_put_on_at_once(f, tmp_path):
    import json
    d = f.characters.made('ranger'); at = tmp_path / 'c.json'; at.write_text(json.dumps(d), encoding='utf-8')
    g, b = (f.characters.worn(f.base(k), k, ('+100 to maximum Life',), name=k) for k in ('Gloves', 'Boots'))
    one, two = f.engine.try_on(str(at), 5, [g, [g, b]]); assert two['life'] >= one['life'] + 90


# ---------- what is read ----------

def test_what_lies_between_the_cheapest_and_the_dearest_is_read(f, monkeypatch):
    lines = ('+30% to Fire Resistance', '+30% to Cold Resistance', '+90 to maximum Mana')
    stock = [f.stall.listing(n, RING, 'Iron Ring', 'Ring', ('+80 to maximum Life',), 1) for n in range(100)] + [f.stall.listing(200 + n, RING, 'Iron Ring', 'Ring', (f'+{120 + n} to maximum Life',), 90) for n in range(50)]
    stock += [f.stall.listing(300 + n, RING, 'Iron Ring', 'Ring', ('+85 to maximum Life', *lines), 40) for n in range(5)]
    s = f.stall.Stall(*stock); monkeypatch.setattr(f.hunt, 'call', s); spec = dict(category=RING, ask=100, want=['life'], slot='ring')
    names = lambda **k: {r['item']['name'] for r, _ in f.hunt.gather({**spec, **k}, C, {}, None)[0]}
    assert not names() & {f'Find {300 + n}' for n in range(5)}, 'this is how they were missed'
    s.calls.clear(); assert names(good=(('life', 50), ('fire', 18), ('cold', 18), ('mana', 50))) >= {f'Find {300 + n}' for n in range(5)} and len(s.calls) <= 9


def test_listings_are_kept_for_the_next_hunt(f, monkeypatch):
    r = f.stall.listing(1, RING, 'Iron Ring', 'Ring', ('+80 to maximum Life',), 30); f.hunt.remember([(r, 'q')], RING); spec = dict(category=RING, ask=100)
    got = lambda least=None, have=(), **k: [x['id'] for x, _ in f.hunt.recalled({**spec, **k}, C, least or {}, have)]
    assert got() == ['id1'] and got({'life': 70}) == ['id1'] and not got({'life': 90}) and not got(have={'id1'}) and not got(ask=20) and not got(category='armour.boots')
    f.hunt.forget('id1'); assert not got()


def test_critical_hit_chance_counts_outside_of_a_weapon(f):
    """It is a line of the weapon there and one of the whole character on gloves, helmets and amulets. It was tried for neither."""
    import worth
    line = '#% increased Critical Hit Chance'; assert line in worth.lines_to_try(60)
    per = {line: [.4, 0]}; assert any(x[1] == line for x in worth.best_lines(f.gear.best_base('Gloves', 60, dict(Str=20, Dex=150, Int=20), 'Evasion'), 60, per))
    assert worth.score(dict(explicitMods=['30% increased Critical Hit Chance']), per)[0] == 12


def test_a_resistance_is_looked_for_as_far_as_it_is_missing(f, monkeypatch):
    import worth
    at = lambda real: dict(resistances=[dict(element=e, real=real if e == 'Cold' else 75, cap=75) for e in ('Fire', 'Cold', 'Lightning', 'Chaos')])
    monkeypatch.setattr(worth, 'best_lines', lambda *a: [(15.6, '+#% to Cold Resistance', 36, '', ''), (7, '+# to maximum Life', 80, '', '')])
    first = lambda real: next(iter(dict(f.hunt.useful(C, None, 'Ring', RING, at(real))))); assert first(72) == 'life' and first(30) == 'cold'


# ---------- small things found on the same day ----------

def test_levels_that_were_never_spent_are_owed(f):
    c = f.characters.made('ranger')['character']; full = f.totals.points_over_level(c)
    behind = dict(c, level=c['level'] + full + 3); assert f.totals.points_over_level(behind) == -3 and f.totals.quest_points(behind) == 0


def test_the_secret_of_the_phone_stays_out_of_the_log(f, monkeypatch):
    import server
    secret = 'a' * 20; monkeypatch.setattr(server.core, 'settings', lambda: dict(display=dict(secret=secret)))
    h = server.Handler.__new__(server.Handler); h.path = f'/{secret}/state.json'; assert h.asked() == '/.../state.json'


def test_no_name_on_the_page_belongs_to_everybody():
    import os, re
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'display', 'index.html'), encoding='utf-8') as x: page = x.read()
    assert not re.search(r";\s*busy=", page), 'without const two clicks share it, and a button stays at "One moment"'
