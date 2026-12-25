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
    assert s['you'] == dict(name='Sam', language='en', coach='codex', input='gamepad', time_zone='Europe/Paris', playing='Testus') and not s['market']['on'] and not s['display']['phone']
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
    assert 'a number from 1 to' in said and core.load_toml(str(folder / 'settings.toml'), core.SETTINGS_SHAPE)['you'] == dict(name='Mia', language='en', coach='claude-code', input='keyboard', time_zone='', playing=before)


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
    assert all(ch in r.stdout for ch in ('ş', 'ğ', 'ı', 'İ')) and '\ufffd' not in r.stdout, r.stdout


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


def test_every_setup_sentence_has_turkish():
    """Every sentence passed to t(), setup constants, and user-facing call literals must have a Turkish entry."""
    import ast, re, string, setup, turkish
    fields = lambda text: sorted(name for _, name, _, _ in string.Formatter().parse(text) if name is not None)
    with open(os.path.join(ROOT, 'setup.py'), encoding='utf-8') as f: tree = ast.parse(f.read(), 'setup.py')

    def check_key(text, where):
        assert text in turkish.TEXT, f'Missing Turkish translation ({where}): {text!r}'
        tr = turkish.TEXT[text]
        assert isinstance(tr, str) and tr.strip(), f'Empty Turkish translation ({where}): {text!r}'
        assert fields(tr) == fields(text), f'Placeholder mismatch ({where}): {text!r} -> {tr!r}'

    for const_name, text in (('HELLO', setup.HELLO), ('LOG_IN', setup.LOG_IN), ('FROM', setup.FROM), ("COACHES['other']", setup.COACHES['other'])):
        check_key(text, const_name)
    for stage_title, _ in setup.STAGES:
        check_key(stage_title, 'STAGES')

    t_calls = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 't' and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                t_calls += 1; check_key(arg.value, f'setup.py:{node.lineno}')
    assert t_calls > 50

    skip_words = {'WRAECLASTR', '1;33', 'y', 'n', 'en', 'tr'}
    has_letters = lambda s: bool(re.search(r'[A-Za-z]{2,}', s)) and s.strip() not in skip_words

    def check_expr(node, where):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 't': return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'colour':
            if node.args: check_expr(node.args[0], where)
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            assert not has_letters(node.value), f'Untranslated string ({where}): {node.value!r}'
        elif isinstance(node, ast.JoinedStr):
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    assert not has_letters(v.value), f'Untranslated f-string part ({where}): {v.value!r}'
                elif isinstance(v, ast.FormattedValue):
                    check_expr(v.value, where)
        elif isinstance(node, ast.IfExp):
            check_expr(node.body, where); check_expr(node.orelse, where)
        elif isinstance(node, ast.BinOp):
            check_expr(node.left, where); check_expr(node.right, where)
        elif isinstance(node, ast.Dict):
            for v in node.values:
                if v is not None: check_expr(v, where)

    unwrapped_calls = {'say': (0,), 'ask': (1,), 'yes': (1,), 'choose': (1, 2), 'Later': (0,), 'exit': (0,), 'error': (0,)}

    class Visitor(ast.NodeVisitor):
        def __init__(self): self.func = None
        def visit_FunctionDef(self, node):
            if node.name == 'pick_language': return
            old, self.func = self.func, node.name
            self.generic_visit(node)
            self.func = old
        def visit_Call(self, node):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ''
            if name == 'exit' and self.func is None and node.lineno < 20: return  # Python version check before tools/ loads
            if name == 'title' and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    check_key(arg.value, f'{self.func or "<module>"}:{node.lineno} title()')
                else:
                    check_expr(arg, f'{self.func or "<module>"}:{node.lineno} title()')
            elif name in unwrapped_calls and (name not in ('exit', 'error') or (isinstance(node.func, ast.Attribute) and getattr(node.func.value, 'id', '') in ('sys', 'ap'))):
                for idx in unwrapped_calls[name]:
                    if idx < len(node.args):
                        check_expr(node.args[idx], f'{self.func or "<module>"}:{node.lineno} {name}()')
            self.generic_visit(node)

    Visitor().visit(tree)
