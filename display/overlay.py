#!/usr/bin/env python3
"""PROTOTYPE. The page's best parts inside the game: see-through pictures on top of it that take no click and no key press. Windows only.

  coach.py overlay                start it. It shows itself only while the game is in front
  coach.py overlay --key Insert   another key, for this start
  coach.py overlay --pad          a gamepad too: both sticks pressed together do what the key does
  coach.py overlay --demo         everything once, over whatever is on the screen, 20 seconds
  coach.py overlay --stop         ends it

One key does two things. A tap looks at the screen once and puts a price next to everything that has one: the choices of a list, what is in the bag, and the
Favours of a Ritual, uniques too when `coach.py bag --pictures` got their pictures.
With an item open it reads that instead, and says whether to wear it and what it sells for: no pointer and no copying, so it works with a gamepad.
The prices go when the list does: with the button, the key or the click that closes it, or with another tap. Holding it shows the rates top left and what is next bottom left, and letting go hides it all.
By itself it shows only: an item you copied, a map the coach looked at, a new level, a line from the coach, and what was sold.

It is a program of its own next to the game: it reads nothing of the game's memory, changes none of its files, presses no key and clicks nothing. It looks at
the screen once for each press by hand, as GGG's rules for tools ask, and that picture stays on this PC. While prices stand there it asks Windows which
buttons and keys are down, only to notice that the list was closed, and keeps nothing of it. The game has to run in a window without a border.
"""
import argparse, ctypes, difflib, json, os, re, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'tools')]
import bag, core, favours, now, paint, pc, prices, shop, tooltip, verdict  # noqa: E402

LOOK = core.Mine('auto', 'overlay.png')  # the last picture of the screen
CLOSE = core.Mine('auto', 'overlay_item.png')  # the part of it with the item, larger
STOP = core.Mine('auto', 'overlay.stop')
HOLD = .3        # seconds after which a press is a hold
STAYS = 30       # seconds the prices stay when a gamepad is in use that Windows does not show us, so nobody hears the button that closes the list
WALK = .5        # seconds a stick or the cross is held until it is walking or scrolling, and no longer a step to the next choice
LOW = 330        # how far above the lower edge the list ends, on a screen 1440 high: the globe with the life is below it
SMALL = .75      # the two corners against the sizes in paint.py
NEAR = 12        # how close the picture of a small thing has to be where a line next to it is covered. Up to that it is no piece of a large one
TRADED = 1       # Divine a day. Below that hardly anybody buys the thing, and its price may be anything
STICKS = 0x00C0  # both sticks pressed, as Windows numbers the buttons of a gamepad
CROSS = 0x000F   # its four directions
QUIET = {*range(0x10, 0x13), *range(0xA0, 0xA6), 0x14, 0x5B, 0x5C, 0x90, 0x91, *range(0xC3, 0xDB)}  # Shift, Ctrl, Alt and the like close nothing. The last ones are a gamepad that Windows shows as keys


# ---------- what has a price on the screen ----------

class Reader:
    """Windows' own text recognition, started once, because starting takes longer than reading."""

    def __init__(self): self.p, self.lock = None, threading.Lock()

    def start(self):
        if self.p and self.p.poll() is None: return True
        self.p = subprocess.Popen(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(HERE, 'read_text.ps1')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=core.HIDDEN)
        return json.loads(self.p.stdout.readline() or b'"none"') == 'ready'

    def read(self, path):
        with self.lock:
            if not self.start(): return []
            self.p.stdin.write((os.path.abspath(path) + '\n').encode()); self.p.stdin.flush(); return json.loads(self.p.stdout.readline() or b'[]')

    def close(self):
        if self.p and self.p.poll() is None: self.p.stdin.close()


COUNT = re.compile(r'^\s*([0-9]{1,3}|[lIi|])\s*[xX×]\s+')  # "3x ", and "lx " or "IX " where the reader took a 1 for a letter
plain = lambda t: re.sub(r'[^a-z0-9 ]', '', t.lower().replace('’', "'")).strip()


def named(text, names):
    """(name in the price list, how many) of a line on the screen, None when it is not the name of a thing with a price. names: {plain name: name}"""
    m = COUNT.match(text); n = int(m[1]) if m and m[1].isdigit() else 1; what = plain(text[m.end():] if m else text)
    if len(what) < 5: return None
    if what in names: return names[what], n
    if '(' in text or re.search(r'\d', what): return None  # "(Level 18)" and "(Level 19)" are one letter apart and not the same thing
    near = difflib.get_close_matches(what, names, 1, .9); return (names[near[0]], n) if near and near[0][:3] == what[:3] else None


def rewards(lines, book):
    """[(what it is worth in Exalted, name, how many, its line)] of the lines that name something with a price."""
    names = {plain(k): k for k in book['stack']}; out = []; quest = [l for l in lines if plain(l[0]) == 'quest item']
    for l in lines:
        if any(0 < q[2] - l[2] < 5 * (l[4] - l[2]) and q[1] < l[3] and q[3] > l[1] for q in quest): continue  # the name above "Quest Item"
        if got := named(l[0], names): out.append((book['stack'][got[0]][0] * got[1], *got, l))
    return out


def shaky(name, book): return book['stack'][name][1] < TRADED


def large(gray, where):
    """The squares under things that are larger than one: their picture covers the thin line to the next square. A piece of a sword looks like many a small thing."""
    left, top, size = where; off, out = max(2, round(size / 18)), set()
    for r in range(bag.HIGH):
        for c in range(bag.WIDE):
            for down in (0, 1):
                if r + down >= bag.HIGH or c + 1 - down >= bag.WIDE: continue
                seen = 0
                for k in range(1, 16):
                    x, y = (round(left + c * size + size * k / 16), round(top + (r + 1) * size)) if down else (round(left + (c + 1) * size), round(top + r * size + size * k / 16))
                    at = lambda d: gray.getpixel((x, y + d) if down else (x + d, y)); seen += max(at(-1), at(0), at(1)) > max(at(-off), at(off)) + 4
                if seen <= 11: out |= {(r, c), (r + down, c + 1 - down)}
    return out


def in_bag(im, book):
    """([(worth, left, top, right, bottom of its square, is the price shaky)], what all of it is worth or 0 when a stack could not be counted, where the bag is) for a picture of the whole screen."""
    where = bag.place(im)
    if not where: return [], 0, None
    left, top, size = where; big = large(im.convert('L'), where); full = [(r, c, cell) for r, c, cell in bag.cells(im) if bag.filled(cell)]; out = []
    def look(x): got = bag.look(x[2]); return got if x[:2] not in big or got and got[2] and bag.match(x[2])[0][0] <= NEAR else None  # an orb can reach over the line as well: Jan 1, 2027, 19 Exalted Orbs without a price
    with ThreadPoolExecutor(4) as pool: found = list(pool.map(look, full))
    for (r, c, _), f in zip(full, found):
        if f and f[2] and f[0] in book['stack']: out.append((book['stack'][f[0]][0] * f[1], left + c * size, top + r * size, left + (c + 1) * size, top + (r + 1) * size, shaky(f[0], book)))
    return out, 0 if any(f and not f[2] for f in found) else sum(x[0] for x in out if not x[5]), where


def covered(lines, where):
    """Does the text about an item lie over the bag? Then what is under it is not counted, and a sum would be too small. A number on a stack is short, such a line is not."""
    left, top, size = where; return any(x1 - x0 > 2.2 * size and x1 > left and x0 < left + bag.WIDE * size and y1 > top and y0 < top + bag.HIGH * size for _, x0, y0, x1, y1 in lines)


def tags(P, im, lines, book):
    """[(picture, its shadow, left, top)] of everything a tap shows."""
    chaos = (book['stack'].get('Chaos Orb') or [15])[0]; out = []; listed = rewards(lines, book); best = max((x[0] for x in listed if not shaky(x[1], book)), default=0)
    ends = [l[3] for *_, l in listed if COUNT.match(l[0])]
    for worth, name, _, (text, x0, y0, x1, y1) in listed:
        lost = not COUNT.match(text) and any(abs(e - x1) < P.u(16) for e in ends); x0 -= P.u(34) if lost else 0  # a line of the same list whose "3x" was not read
        doubt = lost or shaky(name, book); pic, m = P.tag(*paint.split(worth, book), best=len(listed) > 1 and worth == best and not doubt, shaky=doubt); w, h = pic.width - 2 * m, pic.height - 2 * m; gap = P.u(14)
        x = x0 - gap - w if x0 - gap - w > 0 else x1 + gap; out.append((pic, m, x, (y0 + y1 - h) / 2))
    found, total, where = in_bag(im, book)
    for worth, x0, y0, x1, y1, doubt in found:
        if worth < 1: continue  # nobody picks up a tag for that
        pic, m = P.tag(*paint.split(worth, book), best=worth >= chaos and not doubt, small=True, shaky=doubt); out.append((pic, m, x1 - (pic.width - 2 * m), y1 - (pic.height - 2 * m)))
    if total >= 1 and not covered(lines, where): pic, m = P.tag(*paint.split(total, book), best=True); out.append((pic, m, where[0], where[1] - (pic.height - 2 * m) - P.u(10)))
    return out


def favour_tags(P, found, book):
    """The same for the Favours of a Ritual, on the lower right corner of each. Also what is worth less than an Exalted Orb, so that no tag means: not known."""
    chaos = (book['stack'].get('Chaos Orb') or [15])[0]; best = max((x[1] for x in found if not x[2]), default=0); out = []
    for name, worth, doubt, _, _, x1, y1 in found:
        pic, m = P.tag(*paint.split(worth, book), best=worth == best >= chaos and not doubt, small=True, shaky=doubt); out.append((pic, m, x1 - (pic.width - 2 * m), y1 - (pic.height - 2 * m)))
    return out


def doubted(card, unread):
    """A verdict about an item with a line that could not be read: said on the card, and never "worth nothing"."""
    if not unread: return card
    c = dict(card, watch=[f'Not read: {unread[0]}', *(card.get('watch') or [])][:2])
    if c.get('word') == 'Vendor it': c.update(word='Not sure', tone='keep', price='', coin=None, note='One line is missing')
    elif c.get('word') == 'Sell it': c['more'] = True
    return c


# ---------- windows that are only a picture ----------

if core.WINDOWS:
    from ctypes import wintypes
    u32, g32 = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('gdi32', use_last_error=True); P_ = ctypes.POINTER; H = wintypes.HANDLE

    class BLEND(ctypes.Structure): _fields_ = [('op', ctypes.c_byte), ('flags', ctypes.c_byte), ('alpha', ctypes.c_ubyte), ('format', ctypes.c_byte)]
    class HEAD(ctypes.Structure): _fields_ = [('size', wintypes.DWORD), ('w', wintypes.LONG), ('h', wintypes.LONG), ('planes', wintypes.WORD), ('bits', wintypes.WORD), ('rest', wintypes.DWORD * 6)]
    class PAD(ctypes.Structure): _fields_ = [('packet', wintypes.DWORD), ('buttons', wintypes.WORD), ('lt', ctypes.c_ubyte), ('rt', ctypes.c_ubyte), ('lx', ctypes.c_short), ('ly', ctypes.c_short), ('rx', ctypes.c_short), ('ry', ctypes.c_short)]
    for f, back, args in ((u32.CreateWindowExW, H, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [H] * 4), (u32.ShowWindow, wintypes.BOOL, [H, ctypes.c_int]), (u32.DestroyWindow, wintypes.BOOL, [H]),
                          (u32.UpdateLayeredWindow, wintypes.BOOL, [H, H, P_(wintypes.POINT), P_(wintypes.SIZE), H, P_(wintypes.POINT), wintypes.DWORD, P_(BLEND), wintypes.DWORD]), (u32.GetDC, H, [H]), (u32.ReleaseDC, ctypes.c_int, [H, H]),
                          (u32.SetWindowPos, wintypes.BOOL, [H, H] + [ctypes.c_int] * 4 + [wintypes.UINT]), (u32.GetAsyncKeyState, ctypes.c_short, [ctypes.c_int]), (g32.CreateCompatibleDC, H, [H]), (g32.DeleteDC, wintypes.BOOL, [H]), (g32.DeleteObject, wintypes.BOOL, [H]),
                          (g32.SelectObject, H, [H, H]), (g32.CreateDIBSection, H, [H, P_(HEAD), wintypes.UINT, P_(ctypes.c_void_p), H, wintypes.DWORD]), (u32.SetThreadDpiAwarenessContext, ctypes.c_void_p, [ctypes.c_void_p])): f.restype, f.argtypes = back, args


class Sheet:
    """One picture over the game. Windows is told that no click, no key and no focus is ever for it."""

    def __init__(self, pic, m, x, y, stays=None, slide=0):
        from PIL import Image, ImageChops
        self.at, self.slide, self.alpha, self.goal, self.until, self.shown = (round(x) - m, round(y) - m), slide, 0, 1, time.time() + stays if stays else None, False
        r, g, b, a = pic.split(); r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b)); self.size = wintypes.SIZE(*pic.size); data = Image.merge('RGBA', (b, g, r, a)).tobytes()
        self.h = u32.CreateWindowExW(0x080800A8, 'Static', 'Wraeclastr overlay', 0x80000000, 0, 0, 1, 1, None, None, None, None)  # layered, see-through for the mouse, on top, never active, in no list of windows
        screen, bits = u32.GetDC(None), ctypes.c_void_p(); self.dc = g32.CreateCompatibleDC(screen); head = HEAD(40, pic.width, -pic.height, 1, 32)
        self.bmp = g32.CreateDIBSection(screen, ctypes.byref(head), 0, ctypes.byref(bits), None, 0); ctypes.memmove(bits, data, len(data)); self.old = g32.SelectObject(self.dc, self.bmp); u32.ReleaseDC(None, screen); self.draw()

    def draw(self):
        ease = 1 - (1 - self.alpha) ** 3; at = wintypes.POINT(self.at[0] - round(self.slide * (1 - ease)), self.at[1])
        u32.UpdateLayeredWindow(self.h, None, ctypes.byref(at), ctypes.byref(self.size), self.dc, ctypes.byref(wintypes.POINT()), 0, ctypes.byref(BLEND(0, 0, round(255 * ease), 1)), 2)

    def show(self, on):
        if on != self.shown: self.shown = on; u32.ShowWindow(self.h, 8 if on else 0)  # 8: shown, not activated
        if on: u32.SetWindowPos(self.h, H(-1), 0, 0, 0, 0, 0x0013)

    def step(self, dt):
        """A little further in or out. False when it is gone."""
        if self.until and time.time() > self.until: self.goal = 0
        if self.alpha != self.goal: self.alpha = min(1, self.alpha + dt / .16) if self.goal else max(0, self.alpha - dt / .12); self.draw()
        return bool(self.goal or self.alpha)

    def close(self): u32.DestroyWindow(self.h); g32.SelectObject(self.dc, self.old); g32.DeleteObject(self.bmp); g32.DeleteDC(self.dc)


# ---------- when the list under the prices is gone ----------

class Hands:
    """Tells from the buttons that the list, or the item, is closed. Nobody has to look at the screen for that. A step to the next choice closes no list."""

    def __init__(self, own): self.own, self.before, self.since, self.walked, self.scrolls = own, None, None, False, True  # scrolls: does the list move when the stick is held? A window full of squares does not

    def heard(self, now_, keys, pad=None):
        """'closed', 'step' or None. keys: what is down. pad: (buttons, a trigger pulled, left stick tilted, right stick tilted) or None."""
        buttons, trigger, left, right = pad or (0, False, False, False); step = bool(buttons & CROSS or left)
        down = {k for k in keys if k != self.own and k not in QUIET} | {('pad', i) for i in range(16) if buttons & ~CROSS & 1 << i} | ({'trigger'} if trigger else set()) | ({'right'} if right else set())
        new, first = down - (down if self.before is None else self.before), step and self.since is None and self.before is not None; begun, self.before = self.before is None, down
        if not step: self.since, self.walked = None, False
        elif first or begun: self.since = now_
        if new: return 'closed'
        if step and not self.walked and now_ - self.since > WALK: self.walked = True; return 'closed' if self.scrolls else 'step'
        return 'step' if first else None


class Pads:
    """The gamepad, if Windows shows one. Asking for one that is not there is slow, so that happens every three seconds."""

    def __init__(self):
        self.x, self.n, self.asked = None, None, 0
        try: self.x = ctypes.WinDLL('xinput1_4')
        except OSError: say('no gamepad support in this Windows')

    def state(self):
        if not self.x: return None
        s = PAD()
        if self.n is not None and self.x.XInputGetState(self.n, ctypes.byref(s)) == 0: return s
        self.n = None
        if time.time() - self.asked < 3: return None
        self.asked = time.time(); self.n = next((n for n in range(4) if self.x.XInputGetState(n, ctypes.byref(s)) == 0), None); return s if self.n is not None else None


tilted = lambda x, y: x * x + y * y > 16000 ** 2


# ---------- the program ----------

class Overlay:
    def __init__(self, key='End', pad=False, demo=False):
        self.key, self.pad, self.demo = pc.KEYS[key.lower()], pad, demo; self.reader, self.jobs, self.layers, self.state, self.busy = Reader(), [], {}, None, False
        self.lock, self.seen, self.rect, self.paint, self.end = threading.Lock(), {}, (0, 0, 2560, 1440), paint.Paint(), False; self.level = self.gone = self.beside = None; self.one, self.asked = threading.Lock(), 0; self.open = 0; self.pads, self.still, self.hands = None, False, Hands(self.key)  # still: is the item that was read the one that is open now? open: a number for what the last tap saw, 0 when it is closed

    def put(self, name, sheets):
        """From any thread: what stands there now under that name. The window itself is made by the thread that keeps them."""
        with self.lock: self.jobs.append((name, sheets))

    def news(self, head, text='', pic=None, stays=7): self.put('news', [(*self.paint.whisper(head, text, pic), self.rect[0] + self.paint.u(36), self.rect[1] + self.paint.u(520), stays, self.paint.u(60))])

    # what the page knows

    def fetch(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{core.settings()['display']['port']}/state.json", timeout=3) as r: self.state = json.loads(r.read())
        except (OSError, ValueError): self.state = json.loads(json.dumps(now.refresh(), default=str))  # the page is closed: worked out here

    def follow(self):
        """In a thread: what is new since the last look, and the state for the next time the key is held."""
        while not self.end:
            try:
                self.fetch(); self.whats_new()
                if prices.load()['at'] < time.time() - 3 * 3600 and not prices.solo(): prices.fetch()
            except (Exception, SystemExit) as e: say(f'follow: {type(e).__name__}: {e}')
            for _ in range(16):
                if self.end: return
                self.copied(); time.sleep(.25)

    def fresh(self, name, mark):
        """Is this the first time for that mark? What was there at the start is old."""
        old = self.seen.get(name, mark if not self.demo else None); self.seen[name] = mark; return mark is not None and mark != old

    def copied(self):
        c = core.read_json(now.COPIED, {})
        if not self.fresh('copied', c.get('at')): return
        pic, m = self.paint.verdict(c); point = wintypes.POINT(); u32.GetCursorPos(ctypes.byref(point)); l, t, r, b = self.rect; edge = self.paint.u(60); at = self.beside[0] if self.beside and time.time() - self.beside[1] < 45 else point.x
        self.put('item', [(pic, m, l + edge if at > (l + r) / 2 else r - edge - pic.width + 2 * m, t + self.paint.u(330), self.stays() if self.beside and self.open and self.still else 14, 0)])  # on the other side than the pointer, where the game shows the item

    def whats_new(self):
        s, u = self.state or {}, self.paint.u; said, card, who = s.get('said') or {}, core.read_json(now.MAPCARD, None) or {}, s.get('character') or {}
        level = who.get('level')
        if self.level and level and level > self.level: self.news(f'Level {level}', next((j.get('b', '') for j in s.get('jobs') or [] if j.get('a') == f'Level {level}'), 'A passive point is waiting').partition('. ')[0], paint.medal('Ascend', 96))
        self.level = level or self.level
        if self.fresh('said', said.get('at')) and said: self.news(said['text'], stays=10)
        if self.fresh('map', card.get('id')) and card: self.news(card['title'].partition(': ')[2].capitalize() or card['title'], next(iter(card['lines'][1:] or card['lines']), ''), stays=12)
        sold = max((x for x in shop.book() if (x.get('gone') or {}).get('price')), key=lambda x: x['gone']['at'], default=None)
        if sold and self.fresh('sold', sold['gone']['at']): self.news(f"{sold['name']} sold", shop.said(sold['gone']['price']), paint.icon(paint.files().get(f"{sold['gone']['price'][1].capitalize()} Orb"), u(48)))

    # what the key does

    def warm(self):
        """The pictures of all things are loaded before the first tap, which took five seconds without this."""
        from PIL import Image
        try: bag.look(Image.effect_noise((72, 72), 60).convert('RGB')); prices.load(); tooltip.bases(); tooltip.known(); favours.known()
        except Exception as e: say(f'warm: {type(e).__name__}: {e}')

    def item(self, im, spot):
        """The item that is open, read closely, then the same card as for a copied one. A newer tap takes over: the older one says nothing more."""
        self.asked = mine = self.asked + 1; close = os.fspath(CLOSE)
        def look(pic): pic.save(close, compress_level=1); return self.reader.read(close)
        got = tooltip.read(im, spot, look)
        if not got: return False
        self.beside, self.still = (self.rect[0] + spot['middle'], time.time()), True; say(f"read {got['base']['name']}" + (f", not clear: {'; '.join(got['unread'])}" if got['unread'] else ''))
        def put(card, first=None): return verdict.show(doubted(card, got['unread']), first) if mine == self.asked else first
        def judge():
            with self.one:
                if mine != self.asked: return
                try: verdict.look(got['text'], put)
                except (Exception, SystemExit) as e: say(f'item: {type(e).__name__}: {e}'); self.news('That did not work', 'Tell your coach', stays=4)
        threading.Thread(target=judge, daemon=True).start(); return True

    def stays(self): return None if self.pads and self.pads.n is not None else STAYS

    def tap(self, window):
        """One look at the screen, then the prices, unless the list was closed in the meantime."""
        if self.busy: return
        self.busy = True; self.open = mine = time.time()
        try:
            start = time.time(); im = pc.picture_of(window); path = os.fspath(LOOK); self.beside = None; im.save(path, compress_level=1); book = prices.load()
            if not book['stack']: return self.news('No prices yet', 'They come in a minute')
            with ThreadPoolExecutor(2) as pool: words, ritual = pool.submit(self.reader.read, path), pool.submit(favours.read, im, book); lines = words.result(); spots = tooltip.find(lines); offered = ritual.result()
            self.hands.scrolls = offered is None; opened = bool(spots) and self.item(im, spots[0])
            if opened and offered is None: return
            found = ([] if opened else tags(self.paint, im, lines, book)) + favour_tags(self.paint, offered or [], book)  # with a Favour open: its card, and the prices of the others next to it
            l, t = self.rect[:2]; gems = any(re.search(r'skill level \d+\s*:', x[0], re.I) for x in lines)
            if self.open != mine: return say('closed before the prices were there')
            self.put('tags', [(pic, m, l + x, t + y, self.stays(), 0) for pic, m, x, y in found])
            if offered is not None and not favours.known(): self.news('Uniques have no pictures yet', 'Ask your coach')
            elif not found and not opened: self.news('No prices for skill gems' if gems else 'Nothing with a price here', 'Ask your coach' if gems else '', stays=3)
            say(f'{len(found)} prices in {time.time() - start:.1f} s')
        except Exception as e: say(f'tap: {type(e).__name__}: {e}'); self.news('That did not work', 'Tell your coach', stays=4)
        finally: self.busy = False

    def glance(self):
        """[(picture, its shadow, left, top)] of what holding the key shows: the rates top left, what is next bottom left. The middle of the screen stays free."""
        s, u, (l, t, _, b), out = self.state or {}, self.paint.u, self.rect, []; p = paint.Paint((b - t) * SMALL); rates = (s.get('rates') or {}).get('lines') or []; jobs = [j for j in s.get('jobs') or [] if j.get('kind') != 'done'][:4]
        if rates: out.append((*p.rates(rates), l + u(24), t + u(24)))
        if jobs: pic, m = p.next(jobs); out.append((pic, m, l + u(24), b - u(LOW) - pic.height + 2 * m))
        return out

    def hold(self):
        if not self.state: return self.news('One moment', stays=2)
        self.put('look', [(*x, None, self.paint.u(50)) for x in self.glance()])

    def pressed(self, pad):
        if u32.GetAsyncKeyState(self.key) & 0x8000: return True
        return bool(self.pad and pad and pad.buttons & STICKS == STICKS)

    def watch(self, pad):
        """While something of a tap stands there: is what it belongs to still open?"""
        keys = {k for k in range(1, 0xFF) if u32.GetAsyncKeyState(k) & 0x8000}; said = self.hands.heard(time.time(), keys, pad and (pad.buttons, max(pad.lt, pad.rt) > 60, tilted(pad.lx, pad.ly), tilted(pad.rx, pad.ry)))
        if said == 'closed': self.shut()
        elif said == 'step' and self.beside and self.layers.get('item'):
            self.put('item', []); self.still = False
            if not self.layers.get('tags'): self.open = 0  # the prices of a Ritual stay, for the next one

    def shut(self):
        """It is closed: the prices go, and the card of an item that was read from the screen."""
        self.open = 0
        if self.layers.get('tags'): self.put('tags', [])
        if self.beside and self.layers.get('item'): self.put('item', [])

    def run(self):
        u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)); self.pads = Pads()
        threading.Thread(target=self.reader.start, daemon=True).start(); threading.Thread(target=self.warm, daemon=True).start(); threading.Thread(target=self.follow, daemon=True).start()
        down, held, last, msg, began, looked, front = None, False, time.time(), wintypes.MSG(), time.time(), 0, None; script = self.script() if self.demo else None
        while not (os.path.exists(STOP) or self.demo and time.time() - began > 20):
            t = time.time(); dt, last = t - last, t
            while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1): u32.DispatchMessageW(ctypes.byref(msg))
            if t - looked > .2:
                looked = t; front = pc.game_in_front()
                if front:
                    box = wintypes.RECT(); u32.GetWindowRect(front, ctypes.byref(box)); rect = (box.left, box.top, box.right, box.bottom)
                    if rect != self.rect: self.rect, self.paint = rect, paint.Paint(rect[3] - rect[1])
                for x in (x for l in self.layers.values() for x in l): x.show(bool(front) or self.demo)
            if script: next(script, None)
            elif front:
                pad = self.pads.state(); on = self.pressed(pad)
                if self.open: self.watch(None if on else pad)
                else: self.hands = Hands(self.key)
                if on and down is None: down, held = t, False
                elif on and not held and t - down > HOLD: held = True; self.hold()
                elif not on and down is not None:
                    if held: self.put('look', [])
                    elif self.layers.get('tags') or self.beside and self.open and self.layers.get('item'): self.asked += 1; self.shut()
                    else: threading.Thread(target=self.tap, args=(front,), daemon=True).start()
                    down = None
            elif down is not None: down = None; self.put('look', [])
            with self.lock: jobs, self.jobs = self.jobs, []
            for name, sheets in jobs:
                for x in self.layers.pop(name, []): x.goal = 0; self.layers.setdefault('going', []).append(x)
                self.layers[name] = [Sheet(*s) for s in sheets]
                for x in self.layers[name]: x.show(bool(front) or self.demo)
            for name, l in list(self.layers.items()):
                for x in [x for x in l if not x.step(dt)]: l.remove(x); x.close()
                if not l: del self.layers[name]
            moving = any(x.alpha != x.goal for l in self.layers.values() for x in l); time.sleep(.008 if moving else .02 if front or self.demo else .2)
        self.end = True; self.reader.close()
        for l in self.layers.values():
            for x in l: x.close()

    def script(self):
        """The demo: each thing once, without a key and without a look at the screen."""
        book, start, done = prices.load(), time.time(), set(); mons = [m for m in pc.monitors() if m[4]] or pc.monitors(); self.rect = mons[0][:4]; self.paint = paint.Paint(self.rect[3] - self.rect[1]); l, t = self.rect[:2]
        def once(name, at): fresh = name not in done and time.time() - start > at; fresh and done.add(name); return fresh
        while True:
            if once('news', .5): self.news('Level 93', 'A passive point is waiting', paint.medal('Ascend', 96))
            if once('tags', 4): self.put('tags', [(*self.paint.tag(*paint.split(v, book), best=not i), l + self.paint.u(1500), t + self.paint.u(500 + 70 * i), 5, 0) for i, v in enumerate((680, 95, 24, 8, 1.4))])
            if self.state and once('look', 10): self.hold()
            if once('off', 17): self.put('look', [])
            yield


def say(text):
    """Into a file next to the page's own log."""
    try:
        with open(os.path.join(core.AUTO, 'overlay.log'), 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')
    except OSError: pass


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py overlay', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--key', default='End'); ap.add_argument('--pad', action='store_true'); ap.add_argument('--demo', action='store_true'); ap.add_argument('--stop', action='store_true'); a = ap.parse_args(argv)
    if not core.WINDOWS: raise SystemExit('The overlay only works in Windows so far.')
    if a.key.lower() not in pc.KEYS: raise SystemExit(f'"{a.key}" is no key for this. These are: {", ".join(pc.KEYS)}')
    if a.stop: core.write_json(STOP, {}); return print('It closes in a moment.')
    if not core.ready(): raise SystemExit(core.not_ready())
    if os.path.exists(STOP): os.remove(STOP)
    Overlay(a.key, a.pad, a.demo).run()


if __name__ == '__main__': main()
