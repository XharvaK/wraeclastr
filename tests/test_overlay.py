"""The overlay inside the game: what it reads off the screen, what it says a thing is worth, and that it never touches the game."""
import io, os, re, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'display'), os.path.join(ROOT, 'tools')]
import overlay, paint  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

BOOK = dict(divine=358.7, stack={'Chaos Orb': [20.0, 1, ''], 'Greater Chaos Orb': [63.6, 1, ''], 'Thaumaturgic Flux (Level 18)': [.9, 1, ''], 'Thaumaturgic Flux (Level 19)': [1.8, 1, ''], "Saqawal's Rune of Erosion": [5.0, 1, ''], 'Warding Rune of Courage': [1.0, 1, '']})
NAMES = {overlay.plain(k): k for k in BOOK['stack']}


@pytest.mark.parametrize('said, want', [
    ('3x Greater Chaos Orb', ('Greater Chaos Orb', 3)), ('lx Greater Chaos Orb', ('Greater Chaos Orb', 1)), ('IX Warding Rune of Courage', ('Warding Rune of Courage', 1)), ("lx Saqawal's Rune of Erosion", ("Saqawal's Rune of Erosion", 1)),
    ('lx Thaumaturgic Flux (Level 19)', ('Thaumaturgic Flux (Level 19)', 1)), ('lx Warding Rune of Couragc', ('Warding Rune of Courage', 1)),
    ('lx Thaumaturgic Flux (Level 17)', None),  # not in the list: a neighbour's price would be a lie
    ('Skill Level 20: Skyfall', None), ('Support: Healing Runes', None), ('5x Random Currency', None), ('Verisium Pile', None), ('Chaos', None), ('Ru CovUimü0hß', None)])
def test_a_line_on_the_screen_gets_the_price_of_that_thing_or_none(said, want): assert overlay.named(said, NAMES) == want


def test_many_are_worth_more_than_one():
    got = overlay.rewards([['3x Greater Chaos Orb', 0, 0, 9, 9], ['lx Greater Chaos Orb', 0, 20, 9, 29], ['Skill: Leylines', 0, 40, 9, 49]], BOOK)
    assert [round(x[0], 1) for x in got] == [190.8, 63.6]


@pytest.mark.parametrize('worth, number', [(717.4, '2'), (345, '1'), (190.8, '9.5'), (19.5, '1'), (8, '8'), (.94, '0.9'), (.02, '0.1')])
def test_a_price_is_said_in_the_largest_orb_that_makes_one(worth, number): assert paint.split(worth, BOOK)[0] == number


def test_a_piece_of_a_sword_is_no_small_thing():
    size, where = 72, (700, 400, 72); im = Image.new('L', (1700, 900), 6); d = ImageDraw.Draw(im)
    for c in range(13): d.line((700 + c * size, 400, 700 + c * size, 400 + 5 * size), fill=40)
    for r in range(6): d.line((700, 400 + r * size, 700 + 12 * size, 400 + r * size), fill=40)
    d.ellipse((710, 410, 762, 462), fill=150)  # an orb inside its own square
    d.polygon([(860, 480), (980, 480), (980, 740), (860, 740)], fill=120)  # two wide, over the lines between
    big = set().union(*overlay.bag.whole(im, where)); assert (0, 0) not in big and {(2, 2), (2, 3), (3, 2), (3, 3)} <= big and (0, 5) not in big


@pytest.mark.skipif(not paint._font(), reason='this PC has no Sitka')
def test_all_digits_stand_on_the_line():
    f = ImageFont.truetype(io.BytesIO(paint._font()), 100); boxes = [f.getbbox(c, anchor='ls') for c in '0123456789']
    assert all(abs(b[3]) <= 4 for b in boxes) and max(b[1] for b in boxes) - min(b[1] for b in boxes) <= 5


@pytest.mark.parametrize('high', [1080, 1440, 2160])
def test_everything_can_be_drawn_with_little_to_say(high):
    p = paint.Paint(high)
    for pic, m in (p.rates([dict(rate=16.25, icons=[None, None], line=[17.0, 16.25], day=None)] * 3), p.next([dict(a='Level 93')] * 4), p.next([dict(a='Breach ' * 30, b='stabilise ' * 40)]), p.whisper('Level 93'), p.whisper('A very long line that does not end where it should ' * 4, 'and more ' * 40), p.tag('1.9', None, True), p.verdict(dict(name='Rune Fist', word='One moment'))):
        assert pic.mode == 'RGBA' and 0 < pic.width < high * 16 / 9 and pic.height < high / 2


def test_it_touches_nothing_in_the_game():
    """GGG's rules for tools: no key, no click, no memory, no window of the game."""
    for f in ('overlay.py', 'paint.py', 'read_text.ps1'):
        with open(os.path.join(ROOT, 'display', f), encoding='utf-8') as x: text = x.read()
        assert not re.search(r'SendInput|keybd_event|mouse_event|SetCursorPos|SendKeys|ReadProcessMemory|WriteProcessMemory|SetWindowsHook|OpenProcess|PostMessage|SendMessage|XInputSetState', text), f


def test_no_sum_when_the_text_of_an_item_hides_part_of_the_bag():
    """Dec 30, 2026, the first real tap: 2.7 Chaos stood over a bag of which two rows were under the text about an orb."""
    where = (1537, 879, 72); assert overlay.covered([['Unpredictably either upgrades a Normal item', 1504, 866, 2222, 892]], where)
    assert not overlay.covered([['18', 1545, 1100, 1562, 1118], ['Orb of Chance', 1764, 780, 1960, 805], ['Pick Up  Drop', 1200, 1390, 1900, 1420]], where)


@pytest.mark.skipif(os.name != 'nt', reason='the text recognition is part of Windows')
def test_the_same_picture_can_be_written_again_right_after_it_was_read(tmp_path):
    """Dec 30, 2026: every second tap failed, because Windows still held the picture of the one before."""
    from PIL import Image
    r = overlay.Reader()
    try:
        if not r.start(): pytest.skip('no text recognition here')
        for _ in range(6): Image.new('RGB', (1200, 700), 'gray').save(tmp_path / 'a.png', compress_level=1); assert r.read(tmp_path / 'a.png') == []
    finally: r.close()


def test_a_price_nobody_trades_at_is_never_the_best(monkeypatch):
    """Dec 30, 2026: the gold tag stood on a rune for 1 Chaos that had not been traded for hours. The gem below it was the real one."""
    book = dict(divine=376.0, stack={'Chaos Orb': [27.3, 9999, ''], 'Warding Rune of Desperation': [27.28, .05, ''], 'Uncut Skill Gem (Level 19)': [20.89, 124.9, '']}); drawn = []
    P = paint.Paint(); real = P.tag; monkeypatch.setattr(P, 'tag', lambda price, coin, **how: drawn.append((price, how['best'], how['shaky'])) or real(price, coin, **how)); monkeypatch.setattr(overlay, 'in_bag', lambda im, book: ([], 0, None))
    overlay.tags(P, None, [['1x Warding Rune of Desperation', 300, 0, 500, 30], ['1x Uncut Skill Gem (Level 19)', 300, 60, 500, 90]], book)
    assert drawn == [('1', False, True), ('20.9', True, False)]


def test_a_quest_item_has_no_price():
    """Dec 30, 2026: Sevira's Third Signet is sold for 3 Divine, but the one that comes with the quest cannot be."""
    book = dict(divine=374, stack={"Sevira's Third Signet": [1200.0, 3908, '']}); name = ["Sevira's Third Signet", 218, 18, 498, 46]
    assert overlay.rewards([name, ['Quest Item', 300, 66, 418, 90]], book) == [] and overlay.rewards([name, ['Stack Size: 1/10', 300, 66, 418, 90]], book)
    assert overlay.bag.TWINS.fullmatch("Sevira's First Signet") and not overlay.bag.TWINS.fullmatch('Bloodvial of Sevira')


@pytest.mark.skipif(os.name != 'nt', reason='the text recognition is part of Windows')
def test_words_are_where_they_are_when_windows_sees_a_tilted_picture(tmp_path):
    """Dec 30, 2026: crooked scenery made Windows take a screen for tilted by 7 degrees, and every tag stood a line too low."""
    import math
    im = Image.new('RGB', (1600, 900), 'white'); d = ImageDraw.Draw(im); font = ImageFont.truetype('arial.ttf', 40)
    for i in range(7): d.text((200, 150 + 90 * i), f'Warding Rune of Number {"ABCDEFG"[i]} and some more words', 'black', font)
    im.rotate(-6, fillcolor='white').save(tmp_path / 'a.png'); r = overlay.Reader()
    try:
        if not r.start(): pytest.skip('no text recognition here')
        got = r.read(tmp_path / 'a.png')
    finally: r.close()
    first = min((l for l in got if 'Warding' in l[0]), key=lambda l: l[2]); a = math.radians(6); x, y = 200 - 800, 172 - 450  # where the first line begins, turned like the picture
    assert abs(first[1] - (x * math.cos(a) - y * math.sin(a) + 800)) < 30 and abs(first[2] - (x * math.sin(a) + y * math.cos(a) + 450 - 20)) < 30, first


def test_an_orb_that_reaches_over_the_line_still_counts(monkeypatch):
    """Jan 1, 2027: 19 Exalted Orbs without a price, because their picture touches the line to the square below."""
    im = Image.new('RGB', (2560, 1440)); book = dict(stack={'Exalted Orb': [1, 900, 'Currency']})
    monkeypatch.setattr(overlay.bag, 'place', lambda im: (1537, 879, 72)); monkeypatch.setattr(overlay.bag, 'cells', lambda im: [(0, 0, 'orb'), (2, 0, 'piece')]); monkeypatch.setattr(overlay.bag, 'filled', lambda c: True); monkeypatch.setattr(overlay.bag, 'whole', lambda gray, where: [{(0, 0), (2, 0)}])
    monkeypatch.setattr(overlay.bag, 'look', lambda c: ('Exalted Orb', 19, True)); monkeypatch.setattr(overlay.bag, 'match', lambda c: [(11 if c == 'orb' else 16, ['Exalted Orb'], '')])
    out, total, _ = overlay.in_bag(im, book); assert [x[0] for x in out] == [19] and total == 19
