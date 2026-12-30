#!/usr/bin/env python3
"""Every day's prices in player/prices, one small file a day, and what they say about buying and selling.

  coach.py trends                          what to sell of the stash, what is worth buying, and how often such signals were right
  coach.py trends "Omen of Whittling"      its price on every day there is
  coach.py trends --have "9 Divine Orb" "0 Vaal Orb"   what lies in the stash (from pictures, no import shows it). 0 takes it out

Everything is in Divine Orbs, the one orb that holds its value. The rule was tested on the first 17 days of Conquerors of Wraeclast
(276 things): what rose for a week mostly went on rising, what fell for a week mostly went on falling. So a high is no reason to sell and
a low is no reason to buy. It is a small edge and no promise, score() counts on the player's own log how often it was right.
"""
import datetime, os, re, statistics, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, farm, prices  # noqa: E402

DAYS = os.path.join(core.PLAYER, 'prices')
WEEK, LATER = 7, 3               # days a signal looks back, days after which it is judged
MOVE, TURN, EDGE = .15, .05, .2  # the change in a week, the one in 3 days that a buy also needs, how close to the end of the week's range
TRADED = 50                      # Divine a day, below that a price says little
THIN, LEAP = 1, 4                # Divine a day, below that one odd trade makes the price. How many times the usual price is such a leap
SHARDS = {'Regal Shard': 'Regal Orb', "Artificer's Shard": "Artificer's Orb", 'Chance Shard': 'Orb of Chance', 'Transmutation Shard': 'Orb of Transmutation', 'Alchemy Shard': 'Orb of Alchemy'}  # ten make one
CASH = ('Divine Orb', 'Chaos Orb', 'Exalted Orb')  # money, the rates are for that
SHOWN = 3


def folder(): return os.path.join(DAYS, re.sub(r'[^\w-]+', '-', prices.league()).strip('-').lower())
def day(at=None): return time.strftime('%Y-%m-%d', time.gmtime(at))  # poe.ninja counts in UTC
def before(name, n): return str(datetime.date.fromisoformat(name) - datetime.timedelta(n))


def add(name, stack, uniques, over=True, **rates):
    """Put prices into the file of a day. over: they take the place of what is there."""
    path = os.path.join(folder(), name + '.json'); old = core.read_json(path, {})
    join = lambda a, b: {**a, **b} if over else {**b, **a}
    new = dict(old, **rates, stack=join(old.get('stack', {}), stack), uniques=join(old.get('uniques', {}), uniques))
    if new != old: os.makedirs(folder(), exist_ok=True); core.write_json(path, new)


def steady(d):
    """Takes out what one odd trade did to a price list. What hardly trades and suddenly asks for many times its usual price gets the usual one, and
    a shard is never worth more than a tenth of its orb. What was asked stays under 'raw': the log keeps it too, so a price that stays up counts after some days."""
    days = [x.get('stack', {}) for name, x in log().items() if name < day(d['at'])][-WEEK:]; stack, raw = d['stack'], {}
    for n, (ex, vol, t) in stack.items():
        was = [x[n][-1] if len(x[n]) > 2 else x[n][0] for x in days if n in x]; usual = statistics.median(was) * d['divine'] if len(was) > 2 else 0
        good = usual if usual and vol < THIN and ex >= LEAP * usual else ex
        orb = stack.get(SHARDS.get(n), [0])[0]
        if orb: good = min(good, orb / 10)
        if good < ex: raw[n] = ex; stack[n] = [round(good, 4 if good < .01 else 2), vol, t]
    d['raw'] = raw


def keep(d, weeks):
    """Log a fresh price list. weeks has poe.ninja's line of the last 7 days for each thing, in percent: it fills the days nobody played."""
    one = lambda ex: float(f"{ex / d['divine']:.5g}")
    raw = d.get('raw', {})
    now_ = dict(stack={n: [one(ex), vol, *([one(raw[n])] if n in raw else [])] for n, (ex, vol, _) in d['stack'].items()}, uniques={f'{n}, {base}': [one(ex), count] for n, base, ex, count in d['uniques']})
    add(day(d['at']), now_['stack'], now_['uniques'], exalted=d['divine'])
    for back in range(1, WEEK):
        past = {kind: {} for kind in now_}
        for kind, all_ in now_.items():
            for n, (price, *_) in all_.items():
                w = weeks.get(kind, {}).get(n) or []
                if len(w) == WEEK and None not in (w[-1], w[-1 - back]) and min(w[-1], w[-1 - back]) > -100: past[kind][n] = [float(f'{price / (1 + w[-1] / 100) * (1 + w[-1 - back] / 100):.5g}'), None]
        if any(past.values()): add(before(day(d['at']), back), past['stack'], past['uniques'], over=False)


_cache = {}


def log():
    """{day: its file}, the last 40 days."""
    try: files = sorted((e.name, e.stat().st_mtime_ns, e.path) for e in os.scandir(folder()) if re.fullmatch(r'\d{4}-\d\d-\d\d\.json', e.name))[-40:]
    except OSError: return {}
    if _cache.get('files') != files: _cache.clear(); _cache.update(files=files, log={n[:10]: core.read_json(p, {}) for n, _, p in files})
    return _cache['log']


def week(end=None):
    """The stacks of the 7 days up to that one. Asked once for many names: every look at the log is a look at its folder."""
    d = log()
    return [d.get(before(end or day(), b), {}).get('stack', {}) for b in range(WEEK - 1, -1, -1)]


def week_of(name, end=None, days=None):
    """Its price on the 7 days up to that one, None where there is none."""
    return [(x.get(name) or [None])[0] for x in (week(end) if days is None else days)]


def signal(w):
    """'buy', 'sell' or None for the prices of a week."""
    if len(w) < WEEK or not all(w): return None
    change, low, high = w[-1] / w[0] - 1, min(w), max(w); place = (w[-1] - low) / (high - low) if high > low else .5
    if change <= -MOVE and place <= EDGE: return 'sell'
    if change >= MOVE and place >= 1 - EDGE and w[-1] / w[-4] - 1 >= TURN: return 'buy'


def score():
    """How often each signal was right 3 days later, on every day of the log: {'buy': [right, all], 'sell': [right, all]}."""
    d, out = log(), dict(buy=[0, 0], sell=[0, 0]); days = list(d)
    if _cache.get('score'): return _cache['score']
    weeks = {x: week(x) for x in days}
    for name, (_, vol, *_) in (d[days[-1]].get('stack', {}) if days else {}).items():
        if not vol or vol < TRADED or name in CASH: continue
        for x in days:
            then = before(x, -LATER)
            if then not in d or then == days[-1]: continue  # the last day is not over
            w = week_of(name, days=weeks[x]); s, after = signal(w), (d[then].get('stack', {}).get(name) or [None])[0]
            if s and after: out[s][1] += 1; out[s][0] += after > w[-1] if s == 'buy' else after < w[-1]
    _cache['score'] = out
    return out


def stash(): return {k: n for k, n in farm.read(farm.STASH).items() if n}


def signals():
    """For the page and the coach, or None without a market or a log of today or yesterday. sell and keep are about the stash, buy is what one can afford."""
    d = log()
    if prices.solo() or not d or list(d)[-1] < before(day(), 1): return None
    last = list(d)[-1]; have, today, icons = stash(), d[last], core.read_json(os.path.join(core.DATA, 'icons', 'index.json'), {})
    seven = week(last); ex, purse, out = today.get('exalted') or 0, max(1, have.get('Divine Orb', 0) / 3), dict(sell=[], keep=[], buy=[])
    for name, (price, vol, *_) in today['stack'].items():
        s = signal(week_of(name, days=seven)) if vol and vol >= TRADED and name not in CASH else None
        n = have.get(name, 0); kind = {'sell': 'sell' if n else None, 'buy': 'keep' if n else 'buy' if price <= purse else None}.get(s)
        if kind: out[kind].append(dict(name=name, n=n, divine=price, exalted=price * ex, worth=price * max(n, 1) * ex, week=round(100 * (price / week_of(name, days=seven)[0] - 1)), price=f'{price:.1f} Divine' if price >= 1 else f'{price * ex:.0f} Exalted', volume=vol, icon=icons.get(name)))
    chaos = today['stack'].get('Chaos Orb', [0])[0] * ex
    out['sell'] = sorted((x for x in out['sell'] if x['worth'] >= chaos), key=lambda x: -x['worth']); out['keep'].sort(key=lambda x: -x['worth']); out['buy'].sort(key=lambda x: -x['volume'])
    return dict({k: v[:SHOWN] for k, v in out.items()}, day=last, right=score(), days=len(d))


def have(words):
    s = farm.read(farm.STASH); known = prices.load()['stack']
    for w in words:
        n, _, name = w.partition(' ')
        if not n.isdigit() or not name: raise SystemExit(f'"{w}": write the number and the name, like "9 Divine Orb".')
        real = next((k for k in known if k.lower() == name.strip().lower()), None)
        if not real and not name.endswith('Tablet'): raise SystemExit(f'No price for "{name}". Look for its name with coach.py prices "{name.split()[-1]}".')
        s[real or name] = int(n)
    core.write_json(farm.STASH, {k: v for k, v in s.items() if v}); print(f'{len(stash())} kinds of things in the stash.')


def main(argv=None):
    core.utf8(); words = sys.argv[1:] if argv is None else argv
    if words[:1] == ['--have']: return have(words[1:])
    d = log()
    if words:
        word = ' '.join(words).lower(); names = {(k, n) for x in d.values() for k in ('stack', 'uniques') for n in x.get(k, {}) if word in n.lower()}
        for k, n in sorted(names)[:12]:
            print(f'{n}, in Divine: ' + ', '.join(f'{x[5:]} {v[k][n][0]:g}' for x, v in d.items() if n in v.get(k, {})) + (f'. Signal: {signal(week_of(n, list(d)[-1])) or "none"}' if k == 'stack' else ''))
        return None if names else print('Nothing in the log has that name.')
    s = signals()
    if not s: return print('No signals: they need a trade league and prices of today or yesterday. coach.py prices gets them.')
    print(f"Log: {s['days']} days, the last one {s['day']}. Stash: {len(stash())} kinds of things.")
    for k, title in (('sell', 'SELL, it falls'), ('keep', 'KEEP, it rises'), ('buy', 'BUY, it rises')):
        print(title + ': ' + ('; '.join(f"{str(x['n']) + 'x ' if x['n'] else ''}{x['name']} {x['week']:+d}% in a week, {x['worth']:.0f} Exalted{'' if k != 'buy' else ', ' + x['price']}" for x in s[k]) or 'nothing'))
    for k, (right, all_) in s['right'].items():
        if all_: print(f'{k}: right {right} of {all_} times, {100 * right / all_:.0f}%, {LATER} days later')
    print('CATCH: a small edge, no promise. Buying and selling again costs gold and the gap between both prices.')


if __name__ == '__main__': main()
