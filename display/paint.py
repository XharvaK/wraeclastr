"""Draws what the overlay shows inside the game, as pictures with see-through edges. Same colours and letters as the page. It knows nothing about windows.

Sizes are written for a screen 1440 points high and scale with it. What it draws from: the icons and medals setup made on this PC. Without them it draws words only.
"""
import functools, io, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), 'tools')]
import core  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

GOLD, GOLD_HI, GOLD_LO, BONE, ASH, EDGE = '#e7c98d', '#fff3d6', '#a57a3f', '#f2eee6', '#aaa7a1', '#4a4335'
RISE, FALL, WARN = '#7fdcae', '#ff8f76', '#ff9163'
LEAF = 'leaf'  # gold that runs from light to dark, like the big numbers on the page
TONES = dict(up=RISE, sell=LEAF, keep='#97d5ff', junk=ASH, wait=BONE)
MEDALS = ['Fire', 'Cold', 'Lightning', 'Chaos', 'Life', 'Shield', 'Ascend']
ICONS = os.path.join(core.DATA, 'icons')
BIG, PLAIN, BOLD = 'Display Semibold', 'Subheading', 'Subheading Semibold'


# ---------- letters ----------

def straight(data):
    """The font with digits that all stand on the line. Sitka has them, but hands them out only to programs that ask in a way Pillow cannot, so the table
    that says which letter has which shape is written anew, in memory."""
    u16, u32 = (lambda at: struct.unpack_from('>H', data, at)[0]), (lambda at: struct.unpack_from('>I', data, at)[0])
    tables = {data[12 + 16 * i:16 + 16 * i]: 12 + 16 * i for i in range(u16(4))}
    if b'GSUB' not in tables or b'cmap' not in tables: return data
    cmap, shapes = u32(tables[b'cmap'] + 8), {}
    for i in range(u16(cmap + 2)):
        t = cmap + u32(cmap + 4 + 8 * i + 4)
        if u16(t) != 4: continue
        n = u16(t + 6) // 2; end, start = t + 14, t + 16 + 2 * n; delta, off = start + 2 * n, start + 4 * n
        for k in range(n):
            for c in range(u16(start + 2 * k), min(u16(end + 2 * k), 0xFFFE) + 1):
                o = u16(off + 2 * k); g = u16(off + 2 * k + o + 2 * (c - u16(start + 2 * k))) if o else c
                if g: shapes[c] = (g + u16(delta + 2 * k)) & 0xFFFF
        break
    gsub = u32(tables[b'GSUB'] + 8); features, lookups, swap = gsub + u16(gsub + 6), gsub + u16(gsub + 8), {}
    for i in range(u16(features)):
        if data[features + 2 + 6 * i:features + 6 + 6 * i] != b'lnum': continue
        f = features + u16(features + 6 + 6 * i)
        for k in range(u16(f + 2)):
            look = lookups + u16(lookups + 2 + 2 * u16(f + 4 + 2 * k))
            for m in range(u16(look + 4)):
                s = look + u16(look + 6 + 2 * m); kind = u16(look)
                if kind == 7: kind, s = u16(s + 2), s + u32(s + 4)
                if kind != 1: continue
                cover = s + u16(s + 2); n = u16(cover + 2)
                old = [u16(cover + 4 + 2 * j) for j in range(n)] if u16(cover) == 1 else [g for j in range(n) for g in range(u16(cover + 4 + 6 * j), u16(cover + 6 + 6 * j) + 1)]
                swap.update({g: (g + u16(s + 4)) & 0xFFFF if u16(s) == 1 else u16(s + 6 + 2 * j) for j, g in enumerate(old)})
    if not shapes or not swap: return data
    for c in range(0x30, 0x3A): shapes[c] = swap.get(shapes[c], shapes[c])
    body = b''.join(struct.pack('>III', c, c, g) for c, g in sorted(shapes.items()))
    new = struct.pack('>HHHHI', 0, 1, 3, 10, 12) + struct.pack('>HHIII', 12, 0, 16 + len(body), 0, len(shapes)) + body
    out = bytearray(data + b'\0' * (-len(data) % 4)); struct.pack_into('>II', out, tables[b'cmap'] + 8, len(out), len(new)); return bytes(out + new)


@functools.cache
def _font():
    f = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'SitkaVF.ttf')
    if not os.path.exists(f): return None
    with open(f, 'rb') as x: return straight(x.read())


@functools.lru_cache(200)
def font(size, kind=PLAIN):
    if not _font(): return ImageFont.load_default(size)
    f = ImageFont.truetype(io.BytesIO(_font()), size); f.set_variation_by_name(kind); return f


# ---------- pictures ----------

@functools.lru_cache(300)
def icon(file, size):
    """An orb, rune or the like, by its file in data/icons."""
    try: im = Image.open(os.path.join(ICONS, os.path.basename(file or '-'))).convert('RGBA')
    except OSError: return None
    im.thumbnail((size, size), Image.LANCZOS); out = Image.new('RGBA', (size, size)); out.paste(im, ((size - im.width) // 2, (size - im.height) // 2)); return out


@functools.lru_cache(50)
def medal(name, size):
    try: im = Image.open(os.path.join(core.TREE_ART, 'medals.webp')).convert('RGBA')
    except OSError: return None
    s = im.height; k = MEDALS.index(name); return im.crop((k * s, 0, k * s + s, s)).resize((size, size), Image.LANCZOS)


def files(): return core.read_json(os.path.join(ICONS, 'index.json'), {})


class Paint:
    """One screen's worth of sizes. Every drawing comes back as (picture, how far its shadow reaches out)."""

    def __init__(self, high=1440): self.k = high / 1440

    def u(self, v): return max(1, round(v * self.k))
    def wide(self, text, size, kind=PLAIN): return round(font(self.u(size), kind).getlength(text))

    def cut(self, text, size, room, kind=PLAIN):
        """As many whole words as there is room for."""
        if self.wide(text, size, kind) <= room: return text
        words = text.split()
        while len(words) > 1 and self.wide(' '.join(words), size, kind) > room: words.pop()
        return ' '.join(words).rstrip(',.:;')

    def write(self, im, x, y, text, size, fill=BONE, kind=PLAIN, anchor='ls'):
        """y is the line the letters stand on. Returns where the text ends."""
        f = font(self.u(size), kind); mask = Image.new('L', im.size); ImageDraw.Draw(mask).text((x, y), text, font=f, fill=255, anchor=anchor)
        if fill == LEAF:
            ink = Image.new('RGBA', im.size, GOLD); d = ImageDraw.Draw(ink); top, tall = y - self.u(size * .72), self.u(size * .78); stops = [(0, (255, 243, 214)), (.5, (231, 201, 141)), (1, (185, 141, 78))]
            for i in range(tall + 1):
                p = i / tall; a, b = (stops[0], stops[1]) if p < .5 else (stops[1], stops[2]); q = (p - a[0]) / .5
                d.line((0, top + i, im.width, top + i), fill=tuple(round(m + (n - m) * q) for m, n in zip(a[1], b[1])) + (255,))
        else: ink = Image.new('RGBA', im.size, fill)
        ink.putalpha(mask); im.alpha_composite(ink); return x + round(f.getlength(text)) if anchor[0] == 'l' else x

    def plate(self, w, h, gold=False, solid=236):
        """A dark card with a sharp edge and a soft shadow, so that it reads on snow as well as in a cave."""
        m = self.u(16); im = Image.new('RGBA', (w + 2 * m, h + 2 * m)); shade = Image.new('L', im.size); ImageDraw.Draw(shade).rectangle((m, m + self.u(3), m + w, m + h + self.u(3)), fill=210)
        im.putalpha(shade.filter(ImageFilter.GaussianBlur(self.u(6)))); d = ImageDraw.Draw(im)
        d.rounded_rectangle((m, m, m + w - 1, m + h - 1), radius=self.u(2), fill=(24, 20, 12, solid) if gold else (13, 13, 13, solid), outline=GOLD if gold else EDGE, width=self.u(2) if gold else 1)
        return im, m

    def place(self, im, pic, x, y):
        if pic: im.alpha_composite(pic, (round(x), round(y)))

    # ---------- the things on the screen ----------

    def tag(self, price, coin, best=False, small=False):
        """What one thing is worth, to stand next to it. The best one is gold."""
        size, pad, orb = (19, 5, 20) if small else (29, 11, 32); h = self.u(size * 1.42); w = self.wide(price, size, BIG); has = icon(coin, self.u(orb)); o = self.u(orb + 3) if has else 0
        im, m = self.plate(w + o + 2 * self.u(pad), h, best); end = self.write(im, m + self.u(pad), m + round(h * .72), price, size, LEAF if best else BONE, BIG); self.place(im, has, end + self.u(3), m + (h - self.u(orb)) / 2)
        return im, m

    def whisper(self, head, text='', pic=None, tone=LEAF):
        """One line that comes and goes: a picture, a word or two, and a little more."""
        room = self.u(560); head = self.cut(head, 30, room, BIG); text = self.cut(text, 22, room); p = self.u(16); o = self.u(52) if pic else 0; h = self.u(84 if text else 62)
        w = max(self.wide(head, 30, BIG), self.wide(text, 22)) + o + 2 * p + (self.u(6) if pic else 0); im, m = self.plate(w, h); d = ImageDraw.Draw(im); d.rectangle((m, m, m + self.u(3), m + h - 1), fill=GOLD)
        if pic: self.place(im, pic.resize((self.u(48), self.u(48)), Image.LANCZOS), m + p, m + (h - self.u(48)) / 2)
        x = m + p + o + (self.u(6) if pic else 0); self.write(im, x, m + self.u(38 if text else 41), head, 30, tone, BIG)
        if text: self.write(im, x, m + self.u(68), text, 22, ASH)
        return im, m

    def verdict(self, c, coin=None):
        """A copied item: the word first, then the price, then what changes."""
        lines = [(f, BONE) for f in c.get('facts') or []][:3] + ([(c['why'], ASH)] if c.get('why') else []) + [(w, WARN) for w in c.get('watch') or []][:1]; room = self.u(400); p = self.u(20)
        lines = [(self.cut(t[:1].upper() + t[1:], 22, room), k) for t, k in lines]; price = c.get('price') or ''; has = icon(c.get('coin') or coin, self.u(44)) if price else None; number = price.rsplit(' ', 1)[0] if has else price
        w = max([self.u(300), self.wide(c['name'], 23), self.wide(c['word'], 44, BIG) + (self.wide(number, 44, BIG) + self.u(110) if price else 0)] + [self.wide(t, 22) for t, _ in lines]) + 2 * p
        h = self.u(112 + 31 * len(lines) + (8 if lines else 0)); im, m = self.plate(w, h, c.get('tone') == 'up'); self.write(im, m + p, m + self.u(35), c['name'], 23, ASH)
        self.write(im, m + p, m + self.u(86), c['word'], 44, TONES.get(c.get('tone'), BONE), BIG)
        if price: end = m + w - p - (self.u(50) if has else 0); self.write(im, end, m + self.u(86), number, 44, LEAF, BIG, 'rs'); self.place(im, has, end + self.u(6), m + self.u(50))
        for i, (t, k) in enumerate(lines): self.write(im, m + p, m + self.u(128 + 31 * i), t, 22, k)
        return im, m

    def chart(self, im, box, line, colour):
        """The way a price went, drawn large and made small, so that it is smooth."""
        x0, y0, x1, y1 = box; lo, hi = min(line), max(line); s = 3; big = Image.new('L', ((x1 - x0) * s, (y1 - y0) * s)); at = [(i * (big.width - 1) / (len(line) - 1), (big.height - 4 * s) * (1 - (v - lo) / ((hi - lo) or 1)) + 2 * s) for i, v in enumerate(line)]
        ImageDraw.Draw(big).line(at, fill=255, width=self.u(2.2) * s, joint='curve'); ink = Image.new('RGBA', (x1 - x0, y1 - y0), colour); ink.putalpha(big.resize(ink.size, Image.LANCZOS)); im.alpha_composite(ink, (x0, y0))

    def look(self, s, shop=None, clock=''):
        """Everything at one glance, for as long as the key is held: the rates, what is next, the shop, how much the character takes, the level."""
        W, H, p = self.u(1240), self.u(486), self.u(26); im, m = self.plate(W, H, solid=244); d = ImageDraw.Draw(im); X, Y = m + p, m
        rule = lambda x0, y0, x1, y1: d.line((x0, y0, x1, y1), fill='#3a352b', width=1)
        third = (W - 2 * p) // 3; rates = (s.get('rates') or {}).get('lines') or []
        for i, r in enumerate(rates[:3]):
            x = X + i * third + (self.u(24) if i else 0); y = Y + self.u(62); room = third - self.u(48)
            if i: rule(X + i * third, Y + self.u(22), X + i * third, Y + self.u(150))
            num = f"{r['rate']:,.0f}" if r['rate'] >= 100 else f"{r['rate']:.1f}"; a, b = (icon(f, self.u(40)) for f in r['icons']); e = self.write(im, x, y, '1', 40, BONE, BIG); self.place(im, a, e + self.u(5), y - self.u(34)); e += self.u(54)
            e = self.write(im, e, y, '=', 32, ASH) + self.u(9); e = self.write(im, e, y, num, 50, LEAF, BIG); self.place(im, b, e + self.u(6), y - self.u(34)); hour = 100 * (r['line'][-1] / r['line'][-2] - 1) if len(r['line']) > 1 and r['line'][-2] else None
            self.chart(im, (x, Y + self.u(78), x + room, Y + self.u(112)), r['line'][-48:], GOLD_LO); q = x
            for name, v in (('1H', hour), ('24H', r.get('day'))):
                if v is not None: q = self.write(im, q, Y + self.u(144), name, 20, ASH) + self.u(7); q = self.write(im, q, Y + self.u(144), f'{v:+.1f}%'.replace('-', '\u2212'), 22, RISE if v >= 0 else FALL, BOLD) + self.u(22)
        top = Y + self.u(172); rule(X, top, m + W - p, top); mid = X + round((W - 2 * p) * .6); self.write(im, X, top + self.u(42), 'Next', 30, LEAF, BIG); room = mid - X - self.u(40); y = top + self.u(84)
        for j in (s.get('jobs') or [])[:4]:
            if j.get('kind') == 'done': continue
            d.polygon([(X + self.u(7), y - self.u(14)), (X + self.u(13), y - self.u(8)), (X + self.u(7), y - self.u(2)), (X + self.u(1), y - self.u(8))], fill=GOLD_LO); x = X + self.u(28)
            e = self.write(im, x, y, self.cut(j['a'], 25, room - self.u(28), BOLD), 25, BONE, BOLD); more = self.cut((j.get('b') or '').partition('. ')[0], 22, room - (e - X) - self.u(12)); more and self.write(im, e + self.u(12), y, more, 22, ASH); y += self.u(43)
        rule(mid, top + self.u(20), mid, m + H - self.u(82)); x = mid + self.u(28); right = m + W - p
        if shop:
            self.write(im, x, top + self.u(42), 'Shop', 30, LEAF, BIG); div = files().get('Divine Orb'); self.write(im, right - self.u(38), top + self.u(42), f"{shop['up']:.1f}", 34, BONE, BIG, 'rs'); self.place(im, icon(div, self.u(32)), right - self.u(33), top + self.u(16))
            self.write(im, x, top + self.u(76), self.cut(shop['last'], 22, right - x), 22, ASH)
        pool = s.get('pool') or {}; y = top + self.u(112); size = self.u(54); step = (right - x) // 4
        for i, r in enumerate((s.get('resistances') or [])[:4]):
            cx = x + i * step; self.place(im, medal(r['element'], size), cx, y); self.write(im, cx + size + self.u(5), y + self.u(37), str(r['shown']), 27, WARN if r.get('under', 0) > 10 else BONE, BIG)
        kinds = {'physical': 'Physical', 'fire': 'Fire', 'cold': 'Cold', 'lightning': 'Lightning', 'chaos': 'Chaos'}; worst = min((k for k in kinds if pool.get(k)), key=lambda k: pool[k], default=None)
        if worst: e = self.write(im, x, y + self.u(108), f'{pool[worst]:,.0f}', 36, WARN, BIG); self.write(im, e + self.u(12), y + self.u(107), f'{kinds[worst]} hit you survive', 22, ASH)
        who = s.get('character') or {}; y = m + H - self.u(40); e = self.write(im, X, y + self.u(10), str(who.get('level') or ''), 32, LEAF, BIG); x0, x1 = e + self.u(16), right - self.wide(clock, 32, BIG) - self.u(20); y -= self.u(1)
        d.rectangle((x0, y - self.u(3), x1, y + self.u(3)), fill='#2c2a27'); d.rectangle((x0, y - self.u(3), x0 + round((x1 - x0) * (who.get('xp') or 0) / 100), y + self.u(3)), fill=GOLD); self.write(im, right, y + self.u(11), clock, 32, BONE, BIG, 'rs')
        return im, m


def split(price, book):
    """What so many Exalted are, in the largest orb that makes it one or more: (number, file of the orb)."""
    f = files(); chaos = (book['stack'].get('Chaos Orb') or [0])[0]; num = lambda v: f'{v:,.0f}' if v >= 100 else f'{v:.1f}'.removesuffix('.0')
    for each, orb in ((book['divine'], 'Divine Orb'), (chaos, 'Chaos Orb'), (1, 'Exalted Orb')):
        if each and price >= each * (.95 if each > 1 else 0): return (num(price / each) if price / each >= .1 else '0.1'), f.get(orb)
    return num(price), f.get('Exalted Orb')
