"""Nothing in this project opens a window of Path of Building, and no test opens any window. First: does the guard itself work?"""
import os, re, subprocess, sys

import pytest

from conftest import NOTE, ROOT

WOULD = {'the program': "import subprocess; subprocess.Popen([r'C:/somewhere/Path of Building-PoE2.exe'])",
         'the Flatpak': "import subprocess; subprocess.run(['flatpak', 'run', 'community.pathofbuilding.PathOfBuilding', 'poe2'])",
         'behind another program': "import subprocess; subprocess.Popen(['xvfb-run', '-a', '/usr/bin/rusty-path-of-building', 'poe2'])",
         'a line for the shell': "import os; os.system('\"C:/x y/Path of Building-PoE2.exe\"')",
         'a link': "import webbrowser; webbrowser.BackgroundBrowser('firefox').open('https://example.org')",
         'the page': "import subprocess; subprocess.Popen(['C:/Program Files/msedge.exe', '--app=http://127.0.0.1:1/'])",
         'the hidden one': "import sys; sys.audit('wraeclastr.start', [r'C:/somewhere/Path of Building-PoE2.exe', 'timer.lua'])"}


@pytest.mark.parametrize('what', WOULD)
def test_the_guard_stops_it(what):
    """In a program of its own, as setup.py and the page are in other tests, and with the error swallowed."""
    r = subprocess.run([sys.executable, '-c', f'try: exec({WOULD[what]!r})\nexcept Exception as e: print("stopped", e)'], capture_output=True, text=True)
    with open(NOTE, encoding='utf-8') as f: noted = f.read()
    os.remove(NOTE); assert 'stopped' in r.stdout and noted.count('\n') == 1, r.stdout + r.stderr


def test_the_guard_lets_everything_else_pass():
    subprocess.run([sys.executable, '-c', 'pass', 'E:/Path of Building-PoE2.exe'], check=True); subprocess.run(['git', '--version'], check=True, capture_output=True)
    assert not os.path.exists(NOTE)


def test_only_one_file_starts_path_of_building():
    """Whoever adds another way to start it has to come past this test. setup.py may look for the command, it only writes it into the settings."""
    starts = []
    for base in ('', 'tools', 'display', 'db'):
        for name in sorted(os.listdir(os.path.join(ROOT, base))):
            if not name.endswith('.py'): continue
            with open(os.path.join(ROOT, base, name), encoding='utf-8') as f: text = f.read()
            if re.search(r'CreateProcess|xvfb-run|(Popen|run|call|startfile)\(\[?(command|program|finder\.|s\[.pob)', text): starts.append(name)
    assert starts == ['hidden.py']
