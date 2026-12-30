#!/usr/bin/env python3
"""Run every test file side by side, up to 4 worker slots at a time, at low priority.

  python tests/run.py              run all tests/test_*.py files (4 slots)
  python tests/run.py --jobs 2     limit concurrent slots (1 to 4)
  python tests/run.py --cold       clear cached reports first
"""
import argparse, glob, os, re, shutil, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'db')]

# Heaviest files first so they overlap cleanly with shorter ones.
ORDER = ('test_setup.py', 'test_card.py', 'test_setup_ways.py', 'test_engine.py', 'test_server.py', 'test_facts.py', 'test_hidden.py',
         'test_market.py', 'test_patch.py', 'test_page.py', 'test_characters.py', 'test_filter.py', 'test_bag.py')
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
LOW = HIDDEN | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
SUMMARY = re.compile(r'\d+ (?:passed|failed|error|skipped|xfailed|xpassed)\b')


def _files():
    all_ = sorted(glob.glob(os.path.join(HERE, 'test_*.py')))
    rank = lambda p: (ORDER.index(os.path.basename(p)) if os.path.basename(p) in ORDER else len(ORDER), os.path.basename(p))
    return sorted(all_, key=rank)


def _summary(text):
    for line in reversed(text.splitlines()):
        if SUMMARY.search(line): return line.strip().strip('= ')
    return ''


def _popen_kwargs():
    return dict(creationflags=LOW) if os.name == 'nt' else dict(preexec_fn=lambda: os.nice(10))


def _prebuild(env, jobs):
    if not env.get('WRAECLASTR_POB'): return
    code = (
        'import os, sys\n'
        'root = sys.argv[1]\n'
        "sys.path[:0] = [os.path.join(root, 'tools'), os.path.join(root, 'db')]\n"
        'import build, core, finder, tables\n'
        'pob = core.pob_folder()\n'
        'if pob and not finder.good_pob(pob):\n'
        "    with core.only_one('test_data', wait=180, folder=core.DATA):\n"
        '        if not build.current(): build.build(lambda *_: None)\n'
        '        if not tables.current(): tables.make(lambda *_: None)\n'
    )
    subprocess.run([sys.executable, '-c', code, ROOT], cwd=ROOT, env=env, check=False, capture_output=True, **_popen_kwargs())
    # Pre-warm missing character reports across up to `jobs` workers so test_characters, test_lights and test_page share them immediately.
    if jobs < 2: return
    warm = (
        'import os, sys\n'
        'root, jobs = sys.argv[1], int(sys.argv[2])\n'
        "sys.path[:0] = [os.path.join(root, 'tests'), os.path.join(root, 'tools'), os.path.join(root, 'display'), os.path.join(root, 'db')]\n"
        'import conftest, core, finder\n'
        'pob = core.pob_folder()\n'
        'if pob and not finder.good_pob(pob):\n'
        '    from pathlib import Path\n'
        '    from concurrent.futures import ThreadPoolExecutor\n'
        '    import shutil, subprocess, threading\n'
        "    base = Path(conftest.DATA) / 'reports' / conftest.fingerprint(); base.mkdir(parents=True, exist_ok=True)\n"
        "    missing = [k for k in conftest.KINDS if not (base / f'{k}.json').exists()]\n"
        '    if missing:\n'
        "        flags = core.HIDDEN | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)\n"
        '        def build_one(kind):\n'
        "            out = base / f'{kind}.json'\n"
        "            with core.only_one(f'report_{kind}', wait=600, folder=base):\n"
        '                if out.exists(): return\n'
        "                shutil.rmtree(base / kind, ignore_errors=True)\n"
        "                tmp = base / f'{kind}.{os.getpid()}.{threading.get_ident()}.tmp'\n"
        "                subprocess.run([sys.executable, os.path.join(conftest.HERE, 'report.py'), kind, str(base / kind), str(tmp)], "
        "capture_output=True, env=dict(os.environ, PYTHONUTF8='1', WRAECLASTR_ENGINES='1'), timeout=600, creationflags=flags)\n"
        '                if tmp.exists(): core.replace(str(tmp), str(out))\n'
        '        with ThreadPoolExecutor(min(jobs, len(missing))) as pool: list(pool.map(build_one, missing))\n'
    )
    subprocess.run([sys.executable, '-c', warm, ROOT, str(jobs)], cwd=ROOT, env=env, check=False, capture_output=True, **_popen_kwargs())


def _slot_plan(path, jobs):
    base = os.path.basename(path)
    if base == 'test_setup.py' and jobs >= 2: return 2, '1', '2'
    if base == 'test_card.py' and jobs >= 2: return 2, '2', '1'
    return 1, '1', '1'


def run_one(path, env, test_jobs, engines):
    name = os.path.relpath(path, ROOT).replace(os.sep, '/')
    child_env = dict(env, TEST_JOBS=test_jobs, WRAECLASTR_JOBS=test_jobs, WRAECLASTR_ENGINES=engines)
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--tb=short', path],
                       cwd=ROOT, env=child_env, capture_output=True, text=True, encoding='utf-8', errors='replace', **_popen_kwargs())
    elapsed = time.monotonic() - t0
    out = (r.stdout or '') + (r.stderr or '')
    return name, r.returncode, elapsed, _summary(out), out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Run Wraeclastr test files in parallel.')
    ap.add_argument('--jobs', type=int, default=4, help='concurrent worker slots (1 to 4, default 4)')
    ap.add_argument('--cold', action='store_true', help='remove cached reports before running')
    a = ap.parse_args(argv)
    jobs = max(1, min(4, a.jobs))
    data = os.environ.get('WRAECLASTR_DATA') or os.path.join(ROOT, '.pytest_cache', 'wraeclastr')
    if a.cold: shutil.rmtree(os.path.join(data, 'reports'), ignore_errors=True)
    env = dict(os.environ, WRAECLASTR_DATA=data, WRAECLASTR_PLAYER=os.environ.get('WRAECLASTR_PLAYER') or os.path.join(data, 'nobody'),
               WRAECLASTR_STEAM='', TEST_JOBS='1', WRAECLASTR_JOBS='1', WRAECLASTR_ENGINES='1', PYTHONUTF8='1')
    t0 = time.monotonic()
    _prebuild(env, jobs)
    pending = [(f, *_slot_plan(f, jobs)) for f in _files()]
    cond = threading.Condition()
    used = [0]
    failures = []
    passed = 0
    finished = 0
    done = []

    def launch(item, pool):
        f, cost, tj, eng = item
        def work():
            res = run_one(f, env, tj, eng)
            with cond:
                used[0] -= cost
                done.append(res)
                cond.notify_all()
        return pool.submit(work)

    with ThreadPoolExecutor(jobs) as pool:
        futs = []
        while pending or finished < len(futs):
            with cond:
                while pending:
                    idx = next((i for i, (_, cost, _, _) in enumerate(pending) if used[0] + cost <= jobs), None)
                    if idx is None: break
                    item = pending.pop(idx)
                    used[0] += item[1]
                    futs.append(launch(item, pool))
                while done:
                    name, code, elapsed, summary, out = done.pop(0)
                    finished += 1
                    status = 'PASS' if code == 0 else 'FAIL'
                    if code == 0: passed += 1
                    else: failures.append((name, out))
                    print(f'{status} {name} ({summary or f"exit {code}"}, {elapsed:.1f}s)', flush=True)
                if (pending or finished < len(futs)) and not done: cond.wait(timeout=0.5)
    total = time.monotonic() - t0
    for name, out in failures:
        print(f'\n--- {name} ---\n{out.rstrip()}', flush=True)
    print(f'\n{passed}/{len(futs)} files passed in {total:.1f}s', flush=True)
    return 0 if not failures else 1


if __name__ == '__main__': sys.exit(main())
