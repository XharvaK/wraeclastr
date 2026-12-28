#!/usr/bin/env python3
"""The shop book: what the player has for sale, for how much, since when, and whether similar ones have become cheaper.

  coach.py shop                                what is for sale, what was sold
  coach.py shop add item.txt "2 divine"        listed now. The file holds the text the game copies, so that the market can be asked about it later
  coach.py shop add "Spirit Spire" "2 divine"  only the name: then nobody can look for similar ones
  coach.py shop ask "Spirit Spire" "40 chaos"  another price
  coach.py shop sold "Spirit Spire"            sold, for what was asked. With a price: for that much
  coach.py shop out "Spirit Spire"             taken out of the shop
  coach.py shop check                          ask the market now about everything with a text (two to four questions each, 14 in five minutes)

While the page is open and the game runs, it asks the market about one thing every half hour, and about each at most every eight hours. In town the page
then says when similar ones ask clearly less or more. All of it is what sellers ask, not what buyers paid. It lists nothing and buys nothing.
"""
import os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import appraise, core, hunt, prices  # noqa: E402

FILE = core.Mine('shop.json')
LESS, MORE = .8, 1.35   # similar ones ask that much of the player's price: a reason to say something
REST = 8 * 3600         # seconds between two questions about the same thing
WAITED = 24 * 3600      # so long without a buyer is worth a word, when the market does not ask more than the player does
FREE = 8                # calls that have to be left for the player's own hunts


def book(): return core.read_json(FILE, [])
def save(rows): core.write_json(FILE, rows, indent=1)
def open_(rows=None): return [x for x in (book() if rows is None else rows) if not x.get('gone')]


def read_price(words):
    """[amount, currency] of "2 divine", "5 chaos" or "40 ex"."""
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(ex|exalted|chaos|div|divine)s?\s*', words.lower())
    if not m or float(m[1]) <= 0: raise SystemExit(f'"{words}" is no price. For example "2 divine" or "40 chaos".')
    return [float(m[1]), dict(ex='exalted', div='divine').get(m[2], m[2])]


def said(p): return f'{p[0]:g} {p[1].capitalize()}'
def worth(p): return hunt.in_exalted(dict(amount=p[0], currency=p[1])) or 0


def find(rows, name):
    hits = [x for x in open_(rows) if name.lower() in x['name'].lower()]; same = [x for x in hits if x['name'].lower() == name.lower()]
    if len(same or hits) != 1: raise SystemExit(f"{'More than one is' if hits else 'Nothing is'} called \"{name}\". For sale: {', '.join(x['name'] for x in open_(rows)) or 'nothing'}.")
    return (same or hits)[0]


def add(what, price, at=None):
    """What was listed. what: a file with the text of items, or a name."""
    rows, asks, at = book(), read_price(price), at or time.time(); new = []
    if os.path.isfile(what):
        with open(what, encoding='utf-8-sig') as f: items = appraise.read(f.read())
        if not items: raise SystemExit('No item in that file. The game copies one with Ctrl+Alt+C, it starts with "Item Class:".')
        new = [dict(name=x['name'], text=x['text']) for x in items]
    else: new = [dict(name=what, text='')]
    for x in new:
        rows = [r for r in rows if r.get('gone') or r['name'].lower() != x['name'].lower()] + [dict(x, asks=asks, since=at, changed=at, seen=None, gone=None)]
    save(rows); return ', '.join(x['name'] for x in new) + f' is in the book for {said(asks)}.'


def ask(name, price):
    rows = book(); x = find(rows, name); old = said(x['asks']); x.update(asks=read_price(price), changed=time.time()); save(rows)
    return f"{x['name']}: {old} before, {said(x['asks'])} now."


def close(name, price=None, sold=True):
    rows = book(); x = find(rows, name); got = read_price(price) if price else x['asks']
    x['gone'] = dict(at=time.time(), **(dict(price=got) if sold else {})); save(rows)
    return f"{x['name']}: " + (f"sold for {said(got)} after {days(x['gone']['at'] - x['since'])}." if sold else 'out of the shop.')


def days(seconds): h = seconds / 3600; return f'{max(h, 1):.0f} hour{"s" * (round(max(h, 1)) != 1)}' if h < 36 else f'{h / 24:.0f} days'


def check(x):
    """Ask the market about one. What similar ones ask goes into the book."""
    it = appraise.read(x['text'])[0]; it['found'] = None; appraise.judge(it); rows = book()
    for r in rows:
        if r['name'] == x['name'] and r['since'] == x['since']: r['seen'] = dict(at=time.time(), **(it['found'] or dict(ex=None, sure=False))); x = r
    save(rows); return x


def due():
    """The one the page may ask about now, or None: the longest not looked at."""
    if not core.market_on() or prices.solo() or hunt.wait_for(FREE) > 0: return None
    left = [x for x in open_() if x['text'] and time.time() - (x['seen'] or {}).get('at', 0) > REST and time.time() - x['changed'] > 3600]
    return min(left, key=lambda x: (x['seen'] or {}).get('at', 0), default=None)


def nudge(x):
    """dict(key, a, b, ex) for the page and the coach, or None when the price is fine."""
    s = x.get('seen') or {}; mine = worth(x['asks']); waited = time.time() - x['changed']
    if not s.get('ex') or not mine or time.time() - s['at'] > 2 * 86400 or s['at'] < x['changed']: return None
    now_ = appraise.money(s['ex']); key = f"head:shop:{x['name']}:{now_}"
    if s['ex'] < mine * LESS and s['sure']: return dict(key=key, a=f"{x['name']} is too dear now", b=f"You ask {said(x['asks'])}, similar ones {now_}", ex=mine)
    if s['ex'] > mine * MORE and s['sure']: return dict(key=key, a=f"{x['name']} could bring more", b=f"You ask {said(x['asks'])}, similar ones {now_}", ex=s['ex'])
    if waited > WAITED and s['ex'] <= mine * 1.1: return dict(key=key + ':wait', a=f"Nobody bought {x['name']} yet", b=f"{days(waited)} at {said(x['asks'])}. A little less sells faster", ex=mine)
    return None


def nudges(): return sorted(filter(None, map(nudge, open_())), key=lambda n: -n['ex'])


def show():
    rows = book(); mine = sorted(open_(rows), key=lambda x: -worth(x['asks'])); gone = [x for x in rows if (x.get('gone') or {}).get('price')]
    if not mine: print('Nothing is for sale.')
    else: print(f"FOR SALE, {appraise.money(sum(worth(x['asks']) for x in mine))} if all of it goes:")
    for x in mine:
        s, n = x.get('seen') or {}, nudge(x)
        print(f"  {x['name']}: {said(x['asks'])}, for {days(time.time() - x['since'])}" + (f", similar ones {appraise.money(s['ex'])}{'' if s['sure'] else ' or more'} at {core.clock(s['at'])}" if s.get('ex') else '' if x['text'] else ', no text of it, so the market cannot be asked') + (f". {n['a'].upper()}" if n else ''))
    if gone: print(f"SOLD: {appraise.money(sum(worth(x['gone']['price']) for x in gone))} so far. The last: " + ', '.join(f"{x['name']} for {said(x['gone']['price'])} after {days(x['gone']['at'] - x['since'])}" for x in sorted(gone, key=lambda x: -x['gone']['at'])[:5]))


def main(argv=None):
    core.utf8(); words = sys.argv[1:] if argv is None else argv; what, more = (words[0] if words else ''), words[1:]
    if what in ('-h', '--help'): return print(__doc__)
    if not core.ready(): raise SystemExit(core.not_ready())
    if not what: return show()
    if what == 'check':
        for x in open_():
            if not x['text']: continue
            try: check(x)
            except hunt.Stop as e: print(e); break
        return show()
    need = dict(add=2, ask=2, sold=1, out=1).get(what)
    if not need or not need <= len(more) <= max(need, 2): raise SystemExit(__doc__)
    print(add(*more) if what == 'add' else ask(*more) if what == 'ask' else close(*more) if what == 'sold' else close(more[0], sold=False))


if __name__ == '__main__': main()
