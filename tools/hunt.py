#!/usr/bin/env python3
"""One market hunt, start to finish: search, throw out what the character cannot wear, have Path of Building put the rest on one by one,
keep only clear upgrades, make an exact link for each of the best three, and put them on the page as cards to click.

  coach.py hunt boots --budget 10 --want life fire --must movement=20
  coach.py hunt weapon --want "cast speed" --max "2 Divine"
  coach.py hunt belt --unique "Headhunter"
  coach.py hunt jewel --unique "Prism of Belief" --want "level of all flicker strike skills"
  coach.py hunt jewel --unique    without a name: every unique for that slot and what it costs
  coach.py hunt             without a slot: what hunt.json describes

Only the slot is needed. The same words in hunt.json, for a search that comes back often:
  {
    "slot": "boots",              weapon, offhand, helmet, body armour, gloves, boots, belt, amulet, ring, second ring, jewel
    "budget": 10,                 the cheap try, in Exalted. When nothing up to there is a clear upgrade it looks further and says so. Without it: by act
    "max": "1 Divine",            how far it looks, "2 Divine" or a number of Exalted. Without it: "budget_max" in plan.json, then by act
    "want": ["life", "fire"],     what matters most, best first. Scored, not required. Without it: what the engine finds best for the build
    "must": {"movement": 20},     the least it has to have. What would fall under the goal of the act is added by itself (floors)
    "min_level": 54,              item level requirement at least
    "base": "Velour Shoes",       exact base type
    "unique": "Name"              for a unique item ("base" only when several have that name)
  }
Words for want and must: life, mana, fire, cold, lightning, chaos, elemental, movement, rarity, energy shield, evasion, armour, runic ward, block,
spirit, dps, physical dps, elemental dps, strength, dexterity, intelligence, attributes, sockets. And any other line in the game's own words,
without its number: "increased Mana Regeneration Rate", "reduced Slowing Potency of Debuffs on You". A part of an ordinary modifier will do:
"cast speed", "level of all minion skills". market.py knows where the market keeps each of them. A word it does not know stops the hunt.

A jewel goes into a socket that is still empty, otherwise in the place of the one that does least. The hunt says which.

Built in: instant buyout only, the character's level and Attributes, one exact listing per link. It never buys anything and needs no login.
The address it asks is the trade site's own, GGG's rules for tools do not list it. So it only searches after a click or a question, far under
the site's limits, and "on = false" under [market] in player/settings.toml switches it off.
"""
import argparse, collections, copy, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, character, core, engine, facts, gear, imports, market, now, prices, slots, totals, weapons, worth  # noqa: E402
from core import read_json, write_json  # noqa: E402
from market import NAMES, PERCENT, UNIT, bare, has, value, where  # noqa: E402

SITE = 'https://www.pathofexile.com'
CALLS = os.path.join(core.AUTO, 'market_calls.json')
# (calls, seconds): the market's own limits per address (Dec 2026) with room to spare, because the player's browser counts too.
LIMITS = {'POST': [(4, 10), (12, 60), (25, 300)], 'GET': [(9, 4), (13, 12), (42, 300)]}
# Within all of those, 27 calls of both kinds in two minutes still earned a 10 minute pause, and so did 19, and 16 in five minutes. So: never more than this in 5 minutes.
ALL_CALLS, ONE_HUNT = 14, 12
# A clear upgrade: damage and survival together go up by CLEAR percent, and by DEAR more the closer the price comes to "max"
# (so 5% for next to nothing, 12% for the whole budget). When something the character survives or deals falls by more than SLIP, that loss counts double.
CLEAR, DEAR, SLIP = 5, 7, 2
TRY = 60       # how many the engine puts on, about half a second each
STARTER = 16   # up to this level people still wear the first bases, which ask for no Attributes
ONE_NODE = 5   # Attribute points one travel passive gives: a gap that can be closed at once


class Stop(Exception):
    """A reason in plain words."""


def page(): return f'{SITE}/trade2/search/poe2/{urllib.parse.quote(prices.league())}/'


def allowed():
    if not core.market_on(): raise Stop('The market hunt is switched off ("on" under [market] in player/settings.toml).')
    if prices.solo(): raise Stop('This character plays solo self-found, so there is no market.')


# ---------- asking the site, slowly ----------

def pause(seconds):
    m = math.ceil(seconds / 60)
    return Stop(f"The market needs a pause. The next search is possible in {m} minute{'s' if m > 1 else ''}.")


def wait_for(calls):
    """Seconds until that many more calls fit."""
    d, t = read_json(CALLS, {}), time.time()
    done = sorted(x for m in LIMITS for x in d.get(m, []) if t - x < 300)
    over = len(done) + calls - ALL_CALLS
    return max(d.get('blocked', 0) - t, done[over - 1] + 300 - t if over > 0 else 0, 0)


def turn(method):
    """Wait until one more call is fine. Remembered on disk, so hunts right after each other count together."""
    while True:
        with core.only_one('market_calls', wait=5):
            d, t = read_json(CALLS, {}), time.time()
            wait, done = wait_for(1), [x for x in d.get(method, []) if t - x < 300]
            for calls, seconds in LIMITS[method]:
                recent = [x for x in done if t - x < seconds]
                if len(recent) >= calls: wait = max(wait, recent[-calls] + seconds - t + 0.1)
            if wait <= 0:
                write_json(CALLS, {**d, method: done + [t]})
                return
        if wait > 20: raise pause(wait)
        time.sleep(wait)


def call(method, path, body=None):
    allowed(); turn(method)
    r = urllib.request.Request(SITE + path, data=json.dumps(body).encode() if body else None, method=method, headers={'User-Agent': 'wraeclastr/1.0', 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=25) as a: return json.loads(a.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raw_wait = e.headers.get('Retry-After')
            try: wait = max(math.ceil(float(raw_wait)), 1) if raw_wait else 60
            except ValueError: wait = 60
            with core.only_one('market_calls', wait=5):
                write_json(CALLS, {**read_json(CALLS, {}), 'blocked': time.time() + wait, 'why': {k: v for k, v in e.headers.items() if k.lower().startswith(('x-rate-limit', 'retry-after'))}})
            raise pause(wait)
        if e.code in (502, 503, 504): raise Stop('The market is down right now, mostly that is a patch or a restart. Try again in a few minutes.')
        raise Stop(f'The market refused the search ({e.code}): {e.read().decode(errors="replace")[:200]}')
    except (urllib.error.URLError, TimeoutError, ValueError) as e: raise Stop(f'The market did not answer: {e}')


def search(body): return call('POST', '/api/trade2/search/poe2/' + urllib.parse.quote(prices.league()), body)


def fetch(ids, query):
    out = []
    for i in range(0, len(ids), 10): out += call('GET', '/api/trade2/fetch/' + ','.join(ids[i:i + 10]) + '?query=' + query).get('result') or []
    return [r for r in out if r and r.get('item') and not r.get('gone')]


# ---------- what an item is worth to this character ----------

def with_runes(it, worn):
    """The item with the runes of the old one in its empty sockets. The engine counts damage and defences that way too (wear in engine.lua), and a
    resistance that sits in a rune is not lost with the item: the player puts the same one into the new one."""
    has = lambda x: [r for r in x.get('socketedItems') or [] if 'Rune' in str(r.get('typeLine'))]
    mine, free = has(worn or {}), market.sockets(it) - len(it.get('socketedItems') or [])
    if not mine or free <= 0: return it
    lines, share = [x for kind, x in character.lines(worn) if kind == 'rune' and not x.startswith('Bonded')], 1
    if len({r.get('typeLine') for r in mine}) == 1: share = free / len(mine)
    elif free < len(mine): return it  # nobody knows which of them it would be
    return dict(it, runeMods=[*(it.get('runeMods') or []), *(dict(description=re.sub(r'\d+(?:\.\d+)?', lambda m: f'{float(m[0]) * share:g}', x)) for x in lines)])


def put_on(c, it, slot):
    """The character with this item on."""
    c = copy.deepcopy(c); it = dict(copy.deepcopy(it), inventoryId=slot)
    key = 'jewels' if slot == 'PassiveJewels' else 'equipment'; rest = c.get(key) or []
    worn = next((x for x in rest if x.get('inventoryId') == slot and (key != 'jewels' or x.get('x') == it.get('x'))), None)
    c[key] = [x for x in rest if x is not worn] + [it if key == 'jewels' else with_runes(it, worn)]
    return c


def shown(n): return {r['element']: [r['shown'], r['goal'] if r['element'] != 'Chaos' else r['cap']] for r in n['resistances']}  # {element: [what the character sheet says, the goal]}


def holes(n): return f"{n} socket{'s' if n > 1 else ''}"
def amount_of(k, n): return f"{round(n):g}{'%' if k in PERCENT else ''} {NAMES[k]}"


def wears(it):
    """What is in that slot now, for the page."""
    if not it: return None
    v, n = value(it), market.sockets(it)
    return dict(name=slots.name_of(it), base=it.get('baseType') or it.get('typeLine'), rarity=it.get('rarity'), icon=it.get('icon'),
                has=[amount_of(k, v[k]) for k in NAMES if v[k]] + [f'{n} {a}' for a, n in market.points_of(it).items()] + ([holes(n)] if n else []) + worth.oddities(it)[0][:3])


def judge(c, cls, act, before, worn, it, slot, spec):
    """An estimate of one listing against what is worn, good enough to choose what the engine tries. A plain sentence when it cannot be worn."""
    if totals.asks_level(it) > (c.get('level') or 1): return 'too high a level'
    after = totals.numbers(put_on(c, it, slot), cls, act)
    if after['spirit']['spare'] < min(0, before['spirit']['spare']): return 'not enough Spirit'
    had = totals.shortages(before); short = {a: n for a, n in totals.shortages(after).items() if n > had.get(a, 0)}
    if sum(short.values()) > ONE_NODE: return 'too little ' + ' and '.join(sorted(short))
    old, new = value(worn), value(it)
    per, a, b = worth.load().get('per', {}), worth.score(worn or {}, resist=False), worth.score(it, resist=False)
    guess = worth.total(b[0] - a[0], b[1] - a[1]) + b[2] - a[2]
    if old['dps'] and new['dps']: guess += 80 * (new['dps'] / old['dps'] - 1)
    for x, y in zip(before['resistances'], after['resistances']):  # points over the goal are worth little
        one = sum(per.get(f"+#% to {x['element']} Resistance", (0, 0))) or (.45 if x['element'] != 'Chaos' else .2)
        guess += one * ((min(y['real'], y['cap']) - min(x['real'], x['cap'])) + .1 * (max(y['real'] - y['cap'], 0) - max(x['real'] - x['cap'], 0)))
    gain, lose = [], []
    for k in NAMES:
        d = new[k] - old[k]
        if abs(d) >= 0.15 * UNIT[k]: (gain if d > 0 else lose).append((abs(d) / UNIT[k], amount_of(k, abs(d))))
    also, gone, unsure = worth.oddities(it, worn)
    for n, w in enumerate(spec['want']):  # a wish that is a line, or a number without a name above: what share more of it there is
        a, b = has(it, w, spec['category']), has(worn, w, spec['category'])
        if w in NAMES or a == b: continue
        guess += (3 - .4 * n) * (a - b) / max(abs(a), abs(b))
        if w in market.TOTALS or w == 'sockets': continue  # they stand on the card anyway
        x = f'{abs(a - b):g} {w}' if w in UNIT else market.said(w, a - b, it, worn)
        if not any(bare(x) == bare(y) for y in also + gone + unsure): (gain if a > b else lose).append((3 - .4 * n, x))
    n = market.sockets(it) - market.sockets(worn)
    if n: (gain if n > 0 else lose).append((.5, holes(abs(n))))
    wants = totals.gem_wants(c); soon = totals.closes(before, after, wants)
    guess -= 1.5 * bool(soon) + bool(short)
    points = {a: totals.least(after, a) - totals.least(before, a) for a in totals.SHORT.values()}
    words = lambda x, sign: [t for _, t in sorted(x, reverse=True)] + [f'{abs(d)} {a}' for a, d in points.items() if d * sign > 0]
    under = [f"{y['element']} drops under {y['goal']}%" for x, y in zip(before['resistances'], after['resistances']) if y['under'] and not x['under'] and y['element'] != 'Chaos']
    carries = sum(market.points_of(it).values())
    return dict(gap=max([*short.values(), *soon.values()], default=0), score=round(guess, 2), after=shown(after), more=words(gain, 1), less=words(lose, -1) + gone[:2], also=also[:3], liked=round(worth.comfort(it) - worth.comfort(worn), 1), unsure=unsure,
                warn=[f'{n} {a} short' for a, n in short.items()] + [f'{n} {a} short for gem level {wants[1]}' for a, n in soon.items() if a not in short] + under + ([f'carries {carries} Attributes'] if carries >= 15 and not core.profile()['gear']['attributes'] else []))


# ---------- the anoint ----------

def anoint_of(it):
    """The notable an amulet gives, by its name, or None."""
    said = (re.match(r'Allocates (?:\[[^|\]]*\|)?([^\]]+)', x if isinstance(x, str) else x.get('description') or '') for x in (it or {}).get('enchantMods') or [])
    return next((m[1] for m in said if m), None)


def anoint_cost(name):
    """What the three Liquid Emotions for it cost today, in Exalted. None when that is not known."""
    try: nodes = core.read_json(core.pob_file('TreeData', core.tree_version(), 'tree.json'), {}).get('nodes', {}).values()
    except (OSError, ValueError, SystemExit): return None
    recipe = next((n['recipe'] for n in nodes if n.get('recipe') and n.get('name') == name), None)
    stack = prices.load()['stack']; each = [next((v[0] for k, v in stack.items() if k.endswith('Liquid ' + x) and not k.startswith('Ancient')), None) for x in recipe or []]
    return sum(each) if each and None not in each else None


def anointed(it, worn):
    """The same amulet with the anoint of the worn one. As it is when it has its own already, or when it is corrupted and takes none."""
    if not anoint_of(worn) or anoint_of(it) or it.get('corrupted') or it.get('duplicated'): return it
    return dict(it, enchantMods=[*(it.get('enchantMods') or []), *[x for x in worn['enchantMods'] if anoint_of({'enchantMods': [x]})]])


# ---------- queries ----------

ORBS = {'chaos': 'Chaos Orb', 'regal': 'Regal Orb', 'alch': 'Orb of Alchemy', 'vaal': 'Vaal Orb', 'annul': 'Orb of Annulment', 'chance': 'Orb of Chance', 'aug': 'Orb of Augmentation', 'transmute': 'Orb of Transmutation', 'mirror': 'Mirror of Kalandra',
        'gcp': "Gemcutter's Prism", 'artificers': "Artificer's Orb", 'greater-exalted': 'Greater Exalted Orb', 'perfect-exalted': 'Perfect Exalted Orb', 'greater-chaos': 'Greater Chaos Orb', 'perfect-chaos': 'Perfect Chaos Orb'}


def in_exalted(price):
    """What a listing costs in Exalted, None when that orb has no known price."""
    book = prices.load()
    one = {'exalted': 1, 'divine': book['divine']}.get(price.get('currency')) or (book['stack'].get(ORBS.get(price.get('currency'))) or [0])[0]
    return price['amount'] * one if one and price.get('amount') else None


def floors(c, cls, act, before, worn, slot, category):
    """The least a new piece has to bring, so that it is not paid for with something the character needs. Several words as one key: how many of them."""
    if not worn or slot == 'PassiveJewels': return {}
    v, off = value(worn), totals.numbers({**c, 'equipment': [x for x in c['equipment'] if x is not worn]}, cls, act)
    held = {r['element'] for r in before['resistances'] if not r['under']}  # what is short already may move around, the engine weighs that
    out = {r['element'].lower(): min(v[r['element'].lower()], r['goal'] - r['real']) for r in off['resistances'] if r['element'] != 'Chaos' and r['element'] in held}
    if act >= core.ENDGAME: out['chaos'] = min(v['chaos'], next(r['under'] for r in off['resistances'] if r['element'] == 'Chaos')) - 4  # a little less is fine when there is Life for it, the engine decides
    if off['spirit']['spare'] < 0: out['spirit'] = min(v['spirit'], -off['spirit']['spare'])
    if v['movement']: out['movement'] = v['movement']
    defences = {d.lower() for d in core.profile()['build']['defences']}
    out.update({k: round(0.7 * v[k]) for k in ('evasion', 'energy shield', 'armour', 'runic ward') if k in defences and market.printed_on(k, category)})
    had = totals.shortages(before)
    gap = {a.lower(): n - had.get(a, 0) for a, n in totals.shortages(off).items() if n > had.get(a, 0)}  # one travel passive closes ONE_NODE of it, judge() throws out what lacks more
    gap = {a: n for a, n in gap.items() if where(a, category)}
    out.update({a: n - ONE_NODE for a, n in gap.items()})
    if sum(gap.values()) > ONE_NODE and len(gap) > 1:  # several at once: how many of them it has to carry at the very least, otherwise most of what is read cannot be worn
        big = sorted(gap.values(), reverse=True)
        out[tuple(gap)] = next(k for k in range(1, len(big) + 1) if sum(big[:k]) >= sum(big) - ONE_NODE)
    return {k: x for k, x in out.items() if x > 0 and (isinstance(k, tuple) or where(k, category))}


def can_carry(c, cls, act, before, worn, category):
    """The most of each Attribute an item may ask for, one travel passive included. Without it most of what is read has the wrong base: of 60 body
    armours for a Witch 45 wanted Strength or Dexterity. Only for kinds that ask for Attributes: a search with such a limit hides every item that asks
    for none of the three (tried on the market on Dec 24, 2026): all rings, amulets, belts, quivers and jewels, and the first bases of everything else. Those only
    matter to who still wears them."""
    asks = lambda b: any(gear.needs(b).values()); mine = gear.base_of(worn) if worn else None
    if (c.get('level') or 1) <= STARTER or mine and not asks(mine) or not any(map(asks, gear.in_category(category))): return {}
    off = totals.numbers({**c, 'equipment': [x for x in c.get('equipment') or [] if x is not worn]}, cls, act)
    return {k.lower(): max(totals.least(before, a), totals.least(off, a)) + ONE_NODE for k, a in totals.SHORT.items()} if any(s['have'] for s in before['attributes']) else {}


def query(spec, c, least, sort=None, crit=0, levels=0, lines=()):
    """One search. least: {word: the least of it, or (words): how many of them there have to be}. sort: the word to have the most of first,
    without it the cheapest first. crit: the least Critical Hit Chance of a weapon. levels: at least that many in one of these lines."""
    f = {'type_filters': {'filters': {'category': {'option': spec['category']}}}, 'trade_filters': {'filters': {'price': {'max': spec['ask']}}},  # no currency named: every one of them, counted in Exalted by the market
         'req_filters': {'filters': {'lvl': {'max': c['level'], **({'min': spec['min_level']} if spec.get('min_level') else {})}, **{k: {'max': n} for k, n in spec.get('can', {}).items()}}}}
    printed, stats, by = {}, [{'type': 'and', 'filters': []}], {None: {'price': 'asc'}}
    for k, v in least.items():
        if isinstance(k, tuple):
            stats.append({'type': 'count', 'filters': [{'id': where(w, spec['category'])[1], 'value': {'min': 1}} for w in k], 'value': {'min': v}})
            continue
        place, ask = where(k, spec['category'], bool(spec.get('unique')))
        if place == 'printed': printed[ask] = {'min': v}; by[k] = {ask: 'desc'}
        elif place == 'total': stats[0]['filters'].append({'id': ask, 'value': {'min': v}}); by[k] = {f'stat.{ask}': 'desc'}
        else:
            # One of the origins has to have that much. Adding them up ("weight") would be exact, but the market refuses that without a login.
            one_of = [{'id': i, 'value': {'min': v} if sign > 0 else {'max': -v}} for i, sign in ask]
            by[k] = {f'stat.{ask[0][0]}': 'desc' if ask[0][1] > 0 else 'asc'}
            if len(one_of) == 1: stats[0]['filters'] += one_of
            else: stats.append({'type': 'count', 'filters': one_of, 'value': {'min': 1}})
    if crit: printed['crit'] = {'min': crit}
    if levels: stats.append({'type': 'count', 'filters': [{'id': i, 'value': {'min': levels}} for t in lines if (w := where(t, spec['category'])) for i, _ in w[1]], 'value': {'min': 1}})
    if printed: f['equipment_filters'] = {'filters': printed}
    q = {'status': {'option': 'securable'}, 'filters': f, 'stats': stats}
    if spec.get('unique'): q['name'] = spec['unique']
    else: f['type_filters']['filters']['rarity'] = {'option': 'nonunique'}
    if spec.get('base'): q['type'] = spec['base']
    return {'query': q, 'sort': by[sort]}


def gather(spec, c, least, worn):
    """(listings, how many the market has, True when that is all of them, the least that was asked for). Nine calls at most.

    First everything with clearly more of the first wish, cheapest first. When that is too much to read, the best of each wish instead."""
    seen, wish = {}, spec['want']
    def take(body, most):
        d = search(body); ids = [i for i in d.get('result', []) if i not in seen]
        for r in fetch(ids[:most], d['id']): seen[r['id']] = (r, d['id'])
    more = {}
    if wish:
        w = wish[0]; had = has(worn, w, spec['category']); unit = UNIT.get(w, 0)
        # Much more of it where there is little. Where there is plenty, about as much is enough and something else has to be better.
        more = {w: max(least.get(w, 0), round(0.95 * had if 'dps' in w else 2 * unit if had < unit else 0.8 * had), 1)}
        if w == 'life': more[w] = max(least.get(w, 0), min(more[w], c['level']))
    d = search(query(spec, c, {**least, **more})); ids, total = d.get('result', []), d.get('total', 0); every = total <= TRY
    for r in fetch(ids[:TRY if every else 20], d['id']): seen[r['id']] = (r, d['id'])
    if not every or total < 5:
        for w in wish[:2]: take(query(spec, c, {**least, w: least.get(w, 1)}, sort=w), 20)
    return list(seen.values()), total, every, {**least, **more}


def aimed(spec, c, least, weighed):
    """gather() for a weapon that hits: a search for each way to be as good as what is worn (weapons.py), cheapest first, and then the cheapest of
    every one of them in turn, so that no way crowds out the others. Nine calls at most."""
    ways, lists, total = weapons.corners(weighed), [], 0
    for n, crit, much in ways:
        d = search(query(spec, c, {**least, weighed['kind']: max(least.get(weighed['kind'], 0), much)}, crit=crit, levels=n, lines=weighed['lines']))
        lists.append([(i, d['id']) for i in d.get('result', [])]); total += d.get('total', 0)
    turns = {}
    for k in range(max(map(len, lists), default=0)):
        for x in lists:
            if k < len(x): turns.setdefault(*x[k])
    read = list(turns)[:10 * (9 - len(ways))]
    found = [(r, turns[r['id']]) for r in (fetch(read, turns[read[0]]) if read else [])]  # the market gives them all for the id of any search
    return found, total, len(read) == len(turns) and all(len(x) < 100 for x in lists), {**least, 'ways': ways}


def exact_link(r):
    """(a search that finds this one listing and nothing else, how many it finds). A jewel is nothing but its lines, so ten with the same lines for the
    same price are one and the same thing, and any of them will do."""
    it, price = r['item'], r['listing']['price']
    f = {'trade_filters': {'filters': {'price': {'min': price['amount'], 'max': price['amount'], 'option': price['currency']}}},
         'misc_filters': {'filters': {'corrupted': {'option': 'true' if it.get('corrupted') else 'false'}}}}
    q = {'status': {'option': 'securable'}, 'type': it.get('baseType') or it['typeLine'], 'filters': f, 'stats': [{'type': 'and', 'filters': []}]}
    if it.get('rarity') == 'Unique': q['name'] = it['name']
    else: f['type_filters'] = {'filters': {'rarity': {'option': (it.get('rarity') or 'Rare').lower()}}}
    pins = q['stats'][0]['filters']
    for k in ('explicitMods', 'fracturedMods', 'craftedMods', 'desecratedMods', 'implicitMods'):
        for m in it.get(k) or []:
            if not isinstance(m, dict) or not m.get('hash'): continue
            text = character.clean(m.get('description') or ''); nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', text)]
            # The market stores "adds 7 to 9" as the average, "35% reduced" as -35 and rounds 8.76, so those only have to be there.
            pins.append({'id': m['hash'].replace('stat.', '', 1), **({'value': {'min': nums[0], 'max': nums[0]}} if len(nums) == 1 and nums[0] == int(nums[0]) and ' reduced ' not in text else {})})
    d = search({'query': q, 'sort': {'price': 'asc'}})
    if r['id'] not in d.get('result', []):  # a number the market counts in another way (fractured lines do that): the same lines without their numbers
        for x in pins: x.pop('value', None)
        d = search({'query': q, 'sort': {'price': 'asc'}})
        if r['id'] not in d.get('result', []): return None, 0
    twins = bool(d.get('result')) and r['item'].get('baseType') in {b['name'] for b in gear.in_category('jewel')} and pins and all('value' in x for x in pins)
    return page() + d['id'], 1 if twins else d.get('total', 0)


def card(r, j, link, query):
    it, p, m = r['item'], r['listing']['price'], j['tried']; cost = in_exalted(p)
    lines = [f'{x} ({kind})' if kind in ('rune', 'enchant') else x for kind, x in character.lines(it) if not x.startswith('Bonded')] + [f'Grants {s}, level {n}' for s, n in character.grants(it)]
    return dict(id=r['id'], query=query, link=link, state='open', name=slots.name_of(it), base=it.get('baseType') or it.get('typeLine'), rarity=it.get('rarity'), icon=it.get('icon'), price=f"{p['amount']:g} {p['currency'].capitalize()}", cost=round(cost) if p['currency'] != 'exalted' else None,
                amount=p['amount'], currency=p['currency'], level=totals.asks_level(it), tried=bool(m), facts=j['facts'], mods=lines, corrupted=bool(it.get('corrupted')), **{k: j[k] for k in ('warn', 'score', 'after', 'more', 'less', 'also', 'unsure', 'liked')})


def read_spec(s=None, c=None, act=1):
    s = s or read_json(core.HUNT, None)
    if not isinstance(s, dict): raise Stop('hunt.json is missing or cannot be read. Its shape is explained at the top of tools/hunt.py.')
    slot = str(s.get('slot', '')).lower().strip()
    s = {**s, 'slot': gear.OTHER_WORDS.get(slot, slot), 'want': [str(w).lower() for w in s.get('want') or []], 'must': {str(k).lower(): v for k, v in (s.get('must') or {}).items()}}
    if s['slot'] not in gear.SLOTS: raise Stop(f"Slot has to be one of: {', '.join(gear.SLOTS)}.")
    s['category'] = gear.category(s['slot'], c or {})
    if not s['category']: raise Stop(f"I do not know what kind of {s['slot']} this build uses. Put it in [build] in build.toml.")
    s['want'], s['must'] = [understood(w, s['category'], s.get('unique')) for w in s['want']], {understood(k, s['category'], s.get('unique')): v for k, v in s['must'].items()}
    plan, most = now.load_plan()[0], core.settings()['market']['budget']
    s['budget'] = s.get('budget') or plan.get('budget') or acts.budget(act)
    if not isinstance(s['budget'], (int, float)) or s['budget'] <= 0: raise Stop('Give a budget in Exalted, for example "budget": 10.')
    limit = s.get('max') or plan.get('budget_max') or most or ('1 Divine' if act >= core.ENDGAME else 3 * s['budget'])
    raw = str(limit).strip().lower()
    divine = re.fullmatch(r'([\d.]+) *divines?', raw)
    chaos = re.fullmatch(r'([\d.]+) *chaos(?: *orbs?)?', raw)
    exalted = re.fullmatch(r'([\d.]+) *(?:ex|exalts?|exalted(?: *orbs?)?)?', raw)
    book = prices.load()
    try:
        if divine: val, top_word = float(divine[1]) * book['divine'], f'{float(divine[1]):g} Divine'
        elif chaos:
            c_ex = (book['stack'].get('Chaos Orb') or [0])[0]
            if c_ex <= 0: raise Stop('Chaos Orb has no known price right now, so give max in Exalted or Divine.')
            val, top_word = float(chaos[1]) * c_ex, f'{float(chaos[1]):g} Chaos'
        elif exalted: val, top_word = float(exalted[1]), f'{float(exalted[1]):g} Exalted'
        else: raise ValueError(limit)
    except ValueError: raise Stop(f'"{limit}" is not a valid max budget. Use a number of Exalted, "50 Chaos" or "1 Divine".') from None
    if val <= 0: raise Stop('Give a positive max budget.')
    s['max'] = max(val, s['budget'])
    s['top'], s['ask'] = (top_word, math.ceil(s['max'] * 1.04)) if divine and s['max'] > s['budget'] else (top_word if s['max'] > s['budget'] else f"{s['max']:g} Exalted", s['max'])
    if s.get('unique'): s['unique'], s['base'] = unique(s['unique'], s.get('base'), s['category'])
    return s


def unique(name, base, category):
    """(name, base) of a unique as the market writes them. Only the name is needed, the price list knows the base."""
    kind = {b['type'] for b in gear.in_category(category)}; for_sale = [x for x in prices.load()['uniques'] if (gear.bases().get(x[1]) or {}).get('type') in kind]
    said = lambda xs: '; '.join(f"{n}, {b}, from {p:.0f} Exalted" for n, b, p, _ in sorted(xs, key=lambda x: x[2]))
    fit = [x for x in for_sale if x[0].lower() == str(name).lower() and (not base or x[1].lower() == str(base).lower())]
    if len({x[1] for x in fit}) == 1: return fit[0][0], fit[0][1]
    if fit: raise Stop(f'There are several called {fit[0][0]}, so give the base too: {said(fit)}.')
    if name != '?' and base: return name, base  # new ones are not on the list yet
    raise Stop((f'No {gear.called(category)} called "{name}" is on the price list. ' if name != '?' else '') + f'Uniques for that slot: {said(for_sale) or "none on the price list"}. {core.CMD} wiki "Name" says what one does.')


def understood(word, category, unique=None):
    """The word as market.py knows it. A search for something else would find nothing and look like "nobody sells it". A unique can have any line."""
    w = market.meaning(word, category)
    if not w and market.can_learn(): market.learn(call('GET', '/api/trade2/data/stats')['result']); w = market.meaning(word, category)
    if not w:
        near = market.close_to(word)
        raise Stop(f'The market knows no line "{word}". Use one of these words: {", ".join(market.WORDS)}. Or the line as the game writes it.' + (f" Close to it: {'; '.join(near)}." if near else ''))
    if not where(w, category, bool(unique)): raise Stop(f'No {gear.called(category)} can have {w}, so leave that out. Without --want the hunt looks for what helps this build most.')
    return w


def wishes(c, slot, later):
    """What to look for when nobody said it: the elements that are short, and the lines the engine finds best for this slot."""
    word = next(w for w, v in gear.SLOTS.items() if v[0] == slot); have = {k: totals.least(later, v) for k, v in totals.SHORT.items()}
    if word == 'jewel':  # any colour fits any socket, so every line that a jewel can have
        found = {t: n for b in gear.in_category('jewel') if b.get('subtype') != 'Radius' for n, t, *_ in worth.best_lines(b, c.get('level') or 1)}
        return sorted(found, key=lambda t: -found[t])[:3]
    base = slots.base_for(c, word, have)
    if base and gear.weapon_type(base) and gear.dps(base) and gear.weapon_type(base) not in gear.CASTING: return ['dps']
    rolls = {t for t, *_ in gear.rolls(base, c.get('level') or 1)} if base else set()
    short = [r['element'].lower() for r in sorted(later['resistances'][:3], key=lambda r: -r['under']) if r['under'] >= 10 and f"+#% to {r['element']} Resistance" in rolls][:2]
    lines = [market.SHORT.get(t) or (lambda rs: 'elemental' if len(rs) >= 3 else rs[0].lower() if rs else None)(worth.resist_of(t)) or t for _, t, *_ in (worth.best_lines(base, c.get('level') or 1) if base else [])[:4]]
    return list(dict.fromkeys(short + lines))[:3] or ['life']


def total_of(j):
    """Percent the character gets better by. What the engine does not count (speed, Mana, special lines) weighs what worth.py or the player says."""
    return worth.total(j['tried']['damage'], j['tried']['survival']) + j['liked']


def asks(cost, top): return CLEAR + DEAR * min(cost / top, 1)  # how many percent a find of that price has to add


def real(j, cost, top):
    """Is it clearly better for that price, without a hole somewhere else?"""
    loss = -min(j['tried']['damage'], j['tried']['survival'], j['tried']['physical'], j['tried']['fire'], j['tried']['cold'], j['tried']['lightning'], j['tried']['chaos'] / 2)
    return total_of(j) - (loss if loss > SLIP else 0) >= asks(cost, top) and j['gap'] <= ONE_NODE and not any('drops under' in w for w in j['warn'])


def hunt(spec=None):
    """dict(spec, worn, before, cards, note, best, total, looked, broke). The note says in one line what came out, for the page."""
    allowed(); imports.save(); source = imports.newest()
    if not source: raise Stop('There is no import of this character yet.')
    c = character.load(source); act, ahead = now.where(c); cls = character.class_of(c)
    if time.time() - prices.load()['at'] > 86400:
        try: prices.fetch()
        except (SystemExit, OSError, ValueError, KeyError): pass
    if not prices.load()['divine']: raise Stop(f'There are no prices for {prices.league()}, so I cannot tell what anything costs. Is the league in build.toml right?')
    spec, wait = read_spec(spec, c, act), wait_for(ONE_HUNT)
    if wait > 20: raise pause(wait)  # before it starts, not halfway
    worth.measure(source, act, ahead)
    before = totals.numbers(c, cls, ahead); slot, category = gear.SLOTS[spec['slot']][0], spec['category']
    worn, x = slots.place(c) if slot == 'PassiveJewels' else (slots.worn_in(c, spec['slot']), None)
    if slot == 'PassiveJewels' and x is None: raise Stop('There is no Jewel Socket on the passive tree yet, so a jewel has no place to go.')
    at = dict(inventoryId=slot, x=x if x is not None else (worn or {}).get('x', 0), y=(worn or {}).get('y', 0))
    if not spec.get('unique'):  # a unique is wanted for what it is
        spec['want'] = spec['want'] or [w for w in wishes(c, slot, before) if where(w, category)]
        if not spec['want']: raise Stop(f"Nothing is known that a {spec['slot']} could do for this build, so say what it should have with --want.")
    spec['can'] = can_carry(c, cls, ahead, before, worn, category)
    least = {**({} if spec.get('unique') else floors(c, cls, ahead, before, worn, slot, category)), **spec['must']}
    weighed = weapons.weigh(source, ahead, worn, slot, category, c.get('level') or 1) if spec['want'][:1] == ['dps'] and not spec.get('unique') else None
    found, total, every, asked = aimed(spec, c, least, weighed) if weighed else gather(spec, c, least, worn)
    ways = asked.pop('ways', None)
    rated, broke = [], collections.Counter()
    oil = anoint_of(worn) if spec['slot'] == 'amulet' else None; again = anoint_cost(oil) if oil else None  # a new amulet comes without it, and it is part of the price
    for r, qid in found:
        r['item'] = dict(r['item'], **at); fit = anointed(r['item'], worn) if oil else r['item']
        j, cost = judge(c, cls, ahead, before, worn, fit, slot, spec), in_exalted((r.get('listing') or {}).get('price') or {})
        if isinstance(j, str): broke[j] += 1
        elif cost:
            j['fit'] = fit
            if fit is not r['item']: cost += again or 0; j['warn'].append(f'counted with {oil} anointed again' + (f', about {again:.0f} Exalted more' if again else ', and what that costs is not known'))
            rated.append((r, j, qid, cost))
        else: broke['priced in an orb without a known value'] += 1
    rated = sorted(rated, key=lambda x: -x[1]['score'])[:TRY]
    tried = engine.try_on(source, ahead, [j['fit'] for _, j, _, _ in rated], True)
    for (r, j, _, _), m in zip(rated, tried):
        j['tried'] = m and {k: m[k] for k in engine.TRIED}; j['facts'] = facts.told((m['damage'],), m['seen']) + m['more'] + facts.heavy(m['seen']) if m else []
        if m and m['dressed']: j['warn'].append('counted with the quality and runes yours has')
        if m:  # what Path of Building cannot read is not in its numbers, so it is named
            read, known = {bare(x) for x in m['unread']}, {bare(x) for x in character.lines_of(worn or {})}
            j['unsure'] = [x for x in j['unsure'] if bare(x) in read]; known |= {bare(x) for x in j['unsure']}  # what it did read is in the numbers
            j['unsure'] += [x for x in m['unread'] if not x.startswith('Bonded') and bare(x) not in known and worth.general(x) is None]
            gone, new = facts.skills_of(m['seen'])  # the skills of both items: in the numbers, or said to be missing there
            for k in ('also', 'unsure'): j[k] = [x for x in j[k] if not x.startswith('Grants ')]
            j['less'] += [w for _, w, counted in gone if counted]; j['also'] += [w for _, w, _ in new]
            j['warn'] += [f'the skill {w} would be gone, and no number here has it' for _, w, counted in gone if not counted]
    lost = [x[0]['item'].get('name') for x in rated if not x[1]['tried']]
    rated = [x for x in rated if x[1]['tried']]
    out = dict(total=total, every=every, looked=len(found), lost=lost, broke=broke, ways=ways, **settle(spec, worn, before, rated))
    out['asked'] = ', '.join(f"{v} of {', '.join(w.capitalize() for w in k)}" if isinstance(k, tuple) else market.said(k, v) if '#' in k else f"{v:g}{'%' if k in PERCENT else ''} {NAMES.get(k, k.capitalize() if k in market.WORDS else k)}" for k, v in asked.items())
    if ways: out['asked'] = ', '.join(filter(None, [out['asked'], weapons.said(ways, weighed['kind'])]))
    if not found: out['note'] = f"No {spec['slot']} for sale up to {spec['top']} has all that was asked for: {out['asked']}."  # not the same as "nothing is better", and the way a search that asks for too much shows itself
    return out


def settle(spec, worn, before, rated):
    """From everything that was measured: the cards, and the line that says what came out."""
    good = [x for x in rated if real(x[1], x[3], spec['max'])]
    # Reasonably priced: out goes what costs more than another find that is at least as good. A weapon is bought for its damage, so there one that
    # blocks more is no reason to hide one that hits harder.
    hits = 'dps' in (spec['want'] or [''])[0]; worth_of = lambda x: (total_of(x[1]), *([x[1]['tried']['damage']] if hits else []))
    beats = lambda y, x: y[3] <= x[3] and all(a >= b for a, b in zip(worth_of(y), worth_of(x))) and (y[3], worth_of(y)) != (x[3], worth_of(x))
    good = [x for x in good if not any(y is not x and beats(y, x) for y in good)]
    good.sort(key=lambda x: asks(x[3], spec['max']) - total_of(x[1]))  # the most above what its price asks for
    hard = max(good, key=lambda x: x[1]['tried']['damage'] - asks(x[3], spec['max']), default=None)
    if hits and hard and hard not in good[:3]: good.remove(hard); good.insert(2, hard)  # always among the three
    good = list({(x[3], str(character.lines(x[0]['item'])) if spec['slot'] == 'jewel' else x[0]['id']): x for x in reversed(good)}.values())[::-1]  # ten of the same are one find
    cards, unlinked = [], []
    for r, j, qid, cost in good[:5]:
        if len(cards) == 3: break
        try: link, matched = exact_link(r)
        except Stop:
            if cards: break
            raise
        if link and matched == 1: cards.append(dict(card(r, j, link, qid), total=round(total_of(j), 1), hits=j['tried']['damage'], paid=cost))
        else: unlinked.append(f"{r['item'].get('name')} for {r['listing']['price']['amount']:g} {r['listing']['price']['currency'].capitalize()}")
    if len(cards) > 1:  # why each one is there
        for k in cards: k['why'] = 'In between'
        for name, k in (('Cheapest', min(cards, key=lambda k: k['paid'])), ('Strongest', max(cards, key=lambda k: k['total'])), *([('Most damage', max(cards, key=lambda k: k['hits']))] if hits else []), ('Best for the money', cards[0])): k['why'] = name
    top, low = spec['top'], f"{spec['budget']:g} Exalted"
    best = min((x for x in rated if x[1]['gap'] <= ONE_NODE and not any('drops under' in w for w in x[1]['warn'])), key=lambda x: asks(x[3], spec['max']) - total_of(x[1]), default=None)
    if not cards and unlinked: note = f'Found {unlinked[0]}, but no clean link to it. Ask your coach.'
    elif not cards:
        near = total_of(best[1]) if best else 0
        note = f'No clear upgrade up to {top}' + (f", the best brings {', '.join(best[1]['facts'][:2])} for {best[3]:.0f} Exalted" if near >= 1 and best[1]['facts'] else '') + (f". Keep your {spec['slot']}." if worn else '.')
    elif spec['max'] > spec['budget'] and min(x[3] for x in good) > spec['budget'] + 0.5: note = f'Nothing up to {low} is a clear upgrade, so I looked up to {top}'
    else: note = f'The best for the money up to {top}'
    return dict(spec=spec, worn=worn, before=before, cards=cards, note=note, best=best, tried=len(rated), good=len(good), unlinked=unlinked, rated=rated)


def label_of(spec): return f"{spec['slot']} up to {spec['top']}"


def show(found):
    """Put the finds on the page."""
    at, worn = time.time(), found['worn']
    write_json(now.MARKET, {'id': f'market:{at:.0f}', 'at': at, 'title': slots.better(found['spec']['slot']), 'note': found['note'], 'worn': character.item_label({'name': worn.get('name'), 'base': worn.get('typeLine')}) if worn else None, 'wears': wears(worn), 'before': shown(found['before']), 'cards': found['cards']}, indent=1)


def still_there(cards):
    """{id: True or False} for the cards that are still open. Used by the page."""
    out = {}
    for query in {k['query'] for k in cards}:
        mine = [k for k in cards if k['query'] == query]
        alive = {r['id']: (r.get('listing') or {}).get('price') or {} for r in fetch([k['id'] for k in mine], query)}
        for k in mine: out[k['id']] = alive.get(k['id'], {}).get('amount') == k['amount'] and alive[k['id']].get('currency') == k['currency']
    return out


def asked(words):
    """The search in the words of the command. None: the one in hunt.json."""
    if not words: return None
    ap = argparse.ArgumentParser(prog='coach.py hunt', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('slot', nargs='+'); ap.add_argument('--budget', type=float); ap.add_argument('--max'); ap.add_argument('--want', nargs='+', default=[]); ap.add_argument('--must', nargs='+', default=[], metavar='WORD=NUMBER')
    ap.add_argument('--min-level', type=int); ap.add_argument('--base'); ap.add_argument('--unique', nargs='?', const='?'); a = ap.parse_args(words); must = {}
    for x in a.must:
        k, eq, v = x.rpartition('=')
        try: must[k.strip()] = float(v) if '.' in v else int(v)
        except ValueError: raise Stop(f'"{x}" is not understood. A must has its least number: --must movement=20 "cast speed=10"') from None
        if not eq or not k.strip(): raise Stop(f'"{x}" is not understood. A must has its least number: --must movement=20')
    return {k: v for k, v in dict(slot=' '.join(a.slot), budget=a.budget, max=a.max, want=a.want, must=must, min_level=a.min_level, base=a.base, unique=a.unique).items() if v}


def main(argv=None):
    core.utf8()
    if '-h' in (argv or sys.argv[1:]) or '--help' in (argv or sys.argv[1:]): return print(__doc__)
    try: f = hunt(asked(sys.argv[1:] if argv is None else argv))
    except Stop as e: raise SystemExit(str(e))
    spec, worn, cards = f['spec'], f['worn'], f['cards']
    print(f"{f['total']} listings{' about as good as yours or better' if f['ways'] else ' with clearly more ' + re.sub(r'^[+]?#%? (?:to )?', '', spec['want'][0]) if spec['want'] else ''} for {label_of(spec)}{'' if f['every'] else ', too many to read all'}. Read {f['looked']}, tried {f['tried']} on, {f['good']} are a clear upgrade." + (f" Left out {f['broke'].total()}: {', '.join(f'{n} {why}' for why, n in f['broke'].most_common(3))}." if f['broke'] else ''))
    print(f"At least: {f['asked'] or 'nothing in particular'}.")
    if f['lost']: print(f"Path of Building could not measure {len(f['lost'])}: {', '.join(map(str, f['lost'][:5]))}. If that is many, look at tools/engine.py before you trust this hunt.")
    print(f"Worn now: {character.item_label({'name': worn.get('name'), 'base': worn.get('typeLine')}) if worn else 'nothing there'}\n{f['note']}")
    if not cards:
        for r, j, _, cost in sorted(f['rated'], key=lambda x: -total_of(x[1]))[:3]: print(f"  closest: {r['item'].get('name')}, {cost:.0f} Exalted, {', '.join(j['facts']) or 'nothing that can be measured'}; loses {', '.join(j['less']) or 'nothing'}")
        return
    show(f)
    for n, k in enumerate(cards, 1):
        print(f"\n{n}. {k['name']}, {k['base']}, level {k['level']}, {k['price']}" + (f" (about {k['cost']} Exalted)" if k['cost'] else '') + (', CORRUPTED' if k['corrupted'] else '') + f"\n   {', '.join(k['facts']) or 'nothing that can be measured'}"
              f"\n   gains {', '.join(k['more']) or 'nothing'}; loses {', '.join(k['less']) or 'nothing'}" + (f"; special: {', '.join(k['also'])}" if k['also'] else '') + (f"; NOBODY HAS WEIGHED THIS, judge it yourself: {', '.join(k['unsure'])}" if k['unsure'] else '') + (f"; watch out: {', '.join(k['warn'])}" if k['warn'] else '') + f"\n   {'; '.join(k['mods'])}\n   {k['link']}")
    if any(' short' in w for k in cards for w in k['warn']): print('\n"Short" means: one +5 travel passive for that Attribute first, then it can be worn. Say so.')
    print(f'\nThese are on the page now, numbered the same way. Damage is that of all main skills together. Tell {core.name()} which one you would take and why in one or two lines, with its link. Say so if you disagree with the order. Only the player clicks and buys.')


if __name__ == '__main__': main()
