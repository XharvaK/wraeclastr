#!/usr/bin/env python3
"""Tips on what to farm in maps: "do this, it drops something that sells". They show as heads-ups in town, only in the endgame.

  coach.py farm          says which tips there are today, and why
  coach.py farm --look   the daily look: today's prices, and new headlines for the coach to judge. The first chat of a day does it

What to farm stands in db/farm.json, with the source of each tip. That file comes with Wraeclastr and nobody edits it. What a coach finds goes in
player/farm.json, in the same shape: at most three finds a day, 1.0 and later only. The same id takes the place of a tip, {"id": "ritual", "off": true} takes it out.
player/stash.json lists what the player has in the stash, from pictures ({"Ritual Tablet": 2}), because no import shows the stash. It belongs to
the player and not to one character, like the tips they have seen.
"""
import datetime, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, prices  # noqa: E402

FILE = os.path.join(core.ROOT, 'db', 'farm.json')
OWN = os.path.join(core.PLAYER, 'farm.json')
STASH = os.path.join(core.PLAYER, 'stash.json')
STATE = os.path.join(core.AUTO, 'farm.json')  # today's three, how often each was shown, how often "Not now" was clicked, headlines seen
A_DAY, ENOUGH, WORTH = 3, 2, 5  # tips a day, "Not now" until a kind stops, Exalted from which a tip is worth the time
NEWS = 'https://maxroll.gg/poe2/category/news'  # it carries the patch notes too


def read(path): return core.read_json(path, {})
def write(s): core.write_json(STATE, s)


def today():
    """The player's day. It turns at 06:00, because people play past midnight."""
    return str((datetime.datetime.now(core.zone()) - datetime.timedelta(hours=6)).date())


def listed():
    """The tips that come along, with the finds of the coach over them. One that lacks something is left out, it was written by hand."""
    all_ = {t['id']: t for t in [*(read(FILE).get('tips') or []), *(read(OWN).get('tips') or [])] if isinstance(t, dict) and t.get('id')}
    return [t for t in all_.values() if not t.get('off') and isinstance(t.get('items'), dict) and t.get('b') and (t.get('a') or t.get('a_own'))]


def possible(area, jobs):
    """[(score, id, a, b)] of everything that can be done now, best first."""
    if prices.solo(): return []
    stack, s, out, have = prices.load()['stack'], read(STATE), [], {k for k, n in read(STASH).items() if n}
    for t in listed():
        own = t.get('own') in have
        if not own and not t.get('a') or s.get('no', {}).get(t['id'], 0) >= ENOUGH: continue
        can = [(stack[n][0], n) for n, lv in t['items'].items() if isinstance(lv, (int, float)) and lv <= area and n in stack]
        if not can or max(can)[0] < WORTH: continue
        ex, item = max(can)
        need = bool(t.get('need')) and any(j['key'].startswith('swap:') and t['need'] in j['key'].lower() for j in jobs)
        fill = lambda x: x.replace('{item}', item).replace('{price}', f'{ex:.0f}')
        out.append((min(ex, 150) * (1.5 if own else 1) * (1.5 if need else 1) / (1 + s.get('shown', {}).get(t['id'], 0)), t['id'], fill(t.get('a_own') or t['a'] if own else t['a']), fill(t.get('b_need') or t['b'] if need else t['b'])))
    return sorted(out, reverse=True)


def tips(area, jobs):
    """Today's tips as heads-ups. The same three all day, the least seen ones tomorrow."""
    s = read(STATE)
    if s.get('day') != today():
        shown = s.get('shown', {})
        for i in s.get('ids', []): shown[i] = shown.get(i, 0) + 1
        s.update(day=today(), ids=[], shown=shown); write(s)
    all_ = {t[1]: t for t in possible(area, jobs)}
    if all_ and not s.get('ids'): s['ids'] = list(all_)[:A_DAY]; write(s)
    return [dict(key='head:farm:' + i, a=all_[i][2], b=all_[i][3], hunt=None) for i in s.get('ids', []) if i in all_]


def refuse(key, n=1):
    """"Not now" was clicked. The second time that kind of tip stops. n is -1 when the click is taken back."""
    s, i = read(STATE), key.rpartition(':')[2]
    s.setdefault('no', {})[i] = max(s.get('no', {}).get(i, 0) + n, 0); write(s)


def headlines():
    try:
        req = urllib.request.Request(NEWS, headers={'User-Agent': 'Mozilla/5.0 (compatible; wraeclastr)'})
        with urllib.request.urlopen(req, timeout=15) as r: t = r.read().decode('utf-8', 'replace')
    except OSError: return None
    return [(f'https://maxroll.gg{u}', u.rpartition('/')[2].replace('-', ' ')) for u in dict.fromkeys(re.findall(r'href="(/poe2/news/[\w-]+)"', t))]


def look(force=False):
    """Once a day, in the endgame. Returns text for the coach, '' when it was done today."""
    s = read(STATE)
    if s.get('looked') == today() and not force: return ''
    L = [f'DAILY LOOK ({today()}, once a day):']
    try: d = prices.fetch(); L.append(f"  Prices are new: 1 Divine is {d['divine']:.0f} Exalted.")
    except (SystemExit, OSError, ValueError, KeyError) as e: L.append(f'  No new prices ({e}), the old ones count.')
    seen, first, found = set(s.get('seen', [])), not s.get('seen'), headlines()
    if found is None: L.append('  Maxroll news: no answer.')
    else: L += [f'  Maxroll news: {title}  {url}' for url, title in [x for x in found if x[0] not in seen][:5 if first else 8]] or ['  Maxroll news: nothing new.']
    L.append(f'  Your part, two or three minutes: read what looks useful, do one web search for what players farm right now, and put at most three finds in {core.shown(OWN)},\n'
             f'  in the shape of db/farm.json, with source and date. Only 1.0 and later, no boosting sites. Take out what no longer holds. Nothing useful is a fine answer. Do not report this to {core.name()} unless it changes their plans.')
    s = read(STATE); s.update(looked=today(), seen=list(dict.fromkeys([*(s.get('seen') or []), *(u for u, _ in found or [])]))[-600:]); write(s)
    return '\n'.join(L)


def main(argv=None):
    core.utf8()
    if '--look' in (sys.argv[1:] if argv is None else argv): return print(look(True))
    import now
    s = now.build(); area = now.farm_area(s['session'])
    if s['act'] < core.ENDGAME: return print('Farming starts with the maps. In the campaign the next quest reward or area is always the better way.')
    print(f'Area level {area}. Today: ' + '; '.join(f"{t['a']}: {t['b']}" for t in tips(area, s['jobs'])))
    for score, i, a, b in possible(area, s['jobs']): print(f'  {score:6.1f}  {i}: {a}. {b}')
    no = read(STATE).get('no', {})
    if no: print('Not now:', no, f'({ENOUGH} times stops it. To bring one back, take it out of "no" in {STATE})')


if __name__ == '__main__': main()
