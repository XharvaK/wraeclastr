"""An item that is open on the screen, read as if the game had copied it."""
import os, re, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'display'), os.path.join(ROOT, 'tools')]
import appraise, core, overlay, prices, tooltip  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

RING = ['PLAGUE KNUCKLE', 'PEARL RING', '', 'RING', 'REQUIRES: LEVEL 56', '', '10% INCREASED CAST SPEED', '', '33% INCREASED COLD DAMAGE', '25% INCREASED LIGHTNING DAMAGE', '+20 TO INTELLIGENCE', '+38% TO FIRE RESISTANCE', 'GAIN 28 LIFE PER ENEMY KILLED']
STAFF = ['RI FT WEAVER', 'AEGIS UARTERSTAFF', '', 'QUARTERSTAFF', 'QUALITY: +20%', 'PHYSICAL DAMAGE: 416-627', 'CRITICAL HIT CHANCE: 14.40%', 'ATTACKS PER SECOND: 1.30', '', 'REQUIRES: LEVEL 79, 127 DEX, 50 INT', '', '36% INCREASED PHYSICAL DAMAGE', '',
         '+16% TO BLOCK CHANCE', '', 'LEECHES 8.05% OF PHYSICAL DAMAGE AS MANA', '57% INCREASED PHYSICAL DAMAGE', 'ADDS 47 TO 62 PHYSICAL DAMAGE', '+144 TO ACCURACY RATING', '122% INCREASED PHYSICAL DAMAGE', '+3 TO LEVEL OF ALL ATTACK SKILLS', '', 'EQUIPPED: WEAPON SET I']
GOLD, ORANGE = (235, 225, 110), (190, 95, 35)


@pytest.fixture(autouse=True)
def book(monkeypatch): monkeypatch.setattr(prices, 'load', lambda *a, **k: dict(stack={}, uniques=[["Erian's Cobble", 'Guarded Helm', 1.0, 9]], divine=345, at=0, pictures={}))


def placed(words, mid=400, top=60):
    """[(text, left, top, right, bottom)] the way the game sets them: in the middle, with more room where a new part begins ('')."""
    out, y = [], top
    for w in words:
        if not w: y += 12; continue
        half = len(w) * 6; out.append((w, mid - half, y, mid + half, y + 20)); y += 28
    return out


def opened(words, colour=GOLD, wrong=(), mid=400):
    """(the picture, where the item is, look()). wrong: a dict for each look in turn, {line: what is read instead, None for nothing}."""
    at = placed(words, mid); im = Image.new('RGB', (900, 900), 'black'); ImageDraw.Draw(im).rectangle(at[0][1:], fill=colour); spot = tooltip.find(at)[0]; box, turn = spot['box'], [0]
    def look(pic):
        n = turn[0]; turn[0] += 1
        if n >= len(tooltip.LOOKS): return []  # a second, closer look at one line
        k, bad = tooltip.LOOKS[n][0], wrong[n] if n < len(wrong) else {}; return [(bad.get(t, t), *((v - box[i % 2]) * k for i, v in enumerate(r))) for t, *r in at if bad.get(t, t)]
    return im, spot, look


def test_a_ring_becomes_the_text_the_game_would_copy():
    got = tooltip.read(*opened(RING)); x = appraise.read(got['text'])[0]
    assert (x['name'], x['base'], x['rarity'], got['unread']) == ('Plague Knuckle', 'Pearl Ring', 'Rare', []) and 'Requires: Level 56' in got['text']
    assert [(l['text'], l['where']) for l in x['lines']] == [('10% increased Cast Speed', 'implicit'), ('33% increased Cold Damage', 'explicit'), ('25% increased Lightning Damage', 'explicit'), ('+20 to Intelligence', 'explicit'), ('+38% to Fire Resistance', 'explicit'), ('Gain 28 Life per enemy killed', 'explicit')]


def test_a_weapon_keeps_its_numbers_and_its_rune_apart():
    got = tooltip.read(*opened(STAFF)); x = appraise.read(got['text'])[0]; head = {p['name']: p['values'][0][0] for p in x['it']['properties']}
    assert (x['name'], x['base'], x['sockets'], got['unread']) == ('Rift Weaver', 'Aegis Quarterstaff', 2, []) and head == {'Quality': '+20%', 'Physical Damage': '416-627', 'Critical Hit Chance': '14.40%', 'Attacks per Second': '1.30'}
    assert '36% increased Physical Damage (rune)' in got['text'] and '+16% to Block chance (implicit)' in got['text'] and len([l for l in x['lines'] if l['where'] == 'explicit']) == 6


def test_one_wrong_reading_is_outvoted():
    got = tooltip.read(*opened(RING, wrong=[{'33% INCREASED COLD DAMAGE': '83% INCREASED COLD DAMAGE', '+20 TO INTELLIGENCE': '-20 TO INTELLIGENCE'}, {}, {'25% INCREASED LIGHTNING DAMAGE': '250/0 INCREASED LIGHTNINC DAMAGE'}]))
    assert not got['unread'] and all(l in got['text'] for l in ('33% increased Cold Damage', '+20 to Intelligence', '25% increased Lightning Damage'))


def test_a_number_nobody_agrees_on_is_named_and_not_guessed():
    line = '+38% TO FIRE RESISTANCE'; got = tooltip.read(*opened(RING, wrong=[{line: '+36% TO FIRE RESISTANCE'}, {line: 'TO FIRE RESISTANCE'}, {}]))
    assert got['unread'] == ['?% to Fire Resistance'] and 'Fire Resistance' not in got['text']


def test_a_line_the_game_does_not_have_is_named_too():
    got = tooltip.read(*opened([*RING, '12% MORE OF SOMETHING ENTIRELY NEW'])); assert got['unread'] == ['12% more of something entirely new']


def test_a_long_line_that_goes_on_below_is_one_line():
    got = tooltip.read(*opened(['THUNDERSTEP', 'STUDDED BOOTS', '', 'BOOTS', 'REQUIRES: LEVEL 28, 39 DEX', '', '24% INCREASED MOVEMENT SPEED', 'SKILLS WHICH LEAP INTO THE AIR TRIGGER THUNDEROUS IMPACT', 'WHEN YOU LAND'], ORANGE))
    assert 'Rarity: Unique' in got['text'] and re.search('Thunderous Impact when you land', got['text'], re.I) and not got['unread']


def test_what_stands_under_the_item_is_no_part_of_it():
    got = tooltip.read(*opened([*RING, '', 'CORRUPTED', '', '14X DIVINE ORB', '89.865', 'Y BUY ITEM'])); assert not got['unread'] and appraise.read(got['text'])[0]['corrupted'] and 'ivine' not in got['text']


def test_next_to_the_worn_one_the_new_one_is_meant():
    spots = tooltip.find(placed(STAFF, 400) + placed(['DIRE PILE', 'SINISTER QUARTERSTAFF', '', 'QUARTERSTAFF', 'QUALITY: +20%', '', 'REQUIRES: LEVEL 67, 104 DEX, 41 INT', '', '+3 TO LEVEL OF ALL ATTACK SKILLS'], 1200))
    assert [(s['base']['name'], s['worn']) for s in spots] == [('Sinister Quarterstaff', False), ('Aegis Quarterstaff', True)]


@pytest.mark.parametrize('words', [['3X CHAOS ORB', 'REQUIRES: LEVEL 5'], ['PEARL RING', '1X EXALTED ORB', '2X REGAL ORB'], ['RUNESHAPE COMBINATIONS', 'LX SWIFT ALLOY']])
def test_a_list_is_no_item(words): assert tooltip.find(placed(words)) == []


def test_an_unclear_item_is_never_called_worthless():
    junk = dict(name='Plague Knuckle', word='Vendor it', tone='junk', price='1 Exalted', coin='x.webp', watch=['a', 'b'])
    assert overlay.doubted(junk, []) is junk
    got = overlay.doubted(junk, ['?% to Fire Resistance']); assert (got['word'], got['price'], got['watch'][0]) == ('Not sure', '', 'Not read: ?% to Fire Resistance')
    assert overlay.doubted(dict(word='Sell it', price='2 Chaos'), ['x'])['more'] is True


def test_the_key_reads_an_open_item_and_a_newer_tap_wins(monkeypatch, tmp_path):
    im, spot, look = opened(RING); said = []; o = overlay.Overlay(); monkeypatch.setattr(overlay, 'CLOSE', str(tmp_path / 'close.png')); monkeypatch.setattr(overlay, 'say', lambda t: None)
    monkeypatch.setattr(o.reader, 'read', lambda path: look(None)); monkeypatch.setattr(overlay.verdict, 'show', lambda card, first=None: said.append(card['word']) or 'item:1')
    def judged(text, put): assert text.startswith('Item Class: Rings'); i = put(dict(word='One moment')); o.asked += 1; put(dict(word='Too late'), i); done.set()
    done = overlay.threading.Event(); monkeypatch.setattr(overlay.verdict, 'look', judged)
    assert o.item(im, spot) and done.wait(5) and said == ['One moment'] and o.beside[0] == spot['middle']


# ---------- the prices go when the list does (Dec 30, 2026: they hung over the game after it was closed) ----------

def hands(): h = overlay.Hands(0x23); assert h.heard(0, set(), (0, False, False, False)) is None; return h


@pytest.mark.parametrize('keys, pad', [(set(), (0x2000, False, False, False)), (set(), (0x1000, False, False, False)), (set(), (0, True, False, False)), (set(), (0, False, False, True)), ({0x1B}, None), ({0x01}, None)])
def test_a_button_a_key_or_a_click_closes_the_list(keys, pad): h = hands(); assert h.heard(.1, keys, pad) == 'closed' and h.heard(.2, keys, pad) is None


def test_a_step_to_the_next_choice_closes_nothing_and_walking_does():
    h = hands(); down, up = (0x0002, False, False, False), (0, False, False, False); assert [h.heard(t, set(), p) for t, p in ((.1, down), (.2, down), (.3, up), (.4, down), (.5, up))] == ['step', None, None, 'step', None]
    walk = (0, False, True, False); assert [h.heard(t, set(), walk) for t in (1, 1.3, 1.6, 1.9)] == ['step', None, 'closed', None]


def test_the_key_itself_alt_and_what_was_down_before_close_nothing():
    assert hands().heard(.1, {0x23, 0x12, 0xA4}) is None
    h = overlay.Hands(0x23); assert h.heard(0, {0x57}, (0x1000, False, False, False)) is None and h.heard(.1, {0x57}, (0x1000, False, False, False)) is None


def test_a_list_closed_before_the_prices_were_there_gets_none(monkeypatch, tmp_path):
    o, put = overlay.Overlay(), []; monkeypatch.setattr(overlay, 'LOOK', str(tmp_path / 'look.png')); monkeypatch.setattr(overlay, 'say', lambda t: None); monkeypatch.setattr(overlay.pc, 'picture_of', lambda w: Image.new('RGB', (200, 200)))
    monkeypatch.setattr(prices, 'load', lambda *a, **k: dict(stack={'Chaos Orb': [24.0, 9, 'Currency']}, uniques=[], divine=345, at=0, pictures={})); monkeypatch.setattr(overlay.bag, 'find', lambda *a, **k: None, raising=False); monkeypatch.setattr(overlay, 'tags', lambda *a: [('pic', 0, 1, 1)])
    monkeypatch.setattr(o, 'put', lambda name, sheets: put.append((name, len(sheets)))); monkeypatch.setattr(o.reader, 'read', lambda path: [])
    o.tap(None); assert put == [('tags', 1)] and o.open
    monkeypatch.setattr(o.reader, 'read', lambda path: o.shut() or []); o.tap(None); assert put == [('tags', 1)]


def test_a_list_of_skill_gems_says_so(monkeypatch, tmp_path):
    o, said = overlay.Overlay(), []; monkeypatch.setattr(overlay, 'LOOK', str(tmp_path / 'look.png')); monkeypatch.setattr(overlay, 'say', lambda t: None); monkeypatch.setattr(overlay.pc, 'picture_of', lambda w: Image.new('RGB', (200, 200)))
    monkeypatch.setattr(prices, 'load', lambda *a, **k: dict(stack={'Chaos Orb': [24.0, 9, 'Currency']}, uniques=[], divine=345, at=0, pictures={})); monkeypatch.setattr(overlay, 'tags', lambda *a: []); monkeypatch.setattr(o, 'news', lambda head, *a, **k: said.append(head))
    monkeypatch.setattr(o.reader, 'read', lambda path: [['SKILL LEVEL 20: REPULSION', 0, 0, 90, 20]]); o.tap(None); monkeypatch.setattr(o.reader, 'read', lambda path: []); o.tap(None); assert said == ['No prices for skill gems', 'Nothing with a price here']
