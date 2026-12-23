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
    folder, run = place
    before = (folder / 'build.toml').read_text(encoding='utf-8') if (folder / 'build.toml').exists() else ''
    code, said = run('witch', 'character', this_character=False); wrong = run('ranger', 'character')[0]
    assert wrong == 0
    with open(folder.parent / 'said.json', encoding='utf-8') as f: d = json.load(f)
    d['character'] = 'Somebody Else'; (folder.parent / 'said.json').write_text(json.dumps(d), encoding='utf-8')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), '--go-on', 'character', '--answers', str(folder.parent / 'said.json')], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(folder), PYTHONUTF8='1'), timeout=120)
    assert r.returncode == 1 and 'Somebody Else' not in (folder / 'build.toml').read_text(encoding='utf-8'), r.stdout


def test_somebody_who_types(place):
    import core
    folder, run = place
    code, said = run('witch', 'you', typed='Mia\n9\n1\n1\ny\n')
    assert code == 0, said
    assert 'a number from 1 to' in said and core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you'] == dict(name='Mia', coach='claude-code', input='keyboard', time_zone='')
