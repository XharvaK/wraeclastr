"""Regression tests written during the Job 5 code audit (failing test first)."""
import io, os, stat, sys, threading, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'display'))

import pytest
import character, core, fetch_pob, gamelog, hunt, market, now, plan, prices, resale, roster, self_update, server


def test_roster_about_handles_non_dict_json(tmp_path):
    folder = tmp_path / 'hero'
    (folder / 'auto').mkdir(parents=True)
    core.write_json(str(folder / 'auto' / 'last_import.json'), ['not', 'a', 'dict'])
    assert roster.about('Hero', str(folder)) == 'Hero, no import yet'


def test_now_board_handles_incomplete_card_json(tmp_path, monkeypatch):
    bag = tmp_path / 'bag.json'
    mapcard = tmp_path / 'map.json'
    patch = tmp_path / 'patch.json'
    closed = tmp_path / 'closed.json'
    market = tmp_path / 'market.json'
    core.write_json(str(bag), {'lines': ['1 x Orb']})
    core.write_json(str(mapcard), {'lines': ['Run carefully']})
    core.write_json(str(patch), {'card': {'lines': ['Changed']}})
    monkeypatch.setattr(now, 'BAG', str(bag))
    monkeypatch.setattr(now, 'MAPCARD', str(mapcard))
    monkeypatch.setattr(now, 'PATCH', str(patch))
    monkeypatch.setattr(now, 'CLOSED', str(closed))
    monkeypatch.setattr(now, 'MARKET', str(market))
    assert now.board({}, []) is None


def test_resale_least_handles_multiword_orb_name(monkeypatch):
    monkeypatch.setattr(core, 'profile', lambda: {'filter': {'least': '1 greater exalted'}})
    monkeypatch.setattr(prices, 'load', lambda: {'divine': 100.0, 'stack': {'Greater Exalted Orb': [12.0, 1]}})
    assert resale.least() == (12.0, '1 greater exalted')


def test_hunt_still_there_handles_missing_listing(monkeypatch):
    monkeypatch.setattr(hunt, 'fetch', lambda ids, q: [{'id': 'a', 'listing': None}, {'id': 'b'}])
    cards = [{'id': 'a', 'query': 'q1', 'amount': 5, 'currency': 'exalted'}, {'id': 'b', 'query': 'q1', 'amount': 5, 'currency': 'exalted'}]
    assert hunt.still_there(cards) == {'a': False, 'b': False}


def test_hunt_exact_link_handles_mod_without_description(monkeypatch):
    monkeypatch.setattr(hunt, 'search', lambda body: {'id': 'abc', 'result': ['id1'], 'total': 1})
    monkeypatch.setattr(hunt, 'page', lambda: 'https://example.test/')
    r = {
        'id': 'id1',
        'item': {
            'baseType': 'Leather Belt',
            'rarity': 'Rare',
            'explicitMods': [{'hash': 'explicit.stat_12345'}],
        },
        'listing': {'price': {'amount': 5, 'currency': 'exalted'}},
    }
    link, total = hunt.exact_link(r)
    assert link == 'https://example.test/abc' and total == 1


def test_character_handles_int_and_empty_property_values():
    g = {
        'properties': [
            {'name': 'Level', 'values': [[19, 0]]},
            {'name': 'Quality', 'values': [[20, 0]]},
        ],
    }
    assert character.gem_level(g) == '19'
    assert character.quality(g) == 20
    it = {
        'inventoryId': 'Weapon',
        'typeLine': 'Wand',
        'grantedSkills': [{'values': []}, {'values': [[]]}],
        'properties': [{'name': 'Quality', 'values': [[]]}],
    }
    assert character.grants(it) == []
    assert character.quality(it) == 0
    assert character.items({'equipment': [it]})[0]['granted'] == []


def test_weapon_dps_and_market_value_handle_annotated_aps():
    it = {
        'properties': [
            {'name': 'Physical Damage', 'values': [['10-20', 0]]},
            {'name': 'Attacks per Second', 'values': [['1.5 (local)', 0]]},
        ],
    }
    assert now.weapon_dps(it) == 22.5
    assert market.value(it)['dps'] == 22.5
    bad = {'properties': [{'name': 'Physical Damage', 'values': [['10-20', 0]]}, {'name': 'Attacks per Second', 'values': [['?', 0]]}]}
    assert now.weapon_dps(bad) is None
    assert market.value(bad)['dps'] == 0


def test_server_look_into_the_bag_catches_system_exit(monkeypatch):
    shown = []
    monkeypatch.setattr(server.pc, 'picture_of', lambda w: 'img', raising=False)  # only there in Windows
    monkeypatch.setattr(server.bag, 'read', lambda pic, odd: [('Exalted Orb', 1, True)])
    monkeypatch.setattr(server.bag, 'show', lambda found, odd: shown.append(found))
    monkeypatch.setattr(server.bag, 'say', lambda title, lines: shown.append((title, lines)))
    monkeypatch.setattr(server.prices, 'load', lambda: {'at': 0})
    def boom(): raise SystemExit('no prices')
    monkeypatch.setattr(server.prices, 'fetch', boom)
    monkeypatch.setattr(server, 'log', lambda msg: None)
    server.look_into_the_bag(object())
    assert shown


def test_gamelog_afk_clamp_and_partial_window():
    events = [
        (100, 'area', '65', 'MapOne', '1'),
        (150, 'afk', 'ON'),
        (120, 'afk', 'OFF'),
        (200, 'afk', 'ON'),
        (400, 'afk', 'OFF'),
        (500, 'area', '65', 'MapTwo', '2'),
    ]
    stays = gamelog.visits(events)
    assert stays[0]['away'] == 200
    assert gamelog.played(stays, 100, 190) == 90


def test_gamelog_session_attributes_same_second_death(monkeypatch):
    gamelog.forget()
    monkeypatch.setattr(gamelog, 'update', lambda: None)
    monkeypatch.setitem(gamelog._state, 'events', [
        (100, 'area', '65', 'G1_town', '1'),
        (100, 'area', '70', 'MapBloodwood', '2'),
        (100, 'name', 'Bloodwood'),
        (105, 'death'),
    ])
    try:
        s = gamelog.session()
        assert s['deaths'][0]['where'] == 'Bloodwood'
        assert s['deaths'][0]['map'] is True
    finally:
        gamelog.forget()


def test_fetch_pob_download_rejects_unsafe_zip_member(tmp_path, monkeypatch):
    data_dir = tmp_path / 'data'
    data_dir.mkdir()
    pob_dir = tmp_path / 'pob'
    monkeypatch.setattr(core, 'DATA', str(data_dir))
    monkeypatch.setattr(fetch_pob.finder, 'MINE', str(pob_dir))
    def fake_fetch(url, dest, size, digest, say):
        with zipfile.ZipFile(dest, 'w') as z:
            z.writestr('../escape.txt', 'bad')
    monkeypatch.setattr(fetch_pob, 'fetch', fake_fetch)
    with pytest.raises(fetch_pob.Later, match='unsafe'):
        fetch_pob.download({'url': 'https://example.test/p.zip', 'name': 'p.zip', 'size': 10, 'digest': ''}, say=lambda *_: None)
    assert not (tmp_path / 'escape.txt').exists()
    assert not (tmp_path / 'pob.new' / 'escape.txt').exists()
    def fake_link(url, dest, size, digest, say):
        with zipfile.ZipFile(dest, 'w') as z:
            info = zipfile.ZipInfo('link.txt')
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, '/etc/passwd')
    monkeypatch.setattr(fetch_pob, 'fetch', fake_link)
    with pytest.raises(fetch_pob.Later, match='unsafe'):
        fetch_pob.download({'url': 'https://example.test/l.zip', 'name': 'l.zip', 'size': 10, 'digest': ''}, say=lambda *_: None)
    assert not (tmp_path / 'pob.new' / 'link.txt').exists()


def test_self_update_rejects_symlink_zip_member():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        info = zipfile.ZipInfo('repo-main/link.py')
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(info, '/etc/passwd')
    buf.seek(0)
    with zipfile.ZipFile(buf) as z:
        with pytest.raises(ValueError, match='symlink'):
            self_update._safe_zip_members(z)


def test_plan_main_serializes_concurrent_updates(tmp_path, monkeypatch):
    plan_file = tmp_path / 'plan.json'
    core.write_json(str(plan_file), {})
    monkeypatch.setattr(core, 'PLAN', str(plan_file))
    monkeypatch.setattr(core, 'ready', lambda: True)
    real_change = plan.change
    entered = threading.Event()
    gate = threading.Event()
    def slow_change(data, what, words, first=False, only=False):
        if what == 'say':
            entered.set()
            gate.wait(0.25)
        return real_change(data, what, words, first, only)
    monkeypatch.setattr(plan, 'change', slow_change)
    t1 = threading.Thread(target=plan.main, args=(['say', 'hello'],))
    t2 = threading.Thread(target=plan.main, args=(['goal', 'win'],))
    t1.start()
    assert entered.wait(2)
    t2.start()
    t2.join(timeout=2)
    gate.set()
    t1.join(timeout=2)
    saved = core.read_json(str(plan_file), {})
    assert saved.get('say') == 'hello' and saved.get('goals') == ['win']
