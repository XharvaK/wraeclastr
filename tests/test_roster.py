"""Several characters: a folder for each, switching, and a player folder from before that is put in order without losing anything."""
import os, time

import pytest

import core, gamelog, roster


@pytest.fixture
def player(tmp_path, monkeypatch):
    """A player folder of its own, in the process of the tests."""
    base = tmp_path / 'player'; base.mkdir()
    for name, path in dict(PLAYER='', AUTO='auto', SETTINGS='settings.toml', LEARNED='LEARNED.md', CHARACTERS='characters').items(): monkeypatch.setattr(core, name, str(base / path) if path else str(base))
    monkeypatch.setattr(core, '_hero', []); monkeypatch.setattr(core, '_kept', {})
    (base / 'settings.toml').write_text('# my own note\n[you]\nname = "Sam"\n', encoding='utf-8')
    return base


def profile(path, name, summary=''):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'[character]\nname = "{name}"\nclass = "Witch"\n[build]\nsummary = "{summary}"\n', encoding='utf-8')


def everything(base): return sorted(p.read_bytes() for p in base.rglob('*') if p.is_file() and p.suffix != '.lock' and p.name != 'settings.toml')


# ---------- names ----------

@pytest.mark.parametrize('name', ['Testor', 'Zoë_of_Ash', 'Ярослава', '龍の子', 'CON', 'com1', 'LPT\u00b9', 'nul', '_Dash_', '...', 'a' * 200])
def test_every_name_gets_a_folder_that_this_system_can_make(player, name):
    folder = roster.take(name)
    assert os.path.dirname(folder) == core.CHARACTERS
    profile(player / 'characters' / os.path.basename(folder) / 'build.toml', name)
    assert os.listdir(core.CHARACTERS) == [os.path.basename(folder)] and roster.everybody() == {name: folder} and core.character() == name


@pytest.mark.parametrize('a, b', [('Testor', 'TESTOR'), ('_Ash', 'Ash'), ('CON', 'con'), ('Zoe\u0308', 'Zoë')])
def test_two_names_never_share_a_folder(player, a, b):
    """Also not where the system sees no difference between them."""
    for name in (a, b): profile(player / 'characters' / os.path.basename(roster.folder_for(name)) / 'build.toml', name)
    there = roster.everybody()
    assert set(there) == {a, b} and len({f.casefold() for f in there.values()}) == 2
    assert roster.folder_for(a) == there[a] and roster.folder_for(b) == there[b]


# ---------- who is played ----------

def test_who_is_played(player):
    assert roster.current() is None and not core.ready() and core.not_ready().startswith('Nobody is chosen') is False
    profile(player / 'characters/Testor/build.toml', 'Testor')
    assert os.path.basename(roster.current()) == 'Testor', 'a single one needs no choice'
    profile(player / 'characters/Testus/build.toml', 'Testus')
    assert roster.current() is None and 'Testor, Testus' in core.not_ready(), 'of two, nobody guesses'
    roster.play('Testus'); assert os.path.basename(roster.current()) == 'Testus' and core.character() == 'Testus' and core.ready()
    assert '# my own note' in (player / 'settings.toml').read_text(encoding='utf-8')
    profile(player / 'characters/Testus/build.toml', 'Renamed'); assert os.path.basename(roster.current()) == 'Testus', 'a new name in the profile loses nobody'


def test_a_running_program_stays_with_its_character(player):
    for n in ('Testor', 'Testus'): profile(player / f'characters/{n}/build.toml', n)
    roster.play('Testor'); path = core.Mine('auto', 'x.json'); assert not roster.switched()
    text = (player / 'settings.toml').read_text(encoding='utf-8'); time.sleep(.05)
    (player / 'settings.toml').write_text(text.replace('"Testor"', '"Testus"'), encoding='utf-8')  # somebody else switches
    assert roster.switched() and core.character() == 'Testor' and 'Testor' in os.fspath(path)


def test_the_command(player, capsys, monkeypatch):
    import tree_art
    monkeypatch.setattr(tree_art, 'current', lambda: True)
    for n in ('Testor', 'Testus', 'Zoë'): profile(player / f'characters/{n}/build.toml', n)
    monkeypatch.setattr(core, 'utf8', lambda: None)
    assert roster.main([]) == 0 and 'Nobody is chosen yet' in capsys.readouterr().out
    assert roster.main(['zoë']) == 0 and core.character() == 'Zoë'
    core._hero.clear(); capsys.readouterr(); assert roster.main([]) == 0 and '* Zoë' in capsys.readouterr().out
    core._hero.clear(); assert roster.main(['Test']) == 1 and core.character() == 'Zoë', 'two fit, so nothing happens'
    core._hero.clear(); assert roster.main(['Testu', '--list']) == 0 and core.character() == 'Zoë', '"characters" only shows, whatever stands behind it'
    core._hero.clear(); assert roster.main(['Testu']) == 0 and core.character() == 'Testus'


# ---------- the game's log ----------

def test_the_log_counts_for_the_one_who_was_played(player, monkeypatch):
    t0 = time.time() - 4 * 3600; log = player / 'Client.txt'
    at = lambda h: time.strftime('%Y/%m/%d %H:%M:%S', time.localtime(t0 + h * 3600))
    area = lambda h, code, level: f'{at(h)} 1 2caa [DEBUG Client 100] Generating level {level} area "{code}" with seed 4\n'
    log.write_text(f'{at(0)} ***** LOG FILE OPENING *****\n' + area(.1, 'MapBloodwood', 80) + area(.5, 'MapRavine', 81) + area(1.5, 'G2_3', 24) + area(3, 'MapCrypt', 82), encoding='utf-8')
    monkeypatch.setattr(core, 'log_file', lambda: str(log)); gamelog.forget()
    codes = lambda: [v['code'] for v in (gamelog.session() or {}).get('stays', [])]
    for n in ('Testor', 'Testus'): profile(player / f'characters/{n}/build.toml', n)
    roster.play('Testor'); assert codes() == ['MapBloodwood', 'MapRavine', 'G2_3', 'MapCrypt'], 'never switched, so all of it counts'
    core.write_json(player / 'characters/Testor/auto/played.json', [[0, t0 + 3600], [t0 + 2 * 3600, None]]); core.write_json(player / 'characters/Testus/auto/played.json', [[t0 + 3600, t0 + 2 * 3600]])
    gamelog.forget(); assert codes() == ['MapBloodwood', 'MapRavine', 'MapCrypt']
    s = gamelog.session(); assert [v['code'] for v in s['mine']] == ['MapCrypt'], 'back after an hour is a new session'
    assert s['stays'][1]['end'] == t0 + 3600, 'the stay ends with the switch, not hours later'
    with open(log, 'a', encoding='utf-8') as f: f.write(area(3.9, 'MapRavine', 82))
    gamelog.update(); assert codes()[-2:] == ['MapCrypt', 'MapRavine'] and [e[1] for e in gamelog._state['events']].count('open') == 3, 'new lines bring no second switch'
    roster.play('Testus'); gamelog.forget(); assert codes() == ['G2_3']
    spans = [core.read_json(player / f'characters/{n}/auto/played.json', None) for n in ('Testor', 'Testus')]
    assert spans[0][-1][1] and spans[1][-1][1] is None and len(spans[1]) == 2
    gamelog.forget()


# ---------- a player folder from before ----------

def old_folder(base):
    """The shape of December 2026: one character in player/ itself, an earlier one in player/builds."""
    put = lambda path, text: ((base / path).parent.mkdir(parents=True, exist_ok=True), (base / path).write_text(text, encoding='utf-8'))
    profile(base / 'build.toml', 'Testor', 'the one of today'); profile(base / 'builds/Testor.toml', 'Testor', 'an older version'); profile(base / 'builds/Zoë.toml', 'Zoë', 'rests')
    for f in ('HANDOFF.md', 'plan.json', 'hunt.json', 'NOW.md', 'LEARNED.md', 'stash.json', 'Testor build code.txt', 'notes of my own.txt'): put(f, f'{f} of today')
    for f in ('Zoë_HANDOFF.md', 'Zoë_plan.json', 'Gone_HANDOFF.md', 'something.txt'): put(f'builds/{f}', f'{f} from before')
    put('imports/Testor_2026-12-20_2100.json', '{"character": {"name": "Testor"}}'); put('imports/Zoë_2026-12-01_2000.json', '{"character": {"name": "Zoë"}}'); put('imports/broken.json', '{')
    for f in ('last_import.json', 'deaths.json', 'stats.json', 'xp_log.json'): put(f'auto/{f}', f'{f} counted')
    for f in roster.SHARED: put(f'auto/{f}', f'{f} of the PC')
    put('auto/browser/x', 'of the window'); put('backups/2026-12-20_2100/HANDOFF.md', 'a copy')


def check(base, before):
    at = lambda p: (base / p).read_text(encoding='utf-8')
    assert everything(base) == before, 'every file is still there, with every letter in it'
    assert 'of today' in at('characters/Testor/build.toml') and at('characters/Testor/HANDOFF.md') == 'HANDOFF.md of today' and at('characters/Testor/build code.txt') == 'Testor build code.txt of today'
    assert at('characters/Testor/auto/deaths.json') == 'deaths.json counted' and (base / 'characters/Testor/imports/broken.json').exists() and (base / 'characters/Testor/imports/Testor_2026-12-20_2100.json').exists()
    assert 'rests' in at('characters/Zoë/build.toml') and at('characters/Zoë/HANDOFF.md') == 'Zoë_HANDOFF.md from before' and (base / 'characters/Zoë/imports/Zoë_2026-12-01_2000.json').exists()
    assert 'an older version' in next((base / 'characters/Testor/backups').glob('build *.toml')).read_text(encoding='utf-8') and at('characters/Gone/HANDOFF.md')
    assert at('LEARNED.md') and at('stash.json') and at('notes of my own.txt') and at('auto/window.json') and at('auto/browser/x') and at('backups/2026-12-20_2100/HANDOFF.md')
    assert not [f for f in ('build.toml', 'HANDOFF.md', 'plan.json', 'imports', 'builds', 'auto/deaths.json') if (base / f).exists()]
    core._kept.clear(); assert core.settings()['you']['playing'] == 'Testor' and core.settings()['you']['name'] == 'Sam' and '# my own note' in at('settings.toml')


def test_an_old_folder_is_put_in_order(player):
    old_folder(player); before = everything(player)
    assert core.ready() and core.character() == 'Testor'
    check(player, before); core._hero.clear(); assert core.character() == 'Testor' and set(roster.everybody()) == {'Testor', 'Zoë'}; check(player, before)


def test_it_goes_on_after_any_interruption(player, monkeypatch):
    """The PC goes off after the first file, then after two more, and so on."""
    old_folder(player); before = everything(player); real, steps, left = roster.move, 0, [0]

    def move(*a):
        if not left[0]: raise KeyboardInterrupt
        left[0] -= 1; return real(*a)
    monkeypatch.setattr(roster, 'move', move)
    while True:
        left[0] = 1; steps += 1; core._hero.clear()
        try: roster.current(); break
        except KeyboardInterrupt: assert everything(player) == before
    assert steps > 15; check(player, before)


def test_nothing_is_written_over(player):
    """An old page that still runs writes a file in the old place again. Both versions stay."""
    old_folder(player); roster.current(); (player / 'plan.json').write_text('written late', encoding='utf-8'); profile(player / 'build.toml', 'Testor', 'late')
    before = everything(player); roster.current(); assert everything(player) == before and not (player / 'plan.json').exists()
    assert (player / 'characters/Testor/plan.json').read_text(encoding='utf-8') == 'plan.json of today'


def test_a_typo_in_an_old_profile_moves_nothing(player):
    old_folder(player); (player / 'build.toml').write_text('[character\n', encoding='utf-8'); before = everything(player)
    with pytest.raises(core.Broken, match='build.toml'): roster.current()
    assert everything(player) == before and (player / 'HANDOFF.md').exists()
