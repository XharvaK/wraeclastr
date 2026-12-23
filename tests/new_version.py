"""A real new version of Path of Building for the copy that setup fetched: downloaded from its makers and exchanged while the hidden one runs.

    WRAECLASTR_POB=<data/PathOfBuilding> python tests/new_version.py <empty folder>

Nobody can order a patch, so the copy is made to say that it is older than it is, and the notes are made up. The rest is real: the release on
GitHub, 500 MB, the program in the background that has to let go of its folder and comes back after, the engine before and after.
Not for a PC where somebody plays. .github/workflows/timer.yml runs it in Windows, after setup.
"""
import os, re, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
where = os.environ['WRAECLASTR_PLAYER'] = os.path.abspath(sys.argv[1])
os.environ['WRAECLASTR_STEAM'] = ''
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display'), os.path.join(ROOT, 'db')]
import core, fetch_pob, hidden, patch, play, sync  # noqa: E402

if not fetch_pob.is_ours(core.pob_folder()): sys.exit('That is not the copy that setup fetched, so this test leaves it alone.')
real = core.pob_version(); play.folder('witch', where, pob=dict(sync='auto', update='yes'), market=dict(on=False))


def rewrite(name, pattern, new):
    with open(core.pob_file(name), encoding='utf-8') as f: text = f.read()
    with open(core.pob_file(name), 'w', encoding='utf-8') as f: f.write(re.sub(pattern, new, text, count=1))


rewrite('manifest.xml', r'number="[^"]+"', 'number="0.1.0"'); rewrite('changelog.txt', r'VERSION\[[^\]]+\]\[[^\]]+\]', 'VERSION[0.1.0][2024/12/02]')
os.makedirs(core.pob_file('Builds'), exist_ok=True)
with open(core.pob_file('Builds', 'mine.xml'), 'w') as f: f.write('mine')
login = core.pob_file('Settings.xml'); before = os.stat(login).st_mtime_ns if os.path.exists(login) else 0
patch.notice(); print('\n'.join(patch.take_notes('1.0.0 Patch Notes\nSkeletal Sniper shoots straighter.', '2024-12-03')), flush=True)

h, over, seen = hidden.Hidden(), threading.Event(), []


def page():
    """What the page does all the time: keep the hidden one running, and step aside."""
    while not over.is_set():
        if hidden.paused():
            if h.running(): h.stop(sync.ask_quit); seen.append('stepped aside')
        elif not h.running() and h.start(): seen.append('started')
        sync.display_is_open(); time.sleep(1)
    h.stop(sync.ask_quit, 15)


t = threading.Thread(target=page); t.start(); time.sleep(20)
r = subprocess.run([sys.executable, os.path.join(ROOT, 'coach.py'), 'patch', '--update', '--no-wiki'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1200)
print(r.stdout + r.stderr); time.sleep(5); over.set(); t.join()
kept = os.path.exists(core.pob_file('Builds', 'mine.xml')) and (not before or os.path.exists(login))
left = [x for x in os.listdir(core.DATA) if x.startswith('PathOfBuilding') and x != 'PathOfBuilding']
print(f'version: {core.pob_version()} (real: {real}), the hidden one: {seen}, kept: {kept}, left behind: {left}, still running: {hidden.others()}')
fine = r.returncode == 0 and core.pob_version() == real and 'fits the game again' in r.stdout and 'is open already' not in r.stdout and 'stepped aside' in seen and kept and not left and not hidden.others()
sys.exit(0 if fine else 1)
