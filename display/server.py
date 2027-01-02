#!/usr/bin/env python3
"""The page: a small local server, no internet service, no API key.

  coach.py display              start it and open the page the way setup was told: full (second monitor), window (small, behind the game), phone or none
  coach.py display --no-window  only serve it
  coach.py display --link       the address, for the phone also as a picture to scan
  coach.py display --stop       close it

It starts Path of Building without a window (hidden.py) with the import timer, and watches the file it saves an import in. When an import
lands, NOW.md is written again and the page updates. While the player has Path of Building open, the hidden one is closed, because the two
would share one login. It also follows the game's own log: a town reached, a level and a death each ask for an import.

Who can open the page: programs on this PC. With phone = true in player/settings.toml also devices on the home network, but only with the
secret in the link. Without it the server answers nothing at all. Buttons on the page can change the act, close or put away a line, start
Path of Building, search the market for a line that offers it, write the loot filter, or open a market link. Nothing reaches the game.
It ends a few minutes after the page was closed.
"""
import argparse, glob, hashlib, hmac, http.client, json, os, re, socket, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import bag, card, engine as engine_, core, diary, farm, gamelog, hunt, imports, loot_filter, now, prices, roster, shop, sync, verdict  # noqa: E402
import hidden, pc  # noqa: E402

PORT = int(os.environ.get('WRAECLASTR_PORT') or core.settings()['display']['port'])
SPAN = 8  # ports to try from there on
LOG = os.path.join(core.AUTO, 'display.log')
WINDOW = os.path.join(core.AUTO, 'window.json')  # the port the open window looks at
WELCOME = os.path.join(core.AUTO, 'welcome.json')  # the first look at the page is over
IDLE_LIMIT = 240  # seconds without a page asking for data
ANSWERS = 90      # seconds the hidden Path of Building gets to say something


def version():
    """Changes whenever the code or the character does, so an updated page never hides behind an old one that is still running."""
    h = hashlib.sha256(core.hero().encode())
    for f in sorted(glob.glob(os.path.join(ROOT, 'tools', '*.*')) + glob.glob(os.path.join(HERE, '*.*'))):
        if f.endswith(('.py', '.lua', '.html')):
            with open(f, 'rb') as x: h.update(x.read())
    return h.hexdigest()[:12]


HELLO = f'wraeclastr {version()}'
lock, signing, engine_lock = threading.Lock(), threading.Lock(), threading.Lock()
engine, stop = hidden.Hidden(), threading.Event()
cache = dict(stamp=None, body=b'', last_ask=time.time(), page='')


def log(text):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 200_000: os.remove(LOG)
        with open(LOG, 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')
    except OSError: pass


def mtime(path):
    try: return os.path.getmtime(path)
    except OSError: return 0


# ---------- the data of the page ----------

foreign = dict(at=0, there=False)


def somebody_else():
    """Is another Path of Building of this folder open? Every look goes through all programs of the PC, so one in five seconds is enough for the page."""
    if time.time() - foreign['at'] > 5: foreign.update(there=hidden.others(engine.pid), at=time.time())
    return foreign['there']


def state():
    """Rebuilt when the import, the plan, the market cards or a status changed."""
    with lock:
        cache['last_ask'] = time.time()
        snaps, a = imports.snapshots(), sync.status(); mine = somebody_else()
        stamp = (mtime(core.answers()), mtime(core.PLAN) + mtime(core.PROFILE) + mtime(core.SETTINGS), mtime(now.MARKET) + mtime(now.MAPCARD) + mtime(now.BAG) + mtime(now.COPIED) + (time.time() - mtime(now.BAG) < 60) + (time.time() - mtime(now.COPIED) < 60) / 2, mtime(now.CLOSED) + mtime(now.AWAY) + mtime(engine_.STATS) + mtime(card.FILE), snaps[-1] if snaps else '',
                 a['state'], a['note'], now.watching(), mine, int(time.time() / 60), follow(), pc.game_open(), mtime(now.HUNTING) + mtime(now.FILTER) + mtime(now.PATCH), mtime(WELCOME) + mtime(now.STEPS) + mtime(farm.FILE) + mtime(farm.OWN) + mtime(farm.STASH) + mtime(farm.STATE) + mtime(diary.WHY) + mtime(shop.FILE) + mtime(prices.FILE) + mtime(prices.RATES))
        if stamp != cache['stamp']:
            s = now.refresh()
            s['pob'] = 'open' if mine else 'timer' if engine.running() else 'manual' if not sync.automatic() else 'closed'
            mine_ = core.settings(); s['tour'], s['input'], s['log'] = not os.path.exists(WELCOME), mine_['you']['input'], os.path.exists(core.log_file()); s['keys'] = dict(bag=mine_['bag']['key'], copy=mine_['item']['copy'] is True, can=core.WINDOWS)
            s['game'], s['rev'] = stamp[11], HELLO  # when rev changes, the page loads itself again inside its window
            cache['body'] = json.dumps(s, ensure_ascii=False).encode('utf-8')
            snaps = imports.snapshots(); busy = s['note'] and 'still writing' in s['note']  # a half-written import is tried again on the next ask
            cache['stamp'] = None if busy else stamp[:4] + (snaps[-1] if snaps else '',) + stamp[5:]
        return cache['body']


asked, wanted = 0, 0  # the last import the log asked for, and when the next one is due
GAP = 60  # seconds between two of them


def follow():
    """New lines in the game's log. In town after a map or a zone, after a level and after a death the character has changed, so ask for it."""
    global asked, wanted
    first = gamelog._state['at'] is None; new = gamelog.update()
    if not first and any(e[1] in ('level', 'death') or e[1] == 'area' and gamelog.is_town(e[3]) for e in new): wanted = max(time.time() + 6, asked + GAP)
    if wanted and time.time() >= wanted:
        asked, wanted = time.time(), 0
        if sync.automatic(): sync.ask_soon()
    return len(gamelog._state['events'])


def tell(text, busy=False, **more): core.write_json(now.HUNTING, dict(dict(at=time.time(), text=text, busy=busy), **more))


def search_market(key):
    """The button "Find one": the coach looks, not this page. A search without somebody who knows the player found the wrong things (Dec 29, 2026)."""
    if not core.market_on(): return
    s = now.build(); line = next((x for x in s['heads'] + s['jobs'] if x['key'] == key and x.get('hunt')), None)
    if not line: return
    slot = line['hunt']['slot']; core.write_json(now.WISH, dict(slot=slot, at=time.time(), told=False))
    tell(f"Your coach is looking at your {slot}" if now.watching() else f'Tell your coach: "find me better {slot}"' if slot.endswith('s') else f'Tell your coach: "find me a better {slot}"')


def log_in():
    """The button "Log in": the browser of the player opens on this PC, Path of Building waits for the answer. One at a time."""
    if sync.status()['state'] != 'login' or not signing.acquire(blocking=False): return
    try:
        why = sync.sign_in(pc.open_link)
        if why: log(f'the login: {why}')
        else: sync.ask_soon()
    except Exception as e: log(f'the login: {type(e).__name__}: {e}')
    finally: signing.release()


def look_at_filter():
    """After a real change on the character: would the loot filter look different now? Only a note for the page, it writes nothing for the game."""
    try: offer = loot_filter.check()
    except SystemExit as e: log(f'filter: {e}'); offer = None
    if offer == core.read_json(now.FILTER, None): return
    if offer: core.write_json(now.FILTER, offer)
    elif os.path.exists(now.FILTER): os.remove(now.FILTER)


def update_filter():
    """The "Update it" button: the player's yes."""
    if not core.read_json(now.FILTER, None): return
    loot_filter.install(); os.remove(now.FILTER); log('loot filter updated')
    tell('Updated. In the game: Options, Game, then the reload button next to Item Filter', at=time.time() + 180, title='Loot filter')


def switch(hands, what):
    """The answers from the introduction: what the player plays with, the key for the bag, and copied items. Each is a click of theirs."""
    s = core.settings()
    if hands: core.save_settings({**s, 'you': {**s['you'], 'input': hands}})
    elif what == 'copy': core.save_settings({**s, 'item': {**s['item'], 'copy': True}})
    elif what == 'bag':
        core.save_settings({**s, 'bag': {**s['bag'], 'key': s['bag']['key'] or 'Home'}})
        if not os.path.exists(bag.INDEX): threading.Thread(target=lambda: bag.pictures(log), daemon=True).start()  # the bag is read by the pictures of the items


def look_into_the_bag(window):
    try:
        odd = []; found = bag.read(pc.picture_of(window), odd); bag.show(found, odd)
        if found and time.time() - prices.load()['at'] > HOUR + AGAIN:  # not while the hourly look is about to get them
            try: prices.fetch(); bag.show(found, odd, False)  # the same look, only with new prices
            except (Exception, SystemExit) as e: log(f'bag prices: {type(e).__name__}: {e}')
    except Exception as e: log(f'bag: {type(e).__name__}: {e}'); bag.say('That did not work', ['The picture of the bag could not be read. Tell your coach.'])


def keep_the_key():
    """The key for the bag, for as long as the settings name one. They can change while the page is open."""
    key = lambda: str(core.settings()['bag']['key']).strip()
    while not stop.wait(2):
        if not (mine := key()): continue
        class Until:
            is_set = staticmethod(lambda: stop.is_set() or key() != mine)
            wait = staticmethod(stop.wait)
        try: pc.on_key(mine, Until, look_into_the_bag)
        except Exception as e: log(f'the key for the bag: {type(e).__name__}: {e}'); stop.wait(60)


def keep_the_copies():
    """Items the player copies in the game, for as long as the settings want that. The last one wins when several come at once."""
    on = lambda: core.settings()['item']['copy'] is True
    while not stop.wait(3):
        if not on(): continue
        class Until:
            is_set = staticmethod(lambda: stop.is_set() or not on())
            wait = staticmethod(stop.wait)
        def look(text):
            try: verdict.look(text)
            except (Exception, SystemExit) as e: log(f'a copied item: {type(e).__name__}: {e}'); verdict.show(dict(name='That did not work', word='Not read', tone='junk', note='Tell your coach'))
        try: pc.copied(Until, look)
        except Exception as e: log(f'copied items: {type(e).__name__}: {e}'); stop.wait(60)


def close_board():
    b = now.build()['board']
    if b: core.write_json(now.CLOSED, (core.read_json(now.CLOSED, []) + [b['id']])[-20:])


def step(done):
    """The Done button of a step card, and Back. It names the step, so a double click skips nothing."""
    b = now.build()['board']
    if b and b['kind'] == 'step' and 0 <= done <= b['of']: core.write_json(now.STEPS, dict(id=b['id'], done=done))


def open_card(n):
    """A card's exact listing in the player's normal browser. Nothing but trade links can be opened."""
    b = now.build()['board'] or {}
    link = b['cards'][n - 1]['link'] if b.get('kind') == 'market' and n <= len(b['cards']) else ''
    if link.startswith(hunt.SITE + '/trade2/'): pc.open_link(link)


def set_act(act):
    plan = core.read_json(core.PLAN, None) if os.path.exists(core.PLAN) else {}
    if isinstance(plan, dict): core.write_json(core.PLAN, {**plan, 'act': act}, indent=1)  # one with a typo in it is the coach's to mend


def put_away(key):
    s = now.build()
    if key not in now.away() and key not in [j['key'] for j in s['jobs'] + s['heads']]: return
    now.put_away(key)
    if key.startswith('head:farm:'): farm.refuse(key, 1 if key in now.away() else -1)


# ---------- who may ask what ----------

TREE = {'tree/tree.json': 'application/json', **{f'tree/{n}.webp': 'image/webp' for n in ('icons', 'glows', 'frames', 'hero', 'medals')}}  # made by tools/tree_art.py
POST = re.compile(r"(?:act/([1-7])|open/([1-3])|(close|pob|login|quit|filter|seen|rates)|(away|hunt)/([\w%.:~!*()'-]{1,1200})|step/(\d{1,2})|died/(\d{9,11})/(frozen|hit|swarm|ground)|input/(gamepad|keyboard)|on/(bag|copy))")


def phone_on():
    d = core.settings()['display']
    return d['phone'] is True and len(str(d['secret'])) >= 16


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = 'page', ''

    def reply(self, code, body=b'', kind='application/json; charset=utf-8'):
        self.send_response(code)
        for k, v in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('Referrer-Policy', 'no-referrer'), ('X-Content-Type-Options', 'nosniff')): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def who(self):
        """(where it wants to go, is it a phone). None when it may not ask at all.

        A program on this PC names this PC as the host, so another website cannot pass for it. Everybody else has to know the secret."""
        path, here = self.path.split('?')[0].lstrip('/'), self.client_address[0] in ('127.0.0.1', '::1')
        if here and self.headers.get('Host', '') in (f'127.0.0.1:{PORT}', f'localhost:{PORT}'): return path, False
        secret, slash, rest = path.partition('/')
        if phone_on() and hmac.compare_digest(secret.encode(), str(core.settings()['display']['secret']).encode()): return (rest, True) if slash else ('__redirect__', True)
        return None

    def asked(self):
        """The address for the log, without the secret of the phone."""
        secret = str(core.settings()['display']['secret']); return self.path.replace(secret, '...') if secret else self.path

    def do_GET(self):
        try:
            who = self.who()
            if not who: return self.drop()
            path = who[0]
            if path == '__redirect__':
                self.send_response(301)
                self.send_header('Location', '/' + str(core.settings()['display']['secret']) + '/')
                self.send_header('Content-Length', '0')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            if path == '':
                with open(os.path.join(HERE, 'index.html'), 'rb') as f: return self.reply(200, f.read(), 'text/html; charset=utf-8')
            if path == 'state.json':
                size = self.path.partition('?')[2]
                if re.fullmatch(r'\d+x\d+@[\d.]+', size) and size != cache['page']: cache['page'] = size; log(f'page size {size}')
                return self.reply(200, state())
            if path in TREE:
                with open(os.path.join(core.TREE_ART, path[5:]), 'rb') as f: return self.reply(200, f.read(), TREE[path])
            if m := re.fullmatch(r'bag/([0-9a-f]+\.webp)', path):
                with open(os.path.join(bag.FOLDER, m[1]), 'rb') as f: return self.reply(200, f.read(), 'image/webp')
            if path == 'ring.mp3':
                with open(os.path.join(ROOT, 'assets', 'sounds', 'page.mp3'), 'rb') as f: return self.reply(200, f.read(), 'audio/mpeg')
            if path == 'hello' and not who[1]: return self.reply(200, json.dumps(HELLO).encode())
            self.reply(404)
        except FileNotFoundError: self.reply(404)
        except (Exception, SystemExit) as e:  # the page keeps its last good picture
            log(f'{self.asked()}: {type(e).__name__}: {e}')
            self.reply(500, json.dumps({'error': str(e)}).encode('utf-8'))

    def drop(self):
        """Not even an error page for somebody without the secret."""
        self.close_connection = True

    def do_POST(self):
        try:
            who = self.who()
            if not who: return self.drop()
            if self.headers.get('X-Display') != '1': return self.reply(403)  # the header keeps other websites from pressing buttons here
            m = POST.fullmatch(who[0]) if who[0] != '__redirect__' else None
            if not m or who[1] and (m[2] or m[3] in ('quit', 'pob', 'login') or m[10]): return self.reply(404)  # those are for this PC
            if m[3] == 'quit': stop.set(); return self.reply(200, b'{}')  # a newer page takes over
            if m[3] == 'pob':
                if sync.automatic():
                    with engine_lock: engine.start()
            elif m[3] == 'seen': core.write_json(WELCOME, dict(at=time.time()))
            elif m[3] == 'rates': get_rates(60, 300)  # half a second. Before the lock, so that a slow answer holds nobody up
            elif m[3] == 'login': threading.Thread(target=log_in, daemon=True).start()
            else:
                with lock:
                    if m[1]: set_act(int(m[1]))
                    elif m[2]: open_card(int(m[2]))
                    elif m[3] == 'close': close_board()
                    elif m[3] == 'filter': update_filter()
                    elif m[6]: step(int(m[6]))
                    elif m[7]: diary.died(m[8], int(m[7]))
                    elif m[9] or m[10]: switch(m[9], m[10])
                    elif m[4] == 'hunt': search_market(unquote(m[5]))
                    else: put_away(unquote(m[5]))
            self.reply(200, state())
        except (Exception, SystemExit) as e:
            log(f'{self.asked()}: {type(e).__name__}: {e}')
            self.reply(500)

    def log_message(self, *a): pass


# ---------- while the page is open ----------

def keep_syncing(turn):
    """Keep the hidden Path of Building running and step aside for any other of the same folder. turn remembers when to try again."""
    if not sync.automatic(): return
    with engine_lock:
        if hidden.others(engine.pid):
            if engine.running(): log('Another Path of Building was opened from this folder, so the hidden one closes'); engine.stop(sync.ask_quit); turn['started'] = 0
        elif engine.running():
            if time.time() - engine.since > ANSWERS and sync.status()['state'] == 'off':  # it runs, but the timer inside never spoke
                engine.stop(sync.ask_quit); turn['silent'] += 1; turn['started'] = 0
                log(f"the hidden Path of Building does not answer ({turn['silent']})")
                said = sync.last_words(engine.since)
                if turn['silent'] >= 2: sync.give_up(f"Path of Building does not answer without a window here{f' ({said})' if said else ''}")
        elif turn.get('started') and sync.status()['beat'] < int(turn['started']):
            turn['silent'] += 1; said = sync.last_words(turn['started']); turn['started'] = 0
            log(f"the hidden Path of Building exited before answering ({turn['silent']})")
            if turn['silent'] >= 2: sync.give_up(f"Path of Building does not answer without a window here{f' ({said})' if said else ''}")
        elif time.time() > turn['again']:
            if turn.get('started'): turn['silent'] = 0; turn['started'] = 0
            turn['again'] = time.time() + 60
            why = hidden.why_not()
            if why: sync.give_up(why); return log(f'imports go by hand: {why}')
            if engine.start(): turn['started'] = engine.since; log('started Path of Building without a window')


rates_due = 0
HOUR, AGAIN = 3600, 600  # seconds between two looks at the prices, and after one that failed


def get_rates(old, list_old):
    """New rates when those there are older than old seconds, then the price list when that is older than list_old. What fails stays as it was."""
    global rates_due
    if prices.solo(): return
    d = core.read_json(prices.RATES, {})
    if d.get('league') != prices.league() or time.time() - d.get('looked', 0) >= old:
        try: rates_due = prices.rates_due(prices.fetch_rates())
        except Exception as e: log(f'the rates: {type(e).__name__}: {e}')
    if time.time() - prices.load()['at'] > list_old:
        try: prices.fetch()
        except (Exception, SystemExit) as e: log(f'the price list: {type(e).__name__}: {e}')


def look_at_rates():
    """What the orbs are worth against each other, and the whole price list for the bag, the signals and the log of prices: when a new hour is due, and only in maps.
    In a thread, so a slow answer holds nothing up."""
    global rates_due
    if time.time() < rates_due: return
    rates_due = time.time() + AGAIN
    if prices.solo() or now.where()[0] < core.ENDGAME: return
    due = prices.rates_due(core.read_json(prices.RATES, {}))
    if due > time.time(): rates_due = due; return
    threading.Thread(target=lambda: get_rates(0, HOUR - 300), daemon=True).start()


def keep_going():
    """Sync, count again after an import, look at the filter, and see whether market finds are still for sale."""
    beat, looked, counted, rest, dressed, written, priced, turn = 0, time.time(), None, 0, None, None, 0, dict(again=0, silent=0, started=0)
    while not stop.wait(3):
        try:
            with engine_lock:
                if hidden.paused() and engine.running(): log('Path of Building gets a new version, so the hidden one closes'); engine.stop(sync.ask_quit); turn['started'] = 0
            if time.time() - cache['last_ask'] > 30: continue
            if time.time() - beat > 20: sync.display_is_open(); beat = time.time()
            keep_syncing(turn)
            plan_ = core.read_json(core.PLAN, {})
            stand = (mtime(imports.LAST), mtime(core.PROFILE), mtime(now.AWAY), plan_.get('act'),
                     tuple(w.get('target') for w in plan_.get('next_passives') or [] if isinstance(w, dict)),
                     tuple(plan_.get('muted') or []), len(gamelog._state['events']))
            if stand != counted and time.time() > rest and imports.newest() and not roster.switched():  # does nothing when only XP changed. Nor for somebody who is not played any more: the next page waits for this one to end
                trouble = now.count_again()
                if trouble: log(f'the numbers: {trouble}'); rest = time.time() + 300
                else: counted = stand
            who = (now.stats_body(), mtime(os.path.join(os.path.expanduser(core.settings()['game']['filters'] or '-'), loot_filter.title() + '.filter')))
            if who != dressed and imports.newest(): dressed = who; look_at_filter()
            if imports.newest(): look_at_rates()
            if (seen := len(gamelog._state['events'])) != written: written = seen; diary.runs()
            if time.time() - priced > shop.pause() and pc.game_open(): priced = time.time(); look_at_the_shop()
            if time.time() - looked > 600: looked = time.time(); check_market()  # seldom, those calls are missing for the next hunt
        except (Exception, SystemExit) as e: log(f'keep_going: {type(e).__name__}: {e}')
    with engine_lock: engine.stop(sync.ask_quit)


def look_at_the_shop():
    """What similar ones ask now, for one thing the player has for sale."""
    x = shop.due()
    if not x: return
    try: shop.check(x)
    except hunt.Stop: pass  # the market wants a pause, another time


def check_market():
    m = core.read_json(now.MARKET, {})
    cards = [k for k in m.get('cards') or [] if k.get('state') == 'open']
    if not cards or not core.market_on() or m.get('id') in core.read_json(now.CLOSED, []) or time.time() - m.get('at', 0) > 1800: return
    try: alive = hunt.still_there(cards)
    except hunt.Stop: return  # the market wants a pause, the cards stay as they are
    if all(alive.values()): return
    fresh = core.read_json(now.MARKET, {})
    if fresh.get('id') != m['id']: return
    for k in fresh['cards']:
        if alive.get(k['id']) is False: k['state'] = 'sold'
    core.write_json(now.MARKET, fresh, indent=1)


# ---------- start and stop ----------

def port_open(port):
    """Does a program listen there? A free port in the range that the system hands out can be connected to itself, that does not count."""
    with socket.socket() as c:
        c.settimeout(0.2)
        return c.connect_ex(('127.0.0.1', port)) == 0 and c.getsockname() != c.getpeername()


def who_is_there(port):
    """What a page server on that port says: its hello, '' for something else, None when the port is free."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/hello', timeout=1) as r: return str(json.loads(r.read()))
    except (urllib.error.HTTPError, ValueError): return ''
    except (OSError, http.client.HTTPException): return '' if port_open(port) else None  # the second one: our own question came back, see port_open


def look_around():
    with ThreadPoolExecutor(SPAN) as pool: return dict(zip(range(PORT, PORT + SPAN), pool.map(who_is_there, range(PORT, PORT + SPAN))))


def quit_others(found, but=None):
    """Ask every page of ours on these ports to go, except one that says but. The ports that are free now."""
    gone = []
    for port, there in found.items():
        if not there or not there.startswith('wraeclastr') or there == but: continue
        try: urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/quit', method='POST', headers={'X-Display': '1'}), timeout=2).close()
        except (OSError, http.client.HTTPException): pass
        for _ in range(60):  # it closes its Path of Building first. Two at the same moment would both obey the same "quit"
            time.sleep(0.25)
            if not port_open(port): found[port] = None; gone.append(port); break
    return gone


def running_port():
    """The port where the page of this player is served right now, or None."""
    if who_is_there(PORT) == HELLO: return PORT  # nearly always. A free port takes Windows a second to deny
    return next((p for p, there in look_around().items() if there == HELLO), None)


def address(port): return f'http://127.0.0.1:{port}/'
def phone_address(port): return f"http://{pc.lan_address() or 'this-pc'}:{port}/{core.settings()['display']['secret']}/" if phone_on() else ''


def _detached_windows(cmd):
    """Start cmd through WMI (WmiPrvSE.exe) so an assistant's shell cleanup cannot kill the display server when its command exits."""
    if any(k in os.environ for k in ('WRAECLASTR_PLAYER', 'WRAECLASTR_PORT', 'WRAECLASTR_HOST', 'WRAECLASTR_GUARD')): return False
    ps = lambda s: "'" + s.replace("'", "''") + "'"
    script = (f"$si=New-CimInstance -ClassName Win32_ProcessStartup -Property @{{ShowWindow=[uint16]0}} -ClientOnly;"
              f"$r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine={ps(subprocess.list2cmdline(cmd))};CurrentDirectory={ps(ROOT)};ProcessStartupInformation=$si}};"
              f"exit ([int]$r.ReturnValue)")
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=core.HIDDEN, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError): return False


def start_another(*args):
    """The page as a program of its own. It asks the ones that are running to go."""
    exe = sys.executable
    if core.WINDOWS and os.path.exists(w := os.path.join(os.path.dirname(exe), 'pythonw.exe')): exe = w
    cmd = [exe, os.path.abspath(__file__), *args]
    if core.WINDOWS and _detached_windows(cmd): return
    how = dict(creationflags=core.HIDDEN | 0x00000200) if core.WINDOWS else dict(start_new_session=True)
    subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **how)


def start_in_background():
    """For a coach's command that wants to end. The port, or None when the page did not come up."""
    port = running_port()
    if port: return port
    start_another(); end = time.time() + 25
    while time.time() < end:
        time.sleep(0.5)
        if port := running_port(): return port
    return None


def show_link():
    port = running_port() or PORT
    print(f'On this PC: {address(port)}')
    link = phone_address(port)
    if not link: return print('For the phone: switched off. Setup can switch it on.')
    print(f'On a phone in the same home network: {link}\nWhoever has this link can see the page, so keep it to yourself.')
    try: import segno
    except ImportError: return
    segno.make(link, error='l').terminal(compact=True)


def serve(window=True):
    global PORT
    if not core.ready(): raise SystemExit(core.not_ready())
    found, last = look_around(), core.read_json(WINDOW, {}).get('port')
    gone = quit_others(found, but=HELLO)
    free = [p for p, there in found.items() if there is None]
    mode = core.settings()['display']['mode']; window = window and mode in ('full', 'window')
    like = [last, *gone] if window else [*gone, last]  # an open window, or a phone, goes on looking at the same port
    PORT = next((p for p, there in found.items() if there == HELLO), None) or next((p for p in like if p in free), next(iter(free), PORT))
    if found.get(PORT) == HELLO:
        if window and not pc.our_window(): pc.open_window(address(PORT), mode, log)
        return
    ThreadingHTTPServer.request_queue_size = 32  # the pictures of a full bag come at once
    server = ThreadingHTTPServer(((os.environ.get('WRAECLASTR_HOST') or '0.0.0.0') if phone_on() else '127.0.0.1', PORT), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    keeper = threading.Thread(target=keep_going, daemon=True); keeper.start()
    if core.WINDOWS: threading.Thread(target=keep_the_key, daemon=True).start(); threading.Thread(target=keep_the_copies, daemon=True).start()
    if window:
        old = pc.our_window()
        if old and last == PORT: log('restarted, the window stays')  # no new window, so nothing takes the focus
        else:
            if old: pc.close_window(); time.sleep(2)
            pc.open_window(address(PORT), mode, log)
        core.write_json(WINDOW, dict(port=PORT))
    cache['last_ask'] = time.time(); patient, again = mode in ('phone', 'none'), 0  # a phone sleeps between two looks, so the page waits for it while the game runs
    while not stop.is_set() and (time.time() - cache['last_ask'] < IDLE_LIMIT or patient and pc.game_open()):
        time.sleep(1)
        if time.time() > again and roster.switched():  # everything in memory is about the one before, so a new page takes over, on the same port
            again = time.time() + 60; log(f"{core.settings()['you']['playing']} is played now"); start_another(*([] if window else ['--no-window']))
    stop.set()
    with engine_lock: engine.stop(sync.ask_quit)
    keeper.join(12)
    server.shutdown()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='coach.py display', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--no-window', action='store_true'); ap.add_argument('--link', action='store_true'); ap.add_argument('--stop', action='store_true'); a = ap.parse_args(argv)
    if a.link: core.utf8(); return show_link()
    if a.stop: return print('Closed.' if quit_others(look_around()) else 'It was not running.')
    try: serve(not a.no_window)
    except (Exception, SystemExit) as e:
        log(f'stopped: {type(e).__name__}: {e}')
        raise


if __name__ == '__main__': main()
