"""What the market hunt (scout.py) and every other tool need from the trade site: asking it slowly, reading listings, putting one on the character on paper
with the sockets and runes it would get, and an exact link to a single listing. Nothing in here decides whether something is good.

Built in: instant buyout only, the character's level and Attributes, one exact listing per link. It never buys anything and needs no login.
The address it asks is the trade site's own, GGG's rules for tools do not list it. So it only searches after a click or a question, far under
the site's limits, and "on = false" under [market] in player/settings.toml switches it off.
"""
import copy, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, adapt, character, core, gear, market, mend, now, prices, slots, totals, worth  # noqa: E402
from core import read_json, write_json  # noqa: E402
from market import NAMES, PERCENT, UNIT, has, value, where  # noqa: E402

SITE = 'https://www.pathofexile.com'
CALLS = os.path.join(core.AUTO, 'market_calls.json')
STRICT = os.path.join(core.AUTO, 'market_strict.json')  # until when only the light form of a question is asked
# (calls, seconds): the market's own limits per address (Dec 2026) with room to spare, because the player's browser counts too.
LIMITS = {'POST': [(4, 10), (12, 60), (25, 300)], 'GET': [(9, 4), (13, 12), (42, 300)]}
# Within all of those, 27 calls of both kinds in two minutes still earned a 10 minute pause, and so did 19, and 16 in five minutes. So: never more than this in 5 minutes.
ALL_CALLS = 14
SLIP = 2       # percent of damage or of a hit survived that nobody misses
STARTER = 16   # up to this level people still wear the first bases, which ask for no Attributes
KEEP = .7      # that share of a protected line has to be on the new piece ("protect" in build.toml)
SEEN, SEEN_FOR, SEEN_MOST = core.Mine('auto', 'market_seen.json'), 2 * 3600, 400  # listings that were read already are tried again without a call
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


def recent(): d, t = read_json(CALLS, {}), time.time(); return sum(t - x < 300 for m in LIMITS for x in d.get(m, []))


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


def find(ask):
    """One search for the hunt, which measures every find itself. ask(light) is the question. Refused as too complex, it is asked once more in its light form,
    and for an hour the light form comes first."""
    strict = time.time() < read_json(STRICT, {}).get('until', 0)
    try: return search(ask(strict))
    except Stop as e:
        if strict or 'too complex' not in str(e): raise
        write_json(STRICT, {'until': time.time() + 3600}); return search(ask(True))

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
    """Can it be worn, and what stands on it that the worn piece does not have, and the other way around. A plain sentence when it cannot be worn."""
    if totals.asks_level(it) > (c.get('level') or 1): return 'too high a level'
    after = totals.numbers(put_on(c, it, slot), cls, act)
    if after['spirit']['spare'] < min(0, before['spirit']['spare']): return 'not enough Spirit'
    had = totals.shortages(before); short = {a: n for a, n in totals.shortages(after).items() if n > had.get(a, 0)}
    if sum(short.values()) > spec.get('reach', ONE_NODE): return 'too little ' + ' and '.join(sorted(short))
    old, new = value(worn), value(it)
    gain, lose = [], []
    for k in NAMES:
        d = new[k] - old[k]
        if abs(d) >= 0.15 * UNIT[k]: (gain if d > 0 else lose).append((abs(d) / UNIT[k], amount_of(k, abs(d))))
    also, gone, unsure = worth.oddities(it, worn)
    n = market.sockets(it) - market.sockets(worn)
    if n: (gain if n > 0 else lose).append((.5, holes(abs(n))))
    wants = totals.gem_wants(c); soon = totals.closes(before, after, wants)
    points = {a: totals.least(after, a) - totals.least(before, a) for a in totals.SHORT.values()}
    words = lambda x, sign: [t for _, t in sorted(x, reverse=True)] + [f'{abs(d)} {a}' for a, d in points.items() if d * sign > 0]
    lost = unprotected(worn, it)
    under = [f"{y['element']} drops under {x['real'] if x['under'] else y['goal']}%" for x, y in zip(before['resistances'], after['resistances']) if y['element'] in mend.gaps(before, after)]
    carries = sum(market.points_of(it).values())
    return dict(gap=max([*short.values(), *soon.values()], default=0), after=shown(after), more=words(gain, 1), less=words(lose, -1) + gone[:2], also=also[:3], lost=lost, unsure=unsure,
                warn=[f'{n} {a} short' for a, n in short.items()] + [f'{n} {a} short for gem level {wants[1]}' for a, n in soon.items() if a not in short] + under + [f'gives up {x}, which has to stay' for x in lost] + ([f'carries {carries} Attributes'] if carries >= 15 and not core.profile()['gear']['attributes'] else []))


def unprotected(worn, it):
    """The lines of the worn piece that the player wants kept and that this one has clearly less of."""
    words = [w.lower() for w in core.profile()['gear']['protect']]
    return [x for x in dict.fromkeys(character.lines_of(worn or {})) if any(w in x.lower() for w in words) and abs(market.amount(it, x)) < KEEP * abs(market.amount(worn, x))]


def with_change(c, changed):
    """The character with other versions of what it wears: {slot: item}."""
    return {**c, 'equipment': [changed.get(x.get('inventoryId'), x) for x in c.get('equipment') or []]}


def mended(c, cls, act, before, worn, it, slot, spec):
    """judge() for an item as the player would wear it: with its sockets, and with runes for a resistance it takes away. In j: fit, everything that is
    put on for it (the item first), extra, what that costs in Exalted, and the words for it among the warnings."""
    fit, extra, words = mend.with_sockets(it, worn)
    j = judge(c, cls, act, before, worn, fit, slot, spec)
    if isinstance(j, str): return j
    said = [words] if words else []; j['fit'] = [fit]
    if any('drops under' in w for w in j['warn']):
        on = put_on(c, fit, slot); on['equipment'] = [dict(x, runeMods=fit.get('runeMods') or [], socketedItems=fit.get('socketedItems') or []) if x.get('inventoryId') == slot else x for x in on['equipment']]
        found = mend.close(on, slot, before, totals.numbers(put_on(c, fit, slot), cls, act), spare_money(spec))
        if found:
            new = found['changed'].pop(slot, fit); again = judge(with_change(c, found['changed']), cls, act, before, worn, new, slot, spec)
            if not isinstance(again, str) and not any('drops under' in w for w in again['warn']):
                j = again; j['fit'] = [new, *found['changed'].values()]; extra += found['cost']; said.append(mend.said(found))
    j['extra'] = extra
    if said: j['warn'].append(f"counted with {', '.join(said)}" + (f', about {extra:.0f} Exalted more' if extra >= .5 else ''))
    return j


def spare_money(spec):
    """What runes for one find may cost: a tenth of the most the player pays, and a few Exalted when that is little."""
    return min(max(.1 * spec['max'], 3), spec['max'] / 2)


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


def can_carry(c, cls, act, before, worn, category):
    """The most of each Attribute an item may ask for, one travel passive included. Without it most of what is read has the wrong base: of 60 body
    armours for a Witch 45 wanted Strength or Dexterity. Only for kinds that ask for Attributes: a search with such a limit hides every item that asks
    for none of the three (tried on the market on Dec 24, 2026): all rings, amulets, belts, quivers and jewels, and the first bases of everything else. Those only
    matter to who still wears them."""
    asks = lambda b: any(gear.needs(b).values()); mine = gear.base_of(worn) if worn else None
    if (c.get('level') or 1) <= STARTER or mine and not asks(mine) or not any(map(asks, gear.in_category(category))): return {}
    off = totals.numbers({**c, 'equipment': [x for x in c.get('equipment') or [] if x is not worn]}, cls, act)
    return {k.lower(): max(totals.least(before, a), totals.least(off, a)) + ONE_NODE for k, a in totals.SHORT.items()} if any(s['have'] for s in before['attributes']) else {}


def query(spec, c, least, sort=None, crit=0, levels=0, lines=(), light=False):
    """One search. least: {word: the least of it, or (words): how many of them there have to be}. sort: the word to have the most of first,
    without it the cheapest first, "dearest" is the other way around. crit: the least Critical Hit Chance of a weapon. levels: at least that many in one of these lines.
    light: without what is measured here anyway, for a market that calls three conditions too complex (since Dec 30, 2026): no limits on level and Attributes, and of
    the origins of a line only the usual one, so an item that has it from another origin is missed."""
    f = {'type_filters': {'filters': {'category': {'option': spec['category']}}}, 'trade_filters': {'filters': {'price': {'max': spec['ask'], **({'min': spec['low']} if spec.get('low') else {})}}},  # no currency named: every one of them, counted in Exalted by the market
         'req_filters': {'filters': {'lvl': {'max': c['level'], **({'min': spec['min_level']} if spec.get('min_level') else {})}, **{k: {'max': n} for k, n in spec.get('can', {}).items()}}}}
    printed, stats, by = {}, [{'type': 'and', 'filters': []}], {None: {'price': 'asc'}, 'dearest': {'price': 'desc'}}
    for k, v in least.items():
        if isinstance(k, tuple):
            some = []
            for w in k:  # a word, or (word, the least of it)
                w, n = w if isinstance(w, tuple) else (w, 1); place, ask = where(w, spec['category'])
                some += [{'id': ask, 'value': {'min': n}}] if place == 'total' else [{'id': i, 'value': {'min': n} if sign > 0 else {'max': -n}} for i, sign in ask[:1]]  # where it usually sits. All of its origins would count one line twice, and they make the search too long
            stats.append({'type': 'count', 'filters': some, 'value': {'min': v}})
            continue
        place, ask = where(k, spec['category'], bool(spec.get('unique')))
        if place == 'printed': printed[ask] = {'min': v}; by[k] = {ask: 'desc'}
        elif place == 'total': stats[0]['filters'].append({'id': ask, 'value': {'min': v}}); by[k] = {f'stat.{ask}': 'desc'}
        else:
            # One of the origins has to have that much. Adding them up ("weight") would be exact, but the market refuses that without a login.
            one_of = [{'id': i, 'value': {'min': v} if sign > 0 else {'max': -v}} for i, sign in (ask[:1] if light else ask)]
            by[k] = {f'stat.{ask[0][0]}': 'desc' if ask[0][1] > 0 else 'asc'}
            if len(one_of) == 1: stats[0]['filters'] += one_of
            else: stats.append({'type': 'count', 'filters': one_of, 'value': {'min': 1}})
    if crit: printed['crit'] = {'min': crit}
    if levels: stats.append({'type': 'count', 'filters': [{'id': i, 'value': {'min': levels}} for t in lines if (w := where(t, spec['category'])) for i, _ in w[1]], 'value': {'min': 1}})
    if printed: f['equipment_filters'] = {'filters': printed}
    if light: del f['req_filters']
    q = {'status': {'option': 'securable'}, 'filters': f, 'stats': stats}
    if spec.get('unique'): q['name'] = spec['unique']
    else: f['type_filters']['filters']['rarity'] = {'option': 'nonunique'}
    if spec.get('base'): q['type'] = spec['base']
    return {'query': q, 'sort': by[sort]}


def remembered(): return {k: v for k, v in read_json(SEEN, {}).items() if time.time() - v['at'] < SEEN_FOR and v['league'] == prices.league()}


def remember(found, category, slot=None):
    """Keep what was read. It can be measured again without a question, and exact_link() finds out whether it is still there."""
    t, old = time.time(), remembered(); old.update({r['id']: dict(r=r, query=q, at=t, category=category, slot=slot, league=prices.league()) for r, q in found})
    write_json(SEEN, dict(sorted(old.items(), key=lambda x: -x[1]['at'])[:SEEN_MOST]))


def recalled(spec, c, least, have):
    """What was read for that kind of item in the last two hours and costs no more than spec['ask']."""
    out = []
    for i, v in remembered().items():
        it = v['r']['item']; cost = in_exalted((v['r'].get('listing') or {}).get('price') or {})
        if i in have or v['category'] != spec['category'] or not cost or cost > spec['ask'] or spec.get('unique') and it.get('name') != spec['unique'] or spec.get('base') and it.get('baseType') != spec['base']: continue
        if all(isinstance(k, tuple) or has(it, k, spec['category']) >= n for k, n in least.items()): out.append((v['r'], v['query']))
    return out


def forget(i):
    d = read_json(SEEN, {})
    if d.pop(i, None): write_json(SEEN, d)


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
                amount=p['amount'], currency=p['currency'], level=totals.asks_level(it), tried=bool(m), facts=j['facts'], mods=lines, corrupted=bool(it.get('corrupted')), **{k: j[k] for k in ('warn', 'after', 'more', 'less', 'also', 'unsure')})


def money_of(limit):
    """("50 chaos" in Exalted, the words for it)."""
    m = re.fullmatch(r'([\d.]+) *(divines?|chaos(?: *orbs?)?|ex|exalts?|exalted(?: *orbs?)?)?', str(limit).strip().lower()); book = prices.load(); kind = (m and m[2] or 'exalted')[:2]
    try: n = float(m[1]) if m else 0
    except ValueError: n = 0
    one = dict(di=book['divine'], ch=(book['stack'].get('Chaos Orb') or [0])[0], ex=1)[kind]
    if not one: raise Stop(f"{dict(di='Divine', ch='Chaos')[kind]} Orb has no known price right now, so say it in Exalted.")
    if n <= 0: raise Stop(f'"{limit}" is no price. Use a number of Exalted, "50 Chaos" or "1 Divine".')
    return n * one, f"{n:g} {dict(di='Divine', ch='Chaos', ex='Exalted')[kind]}"


def read_spec(s, c=None, act=1):
    """{slot, max, unique, base, min_level} with what the tools need to know about them: the kind of item, and the money in Exalted."""
    slot = str(s.get('slot', '')).lower().strip()
    s = {**s, 'slot': gear.OTHER_WORDS.get(slot, slot)}
    if s['slot'] not in gear.SLOTS: raise Stop(f"Slot has to be one of: {', '.join(gear.SLOTS)}.")
    s['category'] = gear.category(s['slot'], c or {})
    if not s['category']: raise Stop(f"I do not know what kind of {s['slot']} this build uses. Put it in [build] in build.toml.")
    plan, most = now.load_plan()[0], core.settings()['market']['budget']
    s['budget'] = s.get('budget') or plan.get('budget') or acts.budget(act)
    if not isinstance(s['budget'], (int, float)) or s['budget'] <= 0: raise Stop('Give a budget in Exalted, for example "budget": 10.')
    limit = s.get('max') or plan.get('budget_max') or most or ('1 Divine' if act >= core.ENDGAME else 3 * s['budget'])
    val, top_word = money_of(limit)
    s['max'] = max(val, s['budget'])
    s['top'], s['ask'] = top_word if s['max'] == val else f"{s['max']:g} Exalted", math.ceil(s['max'] * 1.001)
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
    if not where(w, category, bool(unique)): raise Stop(f'No {gear.called(category)} can have {w}, so leave that out.')
    return w


def loss(j):
    """What gets worse, in percent, 0 when nobody would miss it."""
    t = j['tried']; soft = -t['damage']; hard = -min(t['survival'], t['physical'], t['fire'], t['cold'], t['lightning'], t['chaos'] / 2)
    return max(soft if soft > SLIP else 0, hard if hard > max(SLIP, adapt.now()['room']) else 0)


def still_there(cards):
    """{id: True or False} for the cards that are still open. Used by the page."""
    out = {}
    for query in {k['query'] for k in cards}:
        mine = [k for k in cards if k['query'] == query]
        alive = {r['id']: (r.get('listing') or {}).get('price') or {} for r in fetch([k['id'] for k in mine], query)}
        for k in mine: out[k['id']] = alive.get(k['id'], {}).get('amount') == k['amount'] and alive[k['id']].get('currency') == k['currency']
    return out
