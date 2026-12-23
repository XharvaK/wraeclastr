"""Does the hidden Path of Building start with the timer, answer, and close again? Without a login the right answer is "login".

    WRAECLASTR_POB=... python tests/timer.py <empty folder>

Not for a PC where somebody plays with the page open: two Paths of Building would share one login. In Linux it needs rusty-path-of-building,
Xvfb and any Vulkan driver, a software one is enough. .github/workflows/timer.yml runs it on both systems.
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
where = os.environ['WRAECLASTR_PLAYER'] = os.path.abspath(sys.argv[1])
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display'), os.path.join(ROOT, 'db')]
import build, core, hidden, play, sync, tables  # noqa: E402

LIMIT = 120  # seconds. A software driver compiles its shaders first


def tail(name):
    try:
        with open(os.path.join(core.AUTO, name), encoding='utf-8', errors='replace') as f: return f.read()[-6000:]
    except OSError as e: return str(e)


if not build.current(): build.build(lambda *_: None)
if core.read_json(core.TABLES, {}).get('pob') != core.pob_version(): tables.make(lambda *_: None)
play.folder('witch', where, pob=dict(sync='auto'))
why = hidden.why_not()
if why: sys.exit(f'It cannot start here: {why}')
h = hidden.Hidden(); sync.display_is_open(); start = time.time(); h.start(); seen = []
while time.time() - start < LIMIT and h.running():
    s = sync.status()['state']
    if s != (seen or [None])[-1]: seen.append(s); print(f'{time.time() - start:5.0f}s  {s}', flush=True)
    if s in ('login', 'error'): break
    sync.display_is_open(); time.sleep(2); sync.ask_soon()
ok, alive = 'login' in seen, h.running()
print('--- status.txt\n' + tail('status.txt'))
h.stop(sync.ask_quit, 15); time.sleep(2)
print('--- timer.log\n' + tail('timer.log'))
print(f'answered: {ok}, was running: {alive}, closed: {not h.running()}')
sys.exit(0 if ok and alive and not h.running() else 1)
