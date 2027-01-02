#!/usr/bin/env python3
"""Does a craft pay today? The odds are fixed until a patch (db/crafts.json), the prices are asked on the day.

  coach.py card craft                          every craft it knows, by the prices that were asked last
  coach.py card craft "Gold Ring"              asks the market, then: worth it or not, when to stop, when to add the second orb
  coach.py craft "Gold Ring" --rolled 30 --hits 4     notes what the player rolled. A hit is any line the card names. The odds follow the count
  coach.py craft "Gold Ring" --again           asks again, although the prices are not old yet

The sum: chance times HALF of what the cheap ones ask, against what one try costs. Half, because asked is not sold, and because one more for sale has
to go under the others. The price of a sale is the third cheapest, so that one or two odd listings do not make it. Answers are kept for some hours.
A card takes up to 14 calls, which is all the market takes in five minutes: when there is no room it uses what it knows and says what is missing.
"""
import argparse, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, farm, hunt, prices  # noqa: E402
from appraise import money  # noqa: E402

BOOK = os.path.join(core.ROOT, 'db', 'crafts.json')
SEEN = core.Mine('auto', 'craft_prices.json')  # what the market said last
TALLY = core.Mine('craft.json')                # what this player rolled: {craft: {rolled, hits}}
SHARE = .5              # of an asked price, that is what the sum counts on
GOOD, EVEN = 2, 1       # times the cost: worth it, and only just
FRESH, OLD = 6 * 3600, 2 * 86400  # no new question before that, and too old to count on
BASE_FRESH = 3 * 86400  # a white base hardly moves
GONE_FROM, GONE_TO = 3600, 3 * 86400  # listings looked up again after that time say whether they sell
FEW = 10                # for sale: below that a price says little
FAITH = 10              # hits: so much the odds of the book weigh against the player's own count


def book(): return core.read_json(BOOK, {})
def crafts(): return book()['crafts']
def one_in(p): return f'1 in {round(1 / p)}'


def find(name):
    """The craft meant by some words of its name."""
    words = re.findall(r'\w+', name.lower()); hits = [c for c in crafts() if all(w.rstrip('s') in f"{c['name']} {c['base']['type']}".lower() for w in words)]
    if len(hits) != 1: raise SystemExit(f"{'More than one craft fits' if hits else 'No craft is known for'} \"{name}\". Known: {', '.join(c['name'] for c in crafts())}.")
    return hits[0]


# ---------- the market ----------

def seen():
    d = core.read_json(SEEN, {})
    return d['at'] if d.get('league') == prices.league() else {}


def question(c, sale=None):
    """One search: the finished thing, or the white base without one."""
    s = c['sales'][sale] if sale else {}; kind = dict(category=dict(option=c['base']['category']), rarity=dict(option=c['rarity'] if sale else 'normal')); value = lambda x: dict(id=x[0], value=dict(min=x[1]))
    if not sale: kind['ilvl'] = dict(min=c['base']['level'])
    f = dict(type_filters=dict(filters=kind), misc_filters=dict(filters=dict(corrupted=dict(option='false'))))
    if s.get('head'): f['equipment_filters'] = dict(filters={k: dict(min=n) for k, n in s['head'].items()})
    stats = [dict(type='and', filters=[value(x) for x in s.get('all', [])])] + ([dict(type='count', value=dict(min=1), filters=[value(x) for x in s['any']])] if s.get('any') else [])
    q = dict(status=dict(option='securable'), filters=f, stats=stats)
    if c['rarity'] == 'magic' or not sale: q['type'] = c['base']['type']  # blue ones are bought for their base, yellow ones for what they do
    return dict(query=q, sort=dict(price='asc'))


def gone(old):
    """[how many of the cheapest from last time are no longer there, of how many, hours later], or None when nothing can be said."""
    after = time.time() - old['at']
    if not old.get('ids') or not GONE_FROM <= after <= GONE_TO: return None
    here = hunt.fetch(old['ids'], old['query']); return [len(old['ids']) - len(here), len(old['ids']), round(after / 3600, 1)]


def ask(c, key):
    """The market's answer to one question, kept under its name."""
    sale = None if key == 'base' else key; name = f"{c['name']}: {key}"; old = seen().get(name) or {}
    sold = gone(old) if sale and c['sales'][sale].get('watch') and old else None
    d = hunt.search(question(c, sale)); ids = (d.get('result') or [])[:10]; rows = hunt.fetch(ids, d['id']) if ids else []
    asks = sorted(x for x in (hunt.in_exalted(r['listing'].get('price') or {}) for r in rows) if x)
    new = dict(at=time.time(), total=d.get('total') or 0, ex=asks[min(2, len(asks) - 1)] if asks else 0, ids=ids, query=d.get('id'), gone=sold or old.get('gone'))
    core.write_json(SEEN, dict(league=prices.league(), at={**seen(), name: new})); return new


def calls(c, key, old):
    """How many calls that question takes."""
    return 2 + bool(key != 'base' and c['sales'][key].get('watch') and old.get('ids') and GONE_FROM <= time.time() - old['at'] <= GONE_TO)


def refresh(c, again=False):
    """Ask what is old, as long as there is room. Returns the reason why it stopped, or None. The base first: without it there is no cost, and it is asked once in days."""
    for key in ['base', *c['sales']]:
        old = seen().get(f"{c['name']}: {key}") or {}; age = time.time() - old.get('at', 0)
        if age < (BASE_FRESH if key == 'base' and not again else 120 if again else FRESH): continue
        wait = hunt.wait_for(calls(c, key, old))
        if wait > 0: return f'The market needs a pause. Ask again in {minutes(wait)}.'
        try: ask(c, key)
        except hunt.Stop as e: return str(e)


# ---------- the sum ----------

def orbs(d):
    """(what these orbs cost in Exalted, those without a known price)."""
    stack = prices.load()['stack']; return sum(n * (stack.get(k) or [0])[0] for k, n in d.items()), [k for k in d if not (stack.get(k) or [0])[0]]


def luck(c):
    """(how the player's own count bends the odds, rolled, hits, hits expected). A few tries hardly move it."""
    t = core.read_json(TALLY, {}).get(c['name']) or {}; n, k = t.get('rolled', 0), t.get('hits', 0); due = n * sum(x['p'] for x in c['lines'])
    return (k + FAITH) / (due + FAITH), n, k, due


def weigh(c, asks, share=SHARE):
    """What one try brings on average with these prices {sale: Exalted}: dict(value, hit, lines). Each line says what to do with it: sell, more (the second orb) or miss."""
    bend = luck(c)[0]; second = orbs(c.get('second', {}))[0]; extra = orbs(c.get('on_hit', {}))[0]; worth = lambda k: max(asks.get(k, 0) * share - extra, 0); out = dict(value=0, hit=0, lines=[])
    for x in c['lines']:
        now_ = worth(x.get('sells')); hits = {k: p for k, p in x.get('then', {}).items() if worth(k)}; later = sum(p * worth(k) for k, p in hits.items()) - second
        do = 'sell' if now_ and now_ >= later else 'more' if later > 0 else 'miss'; p = x['p'] * bend
        out['value'] += p * max(now_, later, 0); out['hit'] += p * (1 if do == 'sell' else sum(hits.values()) if do == 'more' else 0)
        out['lines'].append(dict(x, do=do, later=later, now=now_, best=max(hits, key=worth, default=None)))
    return out


def state(c):
    """Everything the card needs, from the prices that are known."""
    known = {k: seen().get(f"{c['name']}: {k}") for k in [*c['sales'], 'base']}; fit = {k: v for k, v in known.items() if v and time.time() - v['at'] < (2 * BASE_FRESH if k == 'base' else OLD)}
    asks = {k: v['ex'] for k, v in fit.items() if k != 'base'}; first, no_price = orbs(c['orbs']); base = (fit.get('base') or {}).get('ex', 0) * c['base']['each']
    half, full = weigh(c, asks), weigh(c, asks, 1); missing = [k for k in known if k not in fit]
    return dict(known=fit, missing=missing, no_price=no_price, orbs=first, cost=first + base, half=half, full=full, ratio=half['value'] / (first + base) if first + base else 0, at=min((v['at'] for k, v in fit.items() if k != 'base'), default=0))


def word(s):
    """The verdict: (the word, how sure)."""
    if len([k for k in s['missing'] if k != 'base']) and s['ratio'] < GOOD or not s['known'] or 'base' in s['missing'] and s['ratio'] >= EVEN: return 'NOT SURE YET'
    return 'WORTH IT TODAY' if s['ratio'] >= GOOD else 'ONLY JUST, SO A SMALL BATCH OR NONE' if s['ratio'] >= EVEN else 'NOT TODAY'


def amount(ex): return f'{ex:.0f} Exalted' if ex >= 10 else f'{ex:.1f} Exalted'  # one unit, so that cost and return can be held next to each other
def minutes(s): n = max(round(s / 60), 1); return f"{n} minute{'s' * (n != 1)}"


def new_patch():
    """The patch of the game when it is another one than the odds were counted for, else None."""
    label = ((core.read_json(os.path.join(core.DATA, 'patch.json'), {}) or {}).get('game') or {}).get('label') or ''; m = re.match(r'\d+\.\d+\.\d+', label)
    return label if m and m[0] != book()['patch'] else None


def step(x, c, s):
    """What to do with one line, in words."""
    where = f"{x['say']}{', as a ' + x['side'] if x.get('side') else ''} ({one_in(x['p'])})"
    if x['do'] == 'sell': k = s['known'][x['sells']]; return f"{where}: STOP, and sell it. The cheap ones ask {money(k['ex'])}, {k['total']:,} for sale"
    return f"{where}: ONE MORE, {' and '.join(c['second'])}. Best is {c['sales'][x['best']]['say']}, {money(s['known'][x['best']]['ex'])}"


def text(c, trouble=None):
    import card
    s = state(c); v = word(s); bend, n, k, due = luck(c); stash = core.read_json(farm.STASH, {}); have = {o: stash[o] for o in c['orbs'] if stash.get(o)}; unsaid = [x for x in s['half']['lines'] if x['do'] == 'miss']; todo = [x for x in s['half']['lines'] if x['do'] != 'miss']
    hours = (time.time() - s['at']) / 3600 if s['at'] else 0; dead = [(c['sales'][q]['say'], *x['gone']) for q, x in s['known'].items() if x.get('gone')]; patch = new_patch()
    facts = [f"One try costs about {amount(s['cost'])}" + (' without the base' if 'base' in s['missing'] else f", {amount(s['orbs'])} when the base dropped") + f", and brings about {amount(s['half']['value'])} on average at half of today's prices, {amount(s['full']['value'])} at the full ones",
             f"Something to sell comes out of {one_in(s['half']['hit'])} tries" if s['half']['hit'] else None] if s['known'] else []
    facts += [f"{a}: {b} of the {m} cheapest were gone after {h:g} hours" for a, b, m, h in dead]
    if n: facts.append(f"The player's own count: {n} rolled, {k} hits, {due:.1f} were to be expected. " + ('The odds hold so far' if .8 <= bend <= 1.25 else f"So the sum counts with {'better' if bend > 1 else 'worse'} odds than the book"))
    row = [card.many(round(1 / s['half']['hit']), 'try').replace('trys', 'tries') + ' in a row with nothing to sell happen about 1 time in 3, so never with the last orbs'] if s['half']['hit'] else []
    catch = ([f"The odds are from {book()['patch']} and the game is at {patch}. Look in the notes for changes to item modifiers first"] if patch else []) + row
    catch += [f'{a}: none of the cheapest went in {h:g} hours, so that price is a hope' for a, b, m, h in dead if not b and h >= 12] + [f"{c['sales'][q]['say']}: only {x['total']} for sale, so its price says little" for q, x in s['known'].items() if q != 'base' and 0 < x['total'] < FEW]
    unsure = [f"The odds: {book()['odds']}", 'Prices are asked, not paid'] + ([f"Not asked yet, so counted as nothing: {'; '.join('the white base' if q == 'base' else c['sales'][q]['say'] for q in s['missing'])}" + (f'. {trouble}' if trouble and v != 'NOT SURE YET' else '')] if s['missing'] else [trouble and f'{trouble} These prices are {hours:.0f} hours old'])
    unsure += [f"No price for {', '.join(s['no_price'])}, so that is missing in the cost"] if s['no_price'] else []
    steps = ([f"{i}. {x}" for i, x in enumerate(c.get('steps', []), 1)] if v != 'NOT TODAY' else []) + [step(x, c, s) for x in todo] + ([f"Not worth more today, but a hit for the count: {', '.join(x['say'] for x in unsaid)}"] if unsaid and v != 'NOT SURE YET' else []) + ([c['names']] if c.get('names') and todo else []) + ([c['after']] if c.get('after') else []) if s['known'] and v != 'NOT TODAY' else ['Ask again another day, or keep the orbs for something else'] if s['known'] else ['Ask once more when the market has room']
    say = {'NOT SURE YET': f"not every price is known. {trouble or ''}".strip(' .'), 'NOT TODAY': 'it brings less than it costs'}.get(v) or f"it brings about {s['ratio']:.0f} times what it costs, counted carefully" if v != 'ONLY JUST, SO A SMALL BATCH OR NONE' else 'it brings little more than it costs'
    return card.text(f"CRAFT: {c['title']}", verdict=f'{v}: {say}.', facts=facts, costs=', '.join(f'{q:g} {o}' for o, q in c['orbs'].items()) + f", {c['base']['each']:g} {c['base']['type']}" if s['known'] else None, catch=catch,
                     true='the stash holds ' + ', '.join(f'{q} {o}' for o, q in have.items()) + ', by the last pictures of it' if have else None, unsure=[x for x in unsure if x], next=steps,
                     more=[f'{core.CMD} craft "{c["name"]}" --rolled 10 --hits 1  after a batch. A hit is any line named here', 'Ask the price again before every batch, and price each good one on its own day'])


def every():
    """All crafts in a line each, without a question to the market."""
    out = ['CRAFTS, by the prices that were asked last']
    for c in crafts():
        s = state(c); hours = (time.time() - s['at']) / 3600
        out.append(f"  - {c['name']}: " + (f"{word(s)}, {amount(s['cost'])} a try and {amount(s['half']['value'])} back at half the price. Asked {hours:.0f} hours ago" if s['at'] else 'never asked'))
    return '\n'.join(out + [f'MORE: {core.CMD} card craft "{crafts()[0]["name"]}"  asks today\'s prices'])


def note(c, rolled, hits):
    d = core.read_json(TALLY, {}); t = d.get(c['name']) or dict(rolled=0, hits=0); t = dict(rolled=max(t['rolled'] + rolled, 0), hits=max(t['hits'] + hits, 0))
    if t['hits'] > t['rolled']: raise SystemExit(f"{t['hits']} hits in {t['rolled']} tries cannot be. --rolled is how many were made, --hits how many of those had a line the card names.")
    core.write_json(TALLY, {**d, c['name']: t}, indent=1); _, n, k, due = luck(c)
    return f"{c['name']}: {n} rolled, {k} hits by now, {due:.1f} were to be expected."


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py craft', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name', nargs='*'); ap.add_argument('--again', action='store_true'); ap.add_argument('--rolled', type=int, default=0, help='how many were made'); ap.add_argument('--hits', type=int, default=0, help='how many of those had a line the card names')
    a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    if not a.name: print(every()); return
    c = find(' '.join(a.name))
    if a.rolled or a.hits: print(note(c, a.rolled, a.hits)); return
    try: hunt.allowed()
    except hunt.Stop as e: raise SystemExit(str(e))
    print(text(c, refresh(c, a.again)))


if __name__ == '__main__': main()
