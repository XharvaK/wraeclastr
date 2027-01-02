#!/usr/bin/env python3
"""What is in the bag, and what is it worth? One press of a key in the game, one look at the screen, and the page says it.

  coach.py bag --key Home      which key it is. --key off switches it off
  coach.py bag --pictures      gets the pictures of the items (about 640 small ones, 3 MB, from poe.ninja, and for the Favours of a Ritual
                               about 510 uniques, 10 MB, from the game's own server). Again after a new league
  coach.py bag file.png        the same with a picture of the whole screen that is there already

GGG's rules for tools allow one look at the screen for each key that is pressed by hand (https://www.pathofexile.com/developer/docs), so nothing here
looks by itself. The picture is compared on this PC, goes nowhere, and only the last one is kept. It knows what stacks and has a price: orbs, runes,
essences, omens and the like. Gear only shows its modifiers when the pointer is on it, so the bag cannot say what that is worth.
"""
import argparse, collections, hashlib, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, diary, now, prices, trends  # noqa: E402

FOLDER = os.path.join(core.DATA, 'icons')
INDEX = os.path.join(FOLDER, 'index.json')   # {name: file}
LAST = core.Mine('auto', 'bag.png')
N = 32          # a cell and a picture are compared at this size
SURE, APART = 17, 4   # how far off a match may be, and how much worse the next one has to be. With less between them the two have a duel
NEARER = 1.4          # by how much one has to win it
FAINT = 14            # from further off than that there is no duel: Jan 2, 2027, a plain ring (17, the next 17) was The Triskelion Reforged for 45 Exalted, and a right one (16) had the next at 22
NEAR = 12             # how close the picture has to be where a line next to the square is covered. Up to that it is no piece of a larger thing
BLUE = (1, 1, 28)     # the ground under a thing in the bag
WIDE, HIGH = 12, 5
TIERS = {2: 'Greater ', 3: 'Perfect '}

# The digits of the game's font, 8 x 12, as they stand in the corner of a stack.
DIGITS = {'0': '...##....######.##...##.##....####....####....####....####....####....####....#..##..##...####..',
          '2': '.#####..#######..#...##......##......##......##.....##.....###.....##.....##.....###############',
          '3': '..###...#######.##...##.....###....##......####......###.....###.....###.....##....####.####....',
          '4': '.....#......##.....###....####...##.##...##.##...#..##..##..###.########....##......##......###.',
          '5': '..#####..######..#.......##......####.......###......###.....###.....###....###....###..####....',
          '6': '....##....######.##.....##......##......##########...#####....####....####....##.##..##..#####..',
          '7': '##......########.....##.....###.....##.....##......#.......#......##......##.....##.....##......',
          '8': '.#####..##...##.##...##.##...#...####....#####...#.###..##..######...#####...#####...##..#####..',
          '9': '...###....#####..#....#.##....####....#####...##.#######.####.##......##.....##.....###..####...'}


def pictures(say=print):
    """Gets what is missing. The names and the addresses come with the price list."""
    os.makedirs(FOLDER, exist_ok=True); q = urllib.request.quote(prices.league()); where = {}
    def names(t):
        try: d = prices.ask(f'exchange/current/overview?league={q}&type={t}')
        except (OSError, ValueError): return {}
        return {i['name']: i['image'] for i in d['core']['items'] + d.get('items', []) if str(i.get('image')).startswith('https://assets.poe.ninja/')}
    def get(url):
        name = hashlib.md5(url.encode()).hexdigest()[:12] + '.webp'; path = os.path.join(FOLDER, name)
        if not os.path.exists(path):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; wraeclastr)'}), timeout=20) as r: body = r.read(2_000_000)
            except OSError: return url, None
            with open(path, 'wb') as f: f.write(body)
        return url, name
    with ThreadPoolExecutor(4) as pool:
        for d in pool.map(names, prices.STACKS): where.update(d)
        have = dict(pool.map(get, sorted(set(where.values()))))
    index = {**core.read_json(INDEX, {}), **{n: have[u] for n, u in where.items() if have[u]}}
    if index: core.write_json(INDEX, index); _known.clear()
    say(f'{len(index)} items have a picture now.' if index else 'poe.ninja did not answer, so there are no pictures yet. Try again later.')
    return len(index)


# ---------- one cell ----------

_known = {}


def known():
    """(the files, their names, all pictures below each other in one strip)"""
    from PIL import Image
    if not _known:
        by = collections.defaultdict(list)
        for name, f in core.read_json(INDEX, {}).items():
            if os.path.exists(os.path.join(FOLDER, f)): by[f].append(name)
        files, strip = list(by), Image.new('RGB', (N, N * max(1, len(by))))
        for k, f in enumerate(files):
            im = Image.open(os.path.join(FOLDER, f)).convert('RGBA'); s = max(im.size); square = Image.new('RGBA', (s, s))
            square.paste(im, ((s - im.width) // 2, (s - im.height) // 2)); ground = Image.new('RGBA', (N, N), (22, 20, 18, 255)); ground.alpha_composite(square.resize((N, N), Image.BOX))
            strip.paste(ground.convert('RGB'), (0, k * N))
        _known.update(files=files, names=[by[f] for f in files], strip=strip)
    return _known


def tower(im, n):
    """The same picture n times below each other."""
    from PIL import Image
    out = Image.new(im.mode, (N, N * n)); out.paste(im, (0, 0)); have = 1
    while have < n: out.paste(out.crop((0, 0, N, N * min(have, n - have))), (0, N * have)); have *= 2
    return out


def far(strip, cell, n):
    """How far the cell is from each picture in the strip. The number top left and the tier bottom right count for nothing."""
    from PIL import Image, ImageChops
    count = Image.new('L', (N, N), 255); count.paste(0, (0, 0, N // 2 - 2, N // 3)); count.paste(0, (N * 5 // 8, N * 5 // 8, N, N))
    d = ImageChops.multiply(ImageChops.difference(strip, tower(cell, n)).convert('L'), tower(count, n))
    return list(d.resize((1, n), Image.BOX).tobytes())


def match(cell):
    """[(how far off, the names with that picture, its file)], the nearest four."""
    from PIL import Image
    k = known(); n = len(k['files']); w, h = cell.size
    first = far(k['strip'], cell.resize((N, N), Image.BOX), n); near = sorted(range(n), key=first.__getitem__)[:40]
    some = Image.new('RGB', (N, N * len(near)))
    for i, j in enumerate(near): some.paste(k['strip'].crop((0, j * N, N, j * N + N)), (0, i * N))
    best = [255] * len(near); s = max(1, round(w / 38))
    for cut in (0, s, 2 * s):
        for x in (-s, 0, s):
            for y in (-s, 0, s):
                best = [min(a, b) for a, b in zip(best, far(some, cell.crop((cut + x, cut + y, w - cut + x, h - cut + y)).resize((N, N), Image.BOX), len(near)))]
    return sorted(((v, k['names'][near[i]], k['files'][near[i]]) for i, v in enumerate(best)), key=lambda t: t[0])[:4]


def drawn(f, n):
    """A picture at that size, on the blue ground that a thing in the bag has."""
    from PIL import Image
    im = Image.open(os.path.join(FOLDER, f)).convert('RGBA'); s = max(im.size); ground = Image.new('RGBA', (s, s), (*BLUE, 255))
    ground.alpha_composite(im, ((s - im.width) // 2, (s - im.height) // 2)); return ground.convert('RGB').resize((n, n), Image.BOX)


def duel(cell, a, b, n=48):
    """How much nearer the cell is to picture a than to b, looking only at where the two differ: 1 is the same, 2 is twice as near. For scrolls and
    runes that share everything but a small sign. The game draws a little darker or brighter than the pictures are, that is taken out first."""
    from PIL import Image, ImageChops, ImageStat
    one, two = drawn(a, n), drawn(b, n); w, h = cell.size
    where = ImageChops.difference(one, two).convert('L').point(lambda v: 255 if v > 40 else 0); where.paste(0, (0, 0, n // 2, n // 3)); where.paste(0, (n * 5 // 8, n * 5 // 8, n, n))
    if not where.histogram()[255]: return 1

    def off(p, c):
        x, y = ImageStat.Stat(p.convert('L')), ImageStat.Stat(c.convert('L')); k = x.stddev[0] / max(1, y.stddev[0]); more = x.mean[0] - y.mean[0] * k
        return sum(v * m for v, m in enumerate(ImageChops.difference(p, c.point(lambda v: max(0, min(255, v * k + more)))).convert('L').histogram(where)))
    moves = (-1, -.5, 0, .5, 1); crops = [cell.resize((n, n), Image.BICUBIC, box=(max(0, cut + x), max(0, cut + y), min(w, w - cut + x), min(h, h - cut + y))) for cut in (0, 1, 2, 3) for x in moves for y in moves]
    return min(off(two, c) for c in crops) / max(1, min(off(one, c) for c in crops))


def spots(im, least=170):
    """What is written in white: the connected spots from left to right, each as a set of points."""
    w, h = im.size; px = im.load(); out = []
    on = {(x, y) for x in range(w) for y in range(h) if min(px[x, y]) >= least and max(px[x, y]) - min(px[x, y]) < 45}
    while on:
        todo = [on.pop()]; spot = set(todo)
        while todo:
            x, y = todo.pop()
            for q in [(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]:
                if q in on: on.discard(q); spot.add(q); todo.append(q)
        out.append(spot)
    return sorted(out, key=lambda s: min(x for x, _ in s))


def box(spot): xs, ys = [x for x, _ in spot], [y for _, y in spot]; return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def shape(spot):
    """A spot as 8 x 12 points, whatever size it had."""
    from PIL import Image
    x, y, w, h = box(spot); im = Image.new('L', (w, h))
    for a, b in spot: im.putpixel((a - x, b - y), 255)
    return ''.join('#' if v > 127 else '.' for v in im.resize((8, 12), Image.BOX).tobytes())


def digit(spot):
    _, _, w, h = box(spot)
    if w < h * .42: return '1'
    s = shape(spot); wrong, d = min((sum(a != b for a, b in zip(s, t)), d) for d, t in DIGITS.items())
    return d if wrong <= 20 else None


def number(cell):
    """The number in the corner: 1 when there is none, None when it cannot be read."""
    w, h = cell.size; got = []
    for s in spots(cell.crop((0, 0, round(w * .62), round(h * .36)))):
        x, y, a, b = box(s)
        if .15 * h < b < .29 * h and y < .16 * h and (x < .17 * w if not got else x - got[-1][1] < .09 * w): got.append((digit(s), x + a))
    text = [d for d, _ in got]
    return None if None in text else int(''.join(text)) if text else 1


def tier(cell):
    """The strokes in the corner below: 0, 2 or 3."""
    w, h = cell.size; x0, y0 = round(w * .5), round(h * .6)
    bars = [b for b in map(box, spots(cell.crop((x0, y0, w, h)))) if b[3] > .12 * h and b[2] < b[3] * .35]
    return len(bars) if len(bars) in TIERS and max(b[1] for b in bars) - min(b[1] for b in bars) <= 2 else 0


TWINS = re.compile(r"Sevira's (?:First|Second|Third) Signet")  # a quest item looks the same as the one that is sold for Divines


def look(cell):
    """(name, how many, is it certain) of a cell with something in it that has a price, otherwise None."""
    got = match(cell)
    if not got or got[0][0] > SURE: return None
    close = [g for g in got if g[0] - got[0][0] < APART]
    if got[0][0] > FAINT and len(close) > 1: return None  # gear without a price looks a little like many things
    best = next((a for a in close if all(duel(cell, a[2], b[2]) >= NEARER for b in close if b is not a)), None)
    if not best: return None
    names, sure, n = best[1], True, number(cell)
    if n is None: n, sure = 1, False
    if len(names) > 1:
        plain = [x for x in names if not x.startswith(tuple(TIERS.values()))]
        t = TIERS.get(tier(cell), '')
        name = next((x for x in names if t and x.startswith(t)), None) or (plain[0] if len(plain) == 1 else None)
        if not name:  # the same picture for several: the cheapest, and it says so
            cost = prices.load()['stack']; name = min(names, key=lambda x: cost.get(x, [0])[0]); sure = False
    else: name = names[0]
    return None if TWINS.fullmatch(name) else (name, n, sure)  # Dec 30, 2026: the player had the quest item, and it cannot be sold


# ---------- the whole bag ----------

def lines_at(gray, left, top, size):
    """How many of the 55 pieces of thin line between the cells are there, when the bag stands at that place."""
    seen, off = 0, max(2, round(size / 18))
    if left < 0 or top < 0 or left + WIDE * size > gray.width - 1 or top + HIGH * size > gray.height: return 0
    for r in range(HIGH):
        for c in range(1, WIDE):
            x, y = round(left + c * size), round(top + r * size); near = lambda x: sum(gray.getpixel((x, y + round(size * k / 8))) for k in range(1, 8)) / 7
            line = max(near(x + d) for d in (-1, 0, 1)); seen += line > near(x - off) + 12 and line > near(x + off) + 12
    return seen


def search(gray):
    """(left, top, size) of a grid of 12 by 5 cells anywhere in the right half of the screen, or None. The layout for mouse and keyboard has the bag
    somewhere else than the one for a gamepad, and another size of the interface moves it too, so this goes by the lines and by no numbers of a layout."""
    from PIL import Image, ImageChops, ImageFilter
    w, h = gray.size; x0, y0 = w // 2, round(h * .3); part = gray.crop((x0, y0, w, h)); pw, ph = part.size; off = max(2, round(h / 360))
    def thin(dx, dy):  # white where a point is brighter than what is a little to both sides of it
        sides = [part.crop((k * dx, k * dy, pw + k * dx, ph + k * dy)) for k in (-off, off)]
        return ImageChops.darker(*(ImageChops.subtract(part, s) for s in sides)).point(lambda v: 255 if v > 10 else 0)
    up, flat = thin(1, 0), thin(0, 1); step = max(4, round(h / 180)); best = (0, 0, 0, 0)
    # upright lines: how much of a cell's height is white, for each column, every few rows. Then twelve steps to the right are laid over each other
    wide = up.filter(ImageFilter.MaxFilter(3)).resize((pw, ph // step), Image.BOX); size = h / 32
    while size <= h / 15:
        tall = max(1, round(HIGH * size / step)); one = wide.filter(ImageFilter.BoxBlur((0, tall / 2))).point(lambda v: v // 13); total = one
        for c in range(1, WIDE + 1): total = ImageChops.add(total, one.crop((round(c * size), 0, round(c * size) + pw, one.height)))
        top_ = total.getextrema()[1]
        if top_ > best[0]: at = total.tobytes().index(top_); best = (top_, at % pw, at // pw * step, size)
        size += .25 * h / 1440
    _, left, middle, size = best
    if not size: return None
    # now to the point: the same lines unblurred, a little to each side, then the level ones in the width of the bag, for each place of the top
    y1 = max(0, round(middle - HIGH * size / 2)); column = up.crop((0, y1, pw, min(ph, round(y1 + HIGH * size)))).resize((pw, 1), Image.BOX).tobytes(); worth = lambda x: column[x] if 0 <= x < pw else 0
    fine = [(sum(max(worth(round(l + c * s)), worth(round(l + c * s) + 1)) for c in range(WIDE + 1)), l, s) for s in (size + k * .05 for k in range(-8, 9)) for l in (left + k * .5 for k in range(-6, 7))]
    good = [f for f in fine if f[0] >= max(fine)[0] * .985]; left, size = (sum(f[k] for f in good) / len(good) for k in (1, 2)); cols = [flat.crop((round(left + c * size) + 3, 0, max(round(left + c * size) + 4, round(left + (c + 1) * size) - 3), ph)).resize((1, ph), Image.BOX).tobytes() for c in range(WIDE)]
    level = [sum(col[y] for col in cols) for y in range(ph)]; deep = lambda y: max(level[y:y + 2] or [0]) if y >= 0 else 0
    tops = sorted(((sum(deep(round(t + r * size)) for r in range(HIGH + 1)), t) for t in range(0, max(1, round(ph - HIGH * size)))), reverse=True)[:12]
    if not tops: return None
    _, top = max((lines_at(gray, x0 + left, y0 + t, size) * 200 + v, t) for v, t in tops)
    return x0 + left + .4, y0 + top + 1.25, size  # that much too far left and up it was at every size of the screen, measured against the known place for a gamepad. A point too high, and a rune is taken for another


_places = {}  # where the bag was found last, for a size of the screen


def place(im):
    """(left, top, size of a cell) of the bag on this screen, None when it is not there. The layout for a gamepad first, then where it was the last time,
    then a look for it. Measured for a gamepad at 2560 x 1440: a cell is a twentieth of the height, and other sizes are taken to scale with it."""
    h, gray = im.height, im.convert('L'); enough = HIGH * (WIDE - 1) * .25
    for p in ((im.width / 2 + 257 / 1440 * h, 879 / 1440 * h, h / 20), _places.get(im.size)):
        if p and lines_at(gray, *p) >= enough: return p
    p = search(gray)
    if not p or lines_at(gray, *p) < enough: return None
    _places[im.size] = p; return p


def cells(im):
    """[(row, column, cell)] of the bag in a picture of the whole screen, [] when the bag is not there."""
    p = place(im)
    if not p: return []
    left, top, size = p; at = lambda r, c: (round(left + c * size), round(top + r * size))
    return [(r, c, im.crop((at(r, c)[0] + 1, at(r, c)[1] + 1, *at(r + 1, c + 1)))) for r in range(HIGH) for c in range(WIDE)]


def filled(cell):
    """Is there something in it? The ground under a thing is blue, that of an empty cell is not."""
    w, h = cell.size; blue = lambda p: p[2] > max(p[0], p[1]) + 12
    return sum(blue(cell.getpixel((round(w * x), round(h * y)))) for x, y in ((.94, .05), (.94, .5), (.94, .94), (.5, .96), (.06, .94), (.05, .5), (.5, .04))) >= 2


def whole(gray, where):
    """[the squares of it] for each thing that is larger than one: its picture covers the thin line to the next square."""
    left, top, size = where; off, out = max(2, round(size / 18)), []
    for r in range(HIGH):
        for c in range(WIDE):
            for down in (0, 1):
                if r + down >= HIGH or c + 1 - down >= WIDE: continue
                seen = 0
                for k in range(1, 16):
                    x, y = (round(left + c * size + size * k / 16), round(top + (r + 1) * size)) if down else (round(left + (c + 1) * size), round(top + r * size + size * k / 16))
                    at = lambda d: gray.getpixel((x, y + d) if down else (x + d, y)); seen += max(at(-1), at(0), at(1)) > max(at(-off), at(off)) + 4
                if seen > 11: continue
                both = {(r, c), (r + down, c + 1 - down)}; out = [g for g in out if not g & both] + [both.union(*(g for g in out if g & both))]
    return out


def seen(im):
    """([(row, column, cell, what look() says)] of every square with something in it, whole() without the orbs) for a picture of the whole screen. A piece
    of a helmet looks like many a small thing: Jan 1, 2027, two helmets were Bloodvials for 1.2 Divine. An orb can reach over the line as well, so a
    square under something larger counts when its picture is very close."""
    p = place(im)
    if not p: return [], []
    groups = whole(im.convert('L'), p); big = set().union(*groups); full = [x for x in cells(im) if filled(x[2])]
    def one(x):
        if x[:2] not in big: return look(x[2])
        got = match(x[2])[0][0] <= NEAR and look(x[2]); return got if got and got[2] else None
    with ThreadPoolExecutor(4) as pool: found = [(*x, got) for x, got in zip(full, pool.map(one, full))]
    orbs = {x[:2] for x in found if x[3]}; return found, [g - orbs for g in groups]


def small(cell):
    """The cell, or a larger thing, as a square picture that fits into the page's data."""
    import base64, io
    from PIL import Image
    if cell.width != cell.height: s = max(cell.size); square = Image.new('RGB', (s, s), BLUE); square.paste(cell, ((s - cell.width) // 2, (s - cell.height) // 2)); cell = square
    out = io.BytesIO(); cell.resize((72, 72)).save(out, 'WEBP', quality=80); return 'data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode()


def read(im, strange=None):
    """[(name, how many, is it certain)] of everything in the bag that has a price, the same things put together, and ('', how many, True) for
    everything else: into the list strange go pictures of the first eight. The screen's picture stays until the next one."""
    os.makedirs(os.path.dirname(os.fspath(LAST)), exist_ok=True); im.crop((im.width // 2, round(im.height * .55), im.width, im.height)).save(os.fspath(LAST))  # the corner with the bag, not the chat
    got, (found, groups), had = {}, seen(im), set()
    for r, c, cell, f in found:
        if (r, c) in had: continue
        if not f:
            f, mine = ('', 1, True), next((g for g in groups if (r, c) in g), {(r, c)}); had |= mine
            if strange is not None and len(strange) < 8:
                if len(mine) > 1: left, top, size = place(im); rows, cols = zip(*mine); cell = im.crop([round(v) for v in (left + min(cols) * size + 1, top + min(rows) * size + 1, left + (max(cols) + 1) * size, top + (max(rows) + 1) * size)])
                strange.append(small(cell))
        n, sure = got.get(f[0], (0, True)); got[f[0]] = n + f[1], sure and f[2]
    return [(name, n, sure) for name, (n, sure) in got.items()]


def say(title, lines, **more): core.write_json(now.BAG, dict(dict(id=f'bag:{time.time():.2f}', at=time.time(), title=title, lines=lines), **more))


def money(ex, divine):
    if divine and ex >= divine: return f'{ex / divine:.1f} Divine'
    return f'{ex:.0f} Exalted' if ex >= 10 else f'{ex:.1f} Exalted'


def show(found, strange=(), fresh=True):
    """The card on the page, best first. What is worth a Chaos Orb or more gets a large picture there. strange: small pictures of what has no price."""
    p = prices.load(); rows = sorted(((p['stack'][name][0] * n, name, n, sure) for name, n, sure in found if name in p['stack']), reverse=True)
    if not known()['files']: return say('No pictures yet', ['Ask your coach to get the pictures of the items.'])
    other = sum(n for name, n, _ in found if name not in p['stack']); rest = [f"{'One thing' if other == 1 else f'{other} things'} I have no price for"] if other else []
    if not rows: return say('Nothing with a price', rest or ['No orbs, runes or the like in sight. Is the bag open?'] + ([] if core.settings()['you']['input'] == 'gamepad' else ['Keep the pointer off your items, what it shows covers the bag']))
    line = lambda r: f"{r[2]} x {r[1]}: {'' if r[3] else 'at least '}{money(r[0], p['divine'])}"
    new = diary.note_bag(found) if fresh else None
    room = 7 - len(rest); more = rows[room - 1:] if len(rows) > room else []
    old = '' if time.time() - p['at'] < 86400 else ', by old prices'
    chaos = (p['stack'].get('Chaos Orb') or [10])[0]; files = core.read_json(INDEX, {})
    def way(name):  # which way its price went in a week, only when that is clear
        week = trends.week_of(name); w = trends.signal(week); return dict(way={'sell': 'sell', 'buy': 'keep'}[w], week=round(100 * (week[-1] / week[0] - 1))) if w else {}
    things = [dict(way(r[1]), name=r[1], n=r[2], price=money(r[0], p['divine']), worth=round(r[0], 2), sure=r[3], icon=files.get(r[1]), big=r[0] >= chaos) for r in rows]
    say(f"In your bag: {money(sum(r[0] for r in rows), p['divine'])}{old}", [line(r) for r in rows[:len(rows) - len(more)]] + ([f"{len(more)} more kinds, together {money(sum(r[0] for r in more), p['divine'])}"] if more else []) + rest,
        total=money(sum(r[0] for r in rows), p['divine']), old=bool(old), things=things, other=other, strange=list(strange), new=money(new, p['divine']) if new else '')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='coach.py bag', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('picture', nargs='?'); ap.add_argument('--key'); ap.add_argument('--pictures', action='store_true'); a = ap.parse_args(argv); core.utf8()
    if a.pictures:
        import favours
        pictures(); favours.pictures()
    if a.key is not None:
        if not core.WINDOWS: raise SystemExit('The key for the bag only works in Windows so far.')
        s = core.settings(); core.save_settings({**s, 'bag': {**s['bag'], 'key': '' if a.key.lower() in ('off', 'no', 'none', '') else a.key}})
        print(f'{a.key} shows what is in the bag, while the game is in front and the page is open.' if core.settings()['bag']['key'] else 'The key is off.')
    if a.picture:
        from PIL import Image
        odd = []; show(read(Image.open(a.picture).convert('RGB'), odd), odd); b = core.read_json(now.BAG, {}); print('\n'.join([b['title'], *b['lines']]))
    if not (a.pictures or a.key is not None or a.picture): ap.print_help()


if __name__ == '__main__': main()
