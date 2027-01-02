#!/usr/bin/env python3
"""The shop book: what the player has for sale, for how much, since when, and whether similar ones have become cheaper.

  coach.py shop                                what is for sale, what was sold
  coach.py shop add item.txt "2 divine"        listed now. The file holds the text the game copies, so that the market can be asked about it later
  coach.py shop add "Spirit Spire" "2 divine"  only the name: then nobody can look for similar ones
  coach.py shop ask "Spirit Spire" "40 chaos"  another price
  coach.py shop sold "Spirit Spire"            sold, for what was asked. With a price: for that much
  coach.py shop out "Spirit Spire"             taken out of the shop
  coach.py shop check                          ask the market now about everything with a text (two to six questions each, 14 in five minutes)

THREE LOOKS. One question says what sellers hope for. Which listings are gone a few hours later says what buyers pay. So a thing worth a Divine or
more is looked at when it is listed, two hours later and eight hours later, with the same question, and every listing of the first ten that is no longer
there counts as sold (now and then its seller only took it down). Until the third look the price stays high on purpose: too high costs time, too low is
gone in minutes. Then comes one word: keep it, go down to this, or it could bring more. What went within an hour was too cheap, so the next one of
that kind starts a quarter higher, two in a row a half.

While the page is open and the game runs, it does those looks by itself, and asks about everything else at most every eight hours. In town the page
says what came out. All of it stays what the market shows, not a promise. It lists nothing and buys nothing.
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
LOOKS = (0, 2 * 3600, 8 * 3600)   # when something dear is looked at, counted from the first time
DEAR = .9               # of a Divine: from there on it is worth three looks
AGAIN = 2 * 86400       # after that long the question itself is made new, the market has moved on
KEPT = 6                # looks that stay in the book
NEAR, UNDER = 1.1, .95  # the player's price is fine up to that far above what it should be. And that much under the cheapest one that nobody bought
ODD = .25               # of the next one: a single listing that far below the others has a reason nobody sees, so it is passed over. Two are a price
MANY = 30               # with that many as good for sale the price is known, and the one that asks more waits behind all of them
QUICK, LIFT = 3600, 1.25  # sold within that time was too cheap, and the next of that kind starts that much higher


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
    rows = book(); x = find(rows, name); old = said(x['asks']); was = worth(x['asks']); x.update(asks=read_price(price), changed=time.time()); x['down'] = worth(x['asks']) < was; save(rows)
    return f"{x['name']}: {old} before, {said(x['asks'])} now."


def close(name, price=None, sold=True):
    rows = book(); x = find(rows, name); got = read_price(price) if price else x['asks']
    x['gone'] = dict(at=time.time(), **(dict(price=got) if sold else {})); save(rows)
    return f"{x['name']}: " + (f"sold for {said(got)} after {days(x['gone']['at'] - x['since'])}." + (f" That was within an hour, so it was too cheap. The next of its kind ({kind(x)}) starts higher." if x['text'] and quick(x) else '') if sold else 'out of the shop.')


def days(seconds): h = seconds / 3600; return f'{max(h, 1):.0f} hour{"s" * (round(max(h, 1)) != 1)}' if h < 36 else f'{h / 24:.0f} days'


# ---------- three looks ----------

def check(x):
    """One look at the market for one thing. The first asks the full question, the next ones the same one again, and which listings are gone. All of
    it goes into the book."""
    old = (x.get('looks') or [None])[-1]; t = time.time(); new = dict(at=t)
    if old and old.get('q') and t - old['made'] < AGAIN:
        here = {r.get('id'): hunt.in_exalted(r['listing'].get('price') or {}) for r in hunt.fetch([i for i, _ in old['ids']], old['query'])} if old['ids'] else {}
        new.update(made=old['made'], hours=round((t - old['at']) / 3600, 1), sold=sorted(ex for i, ex in old['ids'] if i not in here), stayed=sorted(here[i] or ex for i, ex in old['ids'] if i in here))
        appraise.itself[0] = x['name'] if 'Rarity: Rare' in x['text'] else ''; total, cheap = appraise.listed(old['q']); asked = appraise.last[0]
        found = dict(ex=cheap[min(2, len(cheap) - 1)][0], sure=total >= appraise.ENOUGH) if cheap else None
    else:
        it = appraise.read(x['text'])[0]; it['found'] = it['asked'] = None; appraise.judge(it); found, asked = it['found'], it['asked']; new['made'] = t
    if asked: new.update({k: asked[k] for k in ('q', 'query', 'ids', 'total')})
    found = found or dict(ex=None, sure=False); new.update(ex=found['ex']); rows = book()
    for r in rows:
        if r['name'] == x['name'] and r['since'] == x['since']: r['seen'] = dict(at=t, **found); r['looks'] = [*(r.get('looks') or []), new][-KEPT:]; r.setdefault('first', t); x = r
    save(rows); return x


def divine(): return prices.load().get('divine') or 0


def watched(x):
    """Is this one in its first three looks?"""
    looks = x.get('looks') or []; return bool(looks and len(looks) < len(LOOKS) and looks[0].get('ids') and divine() and (looks[0].get('ex') or 0) >= DEAR * divine())


def when(x):
    """The time of its next look."""
    looks = x.get('looks') or []
    if watched(x): return x['first'] + LOOKS[len(looks)]
    at = looks[-1]['at'] if looks else (x['seen'] or {}).get('at'); return at + REST if at else 0


def due():
    """The one the page may ask about now, or None. New things and those in their three looks come first, then the longest not looked at."""
    if not core.market_on() or prices.solo() or hunt.wait_for(FREE) > 0: return None
    left = [x for x in open_() if x['text'] and when(x) <= time.time()]
    return min(left, key=lambda x: (bool(x.get('looks') or x['seen']) and not watched(x), when(x)), default=None)


def pause():
    """Seconds between two looks of the page: shorter while something is new or in its three looks."""
    return 600 if any(x['text'] and (watched(x) or not (x.get('looks') or x['seen'])) for x in open_()) else 1800


def kind(x): return (re.match(r'Item Class: (.+)', x.get('text') or '') or [0, ''])[1].strip()


def lift(x):
    """How much higher this one starts, because others of its kind went at once."""
    mine = sorted((r for r in book() if (r.get('gone') or {}).get('price') and kind(r) and kind(r) == kind(x) and time.time() - r['gone']['at'] < 30 * 86400), key=lambda r: r['gone']['at'])[-2:]
    return 1 + (LIFT - 1) * sum(quick(r) for r in mine)


def quick(x):
    """Did it go at once? Who goes down after the looks and sells at once has done it right, so a lower price teaches nothing. A higher one does: on
    Jan 2, 2027 a ring went up from 1 to 5 Divine and was gone in half an hour."""
    return not x.get('down') and x['gone']['at'] - x['changed'] < QUICK


def real(asks):
    """Prices, cheapest first, without the one that is oddly cheap. Only ever one: each of them can be bought at once, so what stays there is a price."""
    return asks[1:] if len(asks) > 2 and asks[0] < ODD * asks[1] else asks


def start(x):
    """Where to begin: the middle of the ten cheapest as good as this, but not far above the cheapest. None without a first look."""
    looks = x.get('looks') or []; asks = [ex for _, ex in looks[0].get('ids') or []] if looks else []
    if asks and (looks[0].get('total') or 0) >= MANY: return asks[min(2, len(asks) - 1)]
    return min(asks[len(asks) // 2], 1.5 * asks[min(2, len(asks) - 1)], appraise.HIGH * real(asks)[0]) * lift(x) if asks else None


def weigh(x):
    """dict(ex, sold, of, hours): what the looks say it sells for, or None when nothing was compared yet."""
    both = [l for l in x.get('looks') or [] if 'sold' in l and time.time() - l['at'] < AGAIN]
    if not both: return None
    sold = sorted(ex for l in both for ex in l['sold']); stayed = real(both[-1]['stayed'])
    paid = sold[len(sold) // 2] if len(sold) > 1 else 0  # a single one may be a seller who changed their mind
    under = UNDER * stayed[0] if stayed else 0; ex = max(paid, under) or (sold[-1] if sold else 0)
    return dict(ex=ex, sold=len(sold), of=len(sold) + len(stayed), hours=round(sum(l['hours'] for l in both))) if ex else None


def tag(ex):
    """A price as one can type it in the shop: whole Divines, or Chaos where a whole Divine is too rough."""
    d, chaos = divine(), (prices.load()['stack'].get('Chaos Orb') or [0])[0]; n = ex / d if d else 0
    if n >= 3 or n >= .9 and abs(n - round(n)) < .12: return f'{round(n)} Divine'
    return f'{round(ex / chaos)} Chaos' if chaos and ex >= chaos else f'{max(round(ex), 1)} Exalted'


def nudge(x):
    """dict(key, a, b, ex) for the page and the coach, or None when the price is fine."""
    s = x.get('seen') or {}; mine = worth(x['asks']); waited = time.time() - x['changed']; looks = x.get('looks') or []
    if not s.get('ex') or not mine or time.time() - s['at'] > 2 * 86400: return None
    say = lambda what, a, b, ex: dict(key=f"head:shop:{x['name']}:{what}", a=a, b=b, ex=ex); w = weigh(x)
    if watched(x):  # the price is meant to be high now, so only too low is news. What nobody took in two hours is not too low
        if not w and waited < LOOKS[1] and mine * MORE < start(x): return say(tag(start(x)), f"{x['name']} is too cheap", f"You ask {said(x['asks'])}. Start at {tag(start(x))}, it is watched from there", start(x))
        return say(tag(w['ex']), f"{x['name']} could bring more", seen_going(x, w), w['ex']) if w and w['sold'] > 1 and mine * MORE < w['ex'] else None
    if w and looks[0].get('ids') and (looks[0].get('ex') or 0) >= DEAR * divine():
        if mine * MORE < w['ex']: return say(tag(w['ex']), f"{x['name']} could bring more", seen_going(x, w), w['ex'])
        if mine > w['ex'] * NEAR: return say(tag(w['ex']), f"{x['name']}: go down to {tag(w['ex'])}", seen_going(x, w), mine)
        return say('keep', f"{x['name']}: keep {said(x['asks'])}", seen_going(x, w), 0) if len(looks) == len(LOOKS) and time.time() - looks[-1]['at'] < 2 * 3600 else None
    if s['at'] < x['changed']: return None
    now_ = appraise.money(s['ex']); two = f"You ask {said(x['asks'])}, similar ones {now_}"
    if s['ex'] < mine * LESS and s['sure']: return say(now_, f"{x['name']} is too dear now", two, mine)
    if s['ex'] > mine * MORE and s['sure']: return say(now_, f"{x['name']} could bring more", two, s['ex'])
    if waited > WAITED and s['ex'] <= mine * 1.1: return say(now_ + ':wait', f"Nobody bought {x['name']} yet", f"{days(waited)} at {said(x['asks'])}. A little less sells faster", mine)
    return None


def seen_going(x, w): return f"{w['sold']} of {w['of']} like it went in {w['hours']} hours" + ('' if w['sold'] else ', so buyers wait for less')


def verdicts():
    """What the looks came to, each one once, for the coach who watches. Small change stays on the page."""
    rows, out, least = book(), [], DEAR * divine()
    for x in open_(rows):
        n = nudge(x) if x.get('looks') and x['looks'][0].get('ids') and max(worth(x['asks']), x['looks'][0].get('ex') or 0) >= least else None
        if n and x.get('told') != n['key']: x['told'] = n['key']; out.append(f"{n['a']}. {n['b']}")
    if out: save(rows)
    return out


def nudges(): return sorted(filter(None, map(nudge, open_())), key=lambda n: -n['ex'])


def show():
    rows = book(); mine = sorted(open_(rows), key=lambda x: -worth(x['asks'])); gone = [x for x in rows if (x.get('gone') or {}).get('price')]
    if not mine: print('Nothing is for sale.')
    else: print(f"FOR SALE, {appraise.money(sum(worth(x['asks']) for x in mine))} if all of it goes:")
    for x in mine:
        s, n = x.get('seen') or {}, nudge(x)
        print(f"  {x['name']}: {said(x['asks'])}, for {days(time.time() - x['since'])}" + (f", similar ones {appraise.money(s['ex'])}{'' if s['sure'] else ' or more'} at {core.clock(s['at'])}" if s.get('ex') else '' if x['text'] else ', no text of it, so the market cannot be asked') + (f". {n['a'].upper()}. {n['b']}" if n and watched(x) else f". {n['a'].upper()}" if n else '') + (f". LOOK {len(x['looks'])} OF {len(LOOKS)}, the next at {core.clock(when(x))}, leave the price until then" if watched(x) and not n else ''))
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
    if what == 'add':
        had = {x['since'] for x in book()}; print(add(*more))
        for x in [x for x in open_() if x['text'] and x['since'] not in had]:  # at once: what is too cheap is gone in minutes
            try: y = check(x) if core.market_on() and not prices.solo() and hunt.wait_for(FREE) <= 0 else None
            except hunt.Stop: y = None
            n = nudge(y) if y else None
            print(f"{x['name']}: " + ('not looked at yet, the market wants a pause. The page does it as soon as it can, while the game runs.' if not y else f"{n['a'].upper()}. {n['b']}." if n else f"the price is fine for a start. Look 1 of {len(LOOKS)}, the next at {core.clock(when(y))}." if watched(y) else 'the price is fine.'))
        return
    print( ask(*more) if what == 'ask' else close(*more) if what == 'sold' else close(more[0], sold=False))


if __name__ == '__main__': main()
