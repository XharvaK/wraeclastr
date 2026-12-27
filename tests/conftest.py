"""The tests need Path of Building's files (its source is enough) but no game, no login and no internet:

    WRAECLASTR_POB=<folder with Launch.lua> python -m pytest tests

Without WRAECLASTR_POB the tests that need the engine are skipped, unless CI is set: there they have to run.
"""
import glob, hashlib, json, os, shutil, subprocess, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor

import pytest

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
DATA = os.environ.setdefault('WRAECLASTR_DATA', os.path.join(ROOT, '.pytest_cache', 'wraeclastr'))
os.environ.setdefault('WRAECLASTR_PLAYER', os.path.join(DATA, 'nobody'))  # never the player folder of whoever runs the tests
os.environ['WRAECLASTR_STEAM'] = ''  # nor the Steam of this PC
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display'), os.path.join(ROOT, 'db')]
KINDS = ('sorceress', 'witch', 'ranger', 'warrior')
GUARD = os.path.join(HERE, 'guard')
NOTE = os.environ['WRAECLASTR_GUARD'] = os.path.join(tempfile.mkdtemp(prefix='wraeclastr-'), 'windows.txt')
os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, [GUARD, os.environ.get('PYTHONPATH')]))
exec(compile(open(os.path.join(GUARD, 'sitecustomize.py'), encoding='utf-8').read(), 'guard', 'exec'), dict(__name__='guard'))  # and in this program


@pytest.fixture(autouse=True)
def no_window():
    """Whatever wanted to open a window during a test makes it fail, also when nobody saw the error. See guard/sitecustomize.py."""
    yield
    if not os.path.exists(NOTE): return
    with open(NOTE, encoding='utf-8') as f: said = f.read()
    os.remove(NOTE); pytest.fail(f'this wanted to open a window:\n{said}')


@pytest.fixture(scope='session')
def pob():
    import core, finder
    wrong = finder.good_pob(core.pob_folder()) if core.pob_folder() else 'WRAECLASTR_POB is not set'
    if wrong and os.environ.get('CI'): pytest.fail(f'no Path of Building: {wrong}')
    if wrong: pytest.skip(wrong)
    return core.pob_folder()


@pytest.fixture(scope='session')
def data(pob):
    """The database and the tables, made once for each version of Path of Building."""
    import build, core, tables
    with core.only_one('test_data', wait=180, folder=DATA):
        if not build.current(): build.build(lambda *_: None)
        if not tables.current(): tables.make(lambda *_: None)
    return DATA


def fingerprint():
    """Changes with every line of code a report depends on, and with Path of Building."""
    import core
    h = hashlib.sha256(core.pob_version().encode())
    for f in sorted(glob.glob(os.path.join(ROOT, '*', '*.*'))):
        if os.path.basename(os.path.dirname(f)) in ('data', 'player'): continue  # prices and notes of whoever plays here, no code
        if f.endswith(('.py', '.lua', '.json')) and not os.path.basename(f).startswith(('test_', 'conftest')):
            with open(f, 'rb') as x: h.update(x.read())
    return h.hexdigest()[:16]


@pytest.fixture(scope='session')
def reports(data):
    """What every tool says about every made-up character, two characters at a time so that a PC in use stays usable.

    It takes some minutes, so the answers are kept until a line of code changes. In CI they are always new.
    Suites that use this belong in one run of pytest: characters, lights and page."""
    from pathlib import Path
    import core
    base = Path(DATA) / 'reports' / fingerprint(); base.mkdir(parents=True, exist_ok=True)
    fresh_ci = bool(os.environ.get('CI'))
    flags = core.HIDDEN | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)

    def run(kind):
        out = base / f'{kind}.json'
        if out.exists() and not fresh_ci: return kind, json.loads(out.read_text(encoding='utf-8'))
        with core.only_one(f'report_{kind}', wait=600, folder=base):
            if out.exists() and not fresh_ci: return kind, json.loads(out.read_text(encoding='utf-8'))
            shutil.rmtree(base / kind, ignore_errors=True)  # half of one, from a run that was stopped
            tmp = base / f'{kind}.{os.getpid()}.{threading.get_ident()}.tmp'
            r = subprocess.run([sys.executable, os.path.join(HERE, 'report.py'), kind, str(base / kind), str(tmp)], capture_output=True, text=True, encoding='utf-8', errors='replace',
                               env=dict(os.environ, PYTHONUTF8='1'), timeout=600, creationflags=flags)
            if tmp.exists():
                core.replace(str(tmp), str(out))
                return kind, json.loads(out.read_text(encoding='utf-8'))
            return kind, dict(failed=(r.stdout + r.stderr)[-3000:])
    with ThreadPoolExecutor(int(os.environ.get('TEST_JOBS', 2))) as pool: got = dict(pool.map(run, KINDS))
    for kind, r in got.items(): assert 'failed' not in r, f"{kind}: {r['failed']}"; r['folder'] = str(base / kind)
    return got
