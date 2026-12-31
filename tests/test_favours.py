"""The Favours of a Ritual: a window drawn here, with made up pictures, and nothing from the internet."""
import base64, json, os, random, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display')]
import bag, favours, overlay, paint, prices  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def address(name, w, h): return f"{favours.SERVER}gen/image/{base64.urlsafe_b64encode(json.dumps([25, 14, dict(f=name, w=w, h=h, scale=1)]).encode()).decode().rstrip('=')}/00/{name}.png"


def art(seed, w, h):
    """A thing of its own colours, with nothing around it."""
    r = random.Random(seed); im = Image.new('RGBA', (47 * w, 47 * h)); d = ImageDraw.Draw(im)
    for _ in range(9): x, y = r.randrange(6, 47 * w - 20), r.randrange(6, 47 * h - 20); d.ellipse((x, y, x + 16, y + 16), fill=(r.randrange(90, 255), r.randrange(60, 220), r.randrange(0, 90), 255))
    return im


THINGS = {'Old Boots, Runemastered Rag Boots': ('boots', 2, 2), 'Old Boots, Rag Boots': ('boots', 2, 2), 'Long Stick, Ash Staff': ('stick', 1, 4), 'Red Ring, Iron Ring': ('ring', 1, 1), 'Other Boots, Rag Boots': ('other', 2, 2)}
BOOK = dict(divine=300, stack={'Chaos Orb': [20, 900, 'Currency']}, uniques=[['Old Boots', 'Runemastered Rag Boots', 900, 3], ['Old Boots', 'Rag Boots', 40, 500], ['Long Stick', 'Ash Staff', .4, 900], ['Red Ring', 'Iron Ring', 600, 2], ['Other Boots', 'Rag Boots', 7, 90]],
            pictures={k: address(*v) for k, v in THINGS.items()})


@pytest.fixture
def pics(monkeypatch, tmp_path):
    monkeypatch.setattr(favours, 'FOLDER', str(tmp_path)); monkeypatch.setattr(prices, 'load', lambda: BOOK); monkeypatch.setattr(favours, '_known', {}); monkeypatch.setattr(bag, 'look', lambda cell: None)
    for k, (name, w, h) in THINGS.items(): art(name, w, h).save(favours.file_of(address(name, w, h)))


def window(things, which=0, high=1440, strange=()):
    """A picture of the screen with the window open. things: [(name of the picture, row, column, wide, high)]"""
    x, y, s = favours.PLACES[which]; left, top, im = 1280 + x, y, Image.new('RGB', (2560, 1440), (30, 25, 20)); d = ImageDraw.Draw(im); at = lambda r, c: (round(left + c * s), round(top + r * s))
    d.rectangle((*at(0, 0), *at(favours.HIGH, favours.WIDE)), fill=(8, 8, 8))
    for name, r, c, w, h in things:
        d.rectangle((*at(r, c), *at(r + h, c + w)), fill=bag.BLUE); pic = art(name, w, h).resize((at(r, c + w)[0] - at(r, c)[0], at(r + h, c)[1] - at(r, c)[1])); im.paste(pic, at(r, c), pic); a, b = at(r, c); e, f = at(r + h, c + w); d.polygon((a, b, a + 16, b, a, b + 16), fill=(200, 90, 20)); d.polygon((e, f, e - 16, f, e, f - 16), fill=(200, 90, 20))
    for r in range(favours.HIGH + 1): d.line((*at(r, 0), *at(r, favours.WIDE)), fill=(40, 38, 30))
    for c in range(favours.WIDE + 1): d.line((*at(0, c), *at(favours.HIGH, c)), fill=(40, 38, 30))
    return im if high == 1440 else im.resize((2560 * high // 1440, high), Image.LANCZOS)


ALL = [('stick', 0, 0, 1, 4), ('boots', 0, 1, 2, 2), ('ring', 5, 0, 1, 1)]


@pytest.mark.parametrize('which', [0, 1])
@pytest.mark.parametrize('high', [1080, 1440, 2160])
def test_each_unique_is_known_by_its_picture(pics, which, high):
    got = {x[0]: x for x in favours.read(window(ALL, which, high), BOOK)}; assert set(got) == {'Old Boots', 'Long Stick', 'Red Ring'}
    left, top, size = favours.place(window(ALL, which, high)); assert got['Old Boots'][3:] == (round(left + size), round(top), round(left + 3 * size), round(top + 2 * size))


def test_the_price_is_that_of_the_plain_one(pics):
    got = {x[0]: x[1:3] for x in favours.read(window(ALL), BOOK)}
    assert got == {'Old Boots': (40, False), 'Long Stick': (.4, False), 'Red Ring': (600, True)}, 'not the one with runes in it, and two for sale make no price'


def test_what_is_not_known_gets_nothing(pics):
    assert favours.read(window([('never seen', 0, 0, 2, 2), ('boots', 3, 3, 2, 2)]), BOOK)[0][0] == 'Old Boots' and len(favours.read(window([('never seen', 0, 0, 2, 2), ('boots', 3, 3, 2, 2)]), BOOK)) == 1


def test_two_that_look_alike_are_no_answer(pics):
    art('boots', 2, 2).save(favours.file_of(address('other', 2, 2))); assert 'Old Boots' not in [x[0] for x in favours.read(window(ALL), BOOK)]


def test_no_window_no_answer(pics): assert favours.read(Image.effect_noise((2560, 1440), 50).convert('RGB'), BOOK) is None and favours.read(Image.new('RGB', (2560, 1440)), BOOK) is None


def test_without_pictures_it_still_opens(pics, monkeypatch, tmp_path): monkeypatch.setattr(favours, 'FOLDER', str(tmp_path / 'none')); assert favours.read(window(ALL), BOOK) == [] and not favours.known()


@pytest.mark.parametrize('url', ['', 'https://x/y.png', favours.SERVER + 'gen/image/%%%/a.png', favours.SERVER + 'gen/image/W10/a.png'])
def test_an_address_that_says_no_size(url): assert favours.size_of(url) is None


def test_the_best_favour_is_gold_and_a_cheap_one_still_has_a_tag(monkeypatch):
    drawn = []; P = paint.Paint(); real = P.tag; monkeypatch.setattr(P, 'tag', lambda price, coin, **how: drawn.append((price, how['best'], how['shaky'])) or real(price, coin, **how))
    overlay.favour_tags(P, [('a', 40, False, 0, 0, 9, 9), ('b', .4, False, 0, 0, 9, 9), ('c', 600, True, 0, 0, 9, 9)], BOOK); assert drawn == [('2', True, False), ('0.4', False, False), ('2', False, True)]


def test_walking_through_squares_closes_nothing():
    for scrolls, want in ((True, 'closed'), (False, 'step')):
        h = overlay.Hands(0x23); h.scrolls = scrolls; h.heard(0, set(), (0, False, False, False)); assert h.heard(1, set(), (1, False, False, False)) == 'step' and h.heard(2, set(), (1, False, False, False)) == want and h.heard(3, set(), (0x2000, False, False, False)) == 'closed'
