"""Talks to the timer that display/pob_auto.lua adds to Path of Building. Two small text files, no login data.

want.txt goes to Path of Building (is the page open, how often, import now please), status.txt comes back. With sync = "manual" in
player/settings.toml, or where Path of Building cannot run by itself, the player presses Import and everything follows within seconds.
"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

EVERY = 300  # seconds between automatic imports


def _read(name):
    out = {}
    try:
        with open(os.path.join(core.AUTO, name), encoding='utf-8', errors='replace') as f:
            for line in f:
                k, eq, v = line.rstrip('\n').partition('=')
                if eq: out[k] = v
    except OSError: pass
    return out


def _want(**new):
    d = {**_read('want.txt'), 'character': core.character(), **new, 'every': EVERY}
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
    _want(request=int(time.time()))


def ask_quit():
    """For the Path of Building without a window only: close by yourself."""
    _want(quit=int(time.time()))


def status():
    """state: off (Path of Building is not running with the timer), manual, starting, ok, error or login."""
    s = _read('status.txt')
    num = lambda k: int(s[k]) if s.get(k, '').isdigit() else 0
    alive = time.time() - num('beat') < 30
    return dict(state=s.get('state', 'off') if alive else 'off' if automatic() else 'manual', note=s.get('note', '') if alive else '', last_try=num('last_try'), last_ok=num('last_ok'), every=EVERY)


def last_words(since):
    """The error Path of Building wrote down since then, '' for none. It counts even when nothing came after it."""
    s = _read('status.txt')
    return s.get('note', '') if s.get('state') == 'error' and s.get('beat', '').isdigit() and int(s['beat']) >= since - 1 else ''


def import_now(wait=8.0, fresh_for=45):
    """Ask for an import and wait for it. True when the data is fresh, False when Path of Building could not deliver."""
    s = status()
    if s['state'] in ('off', 'manual', 'login'): return False
    if time.time() - s['last_ok'] < fresh_for: return True
    asked = int(time.time()); _want(request=asked)
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.25)
        s = status()
        if s['last_ok'] >= asked: return True
        if s['last_try'] >= asked and s['state'] in ('error', 'login'): return False
    return False


BY_HAND = 'In Path of Building: Import/Export Build, choose the character, then "Passive Tree and Jewels" or "Items and Skills". One click is enough, both fetch everything.'


def advice(state=None):
    """What the player can do when there is no fresh import, in one line. Empty when all is well."""
    s = state or status()
    return {'off': f'Path of Building is not importing by itself right now. The page starts it ({core.CMD} display), or by hand. {BY_HAND}',
            'manual': f"Imports are by hand here{f', because {by_hand()}' if by_hand() else ''}. {BY_HAND}", 'login': 'Path of Building wants a new login: open it, Import/Export Build, "Authorize with Path of Exile".',
            'error': f"The last automatic import failed: {s['note']}."}.get(s['state'], '')
