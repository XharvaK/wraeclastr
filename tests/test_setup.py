"""Setup from the first question to the last, for two characters after each other, and once with somebody who types."""
import json, os, shutil, subprocess, sys

import pytest

import play
from conftest import ROOT


@pytest.fixture(scope='module')
def place(data, tmp_path_factory):
    base = tmp_path_factory.mktemp('setup')
    env = dict(os.environ, WRAECLASTR_PLAYER=str(base / 'player'), PYTHONUTF8='1')

    def run(kind, *parts, typed=None, **more):
        said = play.answers(kind, str(base), **more)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), '--go-on', *parts, *([] if typed is not None else ['--answers', said])], input=typed, capture_output=True, text=True, encoding='utf-8', env=env, timeout=300)
        return r.returncode, r.stdout + r.stderr
    return base / 'player', run


def test_two_characters_one_after_the_other(place):
    import core
    folder, run = place; one, two = folder / 'characters' / 'Testus', folder / 'characters' / 'Testor'; playing = lambda: core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you']['playing']
    code, said = run('warrior'); assert code == 0, said
    s = core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE); p = core.load_toml(str(one / 'build.toml'), core.PROFILE_SHAPE)
    assert s['you'] == dict(name='Sam', coach='codex', input='gamepad', time_zone='Europe/Paris', playing='Testus') and not s['market']['on'] and not s['display']['phone']
    assert p['character']['name'] == 'Testus' and p['character']['ascendancy'] == 'Titan' and p['build']['style'][0] == 'melee'
    hand = (one / 'HANDOFF.md').read_text(encoding='utf-8'); assert 'Testus' in hand and 'Sam' in hand and '{' not in hand
    (one / 'HANDOFF.md').write_text(hand + '\nWe go for maces.\n', encoding='utf-8')
    assert sorted(p.name for p in folder.iterdir()) == ['LEARNED.md', 'auto', 'characters', 'settings.toml'], 'in player/ itself stands only what belongs to the person'

    code, said = run('witch', 'character'); assert code == 0, said
    p = core.load_toml(str(two / 'build.toml'), core.PROFILE_SHAPE); assert p['character']['name'] == 'Testor' and p['build']['style'][0] == 'minion' and playing() == 'Testor' and 'play "Name"' in said
    assert 'maces' not in (two / 'HANDOFF.md').read_text(encoding='utf-8') and 'Testor' in (two / 'NOW.md').read_text(encoding='utf-8')
    assert 'maces' in (one / 'HANDOFF.md').read_text(encoding='utf-8') and 'Testus' in (one / 'NOW.md').read_text(encoding='utf-8') and len(list((one / 'imports').iterdir())) == 1, 'nothing of the first one was touched'

    code, said = run('warrior', 'character'); assert code == 0 and 'I know this character from before' in said and playing() == 'Testus', said
    assert 'maces' in (one / 'HANDOFF.md').read_text(encoding='utf-8') and not list(folder.rglob('backups'))


def test_the_wrong_character_is_not_taken(place):
    """The player asks for one character, the last import is another one. Nothing may change."""
    folder, run = place; everything = lambda: {p: p.read_bytes() for p in folder.rglob('*.toml')}; before = everything()
    code, said = run('witch', 'character', character='Somebody Else')
    assert code == 1 and everything() == before, said


def test_somebody_who_types(place):
    import core
    folder, run = place; before = core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you']['playing']
    code, said = run('witch', 'you', typed='Mia\n9\n1\n1\ny\n')
    assert code == 0, said
    assert 'a number from 1 to' in said and core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you'] == dict(name='Mia', coach='claude-code', input='keyboard', time_zone='', playing=before)


LIST = [dict(id='a', name='Testus', realm='poe2', **{'class': 'Titan'}, league='Test League', level=82, experience=1), dict(id='b', name='Testor', realm='poe2', **{'class': 'Witch3'}, league='Test League', level=36, experience=1),
        dict(id='c', name='Alt', realm='poe2', **{'class': 'Monk'}, league='Standard', level=3, experience=1)]


@pytest.fixture
def asked(data, tmp_path, monkeypatch):
    """Setup's question about the character, with somebody who types and a Path of Building that answers with the list."""
    import characters, core, login, setup
    path = tmp_path / 'answer.json'; path.write_text(json.dumps(characters.made('warrior')), encoding='utf-8')
    monkeypatch.setattr(core, 'answers', lambda: str(path)); monkeypatch.setattr(core, 'character', lambda: '')
    fetched = []; monkeypatch.setattr(login, 'characters', lambda *_: fetched.append(1) or path.write_text(json.dumps(dict(characters=LIST)), encoding='utf-8') and '')

    def go(*typed):
        said = iter(typed); monkeypatch.setattr('builtins.input', lambda *_: next(said))
        return setup.who({}, lambda: ''), len(fetched)
    return go


def test_the_last_import_is_only_taken_after_a_yes(asked): assert asked('y') == ('Testus', 0)


def test_one_of_several_characters(asked, capsys):
    assert asked('n', '2') == ('Testor', 1), 'the highest level comes first'
    text = capsys.readouterr().out
    assert 'level 82' in text and 'level 36 Witch, Test League' in text and 'Standard' in text


def test_the_quick_way_asks_only_what_nobody_can_guess(data, tmp_path):
    """The answers are "strict": a question that is not in the list below would end setup. It says yes to the phone and no to the downloads."""
    import core
    said = play.answers('sorceress', str(tmp_path)); all_ = json.loads((tmp_path / 'said.json').read_text(encoding='utf-8'))
    keep = ('strict', 'name', 'coach', 'input', 'pob_folder', 'pob_answers', 'log', 'filters', 'character', 'profile_fits', 'look')
    (tmp_path / 'said.json').write_text(json.dumps({**{k: all_[k] for k in keep if k in all_}, 'quick': True, 'display': 'phone', 'phone': True, 'loot_filter': False, 'wiki': False}), encoding='utf-8')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), '--go-on', '--answers', said], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(tmp_path / 'player'), PYTHONUTF8='1'), timeout=240)
    out = r.stdout + r.stderr; assert r.returncode == 0, out
    steps = [out.index(f'Step {n} of 4: ') for n in (1, 2, 3, 4)]; assert steps == sorted(steps) and '---' not in out and out.index('All set, Sam') > steps[-1], out
    s = core.load_toml(str(tmp_path / 'player' / 'settings.toml'), core.SETTINGS_SHAPE)
    assert s['display']['phone'] and not s['market']['on'], 'what is outside the rules of GGG is never switched on by itself'


def test_somebody_new_is_asked_how_first(data, tmp_path):
    """Enter takes the quick way, and then the first of the four steps begins."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), '--go-on'], input='\n', capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(tmp_path / 'player'), PYTHONUTF8='1'), timeout=60)
    out = r.stdout; assert out.index('The quick way') < out.index('Step 1 of 4: You') < out.index('What should the coach call you?') and '(now)' not in out, out + r.stderr


@pytest.mark.skipif(os.name != 'nt', reason='files of Windows')
def test_a_double_click_never_ends_in_an_error_of_windows(tmp_path):
    """page.bat before setup starts setup. setup.bat without Python says where to get it. The copy only prints the address, it opens no browser."""
    def run(name, **env): return subprocess.run(['cmd', '/c', str(tmp_path / name)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, **env}, timeout=30)
    shutil.copy(os.path.join(ROOT, 'page.bat'), tmp_path); (tmp_path / 'setup.bat').write_text('@echo off\necho SETUP RUNS\n')
    r = run('page.bat'); assert 'Setup comes first' in r.stdout and 'SETUP RUNS' in r.stdout and 'not recognized' not in r.stdout + r.stderr
    with open(os.path.join(ROOT, 'setup.bat'), encoding='utf-8') as f: text = f.read()
    assert text.count('start "" https://www.python.org') == 1; (tmp_path / 'setup.bat').write_text(text.replace('start ""', 'echo OPENS'))
    windows = os.path.join(os.environ['SystemRoot'], 'System32')
    r = run('setup.bat', PATH=windows); assert 'needs Python' in r.stdout and 'PATH' in r.stdout and 'OPENS https://www.python.org/downloads/' in r.stdout and r.returncode == 1, r.stdout + r.stderr
