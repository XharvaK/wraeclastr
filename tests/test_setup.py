"""Setup from the first question to the last, for two characters after each other, and once with somebody who types."""
import json, os, subprocess, sys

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
