"""What a find looks like when it is put on: runes that close a gap, sockets, lines that have to stay, and what was read before."""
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


SPEC = dict(slot='ring', max=3700, top='10 Divine', budget=10)




# ---------- what has to stay ----------

def test_a_line_the_player_wants_kept_is_not_given_away(f, monkeypatch):
    worn = f.characters.worn(f.base('Boots'), 'Boots', ('55% reduced Freeze Duration on you', '25% increased Movement Speed'))
    new = lambda *l: f.characters.worn(f.base('Boots'), 'Boots', l)
    profile(f, monkeypatch); assert not f.hunt.unprotected(worn, new('30% increased Movement Speed'))
    profile(f, monkeypatch, protect=['freeze duration'])
    assert f.hunt.unprotected(worn, new('30% increased Movement Speed')) == ['55% reduced Freeze Duration on you'] == f.hunt.unprotected(worn, new('20% reduced Freeze Duration on you'))
    assert not f.hunt.unprotected(worn, new('45% reduced Freeze Duration on you'))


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
    j = f.hunt.mended(c, cls, 7, before, worn, new, 'Gloves', dict(SPEC, slot='gloves', category='armour.gloves'))
    assert not any('drops under' in w for w in j['warn']) and len(j['fit']) == 2 and any('2 Greater Storm Runes in the gloves and the boots' in w for w in j['warn'])
    assert f.mend.close(on, 'Gloves', before, f.totals.numbers(on, cls, 7), .5) is None, 'no money, no runes'


def test_a_socket_is_added_only_where_an_orb_can(f, monkeypatch):
    worn = f.characters.worn(f.base('Gloves'), 'Gloves', (), sockets=1, runes=('Greater Iron Rune',)); bare = f.characters.worn(f.base('Gloves'), 'Gloves', ())
    it, cost, words = f.mend.with_sockets(bare, worn); assert f.market.sockets(it) == 1 and cost == 2 and words == '1 socket added'
    it, cost, words = f.mend.with_sockets(dict(bare, corrupted=True), worn); assert f.market.sockets(it) == 0 == cost and words is None


def test_two_pieces_are_put_on_at_once(f, tmp_path):
    import json
    d = f.characters.made('ranger'); at = tmp_path / 'c.json'; at.write_text(json.dumps(d), encoding='utf-8')
    g, b = (f.characters.worn(f.base(k), k, ('+100 to maximum Life',), name=k) for k in ('Gloves', 'Boots'))
    one, two = f.engine.try_on(str(at), 5, [g, [g, b]]); assert two['life'] >= one['life'] + 90


# ---------- what is read ----------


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
