"""What may and may not be in the repository, and whether the texts fit the code."""
import os, re, subprocess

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


def test_the_three_rule_files_are_one(): assert read('AGENTS.md') == read('CLAUDE.md') == read('GEMINI.md')


def test_the_line_ggg_asks_for(): assert "This product isn't affiliated with or endorsed by Grinding Gear Games in any way." in read('README.md')


def test_every_command_exists_and_the_texts_name_no_other():
    for f in coach.TOOLS.values(): assert os.path.exists(os.path.join(ROOT, 'tools', f + '.py')), f
    for name in ('AGENTS.md', 'HOWTO.md', 'README.md', 'docs/DESIGN.md', *(f for f in FILES if f.startswith(('tools/', 'display/')) and f.endswith('.py'))):
        for word in re.findall(r'coach\.py (\w+)', read(name)): assert word in coach.TOOLS, f'{name} names coach.py {word}'


def test_the_player_is_nobody_in_particular():
    for f in ('AGENTS.md', 'HOWTO.md', 'README.md', *(f for f in FILES if f.startswith(('tools/', 'display/', 'templates/')) and f.endswith(('.py', '.html', '.lua', '.md')))):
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
