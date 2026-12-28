"""Patch day, offline: how a patch is noticed, what made-up notes mean for made-up characters, the new Path of Building, and one brief, never two."""
import copy, hashlib, json, os, threading, time, types, zipfile

import pytest

import character, core, fetch_pob, finder, gamelog, loot_filter, now, patch, update

NOTES = '''Patch Notes
1.0.2 Hotfix
1.0.2 Hotfix
Fixed a crash.
Patch Notes
Posted by Somebody#0000
2 hours ago
12 comments
1.0.2 Patch Notes
1.0.2 Patch Notes
New Items
New Amulet: Enriched Crimson Amulet.
Skill Changes
Frost Bomb now deals 10% less damage.
The skill that sparks things and Spark of Doom are not meant here.
Ascendancy Changes
Improved various mods found on Prospero's Coin. These changes will not affect existing items:
NAME now grants 60% (from 40%).
Oracle
Something about visions.
Atlas Passive Tree Changes
NAME has a new icon.
Bug Fixes
Fixed a bug with maps.
Posted by Somebody#0000
yesterday
1.0.1 Patch Notes
Old things.
'''


LATER = time.strftime('%Y/%m/%d', time.localtime(time.time() + 86400))  # a release from after the patch, which is always today in here. A fixed date ran out on Dec 28, 2026

@pytest.fixture
def pc(tmp_path, monkeypatch, data):
    """A PC of its own: a player folder with two characters, Steam, the log of the game and a Path of Building from December 20."""
    import characters
    base, pob, made = tmp_path / 'player', tmp_path / 'pob', tmp_path / 'data'
    for p in (base, pob, made, tmp_path / 'steam/steamapps'): p.mkdir(parents=True)
    for name, path in dict(PLAYER='', AUTO='auto', SETTINGS='settings.toml', LEARNED='LEARNED.md', CHARACTERS='characters').items(): monkeypatch.setattr(core, name, str(base / path) if path else str(base))
    monkeypatch.setattr(core, '_hero', []); monkeypatch.setattr(core, '_kept', {})
    for name in ('FILE', 'NOTES', 'BEFORE', 'TYPES'): monkeypatch.setattr(patch, name, str(made / os.path.basename(getattr(patch, name))))
    monkeypatch.setattr(now, 'PATCH', patch.FILE); monkeypatch.setattr(finder, 'MINE', str(made / 'PathOfBuilding'))
    log = tmp_path / 'Client.txt'; log.write_text('', encoding='utf-8')
    monkeypatch.setenv('WRAECLASTR_STEAM', str(tmp_path / 'steam')); monkeypatch.setenv('WRAECLASTR_POB', str(pob)); monkeypatch.setenv('POE2_LOG', str(log))
    (base / 'settings.toml').write_text('[you]\nname = "Sam"\nplaying = "Testa"\n[pob]\nsync = "manual"\n[display]\nmode = "none"\n', encoding='utf-8')
    for who, cls in ((copy.deepcopy(characters.made('sorceress')), 'Sorceress'), (copy.deepcopy(characters.made('warrior')), 'Warrior')):
        name = who['character']['name']; folder = base / 'characters' / name; (folder / 'auto').mkdir(parents=True)
        (folder / 'build.toml').write_text(f'[character]\nname = "{name}"\nclass = "{cls}"\n', encoding='utf-8')
        (folder / 'auto/last_import.json').write_text(json.dumps(who), encoding='utf-8')
    it = types.SimpleNamespace(base=base, made=made, tmp=tmp_path, asked=[], numbers={})

    def steam(build, at=None): (tmp_path / f'steam/steamapps/appmanifest_{core.STEAM_ID}.acf').write_text(f'"AppState"\n{{\n\t"LastUpdated"\t\t"{int(at or time.time())}"\n\t"buildid"\t\t"{build}"\n}}\n')
    def wrote(at=None):
        with open(log, 'a', encoding='utf-8') as f: f.write(time.strftime('%Y/%m/%d %H:%M:%S', time.localtime(at or time.time())) + ' 1 a [INFO Client 1] There has been a patch that you need to update to. Please restart Path of Exile.\n')
    def built(version, day, says='* Better trees'):
        (pob / 'manifest.xml').write_text(f'<PoBVersion>\n<Version branch="master" number="{version}" platform="win32"/>'); (pob / 'changelog.txt').write_text(f'VERSION[{version}][{day}]\n\n{says}\n\nVERSION[0.1.0][2024/12/01]\n* 1.0.2 is old\n')
    def newest():
        it.asked.append(1); return dict(version=it.out, day=LATER.replace('/', '-'), name='pob-portable.zip', url=it.url, size=it.size, digest='')
    it.steam, it.wrote, it.built, it.out, it.url, it.size = steam, wrote, built, '0.27.0', '', 0
    built('0.27.0', '2026/12/20')
    monkeypatch.setattr(fetch_pob, 'newest', newest); monkeypatch.setattr(update, 'stale', lambda: []); monkeypatch.setattr(update, 'run', lambda *a, **k: ['database'])
    monkeypatch.setattr(patch, 'numbers', lambda source, *_: dict(it.numbers.get(character.load(source)['name'], dict(damage=100, survival=1000, life=500, es=0, spirit=0, attributes=dict(Strength=3)))))
    gamelog.forget(); yield it; gamelog.forget()


@pytest.fixture
def notes():
    """The made-up notes. The warrior's first notable stands in a list about a unique, and again as something of the Atlas."""
    import characters
    c = copy.deepcopy(characters.made('warrior'))['character']; import reference
    name = next(n for h, n, _ in character.passives(c, 'Warrior') if reference.nodes()[h]['notable'])
    return types.SimpleNamespace(text=NOTES.replace('NAME', name), name=name)


def read(it, text, **how):
    """The notes come in, and what the coach sees then."""
    return '\n'.join(patch.take_notes(text, **how) + patch.report(patch.book()))


def begin(it, build='100'):
    if build: it.steam(build)
    patch.notice()


# ---------- noticing ----------

def test_a_new_build_is_a_patch_and_the_same_one_is_not(pc):
    begin(pc); assert 'open' not in patch.notice() and patch.standing() == ''
    pc.steam('101'); said = patch.standing(patch.notice()); assert 'THE GAME WAS UPDATED' in said and patch.URL in said and '--notes' in said
    at = patch.book()['open']['at']; patch.notice(); assert patch.book()['open']['at'] == at, 'the second look finds nothing new'


def test_the_first_look_has_nothing_to_compare_with(pc):
    pc.wrote(time.time() - 500); begin(pc); assert 'open' not in patch.book() and 'which patch the game has' in patch.at_start(False)


def test_without_steam_the_log_tells(pc):
    begin(pc, ''); assert 'open' not in patch.notice()
    pc.wrote(time.time() + 1); said = patch.standing(patch.notice()); assert 'asks for a restart' in said and patch.book()['open']['by'] == 'log'
    print(patch.small()); assert 'open' not in patch.notice(), 'the same line in the log is no second patch'


def test_the_log_and_steam_tell_of_one_patch(pc, notes):
    begin(pc); pc.wrote(time.time() + 1); patch.notice(); read(pc, notes.text)
    pc.steam('101'); assert not patch.notice()['open'].get('again'), 'the files of the patch that the log announced'
    patch.tell(['short']); assert 'open' not in patch.notice()


def test_the_files_come_after_the_brief(pc, notes):
    begin(pc); pc.wrote(time.time() + 1); patch.notice(); read(pc, notes.text); patch.tell(['short'])
    pc.steam('101'); assert 'open' not in patch.notice()
    pc.steam('102'); assert 'open' in patch.notice(), 'the one after that is another update'


def test_another_update_while_the_first_one_waits(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); pc.steam('102'); assert 'once more' in patch.standing(patch.notice())


def test_nobody_hears_of_it_in_a_fight(pc):
    begin(pc); pc.steam('101'); here = lambda town: dict(here=dict(town=town))
    assert patch.ring(here(False), True) == '' and 'UPDATED' in patch.ring(here(True), True) and patch.ring(here(True), True) == '', 'once, in town'


def test_without_the_game_there_is_no_fight(pc): begin(pc); pc.steam('101'); assert patch.ring(dict(here=dict(town=False)), False)


# ---------- the notes ----------

@pytest.mark.parametrize('line, name', [('1.0.1 Patch Notes', '1.0.1'), ('1.0.0c Hotfix 5', '1.0.0c Hotfix 5'), ('## 1.0.1 Hotfix', '1.0.1 Hotfix'), ('**1.0.2b**', '1.0.2b'), ('Content Update 1.1.0 \u2014 The Long Winter', '1.1.0'), ('Path of Exile 2: 1.2.0 Patch Notes', '1.2.0'),
                                        ('1.0.1 fixed a lot of things for us', None), ('Fixed in 1.0.1', None), ('10% increased Damage (from 8%)', None), ('1.5 seconds', None)])
def test_headlines(line, name): assert (patch.title(line) or [0, None])[1] == name


def test_newer_headlines_come_after_older_ones():
    order = ['1.0.0', '1.0.0c', '1.0.0c Hotfix', '1.0.0c Hotfix 2', '1.0.1', '1.0.1 Hotfix', '1.0.10', '1.1.0']
    assert sorted(reversed(order), key=patch.key) == order


def test_one_hit_and_one_without(pc, notes):
    begin(pc); pc.steam('101'); said = read(pc, notes.text); testa, testus = said.split('\nTesta,')[1].split('\nTestus,')
    assert 'Kept: 1.0.2 Hotfix, 1.0.2' in said and 'Old things' not in open(patch.book()['open']['notes'], encoding='utf-8').read()
    assert 'skill Frost Bomb: Frost Bomb now deals 10% less damage' in testa and 'Spark of Doom' not in testa.split('Looks alike')[0]
    assert 'NOTHING in the notes' in testus, 'said plainly'


def test_names_that_look_alike(pc, notes):
    begin(pc); pc.steam('101'); alike = read(pc, notes.text).split('\nTestus,')[1].split('Looks alike')[1]
    assert notes.name in alike and "Prospero's Coin" in alike and 'about the Atlas' in alike and 'Enriched Crimson Amulet is new' in alike


def test_a_longer_name_is_another_thing(data):
    said = patch.compare(['Detonate Dead now explodes twice.', 'Detonate now explodes twice.', 'Mines detonate.'], [('skill', 'Detonate')])
    assert [(h['line'], bool(h['not_yours'])) for h in said] == [(0, True), (1, False)]


def test_a_support_of_one_word_has_to_be_called_one(data):
    said = patch.compare(['Rage now builds faster.', 'Rage Support now costs more.', 'Brutality II Support is stronger.'], [('support', 'Rage'), ('support', 'Brutality')])
    assert [h['line'] for h in said] == [1, 2]


def test_goals_and_the_own_ascendancy(data):
    mine = patch.things(dict(name='X', level=70, **{'class': 'Warrior1'}), dict(goals=['Beat the King in the Mists', 'Cap Fire Resistance'], next_passives=[dict(target='Stone Skin')]))
    assert ('goal', 'King in the Mists') in mine and ('planned passive', 'Stone Skin') in mine and not any('Resistance' in n for _, n in mine)
    asc = next(n for k, n in mine if k == 'ascendancy')
    said = patch.compare(['Ascendancy Changes', asc, 'It got stronger.', 'Oracle', 'Something else.', 'Endgame Changes', 'The King in the Mists drops more.'], mine)
    assert {h['line'] for h in said if not h['not_yours']} == {2, 6}


def test_what_a_worn_item_brings_counts(data):
    lines = ["Improved various mods found on Prospero's Coin:", 'Stone Skin now grants more.', 'Bug Fixes', 'Nothing.']
    said = patch.compare(lines, [('unique', "Prospero's Coin"), ('passive', 'Stone Skin')])
    assert not any(h['not_yours'] for h in said) and next(h for h in said if h['kind'] == 'unique')['list'] == ['Stone Skin now grants more.']


@pytest.mark.parametrize('text', ['', '<html></html>', 'Sign In\nCreate Account\nLoading', '1.0.2 Patch Notes'])
def test_notes_that_could_not_be_read(pc, text):
    begin(pc); pc.steam('101'); patch.notice()
    with pytest.raises(SystemExit) as e: patch.take_notes(text)
    assert 'nothing was saved' in str(e.value) and '--unread' in str(e.value) and not os.path.exists(patch.NOTES)
    with pytest.raises(SystemExit, match='Nobody read the notes'): patch.tell(['made up'])
    patch.main(['--unread']); said = patch.at_start(False); assert 'say nothing until it works' in said and 'THE GAME WAS UPDATED' in said


def test_the_day_is_needed_once(pc):
    begin(pc)
    with pytest.raises(SystemExit, match='--day'): patch.take_notes('1.0.2 Patch Notes\nA line.')
    said = '\n'.join(patch.take_notes('1.0.2 Patch Notes\nA line.', '2026-12-10')); assert 'first look' in said and 'OLDER' not in said and patch.at_start(False) == ''


# ---------- one brief, never two ----------

def test_the_brief_comes_once(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); patch.tell(['Frost Bomb hits 10% softer', 'Testus: nothing'])
    with pytest.raises(SystemExit, match='nothing to tell'): patch.tell(['again'])
    with pytest.raises(SystemExit, match='No second one'): patch.take_notes(notes.text)
    assert 'brief' not in patch.at_start(False)
    card = now.board({}, []); assert card['title'] == 'Patch 1.0.2' and card['lines'][1] == 'Testus: nothing' and now.board(dict(focus=dict(title='Steps', lines=['one'])), [])['title'] == 'Steps', 'what the coach shows goes first'
    d = patch.book(); d['card']['at'] -= 4 * 3600; patch.keep(d); assert now.board({}, []) is None


def test_a_later_hotfix_is_told_alone(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); patch.tell(['x']); pc.steam('102')
    said = read(pc, '1.0.2 Hotfix 2\nSpark no longer crashes.\n' + notes.text); assert 'Kept: 1.0.2 Hotfix 2 (' in said and 'skill Spark' in said and 'Frost Bomb' not in said
    assert 'Hotfix 2' in patch.tell(['y'])


def test_an_update_without_notes(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); patch.tell(['x']); pc.steam('102'); patch.notice()
    with pytest.raises(SystemExit, match='--small'): patch.take_notes(notes.text)
    patch.small(); assert 'open' not in patch.notice()


def test_the_page_takes_short_lines(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text)
    for lines in ([], ['x'] * 8, ['x' * 91]):
        with pytest.raises(SystemExit): patch.tell(lines)
    assert 'open' in patch.book()


# ---------- Path of Building ----------

def test_older_than_the_patch_and_then_caught_up(pc, notes):
    begin(pc); pc.steam('101'); assert 'DATA IS OLDER' in read(pc, notes.text) and patch.book()['behind']['before'].keys() == {'Testa', 'Testus'}
    patch.tell(['x']); assert 'DATA IS OLDER' in patch.at_start(False) and 'DATA IS OLDER' in patch.at_start(False), 'one line, as long as it is true'
    pc.built('0.28.0', LATER, '* Update the passive tree to 1.0.2'); pc.numbers['Testa'] = dict(damage=90, survival=1000, life=500, es=0, spirit=0, attributes=dict(Strength=-2))
    said = patch.at_start(False); assert 'fits the game again' in said and '1.0.2' in said and 'OLDER' not in said
    said = patch.at_start(False); assert 'SECOND, SHORTER BRIEF' in said and 'Testa: damage -10%, Strength above its need -2, was 3' in said and 'Testus' not in said
    patch.tell(['Testa hits 10% softer']); assert patch.at_start(False) == '' and not os.path.exists(patch.BEFORE)


def test_no_second_brief_when_nothing_moved(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); patch.tell(['x']); pc.built('0.28.0', LATER); pc.numbers['Testa'] = dict(damage=101, survival=1010, life=500, es=0, spirit=0, attributes=dict(Strength=3))
    said = patch.at_start(False); assert 'nothing about the characters moved' in said and 'does not name the patch' in said and patch.at_start(False) == ''


def test_a_release_of_the_same_day_has_to_name_the_patch(pc):
    pc.built('0.28.0', '2026/12/23'); assert patch.older('1.0.2', '2026-12-23')
    pc.built('0.28.0', '2026/12/23', '* Data of 1.0.2'); assert not patch.older('1.0.2', '2026-12-23')


def packed(it, version):
    """A release as the makers pack it."""
    path = it.tmp / 'release.zip'
    with zipfile.ZipFile(path, 'w') as z:
        for name, text in {'Launch.lua': version, 'manifest.xml': f'<PoBVersion>\n<Version number="{version}"/>', 'changelog.txt': f'VERSION[{version}][{LATER}]\n* Data of 1.0.2\n', 'TreeData/1_0/tree.json': '{}', 'Data/ModRunes.lua': '', 'Settings.xml': 'theirs'}.items(): z.writestr('PathOfBuilding/' + name, text)
    it.out, it.url, it.size = version, path.as_uri(), path.stat().st_size


def ours(it, monkeypatch, answer):
    """The copy that setup fetched, with a login in it."""
    home = it.made / 'PathOfBuilding'; (home / 'TreeData/1_0').mkdir(parents=True); (home / 'TreeData/1_0/tree.json').write_text('{}'); (home / 'Builds').mkdir(); (home / 'Builds/mine.xml').write_text('mine')
    for name, text in {'Launch.lua': 'old', 'Settings.xml': 'my login', 'manifest.xml': '<Version number="0.27.0"/>', 'changelog.txt': 'VERSION[0.27.0][2026/12/20]\n'}.items(): (home / name).write_text(text)
    monkeypatch.setenv('WRAECLASTR_POB', str(home)); s = {k: dict(v) for k, v in core.settings().items()}; s['pob']['update'] = answer; core.save_settings(s)
    return home


def test_the_copy_of_the_player_is_never_touched(pc, notes):
    begin(pc); pc.steam('101'); read(pc, notes.text); packed(pc, '0.28.0')
    said = patch.at_start(False); assert 'you never touch it' in said and core.pob_version() == '0.27.0' and not os.path.exists(finder.MINE)
    assert 'is out' not in patch.at_start(False) and len(pc.asked) == 1, 'GitHub is not asked at every start'


@pytest.mark.parametrize('answer, playing, words', [('', False, 'Ask the player once'), ('no', False, 'does not want'), ('yes', True, 'waits until the player is done')])
def test_when_our_copy_stays_as_it_is(pc, notes, monkeypatch, answer, playing, words):
    begin(pc); pc.steam('101'); home = ours(pc, monkeypatch, answer); read(pc, notes.text); packed(pc, '0.28.0')
    assert words in patch.at_start(playing) and (home / 'Launch.lua').read_text() == 'old'


def test_our_copy_is_brought_up_to_date(pc, notes, monkeypatch):
    import hidden
    begin(pc); pc.steam('101'); home = ours(pc, monkeypatch, 'yes'); read(pc, notes.text); patch.tell(['x']); packed(pc, '0.28.0'); monkeypatch.setattr(hidden, 'foreign', lambda ours=0: False)
    said = patch.at_start(False); assert '0.28.0 now' in said and 'fits the game again' in said
    assert (home / 'Launch.lua').read_text() == '0.28.0' and (home / 'Settings.xml').read_text() == 'my login' and (home / 'Builds/mine.xml').read_text() == 'mine'
    assert sorted(p.name for p in pc.made.iterdir() if p.name.startswith(('PathOfBuilding', 'pob'))) == ['PathOfBuilding'] and not hidden.paused(), 'nothing is left lying around'


def test_a_missing_login_says_what_to_do(pc, monkeypatch):
    import contextlib, hidden, sync
    monkeypatch.setattr(sync, 'automatic', lambda: True); monkeypatch.setattr(sync, 'status', lambda: dict(state='off', note='', beat=0))
    monkeypatch.setattr(hidden, 'borrowed', lambda: contextlib.nullcontext(lambda: '')); monkeypatch.setattr(sync, 'import_of', lambda name: 'login')
    assert 'coach.py login' in next(what for good, what in patch.check() if 'fresh import' in what)


def test_setup_asks_once(pc, monkeypatch):
    """Only for the copy that setup fetched, and only until there is an answer."""
    import setup
    home = ours(pc, monkeypatch, ''); s = {k: dict(v) for k, v in core.settings().items()}; asked = []; monkeypatch.setattr(finder, 'good_pob', lambda folder: '')
    monkeypatch.setattr(setup, 'yes', lambda key, question, default=True: asked.append(key) or True); monkeypatch.setattr(setup, 'say', lambda *_: None)
    for folder in (pc.tmp / 'pob', home, home): monkeypatch.setattr(setup, 'answers', dict(pob_folder=str(folder))); setup.pob(s)
    assert asked == ['pob_update'] and s['pob']['update'] == 'yes' and 'update = "yes"' in core.toml_text(core.SETTINGS_SHAPE, s, 'x')


def test_a_player_who_has_it_open_keeps_it(pc, notes, monkeypatch):
    import hidden
    begin(pc); pc.steam('101'); home = ours(pc, monkeypatch, 'yes'); read(pc, notes.text); packed(pc, '0.28.0'); monkeypatch.setattr(hidden, 'foreign', lambda ours=0: True)
    monkeypatch.setattr(hidden, 'aside', lambda patience=40, was=hidden.aside: was(.1))
    assert 'is open already' in patch.at_start(False) and (home / 'Launch.lua').read_text() == 'old' and not hidden.paused()


@pytest.mark.parametrize('stopped', ['before', 'after'])
def test_a_stop_in_the_middle_loses_nothing(pc, monkeypatch, stopped):
    """The PC goes off between two steps of the exchange."""
    home = ours(pc, monkeypatch, 'yes'); os.rename(home, str(home) + '.old')
    if stopped == 'after': home.mkdir(); (home / 'Launch.lua').write_text('new'); (home / 'Settings.xml').write_text('theirs')
    fetch_pob.mend(); assert (home / 'Settings.xml').read_text() == 'my login' and (home / 'Builds/mine.xml').exists() and (home / 'Launch.lua').read_text() == ('old' if stopped == 'before' else 'new') and not os.path.exists(str(home) + '.old')


def test_a_damaged_download_changes_nothing(pc, monkeypatch):
    home = ours(pc, monkeypatch, 'yes'); packed(pc, '0.28.0')
    with pytest.raises(fetch_pob.Later, match='damaged'): fetch_pob.download(dict(fetch_pob.newest(), digest='sha256:' + hashlib.sha256(b'x').hexdigest()), lambda *_: None)
    assert (home / 'Launch.lua').read_text() == 'old'


def test_the_newest_tree_counts_and_none_from_before(tmp_path, monkeypatch):
    monkeypatch.setenv('WRAECLASTR_POB', str(tmp_path)); assert core.tree_version() == '1_0'
    for x in ('0_5', '1_0', '1_2', '1_10', 'legion'): (tmp_path / 'TreeData' / x).mkdir(parents=True); (tmp_path / 'TreeData' / x / 'tree.json').write_text('{}')
    (tmp_path / 'TreeData/2_0').mkdir(); assert core.tree_version() == '1_10', 'an empty folder is no tree'


# ---------- everything up to date ----------

def test_the_whole_routine(pc, notes, monkeypatch, capsys):
    begin(pc); pc.steam('101'); read(pc, notes.text); (pc.base / 'characters/Testa/imports').mkdir(); monkeypatch.setattr(patch, 'check', lambda: [(True, 'all of it')])
    patch.bring_up_to_date(); said = capsys.readouterr().out
    for words in ('1. A copy', '0.27.0 is the newest', '3. Database', '4. Wiki', 'good: all of it', 'DATA IS OLDER', 'Next: the brief'): assert words in said, words
    copy = next((pc.base / 'backups').iterdir()); assert copy.name.endswith('before 1.0.2') and (copy / 'characters/Testa/build.toml').exists() and not (copy / 'characters/Testa/imports').exists() and not (copy / 'characters/Testa/auto').exists()
    patch.bring_up_to_date(); assert len(list((pc.base / 'backups').iterdir())) == 1


def test_the_check_compares_the_filter_with_the_market(pc, monkeypatch, data):
    import engine, hunt
    begin(pc); types_ = ['Crimson Amulet', 'Iron Ring', 'Bone Wand']; asked = []
    monkeypatch.setattr(core, 'market_on', lambda: True); monkeypatch.setattr(hunt, 'call', lambda method, path, body=None: asked.append(path) or dict(result=[dict(entries=[dict(type=t) for t in types_])]))
    monkeypatch.setattr(hunt, 'search', lambda body: asked.append(body['query']['type']) or dict(total=7)); monkeypatch.setattr(loot_filter, 'get', lambda say=print: None); monkeypatch.setattr(engine, 'run', lambda *a, **k: dict(strange=[]))
    path = pc.tmp / 'mine.filter'; path.write_text('Show\n\tBaseType == "Crimson Amulet" "Iron Ring"\nHide\n\tBaseType "Wand"\n'); monkeypatch.setattr(loot_filter, 'target', lambda: str(path)); before = path.read_text()
    assert 'good: The loot filter has no name' in '\n'.join(patch.checked()) and len(asked) == 2, 'one list and one search'
    types_[:] = ['Crimson Amulet', 'Bone Wand', 'Ash Wand', 'Blood Ring']; said = '\n'.join(patch.checked())
    assert 'not on the market any more: Iron Ring.' in said and 'does not know them: Blood Ring.' in said and 'only after the player said yes' in said and path.read_text() == before


def test_the_page_lets_go_while_the_folder_changes(tmp_path, monkeypatch):
    """The hidden Path of Building of another program ends, and nobody starts one until the exchange is over."""
    import hidden
    monkeypatch.setenv('WRAECLASTR_POB', str(tmp_path)); monkeypatch.setattr(hidden, 'foreign', lambda ours=0: False)
    held = [core.grab(hidden.lock_file())]

    def page():
        while not hidden.paused(): time.sleep(.05)
        held[0].close()
    t = threading.Thread(target=page); t.start()
    with hidden.aside(10) as why: assert why == '' and hidden.others(), 'to everybody else the folder is taken'
    t.join(); assert not hidden.others() and not hidden.paused()


def test_patch_regressions(pc, notes, monkeypatch):
    begin(pc); pc.steam('101'); read(pc, notes.text); patch.tell(['done'])
    pc.steam('102'); patch.notice()  # open exists without notes; report() must fall back to game notes
    assert '1.0.2' in '\n'.join(patch.report(patch.book()))
    # caught_up keeps behind when every character recount fails
    d = patch.book(); d['behind'] = dict(label='1.0.3', day='2026-12-27', pob='0.27.0', before={'Testa': dict(file='missing.json', damage=100, survival=100, life=100, es=0, spirit=0, attributes={})})
    patch.keep(d)
    monkeypatch.setattr(patch, 'numbers', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom')))
    out = patch.caught_up(d)
    assert any('keeping the old baseline' in x for x in out) and 'behind' in d
    # check() never auto-downloads NeverSink's filter
    import engine, hunt
    called = []
    monkeypatch.setattr(loot_filter, 'get', lambda *a, **k: called.append(1))
    monkeypatch.setattr(core, 'market_on', lambda: True)
    monkeypatch.setattr(hunt, 'call', lambda *a, **k: dict(result=[dict(entries=[dict(type='Iron Ring')])]))
    monkeypatch.setattr(hunt, 'search', lambda *a, **k: dict(total=1))
    monkeypatch.setattr(engine, 'run', lambda *a, **k: dict(strange=[]))
    fp = pc.tmp / 'f.filter'; fp.write_text('Show\n\tBaseType == "Iron Ring"\n')
    monkeypatch.setattr(loot_filter, 'target', lambda: str(fp))
    patch.check()
    assert not called
