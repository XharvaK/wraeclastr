"""Setup the quick way and in Turkish. In a file of its own, so that it runs next to test_setup.py: each full setup takes most of a minute."""
import json, os, subprocess, sys

import play
from conftest import ROOT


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


def test_setup_in_turkish(data, tmp_path, monkeypatch, capsys):
    """Full setup via --answers, interactive first run, rerun without re-asking language, Turkish İ/I and e/h/y/n, fallback."""
    import core, setup, turkish
    player = tmp_path / 'player'
    env = dict(os.environ, WRAECLASTR_PLAYER=str(player), PYTHONUTF8='1')
    said = play.answers('warrior', str(tmp_path), language='tr')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), '--go-on', '--answers', said], capture_output=True, text=True, encoding='utf-8', env=env, timeout=300)
    out = r.stdout + r.stderr; assert r.returncode == 0, out
    s = core.load_toml(str(player / 'settings.toml'), core.SETTINGS_SHAPE)
    assert s['you']['language'] == 'tr'
    assert 'Adım 1 / 4: Sen' in out and 'Koç sana ne desin?' in out and 'İngilizce' in out and 'Her şey hazır, Sam.' in out

    # Interactive rerun skips the language question and accepts Turkish EVET
    r2 = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py'), 'you'], input='Deniz\n1\n1\nEVET\n', capture_output=True, text=True, encoding='utf-8', env=env, timeout=60)
    out2 = r2.stdout + r2.stderr; assert r2.returncode == 0, out2
    assert 'English or Türkçe?' not in out2 and 'Koç sana ne desin?' in out2
    s2 = core.load_toml(str(player / 'settings.toml'), core.SETTINGS_SHAPE)
    assert s2['you']['language'] == 'tr' and s2['you']['name'] == 'Deniz' and s2['you']['time_zone'] == ''

    # Interactive first run asks English or Türkçe? first
    fresh = tmp_path / 'fresh'
    r3 = subprocess.run([sys.executable, os.path.join(ROOT, 'setup.py')], input='2\n\n', capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(fresh), PYTHONUTF8='1'), timeout=60)
    out3 = r3.stdout
    assert out3.index('English or Türkçe?') < out3.index('Oynarken yanında oturan bir Path of Exile 2 koçu.') < out3.index('Adım 1 / 4: Sen') < out3.index('Koç sana ne desin?'), out3 + r3.stderr

    # Turkish yes/no handling, İ/I lowercasing, and missing-key fallback
    assert turkish.lower('İSTANBUL IĞDIR HAYIR') == 'istanbul ığdır hayır'
    monkeypatch.setattr(setup, 'answers', None); monkeypatch.setattr(setup, 'quick', False); monkeypatch.setattr(setup, 'lang', 'tr')
    assert setup.t('Not translated yet') == 'Not translated yet'
    for word, want in (('e', True), ('E', True), ('evet', True), ('EVET', True), ('h', False), ('H', False), ('hayır', False), ('HAYIR', False),
                       ('y', True), ('Y', True), ('yes', True), ('YES', True), ('n', False), ('N', False), ('no', False), ('NO', False)):
        seq = iter([word]); monkeypatch.setattr('builtins.input', lambda *_: next(seq))
        assert setup.yes('k', 'Soru?', False) is want, word
    seq = iter(['İ', 'I', 'e']); monkeypatch.setattr('builtins.input', lambda *_: next(seq))
    assert setup.yes('k', 'Soru?', False) is True
    assert 'Lütfen e veya h yaz.' in capsys.readouterr().out
