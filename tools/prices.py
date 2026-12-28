#!/usr/bin/env python3
"""What things sell for in your league, from poe.ninja's public price list. The loot filter and the farm tips use it.

  coach.py prices                  gets today's prices (about 5 seconds) and keeps them in data/prices.json
  coach.py prices "Orb of Chance"  says what is known about names with these words, from the saved list

Everything is in Exalted Orbs. Prices of uniques are asking prices. A low volume (Divine a day) means a shaky price.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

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
    out = dict(at=int(time.time()), league=league(), divine=rate, stack={}, uniques=[], missing=[t for _, t, d in got if not d]); weeks = dict(stack={}, uniques={})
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
                    weeks['uniques'][f"{x['name']}, {x['baseType']}"] = (x.get('sparkLine') or {}).get('data')
    core.write_json(FILE, out)
    import trends  # it reads the prices of this file
    trends.keep(out, weeks)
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


def fetch_rates():
    """What a Divine is worth now and was on the days before. Two small questions, not the whole list."""
    q = urllib.parse.quote(league()); r = ask(f'exchange/current/overview?league={q}&type=Currency')['core']['rates']; days = {}
    if not (r.get('exalted') and r.get('chaos')): raise ValueError(f'no rates for {league()}')
    try:
        for p in ask(f'exchange/current/details?league={q}&type=Currency&id=divine-orb')['pairs']:
            for x in p.get('history') or []:
                if p['id'] in ('exalted', 'chaos') and x.get('rate'): days.setdefault(x['timestamp'][:10], {})[p['id']] = x['rate']
    except (OSError, ValueError, KeyError): pass  # the rates of now are what counts
    today = time.strftime('%Y-%m-%d', time.gmtime())
    out = dict(at=int(time.time()), league=league(), exalted=r['exalted'], chaos=r['chaos'], days=[[d, x['exalted'], x['chaos']] for d, x in sorted(days.items()) if d < today and len(x) == 2][-7:])
    core.write_json(RATES, out)
    return out


def rates():
    """The rates for the page, or None: each with the days before it and the change since yesterday in percent.
    dates: the days of all of them, the last one is today."""
    d = core.read_json(RATES, {})
    if d.get('league') != league() or solo() or time.time() - d['at'] > OLD_RATES: return None
    icons, days = core.read_json(os.path.join(core.DATA, 'icons', 'index.json'), {}), d['days']
    yesterday = bool(days) and days[-1][0] == time.strftime('%Y-%m-%d', time.gmtime(d['at'] - 86400))
    def line(one, other, worth):
        now_, was = worth(d['exalted'], d['chaos']), [worth(ex, chaos) for _, ex, chaos in days]
        return dict(one=one, other=other, icons=[icons.get(f'{one} Orb'), icons.get(f'{other} Orb')], rate=now_, days=[*was, now_], change=round(100 * (now_ / was[-1] - 1)) if yesterday else None)
    return dict(at=d['at'], dates=[x[0] for x in days] + [time.strftime('%Y-%m-%d', time.gmtime(d['at']))], lines=[line('Divine', 'Exalted', lambda ex, chaos: ex), line('Chaos', 'Exalted', lambda ex, chaos: ex / chaos), line('Divine', 'Chaos', lambda ex, chaos: chaos)])


def main(argv=None):
    core.utf8(); words = sys.argv[1:] if argv is None else argv
    if words:
        d, word = load(), ' '.join(words).lower()
        for n, (ex, vol, t) in d['stack'].items():
            if word in n.lower(): print(f'{n}: {ex} Exalted, volume {vol} Divine a day ({t})')
        for n, base, ex, count in d['uniques']:
            if word in n.lower() or word in base.lower(): print(f'{n}, {base}: asked {ex} Exalted, {count} listed')
    else:
        d = fetch()
        print(f"{d['league']}: {len(d['stack'])} stackable items and {len(d['uniques'])} uniques. 1 Divine is {d['divine']:.0f} Exalted.{' No answer for: ' + ', '.join(d['missing']) if d['missing'] else ''}")


if __name__ == '__main__': main()
