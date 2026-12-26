"""Prepares the game's own pictures for the page, read from your own Path of Building: the passive tree with its curves and icons, the
painting of your ascendancy (hero.webp) and the round icons for the elements (medals.webp).

  coach.py art        once per patch, and after a change of class or ascendancy. Setup and coach.py update do it too

It only reads Path of Building's folder and writes data/tree/. The pictures stay on your PC. Needs Pillow and zstandard.
"""
import json, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

TO = core.TREE_ART
VERSION = 1  # raise it when the shape of the files changes
BOX = (200, 300, 1340, 850)  # the part of the painting that shows behind the To do list
MEDALS = dict(Fire='Art/2DArt/SkillIcons/passives/firedamageint.dds', Cold='Art/2DArt/SkillIcons/passives/colddamage.dds', Lightning='Art/2DArt/SkillIcons/passives/lightningint.dds', Chaos='Art/2DArt/SkillIcons/passives/ChaosDamagenode.dds', Life='Art/2DArt/SkillIcons/passives/minionlife.dds', Shield='Art/2DArt/SkillIcons/passives/energyshield.dds', Ascend='Art/2DArt/SkillIcons/passives/ashfrostandstorm.dds')  # painted icons the page uses by name, in this order
TINT = dict(Lightning=(30, 1.0))  # the game paints it blue like Cold: (hue 0 to 255, strength of the colour)
ICON, GLOW = 104, 300  # pixels per picture in the two sheets
FRAMES = ['PSSkillFrame', 'PSSkillFrameActive', 'PSSkillFrameHighlighted', 'NotableFrameUnallocated', 'NotableFrameAllocated', 'NotableFrameCanAllocate',
          'KeystoneFrameUnallocated', 'KeystoneFrameAllocated', 'KeystoneFrameCanAllocate', 'JewelFrameUnallocated', 'JewelFrameAllocated', 'JewelFrameCanAllocate']


def source(*path): return core.pob_file('TreeData', core.tree_version(), *path)


def who():
    """What the pictures depend on. The painting is the one of the class until the character ascends."""
    c = core.profile()['character']
    return dict(version=VERSION, pob=core.pob_version(), cls=c['class'], painting=c['ascendancy'] or c['class'])


def current(): return core.read_json(os.path.join(TO, 'about.json'), {}) == who() and os.path.exists(os.path.join(TO, 'tree.json'))


class Art:
    """PoB keeps many pictures of one size in one DDS file. This gets single ones out by name."""
    def __init__(self, coords, folders):
        self.at = {name: (f, v) for f, names in coords.items() if f.startswith(folders) for name, v in names.items()}
        self.files = {}

    def get(self, name):
        if name not in self.at: return None
        f, v = self.at[name]
        if f not in self.files:
            import zstandard
            with open(source(f), 'rb') as h: d = zstandard.ZstdDecompressor().stream_reader(h).read()
            high, wide = struct.unpack('<II', d[12:20]); mips = max(struct.unpack('<I', d[28:32])[0], 1); kind, _, _, count = struct.unpack('<IIII', d[128:144])
            block = {71: 8, 72: 8, 98: 16, 99: 16}.get(kind)
            if not block: raise SystemExit(f'{f} uses an unknown DXGI format ({kind}). Path of Building changed its art files, so Wraeclastr needs an update.')
            total, first, a, b = 0, 0, wide, high
            for _ in range(mips):
                s = max(1, (a + 3) // 4) * max(1, (b + 3) // 4) * block
                first = first or s; total += s; a, b = max(a // 2, 1), max(b // 2, 1)
            if 148 + total * count != len(d): raise SystemExit(f'{f} has a shape this script does not know. Path of Building changed its files, so this version of Wraeclastr needs an update.')
            self.files[f] = d, wide, high, block, first, total
        d, wide, high, block, first, total = self.files[f]
        x, y, w, h, n = v if isinstance(v, list) else (0, 0, wide, high, v)
        start = 148 + total * (n - 1)
        from PIL import Image
        im = Image.frombytes('RGBA', (-(-wide // 4) * 4, -(-high // 4) * 4), d[start:start + first], 'bcn', 1 if block == 8 else 7, 'BC1' if block == 8 else 'BC7')
        return im.crop((x, y, x + w, y + h))


def _save_webp(im, out_path, quality):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = core.temp_path(out_path)
    im.save(tmp, format='WEBP', quality=quality, method=4)
    core.replace(tmp, out_path)


def sheet(pictures, cell, name, quality):
    from PIL import Image
    cols = math.ceil(math.sqrt(len(pictures)))
    out = Image.new('RGBA', (cols * cell, math.ceil(len(pictures) / cols) * cell))
    for k, im in enumerate(pictures): out.paste(im.resize((cell, cell), Image.LANCZOS), (k % cols * cell, k // cols * cell))
    _save_webp(out, os.path.join(TO, name), quality)
    return dict(cell=cell, cols=cols)


def hero(coords):
    """The painting, faded out to the left and at the bottom, so that words can stand on it."""
    from PIL import Image, ImageChops
    art, c = Art(coords, 'ascendancy-background'), core.profile()['character']; path = os.path.join(TO, 'hero.webp')
    im = art.get('Classes' + (c['ascendancy'] or c['class'])) or art.get('Classes' + c['class'])
    if im is None:  # the page is fine without it
        if os.path.exists(path): os.remove(path)
        return
    im = im.convert('RGBA').crop(BOX); w, h = im.size
    ease = lambda x: (lambda v: v * v * (3 - 2 * v))(min(max(x, 0), 1))
    side, down = Image.new('L', (w, 1)), Image.new('L', (1, h))
    side.putdata([round(255 * ease((x / w - .02) / .5)) for x in range(w)]); down.putdata([round(255 * ease((1 - y / h) / .45)) for y in range(h)])
    im.putalpha(ImageChops.multiply(im.getchannel('A'), ImageChops.multiply(side.resize((w, h)), down.resize((w, h)))))
    _save_webp(im, path, 88)


def medals(skills):
    """One row of round pictures, 128 pixels each."""
    from PIL import Image, ImageDraw
    out, big = Image.new('RGBA', (128 * len(MEDALS), 128)), Image.new('L', (512, 512))
    ImageDraw.Draw(big).ellipse((4, 4, 507, 507), fill=255); mask = big.resize((128, 128), Image.LANCZOS)
    for k, (name, path) in enumerate(MEDALS.items()):
        im = skills.get(path)
        if im is None: continue
        im = im.convert('RGB').resize((128, 128), Image.LANCZOS)
        if name in TINT:
            hue, more = TINT[name]; _, s, v = im.convert('HSV').split()
            im = Image.merge('HSV', (Image.new('L', im.size, hue), s.point(lambda x: min(round(x * more), 255)), v)).convert('RGB')
        out.paste(im, (128 * k, 0), mask)
    _save_webp(out, os.path.join(TO, 'medals.webp'), 92)


def curve(a, b, n, m, orbit, c, groups):
    """The way Path of Building draws a connection: [cx, cy, radius, from, to], or nothing for a straight one."""
    radii = c['orbitRadii']
    if orbit and abs(orbit) < len(radii):
        r, dx, dy = radii[abs(orbit)], b[0] - a[0], b[1] - a[1]
        dist = math.hypot(dx, dy)
        if not 0 < dist < 2 * r: return None
        p = math.sqrt(r * r - dist * dist / 4) * (1 if orbit > 0 else -1)
        x, y = a[0] + dx / 2 + p * dy / dist, a[1] + dy / 2 - p * dx / dist
    elif orbit == 0 and n['group'] == m['group'] and n['orbit'] == m['orbit'] and n['orbit']:
        g = groups[n['group'] - 1]; x, y, r = g['x'], g['y'], radii[n['orbit']]
    else: return None
    s, e = math.atan2(a[1] - y, a[0] - x), math.atan2(b[1] - y, b[0] - x)
    if s > e: s, e = e, s
    if e - s >= math.pi: s, e = e, s + 2 * math.pi
    return [round(x), round(y), round(r), round(s, 3), round(e, 3)]


def make(say=print):
    from PIL import Image, ImageChops, ImageDraw
    if not os.path.exists(source('tree.json')): raise SystemExit(f"Path of Building has no tree of 1.0 or later in {core.pob_folder() or 'the settings'}. Is it up to date?")
    with open(source('tree.json'), encoding='utf-8') as f: t = json.load(f)
    CLASS = core.profile()['character']['class']
    os.makedirs(TO, exist_ok=True)
    with core.only_one('tree_art', wait=120, folder=TO):
        _make(t, CLASS, say)


def _make(t, CLASS, say):
    from PIL import Image, ImageChops, ImageDraw
    c, groups, every = t['constants'], t['groups'], t['nodes']
    keep, spot = {}, {}
    for k, n in every.items():
        if n.get('group') is None or any(n.get(x) for x in ('ascendancyName', 'classesStart', 'isOnlyImage', 'unlockConstraint', 'isQuestReward', 'isMultipleChoiceOption')): continue
        g, r, a = groups[n['group'] - 1], c['orbitRadii'][n['orbit']], c['orbitAnglesByOrbit'][n['orbit']][n['orbitIndex']]
        keep[k], spot[k] = n, (g['x'] + math.sin(a) * r, g['y'] - math.cos(a) * r)
    skills, frames, glows = Art(t['ddsCoords'], 'skills_'), Art(t['ddsCoords'], 'group-background'), Art(t['ddsCoords'], 'mastery-active')
    mask = Image.new('L', (ICON * 4, ICON * 4)); ImageDraw.Draw(mask).ellipse((2, 2, ICON * 4 - 3, ICON * 4 - 3), fill=255); mask = mask.resize((ICON, ICON), Image.LANCZOS)
    icons, icon_at, shine, shine_at = [], {}, [], {}

    def icon(name):
        if name not in icon_at:
            im = skills.get(name)
            if im is None: return -1
            im = im.convert('RGBA').resize((ICON, ICON), Image.LANCZOS); im.putalpha(ImageChops.multiply(im.getchannel('A'), mask))
            icon_at[name] = len(icons); icons.append(im)
        return icon_at[name]

    def glow(name):
        if not name: return -1
        if name not in shine_at:
            im = glows.get(name)
            if im is None: return -1
            shine_at[name] = len(shine); shine.append(im)
        return shine_at[name]

    nodes, picks = [], {}
    for k, n in keep.items():
        own = (n.get('options') or {}).get(CLASS, {}) if isinstance(n.get('options'), dict) else {}
        kind = 2 if n.get('isKeystone') else 1 if n.get('isNotable') else 3 if n.get('isJewelSocket') else 0
        nodes.append([int(k), round(spot[k][0]), round(spot[k][1]), kind, icon(own.get('icon') or n.get('icon')), glow(n.get('activeEffectImage')) if kind in (1, 2) else -1])
        if n.get('isAttribute'):
            for o in n['options']:
                if o['name'] in ('Strength', 'Dexterity', 'Intelligence'): picks.setdefault(o['name'], icon(o['icon']))
    lines, seen = [], set()
    for k, n in keep.items():
        for q in n.get('connections') or []:
            j = str(q['id']); pair = tuple(sorted((k, j)))
            if j not in keep or j == k or pair in seen: continue
            seen.add(pair)
            bend = curve(spot[k], spot[j], n, keep[j], q.get('orbit') or 0, c, groups)
            lines.append([int(k), int(j)] + (bend or []))
    frame_imgs = [frames.get(f) for f in FRAMES]
    if missing := [f for f, im in zip(FRAMES, frame_imgs) if im is None]: raise SystemExit(f"Path of Building is missing passive tree frame art: {', '.join(missing)}.")
    hero(t['ddsCoords']); medals(skills)
    art = dict(icons=sheet(icons, ICON, 'icons.webp', 86), glows=sheet(shine, GLOW, 'glows.webp', 80), frames=sheet(frame_imgs, 172, 'frames.webp', 92))
    core.write_json(os.path.join(TO, 'tree.json'), dict(art=art, picks=picks, nodes=nodes, lines=lines), separators=(',', ':'))
    core.write_json(os.path.join(TO, 'about.json'), who())
    say(f'Pictures: {len(nodes)} passives, {len(lines)} connections, {len(icons)} icons, {sum(os.path.getsize(os.path.join(TO, f)) for f in os.listdir(TO)) // 1024} KB.')


if __name__ == '__main__': core.utf8(); make(core.say)
