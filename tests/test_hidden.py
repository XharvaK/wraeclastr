"""Path of Building as a service in the background: who may start it, how it ends, and the login. A small program stands in for it (fake_pob.py),
everything around that is the real thing: the desktop of its own in Windows, the keeper in Linux, the lock, the two text files. The real Path
of Building runs the same way on GitHub (timer.py)."""
import json, os, subprocess, sys, time, types

import pytest

from conftest import HERE, ROOT

LIST = [dict(id='a', name='Testus', realm='poe2', **{'class': 'Titan'}, league='Test League', level=82, experience=1), dict(id='b', name='Testor', realm='poe2', **{'class': 'Witch3'}, league='Test League', level=36, experience=1)]


def alive(pid):
    if os.name != 'nt':
        try:
            with open(f'/proc/{pid}/stat') as f: return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
        except OSError: return False
    return str(pid) in subprocess.run(['tasklist', '/fi', f'PID eq {pid}', '/nh'], capture_output=True, text=True).stdout


def gone(pid, within=12):
    end = time.time() + within
    while time.time() < end and alive(pid): time.sleep(.2)
    return not alive(pid)


@pytest.fixture
def service(tmp_path, monkeypatch):
    """hidden.py with the stand-in, in a player folder and a Path of Building folder of its own."""
    import core, hidden, sync
    pob, auto, notes, data = (tmp_path / x for x in ('pob', 'auto', 'notes', 'data'))
    for p in (pob, auto, notes, data): p.mkdir()
    (pob / 'Launch.lua').write_text('-- nothing'); answer = pob / 'poe_api_response.json'
    settings = {k: dict(v) for k, v in core.settings().items()}; settings['pob'].update(folder=str(pob), answers=str(answer), sync='auto', start=[])
    monkeypatch.setattr(core, 'settings', lambda: settings); monkeypatch.setattr(core, 'pob_folder', lambda: str(pob)); monkeypatch.setattr(core, 'pob_file', lambda *p: os.path.join(pob, *p)); monkeypatch.setattr(core, 'pob_lua', lambda: str(pob))
    monkeypatch.setattr(core, 'AUTO', str(auto)); monkeypatch.setattr(core, 'DATA', str(data)); monkeypatch.setattr(core, 'character', lambda: '')
    mode = []; monkeypatch.setattr(hidden, 'command', lambda: [sys.executable, os.path.join(HERE, 'fake_pob.py'), str(notes), str(answer), *mode])
    monkeypatch.setattr(hidden, 'why_not', lambda: ''); monkeypatch.setattr(hidden, 'others', lambda ours=0: False)
    it = types.SimpleNamespace(hidden=hidden, sync=sync, notes=notes, answer=answer, mode=mode, auto=auto, made=[], pid=lambda: int((notes / 'pid').read_text()), starts=lambda: len((notes / 'starts').read_text()) if (notes / 'starts').exists() else 0)

    def new(): it.made.append(hidden.Hidden()); return it.made[-1]
    it.new = new
    yield it
    for h in it.made: h.stop(sync.ask_quit, 1)


def up(it, h):
    end = time.time() + 15
    while time.time() < end and it.sync.status()['state'] == 'off': time.sleep(.1)
    assert h.running() and it.sync.status()['state'] == 'starting'


def test_it_starts_answers_and_closes_when_asked(service):
    h = service.new(); service.sync.display_is_open(); assert h.start() and h.start(); up(service, h)
    pid = service.pid(); assert alive(pid) and service.starts() == 1, 'the second start() is not a second program'
    h.stop(service.sync.ask_quit); assert not h.running() and gone(pid) and service.sync.status()['state'] == 'off'
    time.sleep(1.1); assert h.start(), 'and again after that'


def test_one_that_does_not_listen_is_ended(service):
    service.mode.append('deaf'); h = service.new(); h.start(); up(service, h); pid = service.pid()
    h.stop(service.sync.ask_quit, 1); assert not h.running() and gone(pid)


def test_never_two_for_one_folder(service, monkeypatch):
    one, two = service.new(), service.new(); assert one.start(); up(service, one)
    assert not two.start() and service.starts() == 1
    one.stop(service.sync.ask_quit); time.sleep(1.1); assert two.start(); two.stop(service.sync.ask_quit)
    monkeypatch.setattr(service.hidden, 'others', lambda ours=0: True)
    assert not one.start(), 'the player has it open'


def test_it_ends_with_the_program_that_started_it(service, tmp_path):
    """That program is killed, so it can clean up nothing."""
    code = f'''import sys, time; sys.path[:0] = [{os.path.join(ROOT, 'tools')!r}, {os.path.join(ROOT, 'display')!r}]
import core, hidden
core.AUTO, core.DATA = {str(service.auto)!r}, {str(tmp_path / 'data')!r}; pob = {str(tmp_path / 'pob')!r}
core.pob_folder = core.pob_lua = lambda: pob; core.pob_file = lambda *p: pob + '/' + '/'.join(p)
hidden.command = lambda: {service.hidden.command()!r}; hidden.others = lambda ours=0: False
h = hidden.Hidden(); assert h.start(); print('up', flush=True); time.sleep(60)'''
    owner = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True); assert owner.stdout.readline().strip() == 'up'
    end = time.time() + 15
    while not (service.notes / 'pid').exists() and time.time() < end: time.sleep(.1)
    time.sleep(.3); pid = service.pid(); assert alive(pid)
    owner.kill(); owner.wait(); owner.stdout.close(); assert gone(pid)
    assert service.new().start(), 'and its lock is free again'


@pytest.mark.skipif(os.name != 'nt', reason='Windows: a program is known by its path')
def test_another_one_from_the_same_folder_is_seen():
    import hidden, pc
    p = subprocess.Popen([sys.executable, '-c', 'input()'], stdin=subprocess.PIPE)
    try:
        exe = getattr(sys, '_base_executable', sys.executable); assert pc.running(exe) and not pc.running(exe.replace('python', 'path of building'))
        assert not pc.running(os.path.join(os.path.dirname(ROOT), os.path.basename(exe))), 'the same name in another folder is another program'
    finally: p.communicate(b'\n')
    assert callable(hidden.others)


def test_the_login_goes_to_the_browser_and_nowhere_else(service):
    h = service.new(); h.start(); up(service, h); assert service.sync.characters(10) == 'login'
    shown = []

    def browser(address): shown.append(address); (service.notes / 'login').write_text('')
    assert service.sync.sign_in(browser, 15) == '' and len(shown) == 1 and shown[0].startswith('https://www.pathofexile.com/oauth/authorize?')
    everything = ''.join(p.read_text(encoding='utf-8', errors='replace') for p in service.auto.rglob('*') if p.is_file())
    assert 'oauth' not in everything and not (service.auto / 'login.txt').exists()


def test_two_wishes_in_one_second_are_both_heard(service):
    (service.notes / 'login').write_text(''); (service.notes / 'characters.json').write_text('{}'); h = service.new(); h.start(); up(service, h); start = time.time()
    assert [service.sync.characters(8) for _ in range(3)] == [''] * 3 and time.time() - start < 6


def test_a_login_that_is_refused(service):
    h = service.new(); h.start(); up(service, h)
    assert 'access_denied' in service.sync.sign_in(lambda _: (service.notes / 'refused').write_text(''), 15)


@pytest.mark.parametrize('said', ['https://example.org/oauth/authorize?x=1\n', 'https://www.pathofexile.com.evil.example/oauth/authorize?\n', 'https://www.pathofexile.com/oauth/authorize?a=1 & calc\n', 'file:///C:/x\n', 'https://www.pathofexile.com/oauth/authorize?half'])
def test_only_the_address_of_the_game_is_opened(service, said):
    (service.auto / 'login.txt').write_text(said); assert service.sync.take_address() == ''


@pytest.fixture
def setting_up(service, monkeypatch):
    """Setup's part about the character, with somebody who types. In the notes lies what the server of the game knows."""
    import characters, core, pc, setup
    made = characters.made('witch'); made['character']['name'] = 'Testor'
    (service.notes / 'characters.json').write_text(json.dumps(dict(characters=LIST))); (service.notes / 'Testor.json').write_text(json.dumps(made), encoding='utf-8')
    opened = []; monkeypatch.setattr(pc, 'open_link', lambda a: (opened.append(a), (service.notes / 'login').write_text('')))

    monkeypatch.setattr(setup, 'wait_for', lambda what, *_: pytest.fail(f'setup went on by hand: {what} {service.sync._read("status.txt")}'))

    def go(*typed):
        said = iter(typed); monkeypatch.setattr('builtins.input', lambda *_: next(said)); monkeypatch.setattr(setup, 'answers', None)
        name = setup.bring(core.settings()); assert next(said, None) is None, 'a question was not asked'
        return name, len(opened)
    return types.SimpleNamespace(go=go, setup=setup, opened=opened)


def test_setup_brings_the_character_without_a_window(data, service, setting_up, capsys):
    import imports
    assert setting_up.go('', '2') == ('Testor', 1), 'go ahead, which opens the browser too, then the second one'
    text = capsys.readouterr().out
    assert 'level 82 Titan' in text and 'level 36 Witch, Test League' in text and 'oauth' not in text and imports.why_not_usable(str(service.answer), 'Testor') is None
    assert service.starts() == 1 and gone(service.pid()), 'one for the whole part, and none is left behind'


def test_who_is_logged_in_is_not_asked_again(data, service, setting_up):
    (service.notes / 'login').write_text(''); assert setting_up.go('', '2') == ('Testor', 0)


def test_no_login_means_by_hand(data, service, setting_up, monkeypatch, capsys):
    monkeypatch.setattr(setting_up.setup, 'wait_for', lambda *_: None)
    with pytest.raises(setting_up.setup.Later): setting_up.go('n')
    assert 'Please open Path of Building yourself' in capsys.readouterr().out and not setting_up.opened and not (service.notes / 'pid').exists(), 'nothing was even started'


def test_one_that_never_answers_is_not_left_behind(service):
    service.mode.append('silent')
    with service.hidden.borrowed(patience=2) as start: assert 'does not answer' in start()
    assert gone(service.pid())


def test_the_one_of_the_page_is_borrowed(service):
    h = service.new(); h.start(); up(service, h)
    with service.hidden.borrowed() as start: assert start() == ''
    assert service.starts() == 1 and h.running(), 'it belongs to the page, so it goes on'


def test_the_one_of_the_page_may_still_be_starting(service, monkeypatch):
    """Right after a new version came in, the page has started its own but that has not said a word yet."""
    import core
    h = service.hidden; page = core.grab(h.lock_file()); real, said = service.sync.status, []
    monkeypatch.setattr(service.sync, 'status', lambda: said.append(1) or (dict(real(), state='ready') if len(said) > 4 else dict(real(), state='off')))
    try:
        with h.borrowed() as start: assert h.at_work() and start() == '' and service.starts() == 0
        said.clear(); monkeypatch.setattr(service.sync, 'status', lambda: dict(real(), state='off'))
        with h.borrowed(patience=2) as start: assert start() == h.TAKEN
    finally: page.close()
    assert not h.at_work()


def test_one_the_player_has_open(service, monkeypatch):
    open_ = [True]; monkeypatch.setattr(service.hidden, 'others', lambda ours=0: open_[0])
    with service.hidden.borrowed() as start:
        assert start() == service.hidden.TAKEN and service.starts() == 0
        open_[0] = False; assert start() == '' and service.starts() == 1


def test_the_window_brings_no_extras_of_edge(tmp_path, monkeypatch):
    """Edge had put 400 MB of shopping, wallet and picture models into the folder of a window that shows one page."""
    import pc
    monkeypatch.setattr(pc, 'BROWSER', str(tmp_path)); started = []
    for n in ('ProvenanceData', 'Edge Wallet', 'Default'): (tmp_path / n).mkdir(); (tmp_path / n / 'x').write_text('x')
    monkeypatch.setattr(pc, 'browser', lambda: 'edge'); monkeypatch.setattr(pc, '_settle', lambda *a: None, raising=False); monkeypatch.setattr(pc.subprocess, 'Popen', lambda cmd, **k: started.append(cmd)); monkeypatch.setattr(pc, 'place', lambda *a: (0, 0, 9, 9, False))
    monkeypatch.setattr(pc, 'our_window', lambda: 1); pc.open_window('http://127.0.0.1/', 'window'); assert (tmp_path / 'ProvenanceData').exists(), 'not under an open window'
    monkeypatch.setattr(pc, 'our_window', lambda: None); pc.open_window('http://127.0.0.1/', 'window')
    assert sorted(p.name for p in tmp_path.iterdir()) == ['Default'] and '--disable-component-update' in started[-1]


def test_the_usual_port_is_asked_first(monkeypatch):
    import server
    asked = []; monkeypatch.setattr(server, 'who_is_there', lambda p: asked.append(p) or (server.HELLO if p == there else None))
    there = server.PORT; assert server.running_port() == there and asked == [there]
    there = server.PORT + 2; assert server.running_port() == there, 'and the others only when it is not there'
