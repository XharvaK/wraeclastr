"""An item that is open on the screen, as the text the game would copy: for a gamepad, where nothing lies under a pointer and Ctrl+Alt+C copies nothing.

find() sees where an item stands in the words of the whole picture. read() looks at that part again, three times and larger, and writes the text: a line counts
only when it is a line of the game, and a number only when two of the readings say the same one. What stays unclear is named and never guessed.
"""
import collections, difflib, functools, os, re, sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import appraise, gear, market, mend, prices, tables  # noqa: E402

LOOKS = ((2, False), (2, True), (3, False))  # how many times larger, and whether only the light of it. Each of them misses something else
SURE = 2         # that many of them have to agree on a number
NEAR = .87       # how alike a line and one of the game's have to be
END = re.compile(r'^\W*(?:equipped|equip\b|corrupted|unidentified|mirrored|asking price|buy\b|fee\b|right click|place into|can be |shift click|unmodifiable|[~\-]?\W?b\W?[il1]?/?o\s+\d|\d+\s*x\s|[\d.,]+\W*$|\w* ?dps\b)', re.I)
NUMBER = re.compile(r'([+\-\u2212\u2013\u2014]?)(\d+(?:\.\d+)?)(\(-?[\d.]+-+[\d.]+\))?(%?)')
CLASS = {'Boots': 'Boots', 'Gloves': 'Gloves', 'Staff': 'Staves', 'Quarterstaff': 'Quarterstaves', 'Body Armour': 'Body Armours', 'Focus': 'Foci'}
OTHERS = ('Flask', 'Fishing Rod', 'Trap', "Prospero's Coin", 'Transcendent Limb')
squashed = lambda t: re.sub(r'[^a-z]', '', t.lower())


@functools.lru_cache(1)
def bases(): return {squashed(n): b for n, b in gear.bases().items() if b['type'] not in OTHERS and not b.get('hidden')}


def base_in(text):
    """(the base a line of the screen names, does it say more than that)."""
    t = squashed(text)
    if t in bases(): return bases()[t], False
    if len(t) >= 9:
        near = difflib.get_close_matches(t, bases(), 1, .9)
        if near: return bases()[near[0]], False
    inside = [k for k in bases() if len(k) >= 8 and k in t]; return (bases()[max(inside, key=len)], True) if inside else (None, False)


# ---------- where it stands ----------

def rows(lines):
    """The pieces of one line belong together: [(text, left, top, right, bottom)] from the top down."""
    out = []
    for text, x0, y0, x1, y1 in sorted(lines, key=lambda l: (l[1], l[2])):
        h = y1 - y0
        for i, (t, a, b, c, d) in enumerate(out):
            if min(d, y1) - max(b, y0) > .55 * min(h, d - b) and -.3 * h <= x0 - c < 1.2 * h: out[i] = (f'{t} {text}', a, min(b, y0), max(c, x1), max(d, y1)); break
        else: out.append((text, x0, y0, x1, y1))
    return sorted(out, key=lambda l: l[2] + l[4])


def find(lines):
    """[dict(base, middle, box, worn, high)] of the items that are open, the one that is not worn first. Next to a new item the game shows the worn one."""
    all_, out = rows(lines), []
    for text, x0, y0, x1, y1 in all_:
        b, more = base_in(text); h = y1 - y0
        if not b: continue
        mid = (x0 + x1) / 2; under = [r for r in all_ if r[1] < mid < r[3] and r[2] > y0 + h / 2]
        if not any(re.match(r'\W*(?:requires|quality|item level)', r[0], re.I) or squashed(r[0]).startswith(squashed(b['type'])) for r in under[:5]): continue  # the name alone stands in many a list
        title = [r for r in all_ if r[1] < mid < r[3] and 0 < y0 - r[2] < 2.4 * h and abs((r[1] + r[3]) / 2 - mid) < 2 * h]; column, last = [], y1
        for r in under:
            if r[2] - last > 3.2 * h: break
            column.append(r); last = r[4]
            if re.match(r'\W*equipped', r[0], re.I): break
        if any(abs(o['middle'] - mid) < 4 * h and o['box'][1] <= y0 <= o['box'][3] for o in out): continue
        half = max([max(r[3] - mid, mid - r[1]) for r in column if abs((r[1] + r[3]) / 2 - mid) < 4 * h] + [x1 - mid]) + 1.5 * h
        out.append(dict(base=b, middle=mid, high=h, worn=any(re.match(r'\W*equipped', r[0], re.I) for r in column), box=(max(0, mid - half), max(0, (title[-1][2] if title else y0) - h), mid + half, last + h)))
    return sorted(out, key=lambda o: o['worn'])


# ---------- what it says ----------

@functools.lru_cache(1)
def known():
    """{the words of a line without numbers and gaps: (the line with # for each number)}"""
    out = {}
    for text in [*tables.load()['mods'], *(v['text'] for v in market.book().values())]:
        text = re.sub(r'\s*\((?:local|global)\)', '', text, flags=re.I); out.setdefault(squashed(text), re.sub(r'^\+(?=#)', '', text))
    return out


def meant(text):
    """(the line of the game, how alike) for one on the screen, or (None, 0)."""
    t = squashed(NUMBER.sub(' ', text))
    if t in known(): return known()[t], 1
    if (other := squashed(market.turned(NUMBER.sub(' ', text)))) in known(): return market.turned(known()[other]), 1
    near = difflib.get_close_matches(t, known(), 1, NEAR) if len(t) > 7 else []
    return (known()[near[0]], difflib.SequenceMatcher(None, t, near[0]).ratio()) if near else (None, 0)


def filled(line, text):
    """The game's line with the numbers of the one on the screen, None when they do not fit into it."""
    got = NUMBER.findall(re.sub(r'(?<=\d)0/[06oO](?=\s|$)', '%', text).replace(')96', ')%')); slots = list(re.finditer(r'(#|\d+(?:\.\d+)?)(%?)', line))
    if len(got) != len(slots): return None
    out, at = '', 0
    for (sign, n, span, percent), s in zip(got, slots):
        if percent != s[2] or s[1] not in ('#', n): return None
        sign = '' if s[1] != '#' else '-' if sign and sign != '+' else '+' if sign or re.match(r'%? to (?!#)', line[s.end(1):]) and not s.start() else ''
        out += line[at:s.start()] + sign + n + span + percent; at = s.end()
    return out + line[at:]


def agreed(texts, line):
    """The line with the numbers that enough readings agree on. A minus alone is a plus with a stroke missing."""
    votes = collections.Counter(x for t in texts if (x := filled(line, t))); plus = collections.Counter()
    for x, n in votes.items(): plus[x.lstrip('+-')] += n
    if not plus: return None
    best, n = plus.most_common(1)[0]
    if n < SURE and not (len(texts) == 1 and '#' not in line): return None
    return max((x for x in votes if x.lstrip('+-') == best), key=lambda x: (votes[x], x[:1] == '+'))


def head_of(text):
    """("Physical Damage", "416-627") of a line above the modifiers. What stands between the two is a colon, whatever it was read as."""
    m = re.match(r'\W*([A-Za-z ]{5,}?)[^0-9]{0,4}(\d[\d.,]*(?:\s*[-\u2212\u2013\u2014]\s*\d+)?%?)\W*$', text); near = m and difflib.get_close_matches(squashed(m[1]), {squashed(h): h for h in appraise.HEAD}, 1, .85)
    if not near: return None
    h = next(h for h in appraise.HEAD if squashed(h) == near[0]); return h, ('+' if h == 'Quality' else '') + re.sub('[\u2212\u2013\u2014]', '-', m[2]).replace(' ', '').replace(',', '')


def rarity_of(im, box):
    """The colour of the name says it: gold, orange, blue or white."""
    raw = im.crop(tuple(map(round, box))).convert('RGB').tobytes(); px = list(zip(raw[::3], raw[1::3], raw[2::3])); px = sorted(px, key=max)[-max(20, len(px) // 12):]; r, g, b = (sum(p[i] for p in px) / len(px) for i in range(3))
    if max(r, g, b) - min(r, g, b) < .2 * max(r, g, b): return 'Normal'
    return 'Magic' if b > r else 'Unique' if g < .68 * r else 'Rare'


def larger(im, box, times, light):
    from PIL import Image, ImageChops, ImageOps
    i = im.crop(tuple(map(round, box))).convert('RGB'); i = i.resize((i.width * times, i.height * times), Image.LANCZOS)
    if not light: return i
    r, g, b = i.split(); top = ImageChops.lighter(ImageChops.lighter(r, g), b); return ImageOps.invert(ImageOps.autocontrast(top.point(lambda v: max(0, v - 60)))).convert('RGB')


def readings(im, box, look):
    """[[(text, left, top, right, bottom)]], a list for each look, in the places of the whole picture. look(picture) is the text recognition."""
    return [[(t, x0 / n + box[0], y0 / n + box[1], x1 / n + box[0], y1 / n + box[1]) for t, x0, y0, x1, y1 in look(larger(im, box, n, light))] for n, light in LOOKS]


def together(all_, mid):
    """[(the texts of one line in all readings, its middle from the top, left, right)] of the column around mid."""
    out = []
    for lines in all_:
        for t, x0, y0, x1, y1 in rows(lines):
            if not x0 < mid < x1: continue
            y = (y0 + y1) / 2; near = next((o for o in out if abs(o['y'] - y) < .5 * o['h']), None)
            if near: near['texts'].append(t); near['x0'], near['x1'] = min(near['x0'], x0), max(near['x1'], x1)
            else: out.append(dict(texts=[t], y=y, h=y1 - y0, x0=x0, x1=x1))
    return sorted((o for o in out if len(o['texts']) >= SURE), key=lambda o: o['y'])


def first(texts, does): return next((x for t in texts if (x := does(t))), None)


def read(im, spot, look):
    """dict(text, unread, base): the text of the item that find() saw, and what is unclear in it. None when it is no item after all."""
    b, mid = spot['base'], spot['middle']; lines = together(readings(im, spot['box'], look), mid); at = next((i for i, l in enumerate(lines) if first(l['texts'], lambda t: (base_in(t)[0] or {}).get('name') == b['name'])), None)
    if at is None: return None
    whole = first(lines[at]['texts'], lambda t: base_in(t)[1]); title = None if whole or not at else lines[at - 1]; shown = title or lines[at]
    rarity = rarity_of(im, (shown['x0'], shown['y'] - shown['h'] / 2, shown['x1'], shown['y'] + shown['h'] / 2)); name = re.sub(r'\s+', ' ', collections.Counter(shown['texts']).most_common(1)[0][0]).strip(' .,_-').title().replace("'S", "'s")
    if title and rarity in ('Rare', 'Magic') and len(name.split()) > 2: *a, z = name.split(); name = ''.join(a).capitalize() + ' ' + z  # "Ri Ft Weaver": a rare one has two words
    ones = {squashed(n): n for n, *_ in prices.load()['uniques']}
    if title and (near := difflib.get_close_matches(squashed(name), ones, 1, .9)) and rarity != 'Magic' and any(u[0] == ones[near[0]] and u[1] == b['name'] for u in prices.load()['uniques']): name, rarity = ones[near[0]], 'Unique'
    heads, level, unread, body, start = {}, None, [], [], at + 1
    for i, l in enumerate(lines[at + 1:at + 14], at + 1):
        said = collections.Counter(h for t in l['texts'] if (h := head_of(t)))
        if said:
            h, n = said.most_common(1)[0]; start = i + 1
            if n >= SURE: heads.setdefault(*h)
            elif h[0] not in heads: unread.append(h[0])
        elif first(l['texts'], lambda t: re.match(r'\W*req', t, re.I)):
            n = collections.Counter(m[1] for t in l['texts'] if (m := re.search(r'level?\s*(\d+)', t, re.I))); level = n.most_common(1)[0][0] if n else None; start = i + 1; break
    flags = set(); rest = lines[start:]; stop = len(rest)
    for i, l in enumerate(rest):
        if m := first(l['texts'], END.match): stop = min(stop, i); w = m[0].strip(' .\u2022').lower(); flags |= {w.capitalize()} if w in ('corrupted', 'unidentified', 'mirrored') else set()
    apart = [(p['y'], q['y']) for p, q in zip(rest[:stop], rest[1:stop])]; rest = [l for l in rest[:stop] if not all(re.match(r'\W*unscalable', t, re.I) for t in l['texts'])]; i = 0
    while i < len(rest):
        tries = [(n, *max((meant(' '.join(p)) for p in zip(*(r['texts'][:SURE + 1] for r in rest[i:i + n]))), key=lambda x: x[1], default=(None, 0))) for n in (1, 2, 3) if i + n <= len(rest)]
        n, line, alike = max(tries, key=lambda t: (t[2], -t[0])); here = rest[i:i + n]
        if line:
            texts = [' '.join(p) for p in zip(*(r['texts'] for r in here))]; got = agreed(texts, line)
            if not got:  # a number at the start gets lost: the line stands in the middle, so its other half says how wide it is
                half = max(max(r['x1'] - mid, mid - r['x0']) for r in here) + here[0]['h']; box = (mid - half, here[0]['y'] - .8 * here[0]['h'], mid + half, here[-1]['y'] + .8 * here[-1]['h'])
                texts += [' '.join(r[0] for r in rows(look(larger(im, box, k, light)))) for k, light in ((4, False), (4, True), (5, True))]; got = agreed(texts, line)
            body.append((got or line, here[0]['y'], here[-1]['y'])); unread += [] if got else [line.replace('#', '?')]
        elif rarity != 'Unique' and any(re.search(r'\d', t) or len(t.split()) > 3 for t in rest[i]['texts']) and not first(rest[i]['texts'], lambda t: re.match(r'\W*(?:bonded|grants)', t, re.I)): unread.append(rest[i]['texts'][0].capitalize())
        i += n
    own = [squashed(NUMBER.sub(' ', re.sub(r'\([\d.]+-[\d.]+\)', '1', x))) for x in (b.get('implicit') or '').split('\n') if x]; gaps = [z - a for a, z in apart]; usual = sorted(gaps)[len(gaps) // 3] if gaps else 0
    imp = next((i for i, x in enumerate(body) if squashed(NUMBER.sub(' ', x[0]).replace('#', '')) in own), None) if own else None
    breaks = [(a, z) for a, z in apart if z - a > 1.22 * usual] if len(gaps) > 1 else []  # between two parts of the item stands a line with more room around it
    cut = max([i + 1 for i, (p, q) in enumerate(zip(body, body[1:])) if any(p[2] <= a and z <= q[1] for a, z in breaks)], default=0); runes = body[:imp if imp is not None else cut]; more = 1 if imp is not None else 0
    good = [x for x in body if '#' not in x[0]]; kind = lambda x: ' (rune)' if x in runes else ' (implicit)' if more and x is body[imp] else ''
    parts = [[f"Item Class: {CLASS.get(b['type'], b['type'] + 's')}", f'Rarity: {rarity}', name] + ([b['name']] if title else []), [f'{k}: {v}' for k, v in heads.items()], [f'Requires: Level {level or b["level"]}']]
    if runes and (b.get('weapon') or b.get('armour')): parts.append(['Sockets: ' + ' '.join('S' * (2 if b.get('socketLimit') == 4 and b.get('weapon') else mend.UP_TO.get(b['type'], 1)))])
    for w, title_ in ((' (rune)', None), (' (implicit)', '{ Implicit Modifier }'), ('', '{ Modifier }')):  # the game writes such a line above, and with a range next to a number nobody understands the line without it
        said = [x[0] + kind(x) for x in good if kind(x) == w]; parts.append(([title_] if title_ and said and ('Implicit' in title_ or any(re.search(r'\d\(', x) for x in said)) else []) + said)
    parts += [[f] for f in sorted(flags)]
    return dict(text='\n--------\n'.join('\n'.join(p) for p in parts if p) + '\n', unread=list(dict.fromkeys(unread)), base=b)
