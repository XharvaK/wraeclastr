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
API = 'https://poe.ninja/poe2/api/economy/'
STACKS = 'Currency Essences Runes Ritual UncutGems Fragments Abyss SoulCores Breach Idols Verisium Expedition Delirium Forgemarks LineageSupportGems'.split()
UNIQUES = 'UniqueArmours UniqueAccessories UniqueWeapons UniqueJewels UniqueFlasks UniqueCharms UniqueTablets'.split()


def league():
    """The league to look prices up in. Solo leagues have no market of their own, their parent league says what things are worth."""
    return re.sub(r'\s+', ' ', re.sub(r'\b(?:Solo Self-Found|SSF)\b|\(PL\d+\)', '', core.profile()['character']['league'] or 'Standard')).strip()


def solo(): return bool(re.search(r'\bSSF\b|Solo Self-Found', core.profile()['character']['league'] or ''))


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
    out = dict(at=int(time.time()), league=league(), divine=rate, stack={}, uniques=[], missing=[t for _, t, d in got if not d])
    for kind, t, d in got:
        if not d: continue
        if kind == 'stack':
            name = {i['id']: i['name'] for i in d['core']['items'] + d.get('items', [])}
            for x in d['lines']:
                if x.get('primaryValue') and x['id'] in name and (ex := x['primaryValue'] * rate) > 0:
                    out['stack'][name[x['id']]] = [round(ex, 4 if ex < .01 else 2), round(x.get('volumePrimaryValue') or 0, 2), t]
        else:
            for x in d['lines']:
                if x.get('primaryValue') and x.get('baseType') and (ex := x['primaryValue'] * rate) > 0:
                    out['uniques'].append([x['name'], x['baseType'], round(ex, 4 if ex < .01 else 2), x.get('listingCount') or 0])
    core.write_json(FILE, out)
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
