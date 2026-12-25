"""Talks to the timer that display/pob_auto.lua adds to Path of Building. Two small text files, no login data.

want.txt goes to Path of Building (is the page open, how often, import now please, the list of characters please, a login please), status.txt
comes back. With sync = "manual" in player/settings.toml, or where Path of Building cannot run by itself, the player presses Import and
everything follows within seconds.
"""
import os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

EVERY = 300  # seconds between automatic imports
LOGIN = 'https://www.pathofexile.com/oauth/authorize?'  # the one address that is ever opened for a login


def _read(name):
    out = {}
    for _ in range(5):  # Path of Building writes its file in place, so for a moment it can be empty
        try:
            with open(os.path.join(core.AUTO, name), encoding='utf-8', errors='replace') as f:
                for line in f:
                    k, eq, v = line.rstrip('\n').partition('=')
                    if eq: out[k] = v
        except FileNotFoundError: break
        except OSError: pass
        if out: break
        time.sleep(.02)
    return out


def _want(**new):
    with core.only_one('want', wait=5):
        d = {**_read('want.txt'), **new, 'every': EVERY}
        core.write_text(os.path.join(core.AUTO, 'want.txt'), ''.join(f'{k}={v}\n' for k, v in d.items()))


def by_hand():
    """Why Path of Building cannot import by itself on this PC, in words. '' when nothing is known against it. Forgotten after a day."""
    d = core.read_json(os.path.join(core.AUTO, 'by_hand.json'), {})
    return d.get('why', '') if time.time() - d.get('at', 0) < 86400 else ''


def give_up(why): core.write_json(os.path.join(core.AUTO, 'by_hand.json'), dict(at=time.time(), why=why))
def automatic(): return core.settings()['pob']['sync'] == 'auto' and not by_hand()
def display_is_open(): _want(alive=int(time.time()))


def ask_soon():
    """An import as soon as Path of Building can, without waiting for it."""
    _want(request=int(time.time()), character=core.character())


def ask_quit():
    """For the Path of Building without a window only: close by yourself."""
    _want(quit=int(time.time()))


def status():
    """state: off (Path of Building is not running with the timer), manual, starting, ok, error, login (the player has to log in) or signing (they are at it)."""
    s = _read('status.txt')
    num = lambda k: int(s[k]) if s.get(k, '').isdigit() else 0
    alive = time.time() - num('beat') < 30
    return dict(state=s.get('state', 'off') if alive else 'off' if automatic() else 'manual', note=s.get('note', '') if alive else '', every=EVERY, busy=num('busy'), beat=num('beat'),
                **{k: num(k) for k in ('last_try', 'last_ok', 'last_list', 'last_list_ok', 'last_sign', 'last_sign_ok')})


def last_words(since):
    """The error Path of Building wrote down since then, '' for none. It counts even when nothing came after it."""
    s = _read('status.txt')
    return s.get('note', '') if s.get('state') == 'error' and s.get('beat', '').isdigit() and int(s['beat']) >= since - 1 else ''


def import_now(wait=8.0, fresh_for=45):
    """Ask for an import and wait for it. True when the data is fresh, False when Path of Building could not deliver."""
    s = status()
    if s['state'] in ('off', 'manual', 'login', 'signing'): return False
    if time.time() - s['last_ok'] < fresh_for: return True
    asked = int(time.time()); _want(request=asked, character=core.character())
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.25)
        s = status()
        if s['last_ok'] >= asked: return True
        if s['last_try'] >= asked and not s['busy'] and s['state'] in ('error', 'login'): return False
    return False


def _now(*kinds):
    """The time as a wish of these kinds. Path of Building takes up a wish when its number is new, so two of a kind never share a second."""
    old = _read('want.txt'); last = max((int(old[k]) for k in kinds if old.get(k, '').isdigit()), default=0)
    if last > time.time() + 5: return int(time.time())  # the clock was put back
    while int(time.time()) <= last: time.sleep(.05)
    return int(time.time())


def _job(wait, tried, did, **want):
    """Give the hidden Path of Building a job and wait for it. '' when it is done, 'login' when the player has to log in first, otherwise what went wrong."""
    asked = _now(*(k for k, v in want.items() if v is None)); end, told = asked + wait, 0
    while time.time() < end:
        if time.time() - told > 2: told = time.time(); _want(alive=int(told), **{k: asked if v is None else v for k, v in want.items()})  # again and again, because the page writes into this file too
        time.sleep(.25); s = status()
        if s[did] >= asked: return ''
        if s[tried] >= asked and not s['busy'] and s['state'] in ('login', 'error'): return 'login' if s['state'] == 'login' else s['note'] or 'the server of the game gave no character'
        if s['state'] in ('off', 'manual'): return 'Path of Building stopped'
    return 'no answer from Path of Building'


def characters(wait=60):
    """The list of characters into the file of the last answer (core.answers)."""
    return _job(wait, 'last_list', 'last_list_ok', characters=None)


def import_of(name, wait=75):
    """One character into that file, also one that is not played yet."""
    return _job(wait, 'last_try', 'last_ok', request=None, character=name)


def take_address():
    """Where the player logs in, once: it goes into their browser and nowhere else, so the file is gone right away."""
    path = os.path.join(core.AUTO, 'login.txt')
    try:
        with open(path, encoding='utf-8') as f: said = f.read()
        if not said.endswith('\n'): return ''  # still being written
        os.remove(path)
    except OSError: return ''
    return said.strip() if said.startswith(LOGIN) and not re.search(r'[\s"\'<>\\^`|]', said.strip()) else ''


def sign_in(show, wait=320):
    """The player logs in on the website of the game. show(address) opens it in their browser. '' when Path of Building has the login, else why not."""
    take_address(); asked = _now('login'); end, told = asked + wait, 0
    while time.time() < end:
        if time.time() - told > 10: told = time.time(); _want(alive=int(told), login=asked)
        if address := take_address(): show(address)
        s = status()
        if s['last_sign_ok'] >= asked: return ''
        if s['last_sign'] >= asked and s['state'] not in ('signing', 'off'): return s['note'] or 'the login did not work'
        if s['state'] in ('off', 'manual'): return 'Path of Building stopped'
        time.sleep(.25)
    return 'nobody logged in'


BY_HAND = 'In Path of Building: Import/Export Build, choose the character, then "Passive Tree and Jewels" or "Items and Skills". One click is enough, both fetch everything.'


def advice(state=None):
    """What the player can do when there is no fresh import, in one line. Empty when all is well."""
    s = state or status()
    return {'off': f'Path of Building is not importing by itself right now. The page starts it ({core.CMD} display), or by hand. {BY_HAND}',
            'manual': f"Imports are by hand here{f', because {by_hand()}' if by_hand() else ''}. {BY_HAND}", 'login': f'The import needs a login: "Log in" on the page, or {core.CMD} login. It opens the website of the game in the browser of the player.',
            'signing': 'The browser is open for the login on the website of the game.',
            'error': f"The last automatic import failed: {s['note']}."}.get(s['state'], '')
