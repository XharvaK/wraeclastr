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
    folder, run = place
    code, said = run('warrior'); assert code == 0, said
    s = core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE); p = core.load_toml(str(folder / 'build.toml'), core.PROFILE_SHAPE)
    assert s['you'] == dict(name='Sam', coach='codex', input='gamepad', time_zone='Europe/Paris') and not s['market']['on'] and not s['display']['phone']
    assert p['character']['name'] == 'Testus' and p['character']['ascendancy'] == 'Titan' and p['build']['style'][0] == 'melee'
    hand = (folder / 'HANDOFF.md').read_text(encoding='utf-8'); assert 'Testus' in hand and 'Sam' in hand and '{' not in hand
    (folder / 'HANDOFF.md').write_text(hand + '\nWe go for maces.\n', encoding='utf-8')

    code, said = run('witch', 'character'); assert code == 0, said
    p = core.load_toml(str(folder / 'build.toml'), core.PROFILE_SHAPE); assert p['character']['name'] == 'Testor' and p['build']['style'][0] == 'minion'
    assert 'maces' not in (folder / 'HANDOFF.md').read_text(encoding='utf-8') and 'Testor' in (folder / 'NOW.md').read_text(encoding='utf-8')

    code, said = run('warrior', 'character', old_profile=True); assert code == 0, said
    assert 'maces' in (folder / 'HANDOFF.md').read_text(encoding='utf-8'), 'the notes of the first one are back'


def test_the_wrong_character_is_not_taken(place):
    """The player asks for one character, the last import is another one. Nothing may change."""
    folder, run = place; profile = folder / 'build.toml'; before = profile.read_text(encoding='utf-8') if profile.exists() else ''
    code, said = run('witch', 'character', character='Somebody Else')
    assert code == 1 and (profile.read_text(encoding='utf-8') if profile.exists() else '') == before, said


def test_somebody_who_types(place):
    import core
    folder, run = place
    code, said = run('witch', 'you', typed='Mia\n9\n1\n1\ny\n')
    assert code == 0, said
    assert 'a number from 1 to' in said and core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you'] == dict(name='Mia', coach='claude-code', input='keyboard', time_zone='')


LIST = [dict(id='a', name='Testus', realm='poe2', **{'class': 'Titan'}, league='Test League', level=82, experience=1), dict(id='b', name='Testor', realm='poe2', **{'class': 'Witch3'}, league='Test League', level=36, experience=1),
        dict(id='c', name='Alt', realm='poe2', **{'class': 'Monk'}, league='Standard', level=3, experience=1)]


@pytest.fixture
def asked(data, tmp_path, monkeypatch):
    """Setup's question about the character, with somebody who types and a Path of Building that answers with the list."""
    import characters, core, setup
    path = tmp_path / 'answer.json'; path.write_text(json.dumps(characters.made('warrior')), encoding='utf-8')
    monkeypatch.setattr(core, 'answers', lambda: str(path)); monkeypatch.setattr(core, 'character', lambda: '')
    opened = []

    def open_pob(s): opened.append(1); path.write_text(json.dumps(dict(characters=LIST)), encoding='utf-8')
    monkeypatch.setattr(setup, 'open_pob', open_pob)

    def go(*typed):
        said = iter(typed); monkeypatch.setattr('builtins.input', lambda *_: next(said))
        return setup.who({}), len(opened)
    return go


def test_the_last_import_is_only_taken_after_a_yes(asked): assert asked('y') == ('Testus', 0)


def test_one_of_several_characters(asked, capsys):
    assert asked('n', '2') == ('Testor', 1), 'the highest level comes first'
    text = capsys.readouterr().out
    assert 'level 82' in text and 'level 36 Witch, Test League' in text and 'Standard' in text
