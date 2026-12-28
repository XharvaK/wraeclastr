"""The page's server: what it shows, and above all whom it answers. It listens on this PC only, the phone is played by its headers."""
import http.client, json, os, socket, subprocess, sys, time, types, urllib.error, urllib.request

import pytest

from conftest import HERE, ROOT

SECRET = 'a-long-secret-for-the-test'


def free_port():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


@pytest.fixture(scope='module')
def running(data, tmp_path_factory):
    where = str(tmp_path_factory.mktemp('page') / 'player'); port = free_port()
    env = dict(os.environ, WRAECLASTR_PLAYER=where, WRAECLASTR_PORT=str(port), WRAECLASTR_HOST='127.0.0.1', PYTHONUTF8='1')
    code = lambda kind: f"import sys; sys.path[:0] = [{HERE!r}, {os.path.join(ROOT, 'tools')!r}]; import play; play.folder('{kind}', {where!r}, display=dict(phone=True, secret={SECRET!r}, mode='none'))"
    for kind in ('sorceress', 'witch'): subprocess.run([sys.executable, '-c', code(kind)], env=env, check=True)  # two characters, the second one is played
    server = subprocess.Popen([sys.executable, os.path.join(ROOT, 'display', 'server.py'), '--no-window'], env=env)
    for _ in range(100):
        if ask(port, '/hello')[0] == 200: break
        assert server.poll() is None, log(where)
        time.sleep(.2)
    else: pytest.fail('the page did not start. ' + log(where))
    yield types.SimpleNamespace(port=port, env=env, where=where, server=server)
    ask(port, '/quit', 'POST'); server.wait(60)
    for _ in range(100):  # after a switch it is another program that has to close its port
        if not ask(port, '/hello')[0]: break
        time.sleep(.2)


def log(where):
    try:
        with open(os.path.join(where, 'auto', 'display.log'), encoding='utf-8') as f: return f.read()
    except OSError: return 'It wrote no log.'


def ask(port, path, method='GET', host=None, **headers):
    """(status, body). 0 when the server says nothing at all."""
    r = urllib.request.Request(f'http://127.0.0.1:{port}{path}', method=method, headers={'Host': host or f'127.0.0.1:{port}', **({'X-Display': '1'} if method == 'POST' else {}), **headers})
    try:
        with urllib.request.urlopen(r, timeout=30) as a: return a.status, a.read()
    except urllib.error.HTTPError as e: return e.code, b''
    except (OSError, ValueError, http.client.HTTPException): return 0, b''


@pytest.fixture
def page(running): return running.port


def test_the_page_and_its_data(page):
    assert b'<title>Wraeclastr</title>' in ask(page, '/')[1]
    s = json.loads(ask(page, '/state.json')[1])
    assert s['character']['name'] == 'Testor' and s['act'] == 3 and s['game'] in (True, False) and s['pob'] in ('manual', 'open')


def test_the_bell_of_the_page(page):
    code, sound = ask(page, '/ring.mp3'); assert code == 200 and 20000 < len(sound) < 300000 and (sound[:3] == b'ID3' or sound[0] == 0xff)


def test_no_other_website_and_no_neighbour(page):
    phone = f'192.168.1.20:{page}'
    assert ask(page, '/state.json', host='evil.example')[0] == 0
    assert ask(page, '/state.json', host=phone)[0] == 0, 'no answer without the secret'
    assert ask(page, '/wrong-secret-of-some-length/state.json', host=phone)[0] == 0
    assert ask(page, f'/{SECRET}/state.json', host=phone)[0] == 200
    assert ask(page, f'/{SECRET}/quit', 'POST', host=phone)[0] == 404 and ask(page, f'/{SECRET}/pob', 'POST', host=phone)[0] == 404 and ask(page, f'/{SECRET}/login', 'POST', host=phone)[0] == 404, 'a phone cannot start or stop programs or open a login'
    # exact /<secret> redirects to trailing slash
    conn = http.client.HTTPConnection('127.0.0.1', page, timeout=10)
    conn.request('GET', f'/{SECRET}', headers={'Host': phone}); resp = conn.getresponse(); resp.read(); conn.close()
    assert resp.status == 301 and resp.getheader('Location') == f'/{SECRET}/'


def test_plan_and_now_regressions(tmp_path, monkeypatch):
    import core, now, plan
    with pytest.raises(SystemExit): plan.change({}, 'budget', ['nan'])
    with pytest.raises(SystemExit): plan.change({}, 'budget', ['inf'])
    with pytest.raises(SystemExit): plan.change({}, 'steps', ['T', '| missing action'])
    monkeypatch.setattr(now, 'CLOSED', str(tmp_path / 'closed.json'))
    monkeypatch.setattr(now, 'STEPS', str(tmp_path / 'steps.json'))
    a = now.board(dict(focus=dict(title='Setup', steps=[dict(do='One')])), [])
    b = now.board(dict(focus=dict(title='Setup', steps=[dict(do='Two')])), [])
    assert a['id'] != b['id']


def test_the_login_button_without_need(page):
    assert ask(page, '/login', 'POST')[0] == 200 and ask(page, '/login', 'POST', **{'X-Display': '0'})[0] == 403, 'nothing opens: conftest.py would see it'


def test_buttons_need_the_header(page):
    assert ask(page, '/act/5', 'POST', **{'X-Display': '0'})[0] == 403
    assert ask(page, '/act/9', 'POST')[0] == 404
    assert json.loads(ask(page, '/act/4', 'POST')[1])['act'] == 4


def test_nothing_else_is_served(page):
    for path in ('/../player/settings.toml', '/tree/../../player/settings.toml', '/server.py', '/tree/nothing.webp', '/settings.toml'): assert ask(page, path)[0] == 404, path


def test_put_away_and_back(page):
    key = next(j['key'] for j in json.loads(ask(page, '/state.json')[1])['jobs'] if j['kind'] == 'next')
    from urllib.parse import quote
    gone = json.loads(ask(page, '/away/' + quote(key, safe=''), 'POST')[1]); assert key not in [j['key'] for j in gone['jobs']]
    back = json.loads(ask(page, '/away/' + quote(key, safe=''), 'POST')[1]); assert key in [j['key'] for j in back['jobs']]


def test_the_first_look_is_over_after_a_click(page):
    """Also the next time the page starts, so it stands in a file."""
    assert json.loads(ask(page, '/state.json')[1])['tour'] is True
    assert json.loads(ask(page, '/seen', 'POST')[1])['tour'] is False and json.loads(ask(page, '/state.json')[1])['tour'] is False


def test_the_introduction_asks_what_one_plays_with_and_switches_things_on(page):
    state = lambda: json.loads(ask(page, '/state.json')[1]); before = state(); press = lambda what, **more: ask(page, what, 'POST', **more)[0]
    assert before['keys']['copy'] is False and press('/input/keyboard') == 200 and state()['input'] == 'keyboard' and press('/input/gamepad') == 200 and state()['input'] == 'gamepad'
    assert press('/on/copy') == 200 and state()['keys']['copy'] is True and press('/on/everything') == 404 and press('/input/wheel') == 404
    assert press(f'/{SECRET}/on/bag', host=f'192.168.1.20:{page}') == 404 and state()['keys']['bag'] == before['keys']['bag'], 'keys of this PC are switched on at this PC'


def test_the_page_follows_to_another_character(running):
    """Last in this file: afterwards another program answers on the same port."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'coach.py'), 'play', 'testa'], env=running.env, capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert r.returncode == 0 and 'characters/Testa' in r.stdout, r.stdout + r.stderr
    running.server.wait(60); end, name = time.time() + 40, ''  # the page of the one before closes by itself
    while time.time() < end and name != 'Testa':
        code, body = ask(running.port, '/state.json')
        name = json.loads(body)['character']['name'] if code == 200 else ''; time.sleep(.3)
    assert name == 'Testa', log(running.where)
    for n in ('Testa', 'Testor'):
        with open(os.path.join(running.where, 'characters', n, 'NOW.md'), encoding='utf-8') as f: assert f.readline().startswith(f'# NOW: {n},'), 'each folder has its own facts'
