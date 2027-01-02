"""The look into the bag, on a screen made up here: coloured pictures in a grid, with numbers and tiers in the game's shapes."""
import random, time

import pytest
from PIL import Image, ImageDraw

import bag, core, now, prices

NAMES = {'Orb of Tests': 'a', 'Greater Orb of Tests': 'a', 'Perfect Orb of Tests': 'a', 'Rune of Proof': 'b', 'Uncut Gem (Level 1)': 'c', 'Uncut Gem (Level 2)': 'c'}
BOOK = dict(at=time.time(), divine=300, stack={'Orb of Tests': [1.0], 'Greater Orb of Tests': [5.0], 'Perfect Orb of Tests': [600.0], 'Rune of Proof': [2.5], 'Uncut Gem (Level 1)': [3.0], 'Uncut Gem (Level 2)': [9.0]})


@pytest.fixture
def pictures(tmp_path, monkeypatch):
    dice, made = random.Random(7), {}
    for f in 'abcdefgh':
        im = Image.new('RGBA', (108, 108)); d = ImageDraw.Draw(im)
        for _ in range(9): x, y = dice.randrange(10, 60), dice.randrange(10, 60); d.ellipse((x, y, x + 38, y + 38), fill=(*(dice.randrange(30, 165) for _ in range(3)), 255))
        im.save(tmp_path / f'{f}.png'); made[f] = im
    core.write_json(str(tmp_path / 'index.json'), {**{n: f + '.png' for n, f in NAMES.items()}, **{f'Other {f}': f + '.png' for f in 'defgh'}})
    monkeypatch.setattr(bag, 'FOLDER', str(tmp_path)); monkeypatch.setattr(bag, 'INDEX', str(tmp_path / 'index.json')); monkeypatch.setattr(bag, 'LAST', str(tmp_path / 'last.png'))
    monkeypatch.setattr(now, 'BAG', str(tmp_path / 'bag.json')); monkeypatch.setattr(prices, 'load', lambda: BOOK)
    bag._known.clear(); yield made; bag._known.clear()


def screen(made, things, size=(2560, 1440), grid=True, at=None):
    """things: {(row, column): (picture, number, tier)}"""
    im = Image.new('RGB', (2560, 1440), (8, 8, 8)); d = ImageDraw.Draw(im)
    if grid:
        for c in range(13): d.line((1537 + 72 * c, 879, 1537 + 72 * c, 1239), fill=(52, 44, 30), width=2)
        for r in range(6): d.line((1537, 879 + 72 * r, 2401, 879 + 72 * r), fill=(52, 44, 30), width=2)
    for (r, c), (f, n, tier) in things.items():
        x, y = 1537 + 72 * c, 879 + 72 * r; d.rectangle((x + 2, y + 2, x + 70, y + 70), fill=(0, 0, 28)); p = made[f].resize((70, 70), Image.BOX); im.paste(p, (x + 1, y + 1), p); left = x + 5
        for k in str(n) if n else '':
            if k == '1': d.rectangle((left, y + 8, left + 3, y + 20), fill='white'); left += 7; continue
            for i, v in enumerate(bag.DIGITS[k]):
                if v == '#': im.putpixel((left + i % 8, y + 8 + i // 8), (255, 255, 255))
            left += 11
        for b in range(tier): d.rectangle((x + 52 + 6 * b, y + 50, x + 53 + 6 * b, y + 61), fill='white')
    if at:  # the same bag somewhere else and smaller, as in the layout for mouse and keyboard
        left, top, cell = at; bag_ = im.crop((1520, 862, 2420, 1256)); k = cell / 72; im = Image.new('RGB', (2560, 1440), (8, 8, 8))
        im.paste(bag_.resize((round(bag_.width * k), round(bag_.height * k)), Image.LANCZOS), (round(left - 17 * k), round(top - 17 * k)))
    return im if size == im.size else im.resize(size, Image.LANCZOS)


def test_names_numbers_and_tiers(pictures):
    im = screen(pictures, {(0, 0): ('a', 4, 0), (0, 1): ('a', 23, 2), (2, 5): ('a', 1, 3), (4, 11): ('b', 807, 0), (1, 1): ('b', 95, 0), (3, 3): ('b', 16, 0)})
    assert sorted(bag.read(im)) == [('Greater Orb of Tests', 23, True), ('Orb of Tests', 4, True), ('Perfect Orb of Tests', 1, True), ('Rune of Proof', 918, True)], 'the same thing in three places is one line'


@pytest.mark.parametrize('at, size', [((1696, 784), (2560, 1440)), ((1640, 700), (2560, 1440)), ((1696, 784), (1920, 1080)), ((1590, 830), (3840, 2160))])
def test_the_bag_is_found_wherever_the_layout_has_it(pictures, at, size):
    """Mouse and keyboard have the bag somewhere else than a gamepad. It is found by its lines, and no place of it is written down."""
    bag._places.clear(); im = screen(pictures, {(0, 0): ('a', 4, 0), (2, 5): ('a', 0, 3), (4, 11): ('b', 0, 0), (1, 1): ('b', 0, 0)}, size, at=(*at, 70.2)); k = size[1] / 1440; p = bag.place(im)
    assert p and all(abs(a - b) < 2.6 * max(1, k) for a, b in zip(p, (at[0] * k, at[1] * k, 70.2 * k))) and abs(p[2] - 70.2 * k) < .3 * max(1, k), p
    assert {n for n, _, _ in bag.read(im)} == {'Orb of Tests', 'Perfect Orb of Tests', 'Rune of Proof'} and bag._places[im.size] == p, 'the next look goes straight there'


def test_what_shares_a_picture_counts_as_the_cheapest_and_says_so(pictures):
    bag.show(bag.read(screen(pictures, {(0, 0): ('c', 0, 0)}))); assert core.read_json(now.BAG, {})['lines'] == ['1 x Uncut Gem (Level 1): at least 3.0 Exalted']


def test_the_best_comes_first(pictures):
    bag.show(bag.read(screen(pictures, {(0, 0): ('a', 4, 0), (0, 1): ('a', 1, 3), (0, 2): ('b', 6, 0)}))); b = core.read_json(now.BAG, {})
    assert b['title'] == 'In your bag: 2.1 Divine' and b['lines'] == ['1 x Perfect Orb of Tests: 2.0 Divine', '6 x Rune of Proof: 15 Exalted', '4 x Orb of Tests: 4.0 Exalted']


def test_the_page_gets_pictures_and_what_has_no_price(pictures, monkeypatch):
    other, round_ = Image.effect_noise((108, 108), 90).convert('RGBA'), Image.new('L', (108, 108)); ImageDraw.Draw(round_).ellipse((14, 14, 94, 94), fill=255); other.putalpha(round_)
    odd = []; bag.show(bag.read(screen({**pictures, 'x': other}, {(0, 0): ('a', 4, 0), (0, 1): ('a', 1, 3), (0, 2): ('x', 0, 0)}), odd), odd); b = now.board({}, [])
    assert b['kind'] == 'bag' and b['total'] == '2.0 Divine' and [(t['name'], t['big'], t['icon']) for t in b['things']] == [('Perfect Orb of Tests', True, 'a.png'), ('Orb of Tests', False, 'a.png')]
    assert b['other'] == 1 and len(b['strange']) == 1 and b['strange'][0].startswith('data:image/webp;base64,')
    core.write_json(now.BAG, {**core.read_json(now.BAG, {}), 'at': time.time() - 61}); assert (now.board({}, []) or {}).get('kind') != 'bag', 'gone after a minute'


def test_no_bag_on_the_screen(pictures):
    assert bag.cells(screen(pictures, {}, grid=False)) == [] and bag.read(screen(pictures, {(0, 0): ('a', 4, 0)}, grid=False)) == []
    bag.show([]); assert 'Is the bag open?' in core.read_json(now.BAG, {})['lines'][0]


def test_an_empty_cell_and_a_strange_thing_are_nothing(pictures):
    other, round_ = Image.effect_noise((108, 108), 90).convert('RGBA'), Image.new('L', (108, 108)); ImageDraw.Draw(round_).ellipse((14, 14, 94, 94), fill=255); other.putalpha(round_)
    assert bag.read(screen({**pictures, 'x': other}, {(0, 0): ('x', 0, 0)})) == [('', 1, True)]
    bag.show([('', 3, True), ('Orb of Tests', 2, True)]); assert core.read_json(now.BAG, {})['lines'] == ['2 x Orb of Tests: 2.0 Exalted', '3 things I have no price for']


def test_a_piece_of_a_helmet_is_no_small_thing(pictures):
    """Jan 1, 2027: a corner of each of two helmets was a Bloodvial, together 1.2 Divine that were not there."""
    im = screen(pictures, {(0, 0): ('a', 4, 0)}); big = Image.new('RGB', (142, 142), (70, 70, 74)); im.paste(big, (1537 + 72 * 5 + 1, 879 + 72 + 1)); p = pictures['b'].resize((70, 70), Image.BOX)
    im.paste(Image.new('RGB', (70, 70), (0, 0, 28)), (1537 + 72 * 5 + 2, 879 + 72 + 2)); im.paste(p, (1537 + 72 * 5 + 1, 879 + 72 + 1), p)  # a corner that looks like a rune, a bit off
    odd = []; was = bag.match; bag.match = lambda c: [(v + 5, *x) for v, *x in was(c)]  # as far off as the helmets were
    try: got = bag.read(im, odd)
    finally: bag.match = was
    assert sorted(got) == [('', 1, True), ('Orb of Tests', 4, True)] and len(odd) == 1, got


def test_a_ring_that_looks_a_little_like_two_things_is_neither(pictures, monkeypatch):
    """Jan 2, 2027: a plain Iron Ring was The Triskelion Reforged for 45 Exalted, and half a belt a Shattered Triskelion."""
    cell = screen(pictures, {(0, 0): ('a', 4, 0)}).crop((1538, 880, 1608, 950)); right = bag.match(cell); monkeypatch.setattr(bag, 'duel', lambda *a: 9)
    def off(first, second): monkeypatch.setattr(bag, 'match', lambda c: [(first, *right[0][1:]), (second, *right[1][1:])]); return bag.look(cell)
    assert off(17, 17) is None and off(16, 17) is None
    assert off(16, 22)[1:] == (4, True) and off(14, 15)[1:] == (4, True)  # alone it may be far off, and close by the duel decides


def test_many_kinds_fit_on_the_card(pictures, monkeypatch):
    monkeypatch.setitem(BOOK, 'stack', {**BOOK['stack'], **{f'T{n}': [n + 1.0] for n in range(12)}}); bag.show([(f'T{n}', 1, True) for n in range(12)]); b = core.read_json(now.BAG, {})
    assert len(b['lines']) == 7 and b['lines'][-1] == '6 more kinds, together 21 Exalted'


def test_only_the_player_makes_it_look():
    """GGG allows one look for each press by hand: the picture is taken in one place, and only the key leads there."""
    import os; from conftest import ROOT
    where = {f: open(os.path.join(ROOT, *f.split('/')), encoding='utf-8').read() for f in ('display/server.py', 'display/pc.py')}
    assert where['display/server.py'].count('picture_of(') == 1 and where['display/server.py'].count('look_into_the_bag') == 2 and 'pc.on_key(mine, Until, look_into_the_bag)' in where['display/server.py']


def test_two_scrolls_that_differ_in_a_sign(pictures, tmp_path):
    """Real ones cost 26 and 152 Exalted and share all but the sign on them: neither is left out, neither is taken for the other."""
    for f, sign in (('g', (52, 44, 74, 50)), ('h', (60, 36, 66, 58))):
        im = Image.new('RGBA', (108, 108)); d = ImageDraw.Draw(im); d.polygon([(30, 8), (98, 20), (78, 100), (10, 84)], fill=(150, 155, 165, 255)); d.rectangle(sign, fill=(20, 22, 30, 255)); im.save(tmp_path / f'{f}.png'); pictures[f] = im
    bag._known.clear(); dark = {k: v.point(lambda x: x) for k, v in pictures.items()}
    assert sorted(bag.read(screen(dark, {(0, 0): ('g', 1, 0), (0, 1): ('h', 3, 0)}))) == [('Other g', 1, True), ('Other h', 3, True)]
