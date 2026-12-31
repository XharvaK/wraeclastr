#!/usr/bin/env python3
"""The Favours of a Ritual: which uniques, omens and orbs lie in that window, and what are they worth? The overlay asks this for each press of its key.

The window shows no names, so the pictures are compared, as for the bag (see bag.py). `coach.py bag --pictures` gets those of the uniques too: about 510
small ones, 11 MB, from the game's own server for pictures. A rare item has the picture of its base, so nothing here can say what it is worth.
"""
import base64, hashlib, json, os, urllib.request
from concurrent.futures import ThreadPoolExecutor

import bag, prices

FOLDER = os.path.join(bag.FOLDER, 'uniques')
SERVER = 'https://web.poecdn.com/'


def size_of(url):
    """(squares wide, squares high) of the thing on that picture. Its address says so."""
    part = url.partition('/image/')[2].partition('/')[0]
    try: d = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))[2]; return int(d['w']), int(d['h'])
    except (ValueError, LookupError, TypeError): return None


def file_of(url): return os.path.join(FOLDER, hashlib.md5(url.encode()).hexdigest()[:12] + '.png')


def pictures(say=print):
    """Gets the pictures of the uniques that are missing."""
    os.makedirs(FOLDER, exist_ok=True); want = [u for u in sorted(set(prices.load().get('pictures', {}).values())) if u.startswith(SERVER) and size_of(u)]
    def get(url):
        if os.path.exists(path := file_of(url)): return True
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; wraeclastr)'}), timeout=20) as r: body = r.read(2_000_000)
        except OSError: return False
        with open(path, 'wb') as f: f.write(body)
        return True
    with ThreadPoolExecutor(4) as pool: have = sum(pool.map(get, want))
    say(f'{have} of {len(want)} uniques have a picture now.' if want else 'The price list has no uniques yet, so there are no pictures of them.'); return have


# ---------- the window ----------

WIDE, HIGH = 12, 10
PLACES = ((-983.5, 410.5, 70.2), (-1048, 406, 75.95))  # from the middle of the screen, from the top, a square, at 1440 high: for a gamepad, for mouse and keyboard
ENOUGH = .7  # of the thin lines between the squares. Things that are larger than one square cover some


def lines_at(gray, left, top, size):
    """How much of the thin lines between the squares is there, when the window stands at that place. They are fainter than those of the bag."""
    seen, off = 0, max(2, round(size / 18))
    if left < off + 1 or top < 0 or left + WIDE * size > gray.width - off - 2 or top + HIGH * size > gray.height: return 0
    for r in range(HIGH):
        for c in range(1, WIDE):
            x, y = round(left + c * size), round(top + r * size); near = lambda x: sum(gray.getpixel((x, y + round(size * k / 8))) for k in range(1, 8)) / 7
            line = max(near(x + d) for d in (-1, 0, 1)); seen += line > near(x - off) + 4 and line > near(x + off) + 4
    return seen / HIGH / (WIDE - 1)


def place(im):
    """(left, top, size of a square) of the Favours on a picture of the whole screen, None when that window is not open."""
    h, gray = im.height, im.convert('L'); best = max(((lines_at(gray, *p), p) for p in ((im.width / 2 + x * h / 1440, y * h / 1440, s * h / 1440) for x, y, s in PLACES)), key=lambda t: t[0])
    return best[1] if best[0] >= ENOUGH else None


# ---------- what lies in it ----------

Q = 16                # points for a square, when two pictures are compared
SURE, APART = 12, 6   # how far off a picture may be, and how much worse the next one has to be. On Jan 1, 2027 the right ones were 3 to 10 off and the next ones 8 to 23 more
_known = {}


def known():
    """{(squares wide, squares high): ([the names with that picture], all pictures below each other, where to look)}. Made once, it takes half a second."""
    from PIL import Image
    if _known: return _known
    by = {}
    for name, url in prices.load().get('pictures', {}).items(): by.setdefault(url, []).append(name)
    groups = {}
    for url, names in by.items():
        if (s := size_of(url)) and os.path.exists(file_of(url)): groups.setdefault(s, []).append((file_of(url), names))
    for (w, h), some in groups.items():
        strip = Image.new('RGB', (w * Q, h * Q * len(some))); mask = Image.new('L', (w * Q, h * Q), 255)
        mask.paste(0, (0, 0, Q // 2, Q // 3)); mask.paste(0, (w * Q - Q // 3, h * Q - Q // 3, w * Q, h * Q))  # the ornaments in the corners of a unique, and the number of a stack
        for i, (path, _) in enumerate(some):
            im = Image.open(path).convert('RGBA'); k = min(w * 48 / im.width, h * 48 / im.height); im = im.resize((round(im.width * k), round(im.height * k)))
            ground = Image.new('RGBA', (w * 48, h * 48), (*bag.BLUE, 255)); ground.alpha_composite(im, ((ground.width - im.width) // 2, (ground.height - im.height) // 2)); strip.paste(ground.convert('RGB').resize((w * Q, h * Q), Image.BOX), (0, i * h * Q))
        _known[w, h] = [names for _, names in some], strip, _below(mask, len(some))
    return _known


def _below(im, n):
    """The same picture n times below each other."""
    from PIL import Image
    out = Image.new(im.mode, (im.width, im.height * n))
    for i in range(n): out.paste(im, (0, i * im.height))
    return out


def unique(part, w, h):
    """(how far off, the names with that picture) for a cut-out of w x h squares, None when nothing fits or two fit about as well."""
    from PIL import Image, ImageChops
    names, strip, mask = known()[w, h]; best, s = [255] * len(names), max(1, round(part.width / w / 38))
    for x, y in ((0, 0), (-s, 0), (s, 0), (0, -s), (0, s)):
        cut = _below(part.crop((x, y, part.width + x, part.height + y)).resize((w * Q, h * Q), Image.BOX), len(names))
        best = [min(a, b) for a, b in zip(best, ImageChops.multiply(ImageChops.difference(strip, cut).convert('L'), mask).resize((1, len(names)), Image.BOX).tobytes())]
        if min(best) > 2 * SURE: return None  # a little to the side changes nothing then
    order = sorted(range(len(names)), key=best.__getitem__); first = best[order[0]]
    return (first, names[order[0]]) if first <= SURE and (len(order) < 2 or best[order[1]] - first >= APART) else None


def price(names, book):
    """(its name, Exalted, is the price shaky) of a unique. The same picture stands for its base and for the one with runes in it, which a Ritual does not offer."""
    rows = {f'{n}, {base}': (n, ex, count) for n, base, ex, count in book['uniques']}; rows = [rows[x] + (', Rune' not in x,) for x in names if x in rows]
    if not rows: return None
    n, ex, count, plain = min(rows, key=lambda r: (not r[3], r[1])); return n, ex, not plain or count < 5


def read(im, book):
    """[(name, Exalted for all of it, is the price shaky, left, top, right, bottom)] of what has a price in the window, None when it is not open."""
    where = place(im)
    if not where: return None
    left, top, size = where; at = lambda r, c: (round(left + c * size), round(top + r * size)); cut = lambda r, c, w, h: im.crop((at(r, c)[0] + 1, at(r, c)[1] + 1, *at(r + h, c + w)))
    full = {(r, c) for r in range(HIGH) for c in range(WIDE) if bag.filled(cut(r, c, 1, 1))}; taken, out = set(), []
    blocks = {(r, c, w, h): {(r + y, c + x) for x in range(w) for y in range(h)} for r, c in full for w, h in known()}
    fits = [b for b, squares in blocks.items() if squares <= full]
    with ThreadPoolExecutor(4) as pool: seen = [(b, f) for b, f in zip(fits, pool.map(lambda b: unique(cut(*b), *b[2:]), fits)) if f]
    for b, (_, names) in sorted(seen, key=lambda x: (-x[0][2] * x[0][3], x[1][0])):  # large ones first: a piece of a staff can look like a ring
        if blocks[b] & taken or not (got := price(names, book)): continue
        taken |= blocks[b]; r, c, w, h = b; out.append((*got, *at(r, c), *at(r + h, c + w)))
    rest = sorted(full - taken)  # pieces of a rare staff among them. The lines go over the things in this window, so they do not tell what is large
    with ThreadPoolExecutor(4) as pool: small = list(pool.map(lambda x: bag.look(cut(*x, 1, 1)), rest))
    for (r, c), f in zip(rest, small):
        if f and f[2] and f[0] in book['stack']: ex, volume = book['stack'][f[0]][:2]; out.append((f[0], ex * f[1], volume < 1, *at(r, c), *at(r + 1, c + 1)))
    return out
