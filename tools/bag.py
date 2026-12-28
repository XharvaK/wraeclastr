#!/usr/bin/env python3
"""What is in the bag, and what is it worth? One press of a key in the game, one look at the screen, and the page says it.

  coach.py bag --key Home      which key it is. --key off switches it off
  coach.py bag --pictures      gets the pictures of the items (about 640 small ones, 3 MB, from poe.ninja). Again after a new league
  coach.py bag file.png        the same with a picture of the whole screen that is there already

GGG's rules for tools allow one look at the screen for each key that is pressed by hand (https://www.pathofexile.com/developer/docs), so nothing here
looks by itself. The picture is compared on this PC, goes nowhere, and only the last one is kept. It knows what stacks and has a price: orbs, runes,
essences, omens and the like. Gear only shows its modifiers when the pointer is on it, so the bag cannot say what that is worth.
"""
import argparse, collections, hashlib, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, diary, now, prices  # noqa: E402

FOLDER = os.path.join(core.DATA, 'icons')
INDEX = os.path.join(FOLDER, 'index.json')   # {name: file}
LAST = core.Mine('auto', 'bag.png')
N = 32          # a cell and a picture are compared at this size
SURE, APART = 17, 4   # how far off a match may be, and how much worse the next one has to be. With less between them the two have a duel
NEARER = 1.4          # by how much one has to win it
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


def look(cell):
    """(name, how many, is it certain) of a cell with something in it that has a price, otherwise None."""
    got = match(cell)
    if not got or got[0][0] > SURE: return None
    close = [g for g in got if g[0] - got[0][0] < APART]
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
    return name, n, sure


# ---------- the whole bag ----------

def cells(im):
    """[(row, column, cell)] of the bag in a picture of the whole screen, [] when the bag is not there.

    Measured in the layout for a gamepad at 2560 x 1440. A cell is a twentieth of the height, and other sizes are taken to scale with it."""
    h = im.height; size = h / 20; left, top = im.width / 2 + 257 / 1440 * h, 879 / 1440 * h; gray = im.convert('L'); seen = 0
    if left + WIDE * size > im.width: return []
    at = lambda r, c: (round(left + c * size), round(top + r * size))
    for r in range(HIGH):  # the thin lines between the cells say that it is the bag
        for c in range(1, WIDE):
            x, y = at(r, c); near = lambda x: sum(gray.getpixel((x, y + round(size * k / 8))) for k in range(1, 8)) / 7
            line = max(near(x + d) for d in (-1, 0, 1)); seen += line > near(x - 4) + 12 and line > near(x + 4) + 12
    if seen < HIGH * (WIDE - 1) * .25: return []
    return [(r, c, im.crop((at(r, c)[0] + 1, at(r, c)[1] + 1, *at(r + 1, c + 1)))) for r in range(HIGH) for c in range(WIDE)]


def filled(cell):
    """Is there something in it? The ground under a thing is blue, that of an empty cell is not."""
    w, h = cell.size; blue = lambda p: p[2] > max(p[0], p[1]) + 12
    return sum(blue(cell.getpixel((round(w * x), round(h * y)))) for x, y in ((.94, .05), (.94, .5), (.94, .94), (.5, .96), (.06, .94), (.05, .5), (.5, .04))) >= 2


def small(cell):
    """The cell as a picture that fits into the page's data."""
    import base64, io
    out = io.BytesIO(); cell.resize((72, 72)).save(out, 'WEBP', quality=80); return 'data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode()


def read(im, strange=None):
    """[(name, how many, is it certain)] of everything in the bag that has a price, the same things put together, and ('', cells, True) for those with
    something else in them: into the list strange go pictures of the first eight. The screen's picture stays until the next one."""
    os.makedirs(os.path.dirname(os.fspath(LAST)), exist_ok=True); im.crop((im.width // 2, round(im.height * .55), im.width, im.height)).save(os.fspath(LAST))  # the corner with the bag, not the chat
    got = {}
    for _, _, cell in cells(im):
        if filled(cell):
            found = look(cell) or ('', 1, True)
            if not found[0] and strange is not None and len(strange) < 8: strange.append(small(cell))
            n, sure = got.get(found[0], (0, True)); got[found[0]] = n + found[1], sure and found[2]
    return [(name, n, sure) for name, (n, sure) in got.items()]


def say(title, lines, **more): core.write_json(now.BAG, dict(dict(id=f'bag:{time.time():.2f}', at=time.time(), title=title, lines=lines), **more))


def money(ex, divine):
    if divine and ex >= divine: return f'{ex / divine:.1f} Divine'
    return f'{ex:.0f} Exalted' if ex >= 10 else f'{ex:.1f} Exalted'


def show(found, strange=(), fresh=True):
    """The card on the page, best first. What is worth a Chaos Orb or more gets a large picture there. strange: small pictures of what has no price."""
    p = prices.load(); rows = sorted(((p['stack'][name][0] * n, name, n, sure) for name, n, sure in found if name in p['stack']), reverse=True)
    if not known()['files']: return say('No pictures yet', ['Ask your coach to get the pictures of the items.'])
    other = sum(n for name, n, _ in found if name not in p['stack']); rest = [f"{'One square' if other == 1 else f'{other} squares'} with something I have no price for"] if other else []
    if not rows: return say('Nothing with a price', rest or ['No orbs, runes or the like in sight. Is the bag open?'])
    line = lambda r: f"{r[2]} x {r[1]}: {'' if r[3] else 'at least '}{money(r[0], p['divine'])}"
    new = diary.note_bag(found) if fresh else None
    room = 7 - len(rest); more = rows[room - 1:] if len(rows) > room else []
    old = '' if time.time() - p['at'] < 86400 else ', by old prices'
    chaos = (p['stack'].get('Chaos Orb') or [10])[0]; files = core.read_json(INDEX, {})
    things = [dict(name=r[1], n=r[2], price=money(r[0], p['divine']), worth=round(r[0], 2), sure=r[3], icon=files.get(r[1]), big=r[0] >= chaos) for r in rows]
    say(f"In your bag: {money(sum(r[0] for r in rows), p['divine'])}{old}", [line(r) for r in rows[:len(rows) - len(more)]] + ([f"{len(more)} more kinds, together {money(sum(r[0] for r in more), p['divine'])}"] if more else []) + rest,
        total=money(sum(r[0] for r in rows), p['divine']), old=bool(old), things=things, other=other, strange=list(strange), new=money(new, p['divine']) if new else '')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='coach.py bag', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('picture', nargs='?'); ap.add_argument('--key'); ap.add_argument('--pictures', action='store_true'); a = ap.parse_args(argv); core.utf8()
    if a.pictures: pictures()
    if a.key is not None:
        if not core.WINDOWS: raise SystemExit('The key for the bag only works in Windows so far.')
        s = core.settings(); core.save_settings({**s, 'bag': {**s['bag'], 'key': '' if a.key.lower() in ('off', 'no', 'none', '') else a.key}})
        print(f'{a.key} shows what is in the bag, while the game is in front and the page is open.' if core.settings()['bag']['key'] else 'The key is off.')
    if a.picture:
        from PIL import Image
        odd = []; show(read(Image.open(a.picture).convert('RGB'), odd), odd); b = core.read_json(now.BAG, {}); print('\n'.join([b['title'], *b['lines']]))
    if not (a.pictures or a.key is not None or a.picture): ap.print_help()


if __name__ == '__main__': main()
