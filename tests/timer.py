"""The real Path of Building in the background: does it start with the timer, answer, prepare a login, and close again?

    WRAECLASTR_POB=... python tests/timer.py <empty folder>

Without a login the right answer is "login". Then it asks for one, up to the address that the player's browser would open. Nobody signs in here,
the address is opened by nobody and never printed: the test only looks at its form, at the port that waits for the answer, and says "refused".
Not for a PC where somebody plays with the page open. In Linux it needs rusty-path-of-building, Xvfb and any Vulkan driver, a software one is
enough. .github/workflows/timer.yml runs it on both systems.
"""
import os, re, sys, time, urllib.parse, urllib.request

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
h = hidden.Hidden(); sync.display_is_open(); start = time.time(); seen = []
if not h.start(): sys.exit('A Path of Building runs from this folder already, so this test leaves it alone.')
while time.time() - start < LIMIT and h.running():
    s = sync.status()['state']
    if s != (seen or [None])[-1]: seen.append(s); print(f'{time.time() - start:5.0f}s  {s}', flush=True)
    if s in ('login', 'error'): break
    sync.display_is_open(); time.sleep(2); sync.ask_soon()
ok, alive = 'login' in seen, h.running()


def browser(address):
    """Plays the browser of somebody who refuses."""
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(address).query); back = asked['redirect_uri'][0]; login.update(shown=login.get('shown', 0) + 1, form=sorted(asked), back=back, state=sync.status()['state'], secret=asked['code_challenge'][0])
    assert re.fullmatch(r'http://localhost:4908[234]', back)
    time.sleep(1)
    with urllib.request.urlopen(back + '/?error=access_denied', timeout=10) as r: login['page'] = r.status


login = {}
if ok:
    login['list'] = sync.characters(30)
    login['said'] = sync.sign_in(browser, 60); after = sync.status()['state']
    logs = tail('timer.log') + tail('status.txt') + tail('want.txt')
    fine = login['list'] == 'login' and login.get('shown') == 1 and login.get('page') == 200 and {'client_id', 'state', 'code_challenge', 'redirect_uri', 'scope'} <= set(login['form']) and after == 'login' and login.pop('secret') not in logs and 'oauth' not in logs.lower()
    print(f"--- the login, up to the address: {'good' if fine else 'BAD'}, afterwards {after}\n{ {k: v for k, v in login.items() if k != 'secret'} }"); ok = fine
print('--- status.txt\n' + tail('status.txt'))
h.stop(sync.ask_quit, 15); time.sleep(2)
print('--- timer.log\n' + tail('timer.log'))
left = hidden.others()
print(f'answered: {ok}, was running: {alive}, closed: {not h.running()}, left behind: {left}')
sys.exit(0 if ok and alive and not h.running() and not left else 1)
