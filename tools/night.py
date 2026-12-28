#!/usr/bin/env python3
"""The goodnight card: the maps of today, the deaths, the loot, the shop, and the one thing to do first tomorrow. On the page and for the coach.

  coach.py night                                         what the tools think comes first
  coach.py night --first "Buy the ring for 2 Divine"     what was talked about counts more

Tomorrow's first chat hears of that one thing again.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import core, diary, now, shop  # noqa: E402

FILE = core.Mine('auto', 'night.json')
SLEEP, OLD = 4 * 3600, 48 * 3600  # seconds: after that long it is another day, and after that long nobody cares any more


def first_thing(s):
    """The one thing for tomorrow: what is broken, then money that lies in the shop, then the best next step."""
    jobs = [j for j in s['jobs'] if j['kind'] not in ('done', 'goal')]; say = lambda j: j['a'] + (f": {j['b']}" if j['b'] else '')
    fix = next((j for j in jobs if j['kind'] == 'fix'), None); shop_ = next(iter(shop.nudges()), None)
    if fix: return say(fix)
    if shop_: return f"{shop_['a']}: {shop_['b']}"
    if jobs: return say(jobs[0])
    r = next(iter(s['routes']), None); return f"{r['target']}, your next passive" if r else 'Nothing is open. Just play'


def card(first=None):
    since = diary.today(); d = diary.look(since); lines = []
    if d['maps']:
        lines.append(f"{diary.many(d['maps'], 'map')}, about {d['seconds'] / d['maps'] / 60:.0f} minutes each")
        lines.append((f"{diary.many(d['deaths'], 'death')}" + (f", mostly {diary.CAUSES[max(d['why'], key=d['why'].get)].lower()}" if d['why'] else '')) if d['deaths'] else 'Not one death')
    if d['hour'] is not None: lines.append(f"{diary.money(d['loot'])} of loot from {diary.many(d['priced'], 'map')} with a look into the bag")
    sold = [x for x in shop.book() if (x.get('gone') or {}).get('price') and x['gone']['at'] >= since]
    if sold: lines.append(f"Sold: {', '.join(x['name'] for x in sold[:3])}{f' and {len(sold) - 3} more' if len(sold) > 3 else ''}, {diary.money(sum(shop.worth(x['gone']['price']) for x in sold))}")
    first = (first or first_thing(now.build())).strip().rstrip('.')
    return lines + [f'First tomorrow: {first}'], first


def morning():
    """What last night's card said comes first, once, for the coach of the next day."""
    n = core.read_json(FILE, {})
    if not n.get('first') or n.get('told') or not SLEEP < time.time() - n['at'] < OLD: return None
    core.write_json(FILE, dict(n, told=True)); return f"Last night's card said what comes first today: {n['first']}. Is it still so? Then begin with it."


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py night', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--first'); a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    lines, first = card(a.first); core.write_json(FILE, dict(at=time.time(), first=first))
    core.write_json(now.MAPCARD, dict(id=f'night:{time.time():.0f}', at=time.time(), title='Good night', lines=lines))
    print('GOOD NIGHT, on the page now:\n' + '\n'.join(f'  - {x}' for x in lines) + '\nSay good night in two sentences: the best thing of today, and the first thing tomorrow. No advice.')


if __name__ == '__main__': main()
