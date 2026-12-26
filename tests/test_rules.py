"""The small rules everything stands on. No Path of Building, no database."""
import os

import pytest

import acts, core, finder, gamelog, pc, wiki

ROOT = core.ROOT


# ---------- the two text files ----------

def test_settings_survive_a_round_trip(tmp_path):
    path = str(tmp_path / 'settings.toml'); s = core.load_toml(path, core.SETTINGS_SHAPE)
    s['you']['name'] = 'Zoë "the brave" \\ Ümit'; s['pob']['start'] = ['flatpak', 'run', 'x']; s['display']['port'] = 9000; s['mine'] = {'odd key': [1.5, True]}
    core.write_text(path, core.toml_text(core.SETTINGS_SHAPE, s, 'about'))
    assert core.load_toml(path, core.SETTINGS_SHAPE) == s


def test_what_needs_a_yes_is_off(tmp_path):
    s = core.load_toml(str(tmp_path / 'none.toml'), core.SETTINGS_SHAPE)
    assert not s['market']['on'] and not s['display']['phone']


def test_a_typo_is_told_in_words(tmp_path):
    path = tmp_path / 'build.toml'; path.write_text('[character]\nname = Testa\n', encoding='utf-8')
    with pytest.raises(core.Broken, match='line 2'): core.load_toml(str(path), core.PROFILE_SHAPE)


def test_a_profile_with_only_a_name_works(tmp_path):
    path = tmp_path / 'build.toml'; path.write_text('[character]\nname = "Testa"\n', encoding='utf-8')
    p = core.load_toml(str(path), core.PROFILE_SHAPE)
    assert p['character']['name'] == 'Testa' and p['fight']['damage_weight'] == 1.0 and p['filter']['strictness'] == 'auto'


def test_a_lock_goes_with_its_program(tmp_path, monkeypatch):
    """A page that was closed in the middle of a calculation must not make the next one wait."""
    import subprocess, sys, time
    monkeypatch.setattr(core, 'AUTO', str(tmp_path))
    code = f"import sys, time; sys.path.insert(0, {os.path.join(ROOT, 'tools')!r}); import core; core.AUTO = {str(tmp_path)!r}\nwith core.only_one('x'): print('mine', flush=True); time.sleep(60)"
    other = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE)
    assert other.stdout.readline().strip() == b'mine'
    start = time.time()
    with core.only_one('x', wait=1): assert time.time() - start >= 1, 'it waited, then went ahead'
    other.kill(); other.wait(); start = time.time()
    with core.only_one('x', wait=30): assert time.time() - start < 5, 'nobody holds it any more'


# ---------- the campaign ----------

def test_every_act_has_its_numbers():
    assert [acts.penalty(a) for a in range(1, 8)] == [0, -10, -20, -30, -40, -50, -60]
    assert [acts.of_level(x) for x in (1, 15, 16, 33, 46, 54, 61, 65, 90)] == [1, 1, 2, 3, 4, 5, 6, 7, 7]
    assert all(acts.goal(a) <= acts.goal(a + 1) and acts.budget(a) <= acts.budget(a + 1) for a in range(1, 7))


@pytest.mark.parametrize('code, level, act', [('G1_4', 4, 1), ('G3_6_1', 38, 3), ('G6_town', 61, 6), ('MapBloodwood', 74, 7), ('G_Endgame_Town', 65, 7), ('HideoutFelled', 65, None), ('Something', 50, 4)])
def test_area_codes(code, level, act): assert acts.of_area(code, level) == act


def stay(code, level): return dict(code=code, level=level, name=code, seed='1', start=0, end=1, away=0, deaths=0)


def test_the_act_follows_the_furthest_area_but_not_a_friends_map():
    assert acts.current({}, dict(level=20), [stay('G2_3', 22), stay('G1_4', 4)]) == 2, 'a look back changes nothing'
    assert acts.current({}, dict(level=20), [stay('G2_3', 22), stay('MapBloodwood', 75)]) == 2, 'that was another character'
    assert acts.current(dict(act=5), dict(level=20), []) == 5, 'the coach may say it'
    assert acts.current({}, dict(level=50), []) == 4, 'without a log the level decides'


# ---------- the game's log ----------

LOG = '''2026/12/20 10:00:00 ***** LOG FILE OPENING *****
2026/12/20 10:00:05 1 2caa [DEBUG Client 100] Generating level 4 area "G1_4" with seed 7
2026/12/20 10:00:06 1 775a [INFO Client 100] [SCENE] Set Source [Grelwood]
2026/12/20 10:01:00 1 3ef2 [INFO Client 100] #Stranger: Testa has been slain. Testa (Witch) is now level 50
2026/12/20 10:01:30 1 3ef2 [INFO Client 100] : Stranger (Witch) is now level 9
2026/12/20 10:02:00 1 3ef2 [INFO Client 100] : Testa (Witch) is now level 5
2026/12/20 10:03:00 1 3ef2 [INFO Client 100] : Testa has been slain.
2026/12/20 10:04:00 1 3ef2 [INFO Client 100] @From Stranger: my password is hunter2
'''


def test_the_log_reader_takes_events_and_never_chat(tmp_path, monkeypatch):
    path = tmp_path / 'Client.txt'; path.write_text(LOG, encoding='utf-8')
    monkeypatch.setattr(core, 'log_file', lambda: str(path)); monkeypatch.setattr(core, 'character', lambda: 'Testa')
    gamelog.forget(); s = gamelog.session()
    kinds = [e[1] for e in gamelog._state['events']]
    assert kinds == ['open', 'area', 'name', 'level', 'death']
    assert s['here']['name'] == 'Grelwood' and len(s['deaths']) == 1
    assert 'hunter2' not in str(gamelog._state['events']) and 'Stranger' not in str(s)
    gamelog.forget()


# ---------- finding things ----------

def touch(path): os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'w', encoding='utf-8').close(); return path


def test_linux_proton_and_a_second_drive(tmp_path, monkeypatch):
    monkeypatch.delenv('WRAECLASTR_STEAM', raising=False)
    home, drive = tmp_path / 'home', tmp_path / 'games'
    monkeypatch.setattr(core, 'WINDOWS', False); monkeypatch.setattr(finder, 'HOME', str(home)); monkeypatch.delenv('WINEPREFIX', raising=False)
    steam = home / '.local/share/Steam/steamapps'; os.makedirs(steam)
    (steam / 'libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" "%s" } "1" { "path" "%s" } }' % (str(home / '.local/share/Steam').replace('\\', '\\\\'), str(drive).replace('\\', '\\\\')), encoding='utf-8')
    log = touch(str(drive / 'steamapps/common/Path of Exile 2/logs/Client.txt'))
    old = touch(str(home / '.wine/drive_c/Program Files (x86)/Grinding Gear Games/Path of Exile 2/logs/Client.txt')); os.utime(old, (1, 1))
    mine = str(steam / 'compatdata/2694490/pfx/drive_c/users/steamuser/Documents/My Games/Path of Exile 2'); os.makedirs(mine)
    assert [os.path.normpath(p) for p in finder.logs()] == [os.path.normpath(log), os.path.normpath(old)], 'the one played last comes first'
    assert finder.filter_folders() == [os.path.normpath(mine)]


def test_the_wrong_path_of_building_is_refused(tmp_path):
    assert 'Launch.lua' in finder.good_pob(str(tmp_path))
    touch(str(tmp_path / 'Launch.lua')); assert 'first Path of Exile' in finder.good_pob(str(tmp_path))
    touch(str(tmp_path / 'Data/ModRunes.lua')); os.makedirs(tmp_path / 'TreeData/0_5'); assert 'too old' in finder.good_pob(str(tmp_path))
    touch(str(tmp_path / 'TreeData/1_0/tree.json')); assert finder.good_pob(str(tmp_path)) == ''


# ---------- where the page goes ----------

ONE, TWO = [(0, 0, 2560, 1440, True)], [(0, 0, 2560, 1440, True), (300, -1080, 2220, 0, False)]


def test_the_page_is_never_full_screen_over_the_game():
    assert pc.place('full', TWO) == (300, -1080, 2220, 0, True)
    for mode, screens in (('full', ONE), ('window', ONE), ('window', TWO), ('window', [])):
        l, t, r, b, full = pc.place(mode, screens)
        assert not full and r - l <= 960 and b - t <= 540


# ---------- the wiki ----------

def test_wiki_marks():
    m = lambda title='Page', text='', cats=(), at='2026-11-01', gems={'spark'}: wiki.mark(title, text, list(cats), at, gems)
    gem = '{{Item\n|metadata_id = Metadata/Items/Gems/SkillGemSpark\n}}'
    assert m('Version 0.3.0') == 'early_access' and m(cats=['Historical game content']) == 'early_access'
    assert m('Spark', gem) == 'verified_1_0' and m('Flicker', gem) == 'not_in_1_0'
    assert m(text='Since 1.0.0 it is better') == 'mentions_1_0' and m(at='2026-12-15') == 'updated_after_1_0' and m() == 'unverified_pre_1_0'


def test_wiki_text(): assert wiki.plain("'''Spark''' is a [[Spell|spell]].<br>{{Stat|id=x|text=20% more}}<!-- no -->") == 'Spark is a spell.\n20% more'


def test_a_wiki_answer_in_parts_loses_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'WIKI', str(tmp_path)); monkeypatch.setattr(wiki, 'FILE', str(tmp_path / 'wiki.sqlite'))
    full = dict(pageid=1, ns=0, title='Spark', revisions=[dict(revid=5, timestamp='2026-12-15T00:00:00Z', slots=dict(main=dict(content='A spell')))], categories=[dict(title='Category:A')])
    parts = [dict(query=dict(pages=[full]), **{'continue': dict(clcontinue='x')}), dict(query=dict(pages=[dict(pageid=1, ns=0, title='Spark', categories=[dict(title='Category:B')])]))]
    monkeypatch.setattr(wiki, 'get', lambda p: parts.pop(0) if parts else dict(query=dict(pages=[]))); wiki.download(lambda *_: None)
    db = wiki.connect(); row = db.execute('SELECT wikitext, categories, mark FROM pages').fetchone(); db.close()
    assert row == ('A spell', '["A", "B"]', 'updated_after_1_0') and wiki.complete() and wiki.search('spell')[0][0] == 'Spark'


def test_a_question_that_comes_back_is_a_free_port(monkeypatch):
    """A connection to a free port can end up at itself. Then the page read its own question as an answer and did not start."""
    import http.client, urllib.request
    monkeypatch.setattr(core, 'settings', lambda: core.load_toml('none', core.SETTINGS_SHAPE))
    import server

    def echo(*a, **k): raise http.client.BadStatusLine('GET /hello HTTP/1.1')
    monkeypatch.setattr(urllib.request, 'urlopen', echo); monkeypatch.setattr(server, 'port_open', lambda p: False)
    assert server.who_is_there(8763) is None


# ---------- what a character makes in the fight ----------

def gems(*names): return [dict(typeLine=n, socketedItems=[dict(typeLine=s) for s in more]) for n, *more in names]


@pytest.mark.parametrize('skills, makes', [
    ([('Killing Palm',)], {'Power Charge': 'Killing Palm'}), ([('Falling Thunder',)], {}),  # one makes them, the other only spends them
    ([('Boneshatter', 'Rage II')], {'Endurance Charge': 'Boneshatter', 'Rage': 'Rage II'}), ([('Boneshatter', 'Rageforged I')], {'Endurance Charge': 'Boneshatter'}),
    ([('Lightning Arrow', 'Ferocity')], {}),  # "cannot generate Frenzy Charges"
    ([("Sniper's Mark",)], {'Frenzy Charge': "Sniper's Mark"}), ([('Tempest Bell',)], {'Combo': 'Tempest Bell'})])
def test_what_the_character_makes(data, monkeypatch, skills, makes):
    import core, draft
    c = dict(skills=gems(*skills), equipment=[], jewels=[], passives=dict(hashes=[])); monkeypatch.setattr(draft.character, 'class_of', lambda c: 'Monk'); monkeypatch.setattr(draft.character, 'allocated', lambda c: set())
    assert draft.makes(c) == makes
    monkeypatch.setattr(core, 'profile', lambda: dict(fight=dict(switches=['conditionHitRecently']))); assert draft.missing(c) == makes
    monkeypatch.setattr(core, 'profile', lambda: dict(fight=dict(switches=['usePowerCharges', 'useFrenzyCharges', '-useEnduranceCharges', 'multiplierRage=10', 'multiplierCombo=max']))); assert draft.missing(c) == {}


def test_a_line_that_only_helps_who_makes_it_already(data, monkeypatch):
    import draft
    monkeypatch.setattr(draft.character, 'class_of', lambda c: 'Monk'); monkeypatch.setattr(draft.character, 'allocated', lambda c: set())
    worn = lambda *x: dict(skills=[], jewels=[], equipment=[dict(name='Some Ring', typeLine='Iron Ring', explicitMods=list(x))])
    assert draft.makes(worn('25% chance when you gain a Power Charge to gain an additional Power Charge', '5% increased Damage per Frenzy Charge', '+1 to Maximum Endurance Charges')) == {}
    assert draft.makes(worn('20% chance to gain a Power, Frenzy or Endurance Charge on Kill')) == {f'{k} Charge': 'Some Ring' for k in ('Power', 'Frenzy', 'Endurance')}


def test_what_the_player_switched_off_stays_off():
    import draft
    old = dict(character={}, build=dict(ignore=[]), fight=dict(switches=['conditionHitRecently', '-usePowerCharges'])); new = dict(character={}, build={}, fight=dict(switches=['conditionHitRecently', 'usePowerCharges', 'multiplierRage=max']))
    assert draft.merge(old, new)['fight']['switches'] == ['conditionHitRecently', 'multiplierRage=max', '-usePowerCharges']


def test_a_new_draft_forgets_nothing_the_player_turned_down():
    import draft
    old = dict(character={}, build=dict(ignore=['Snipe'], rejected=['Brutality II'], style=['bow']), fight=dict(switches=[])); new = dict(character={}, build=dict(ignore=[], rejected=[], style=['bow', 'crit']), fight=dict(switches=[]))
    b = draft.merge(old, new)['build']; assert b['rejected'] == ['Brutality II'] and b['ignore'] == ['Snipe']


# ---------- what to farm ----------

def test_the_finds_of_a_coach_go_to_the_player(tmp_path, monkeypatch):
    """Nobody edits db/farm.json, the next update would take it away again. player/farm.json adds a tip, changes one or switches one off."""
    import farm
    for name in ('FILE', 'OWN', 'STATE'): monkeypatch.setattr(farm, name, str(tmp_path / f'{name}.json'))
    tip = lambda i, **more: dict(dict(id=i, items={}, a='Pick it up', b='It sells'), **more)
    core.write_json(farm.FILE, dict(tips=[tip('one'), tip('two')])); assert [t['id'] for t in farm.listed()] == ['one', 'two']
    core.write_json(farm.OWN, dict(tips=[dict(id='one', off=True), tip('two', a='Leave it'), tip('three'), dict(id='half'), 'no tip at all']))
    assert [(t['id'], t['a']) for t in farm.listed()] == [('two', 'Leave it'), ('three', 'Pick it up')]
    farm.refuse('head:farm:two'); farm.refuse('head:farm:two', -1); farm.refuse('head:farm:two', -1); assert farm.read(farm.STATE)['no'] == {'two': 0}, 'a click that was taken back does not count'


def test_core_and_coaching_regressions(tmp_path, monkeypatch):
    import draft, facts, totals, waystone
    # mutable list defaults are copied
    a = core.load_toml(str(tmp_path / 'none.toml'), core.PROFILE_SHAPE)
    a['build']['main_skills'].append('Spark')
    b = core.load_toml(str(tmp_path / 'none.toml'), core.PROFILE_SHAPE)
    assert b['build']['main_skills'] == []
    # 3-part tree versions
    monkeypatch.setenv('WRAECLASTR_POB', str(tmp_path))
    for v in ('1_0', '1_0_2', '1_0_10'):
        (tmp_path / 'TreeData' / v).mkdir(parents=True)
        (tmp_path / 'TreeData' / v / 'tree.json').write_text('{}')
    assert core.tree_version() == '1_0_10'
    # multi-node quest reward requires all nodes
    partial = dict(passives=dict(hashes=[7855]))
    assert any(r[1] == 'Halls of the Dead' for r in acts.missed(partial, 5))
    # negative flat and % reduced spirit / attributes
    assert totals.spirit(dict(equipment=[], jewels=[], passives=dict(hashes=[]), skills=[]), 'Witch')['total'] >= 0
    monkeypatch.setattr(totals, 'mod_lines', lambda *a, **k: ['+50 to Spirit', '-10 to Spirit', '20% reduced Spirit', '+20 to Strength', '-5 to Strength', '10% reduced Strength'])
    monkeypatch.setattr(totals.reference, 'classes', lambda: {'Witch': dict(str=10, dex=10, int=10)})
    assert totals.spirit(dict(equipment=[], jewels=[], passives=dict(hashes=[]), skills=[]), 'Witch')['total'] == 32
    assert totals.attributes(['+20 to Strength', '-5 to Strength', '10% reduced Strength'], 'Witch')['Strength'] == 23
    # facts.helps ignores *_over and tiny noise
    assert not facts.helps(dict(moved=dict(fire_over=[0, 10], life=[1000, 1002])))
    assert facts.helps(dict(moved=dict(life=[1000, 1020])))
    # waystone risk does not penalize un-amplified undercap
    maps = [dict(element=e, real=50 if e == 'Fire' else 75, shown=50 if e == 'Fire' else 75, cap=75, immune=False, short=25 if e == 'Fire' else 0) for e in ('Fire', 'Cold', 'Lightning', 'Chaos')]
    _, danger, *_ = waystone.read(['Monsters deal 10% of Physical Damage as Extra Cold'], maps)
    assert danger['Fire'] == 0
    # draft.merge keeps openers and existing summary
    old = dict(character={}, build=dict(summary='My build', openers=['Tempest Bell'], ignore=[], rejected=[]), fight=dict(switches=[]))
    new = dict(character={}, build=dict(summary='Auto', openers=[], ignore=[], rejected=[]), fight=dict(switches=[]))
    merged = draft.merge(old, new)['build']
    assert merged['openers'] == ['Tempest Bell'] and merged['summary'] == 'My build'
    # worth.custom overrides per and resistances
    import worth
    p = core.load_toml(str(tmp_path / 'none.toml'), core.PROFILE_SHAPE); p['worth']['fire resistance'] = 2.0
    monkeypatch.setattr(core, 'profile', lambda: p)
    _, _, extra = worth.score(dict(explicitMods=['+10% to Fire Resistance']), {'+#% to Fire Resistance': [0, 0.5]})
    assert extra == 20.0 and worth.comfort(dict(explicitMods=['+10% to Fire Resistance'])) == 20.0


def test_parallel_sheet_and_folder_locks(tmp_path, monkeypatch):
    """Two threads calling tree_art.sheet() on the same output name must not collide on a shared .tmp file."""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image
    import tree_art
    monkeypatch.setattr(tree_art, 'TO', str(tmp_path))
    pics = [Image.new('RGBA', (16, 16), (k * 20, 40, 80, 255)) for k in range(4)]
    with ThreadPoolExecutor(4) as pool:
        res = list(pool.map(lambda _: tree_art.sheet(pics, 16, 'icons.webp', 80), range(8)))
    assert all(r == dict(cell=16, cols=2) for r in res) and (tmp_path / 'icons.webp').exists()
    assert not list(tmp_path.glob('*.tmp'))
    # core.only_one with a custom folder isolates locks from core.AUTO
    lock_dir = tmp_path / 'locks'
    with core.only_one('shared', wait=5, folder=lock_dir):
        assert (lock_dir / 'shared.lock').exists()
        assert core.grab(str(lock_dir / 'shared.lock')) is None
    held = core.grab(str(lock_dir / 'shared.lock'))
    assert held is not None
    held.close()
