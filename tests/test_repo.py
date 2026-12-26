"""What may and may not be in the repository, and whether the texts fit the code."""
import io, os, re, subprocess, sys, tokenize

import coach, core
from conftest import ROOT

FILES = [f for f in subprocess.run(['git', 'ls-files', '-co', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.splitlines() if os.path.exists(os.path.join(ROOT, f))]
TEXTS = [f for f in FILES if f.endswith(('.md', '.py', '.lua', '.html', '.toml', '.yml', '.sh', '.bat', '.txt'))]


def read(name):
    with open(os.path.join(ROOT, name), encoding='utf-8') as f: return f.read()


def test_nothing_that_belongs_to_others():
    assert FILES and not [f for f in FILES if f.endswith(('.webp', '.png', '.jpg', '.dds', '.zst', '.sqlite', '.dll', '.exe', '.zip', '.filter')) or f.startswith(('player/', 'data/', '.venv/'))]
    assert not [f for f in FILES if os.path.getsize(os.path.join(ROOT, f)) > 300_000]


def test_nothing_of_a_single_pc():
    for f in TEXTS:
        if f.startswith('tests/'): continue
        assert not re.search(r'[A-Z]:[\\/]+(Users|PoE)|/home/\w+/|Steam(?:Library)|[\w.]+@(gmail|outlook|hotmail)\.', read(f)), f


def test_the_oldest_python_can_read_every_file():
    """Python 3.12 reads f-strings that 3.11 does not: the same quote, a backslash or a comment inside the braces. Only a 3.11 would notice, and few of us have one."""
    def newer(text):
        out, inside = [], []
        for t in tokenize.generate_tokens(io.StringIO(text).readline):
            kind = tokenize.tok_name[t.type]
            if kind in ('FSTRING_START', 'STRING'):
                quote = t.string.lstrip('rRbBfFuU'); quote = quote[:3] if quote[:3] in ('"""', "'''") else quote[:1]
                if any(q == quote or q == quote[0] for q in inside) or inside and kind == 'STRING' and '\\' in t.string: out.append(t.start[0])
            if kind == 'FSTRING_START': inside.append(quote)
            elif kind == 'FSTRING_END': inside.pop()
            elif inside and (kind == 'COMMENT' or kind == 'FSTRING_MIDDLE' and len(inside) > 1 and '\\' in t.string): out.append(t.start[0])
        return out
    if sys.version_info >= (3, 12): assert newer("f'{a['b']}'") and newer("f'{a[f\"{b['c']}\"]}'") and not newer("f'{a[\"b\"]}'")
    for f in FILES:
        if f.endswith('.py'): compile(read(f), f, 'exec', dont_inherit=True); assert not newer(read(f)), f'{f}, lines {newer(read(f))}'


def test_the_three_rule_files_are_one(): assert read('AGENTS.md') == read('CLAUDE.md') == read('GEMINI.md')


def test_the_rules_stay_one_page():
    """A small model follows one page. What is longer belongs in docs/COACHING.md, whose section numbers other texts point to."""
    assert len(read('AGENTS.md').split()) < 1200
    for f in FILES:
        if f.endswith(('.md', '.py')):
            for n in re.findall(r'COACHING\.md`?, section (\d+)', read(f)): assert f'\n## {n}. ' in read('docs/COACHING.md'), f'{f}: section {n}'


def test_the_line_ggg_asks_for(): assert "This product isn't affiliated with or endorsed by Grinding Gear Games in any way." in read('README.md')


def test_every_command_exists_and_the_texts_name_no_other():
    for f in coach.TOOLS.values(): assert os.path.exists(os.path.join(ROOT, 'tools', f + '.py')), f
    for name in ('AGENTS.md', 'HOWTO.md', 'README.md', 'setup.py', *(f for f in FILES if f.startswith(('tools/', 'display/')) and f.endswith('.py') or f.startswith('docs/') and f.endswith('.md'))):
        for word in re.findall(r'coach\.py (\w+)', read(name)): assert word in coach.TOOLS, f'{name} names coach.py {word}'


def test_every_link_in_the_texts_leads_somewhere():
    slug = lambda head: re.sub(r'[^\w\- ]', '', head.strip().lower()).replace(' ', '-')
    for f in FILES:
        if not f.endswith('.md'): continue
        for to in re.findall(r'\]\(([^)\s]+)\)|src="([^"]+)"', read(f)):
            to = ''.join(to)
            if to.startswith(('http', 'mailto')): continue
            path, _, part = to.partition('#'); goal = os.path.normpath(os.path.join(os.path.dirname(f), path)).replace(os.sep, '/') if path else f
            assert os.path.exists(os.path.join(ROOT, goal)), f'{f} links to {to}'
            assert not part or part in [slug(h) for h in re.findall(r'^#+ (.+)$', read(goal), re.M)], f'{f} links to {to}'


def test_the_picture_is_drawn_by_hand():
    """docs/page.svg holds no picture of the game and loads nothing."""
    text = read('docs/page.svg'); assert '<image' not in text and 'data:' not in text and 'href' not in text and '<script' not in text


def test_the_player_is_nobody_in_particular():
    for f in ('AGENTS.md', 'HOWTO.md', 'README.md', 'setup.py', *(f for f in FILES if f.startswith(('tools/', 'display/', 'templates/', 'docs/')) and f.endswith(('.py', '.html', '.lua', '.md')))):
        assert not re.search(r'\b(he|his|him|she|her|hers)\b', read(f)), f


def test_no_input_is_ever_sent_to_the_game():
    for f in FILES:
        if f.startswith(('tools/', 'display/')) and f.endswith('.py'): assert not re.search(r'SendInput|keybd_event|mouse_event|pyautogui|pynput|WriteProcessMemory|ReadProcessMemory|xdotool|ydotool', read(f)), f


def test_the_login_file_is_never_opened():
    for f in FILES:
        if f.startswith(('tools/', 'display/', 'db/')) and f.endswith('.py'):
            for line in read(f).splitlines():
                if 'Settings.xml' in line: assert 'open(' not in line, f'{f}: {line}'


def test_shape_of_the_settings_is_explained():
    for shape in (core.SETTINGS_SHAPE, core.PROFILE_SHAPE):
        for section, keys in shape.items():
            for k, (_, what) in keys.items(): assert what or section in ('character',), f'[{section}] {k}'


def test_the_gate_knows_a_player_folder(tmp_path):
    """The gate before a push stops files of a player by their place, and the names of the characters that live on this PC."""
    import gate
    for bad in ('player/settings.toml', 'player/characters/Zoë/HANDOFF.md', 'old/build.toml', 'HANDOFF.md', 'notes/LEARNED.md', 'tests/Testor_2026-12-20_2100.json', 'plan.json', 'data/reference.sqlite'): assert gate.PRIVATE.search(bad), bad
    assert not [f for f in FILES if gate.PRIVATE.search(f)], 'and nothing of ours looks like that'
    code = "import sys; sys.path[:0] = sys.argv[1:3]; import core, gate, os; core.write_text(os.path.join(core.CHARACTERS, 'x', 'build.toml'), '[character]\\nname = \"Zoë Ash\"\\n'); print(len(gate.people()), any(p.search('about zoë ash.') for p in gate.people()), any(p.search('Zoë Ashes') for p in gate.people()))"
    r = subprocess.run([sys.executable, '-c', code, os.path.join(ROOT, 'tests'), os.path.join(ROOT, 'tools')], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(tmp_path), PYTHONUTF8='1'))
    assert r.stdout.split() == ['1', 'True', 'False'], r.stdout + r.stderr


def test_the_gate_passes_over_a_public_github_name_only():
    """A character may be called like the GitHub account that signs the commits. Everything else in a commit still counts."""
    import gate
    commit = lambda who, message='Fix it': f'tree 1234\nauthor {who} 1766700000 +0300\ncommitter {who} 1766700000 +0300\n\n{message}\n'.encode()
    public = 'TestaK <1234+TestaK@users.noreply.github.com>'
    assert b'Testa' not in gate.unsigned(commit(public))
    for who in ('TestaK <testak@example.com>', 'Testa Klein <1234+TestaK@users.noreply.github.com>', 'Other <1234+TestaK@users.noreply.github.com>', 'TestaK <1234+Other@users.noreply.github.com>'):
        assert gate.unsigned(commit(who)) == commit(who), who
    for message in ('Made for TestaK', f'Fix it\n\nauthor {public} 1766700000 +0300'):
        assert b'TestaK' in gate.unsigned(commit(public, message)), message
