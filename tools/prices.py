#!/usr/bin/env python3
"""What things sell for in your league, from poe.ninja's public price list. The loot filter and the farm tips use it.

  coach.py prices                  gets today's prices (about 5 seconds) and keeps them in data/prices.json
  coach.py prices "Orb of Chance"  says what is known about names with these words, from the saved list

Everything is in Exalted Orbs. Prices of uniques are asking prices. A low volume (Divine a day) means a shaky price.
"""
import calendar, json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, divview  # noqa: E402

FILE = os.path.join(core.DATA, 'prices.json')
RATES = os.path.join(core.DATA, 'rates.json')  # Divine, Chaos and Exalted Orbs against each other, for the page
API = 'https://poe.ninja/poe2/api/economy/'
STACKS = 'Currency Essences Runes Ritual UncutGems Fragments Abyss SoulCores Breach Idols Verisium Expedition Delirium Forgemarks LineageSupportGems'.split()
UNIQUES = 'UniqueArmours UniqueAccessories UniqueWeapons UniqueJewels UniqueFlasks UniqueCharms UniqueTablets'.split()


def league():
    """The league to look prices up in. Solo leagues have no market of their own, their parent league says what things are worth."""
    return re.sub(r'\s+', ' ', re.sub(r'\b(?:Solo Self-Found|SSF)\b|\(PL\d+\)', '', core.profile()['character']['league'] or 'Standard')).strip()


def solo(): return bool(re.search(r'\bSSF\b|Solo Self-Found', core.profile()['character']['league'] or ''))


FORGED = re.compile(r"^(Runeforged|Runemastered|Runefather's) ")  # what the Verisium Anvil makes of a base. Nothing drops like that
WORTH_FORGING = 3  # Chaos more than before, because the Verisium costs something too, and only the anvil shows how much


def forged(book, name, base):
    """(what sellers ask, how many are for sale) for this unique once it is runeforged, None when that is hardly more or hardly anybody sells one. A fact and no advice: what the anvil takes is on no list."""
    ex = next((ex for n, b, ex, _ in book['uniques'] if (n, b) == (name, base)), 0); chaos = (book['stack'].get('Chaos Orb') or [15])[0]
    return max(((e, c) for n, b, e, c in book['uniques'] if n == name and FORGED.match(b) and FORGED.sub('', b) == base and c >= 20 and e >= ex + WORTH_FORGING * chaos), default=None)


def ask(path):
    req = urllib.request.Request(API + path, headers={'User-Agent': 'Mozilla/5.0 (compatible; wraeclastr)'})
    with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)


def fetch():
    """Get everything and save it. Nothing is saved when the basic orbs are missing."""
    q = urllib.parse.quote(league())
    def one(job):
        kind, t = job
        try: return kind, t, ask(f"{'exchange/current' if kind == 'stack' else 'stash/current/item'}/overview?league={q}&type={t}")
        except (OSError, ValueError): return kind, t, None
    with ThreadPoolExecutor(4) as pool: got = list(pool.map(one, [('stack', t) for t in STACKS] + [('unique', t) for t in UNIQUES]))
    rate = next((d['core']['rates'].get('exalted') for k, t, d in got if t == 'Currency' and d and (d.get('core') or {}).get('rates')), None)  # one Divine in Exalted
    if not rate: raise SystemExit(f'poe.ninja has no prices for {league()}. The old list stays.')
    out = dict(at=int(time.time()), league=league(), divine=rate, stack={}, uniques=[], pictures={}, missing=[t for _, t, d in got if not d]); weeks = dict(stack={}, uniques={})
    for kind, t, d in got:
        if not d: continue
        if kind == 'stack':
            name = {i['id']: i['name'] for i in d['core']['items'] + d.get('items', [])}
            for x in d['lines']:
                if x.get('primaryValue') and x['id'] in name and (ex := x['primaryValue'] * rate) > 0:
                    out['stack'][name[x['id']]] = [round(ex, 4 if ex < .01 else 2), round(x.get('volumePrimaryValue') or 0, 2), t]
                    weeks['stack'][name[x['id']]] = (x.get('sparkline') or {}).get('data')
        else:
            for x in d['lines']:
                if x.get('primaryValue') and x.get('baseType') and (ex := x['primaryValue'] * rate) > 0:
                    out['uniques'].append([x['name'], x['baseType'], round(ex, 4 if ex < .01 else 2), x.get('listingCount') or 0])
                    if str(x.get('icon')).startswith('https://web.poecdn.com/'): out['pictures'][f"{x['name']}, {x['baseType']}"] = x['icon']
                    weeks['uniques'][f"{x['name']}, {x['baseType']}"] = (x.get('sparkLine') or {}).get('data')
    import trends  # it reads the prices of this file
    trends.steady(out); core.write_json(FILE, out); trends.keep(out, weeks)
    return out


_cache = {}


def load():
    """The saved list. Prices of another league count for nothing."""
    try: stamp = os.stat(FILE).st_mtime_ns
    except OSError: return dict(at=0, divine=0, stack={}, uniques=[], missing=[])
    key = (FILE, stamp)
    if key not in _cache: _cache.clear(); _cache[key] = core.read_json(FILE, {})
    d = _cache[key]
    return d if d.get('league') == league() else dict(at=0, divine=0, stack={}, uniques=[], missing=[])


# ---------- the orbs against each other ----------

OLD_RATES = 6 * 3600  # seconds until rates are no longer worth showing
LATE = 4 * 3600  # DivView has nothing newer for so long: then poe.ninja is asked
NAMES = [('Divine', 'Exalted'), ('Chaos', 'Exalted'), ('Divine', 'Chaos')]


def fetch_rates():
    """The orbs against each other, now and hour by hour for a week, from DivView. Where that does not help, poe.ninja: now and day by day.
    at: when these prices were first seen here. looked: when somebody last asked."""
    now_, old = int(time.time()), core.read_json(RATES, {})
    old = old if old.get('league') == league() and old.get('source') == 'DivView' else None
    try: out = divview.fetch(league(), old)
    except (OSError, ValueError, KeyError, TypeError, EOFError):
        if old and now_ - old['until'] < LATE: raise  # one failed question, the prices are still good
        out = None
    if not out or now_ - out['until'] > LATE: out = by_day()
    out.update(looked=now_, at=old['at'] if old and old['until'] == out['until'] else now_)
    core.write_json(RATES, out)
    return out


def by_day():
    """What a Divine is worth now and was on the days before, by poe.ninja. Two small questions, not the whole list."""
    q = urllib.parse.quote(league()); r = ask(f'exchange/current/overview?league={q}&type=Currency')['core']['rates']; days = {}
    if not (r.get('exalted') and r.get('chaos')): raise ValueError(f'no rates for {league()}')
    try:
        for p in ask(f'exchange/current/details?league={q}&type=Currency&id=divine-orb')['pairs']:
            for x in p.get('history') or []:
                if p['id'] in ('exalted', 'chaos') and x.get('rate'): days.setdefault(calendar.timegm(time.strptime(x['timestamp'][:10], '%Y-%m-%d')), {})[p['id']] = x['rate']
    except (OSError, ValueError, KeyError): pass  # the rates of now are what counts
    now_ = int(time.time()); today = now_ // 86400 * 86400; days = {d: x for d, x in days.items() if today - 7 * 86400 <= d < today and len(x) == 2}; yesterday = today - 86400 in days
    days[today] = r; line, was = [], None
    for d in range(min(days), today + 1, 86400): was = days.get(d) or was; line.append((was['exalted'], was['chaos']))
    series = [[ex for ex, _ in line], [ex / chaos for ex, chaos in line], [chaos for _, chaos in line]]
    return dict(league=league(), source='poe.ninja', until=now_, start=min(days), step=86400, series=series, day=[round(100 * (s[-1] / s[-2] - 1), 1) if yesterday else None for s in series],
                week=[round(100 * (s[-1] / s[0] - 1), 1) if len(s) == 8 else None for s in series])


def rates_due(d):
    """When it is worth asking again. DivView has the prices of an hour about a quarter of an hour after it ended, and then a look costs next to nothing."""
    if d.get('league') != league() or 'looked' not in d: return 0
    return max(d['looked'] + 300, d['until'] + 3600 + 720) if d['source'] == 'DivView' else d['looked'] + 3600


def rates():
    """The rates for the page, or None: each with its week and the change in percent, over 24 hours (day) and over seven days (week)."""
    d = core.read_json(RATES, {})
    if d.get('league') != league() or 'series' not in d or solo() or time.time() - d['until'] > OLD_RATES: return None
    icons = core.read_json(os.path.join(core.DATA, 'icons', 'index.json'), {})
    return dict({k: d[k] for k in ('at', 'source', 'until', 'start', 'step')}, lines=[dict(one=one, other=other, icons=[icons.get(f'{one} Orb'), icons.get(f'{other} Orb')], rate=s[-1], line=s, day=day, week=week)
                                                                                     for (one, other), s, day, week in zip(NAMES, d['series'], d['day'], d['week'])])
