"""Nothing that a test starts may open a window on the PC it runs on. Somebody may be playing there.

Python loads a file with this name by itself, in every program that the tests start (conftest.py puts this folder into PYTHONPATH). It
stops what would open Path of Building, a browser or a link, and writes it down: a test fails even when the code under test swallows the
error. Path of Building starts in display/hidden.py only, which says so with an audit event of its own ("wraeclastr.start").
"""
import os, re, sys

NOTE = os.environ.get('WRAECLASTR_GUARD', '')
WINDOW = re.compile(r'path[ -]of[ -]building[^"\n]*\.exe|rusty-path-of-building|community\.pathofbuilding|xdg-open|msedge|chrome|brave|chromium|--app=', re.I)


def stop(what):
    try:
        with open(NOTE, 'a', encoding='utf-8') as f: f.write(what[:300] + '\n')
    except OSError: pass
    raise RuntimeError(f'A test wanted to open a window: {what[:300]}')


def hook(event, given):
    if event in ('os.startfile', 'webbrowser.open'): stop(f'{event} {given[0]}')
    if event in ('subprocess.Popen', 'os.exec', 'os.posix_spawn', 'os.system', 'wraeclastr.start'):
        program, *line = given[:2]; words = [str(x) for x in ([program] if program else []) + [y for x in line for y in (x if isinstance(x, (list, tuple)) else [x])]]
        if event == 'wraeclastr.start': words = [str(x) for x in given[0]]
        if event == 'subprocess.Popen' and any(' --headless=' in ' ' + w for w in words): return  # a browser without a window, for test_page.py
        # what counts is the program, or a program behind one like xvfb-run or cmd. A path with that name in an argument of Python is harmless
        if any(WINDOW.search(w) for w in (words if not re.search(r'python[\w.]*(\.exe)?"?( |$)', words[0] if words else '', re.I) else [])): stop(f"{event} {' '.join(words)}")


if NOTE: sys.addaudithook(hook)
