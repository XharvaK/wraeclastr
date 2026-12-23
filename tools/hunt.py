#!/usr/bin/env python3
"""One market hunt, start to finish: search, throw out what the character cannot wear, have Path of Building put the rest on one by one,
keep only clear upgrades, make an exact link for each of the best three, and put them on the page as cards to click.

  1. Write what to look for in player/hunt.json (the coach edits that file, no command needed)
  2. coach.py hunt          (always the same command)

player/hunt.json, only "slot" is needed:
  {
    "slot": "boots",              weapon, offhand, helmet, body armour, gloves, boots, belt, amulet, ring, second ring, jewel
    "budget": 10,                 the cheap try, in Exalted. When nothing up to there is a clear upgrade it looks further and says so. Without it: by act
    "max": "1 Divine",            how far it looks, "2 Divine" or a number of Exalted. Without it: "budget_max" in player/plan.json, then by act
    "want": ["life", "fire"],     what matters most, best first. Scored, not required. Without it: what the engine finds best for the build
    "must": {"movement": 20},     the least it has to have. What would fall under the goal of the act is added by itself (floors)
    "min_level": 54,              item level requirement at least
    "base": "Velour Shoes",       exact base type
    "unique": "Name"              for a unique item ("base" is needed too)
  }
Words for want and must: life, mana, fire, cold, lightning, chaos, elemental, movement, rarity, energy shield, evasion, armour, spirit, dps,
physical dps, elemental dps, or a part of any modifier: "cast speed", "level of all minion skills".

Built in: instant buyout only, the character's level and Attributes, one exact listing per link. It never buys anything and needs no login.
The address it asks is the trade site's own, GGG's rules for tools do not list it. So it only searches after a click or a question, far under
the site's limits, and "on = false" under [market] in player/settings.toml switches it off.
"""
import collections, copy, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, character, core, engine, gear, imports, now, prices, slots, tables, totals, worth  # noqa: E402
from core import read_json, write_json  # noqa: E402

SITE = 'https://www.pathofexile.com'
PSEUDO = {'life': 'total_life', 'mana': 'total_mana', 'fire': 'total_fire_resistance', 'cold': 'total_cold_resistance', 'lightning': 'total_lightning_resistance', 'chaos': 'total_chaos_resistance',
          'elemental': 'total_elemental_resistance', 'movement': 'increased_movement_speed'}
EQUIPMENT = {'energy shield': 'es', 'evasion': 'ev', 'armour': 'ar', 'dps': 'dps', 'physical dps': 'pdps', 'elemental dps': 'edps'}
STATS = {'spirit': '+# to Spirit', 'rarity': '#% increased Rarity of Items found'}  # Spirit: the site's own field for it finds nothing on body armour
PATTERN = {'life': '+# to maximum Life', 'mana': '+# to maximum Mana', 'movement': '#% increased Movement Speed', 'energy shield': '+# to maximum Energy Shield', 'evasion': '+# to Evasion Rating', 'armour': '+# to Armour', **STATS}
UNIT = {'life': 25, 'mana': 30, 'fire': 8, 'cold': 8, 'lightning': 8, 'chaos': 7, 'elemental': 16, 'movement': 5, 'energy shield': 15, 'evasion': 60, 'armour': 60, 'spirit': 10, 'rarity': 8, 'dps': 25, 'physical dps': 25, 'elemental dps': 25}  # about one tier of each
NAMES = {'life': 'Life', 'mana': 'Mana', 'movement': 'Movement Speed', 'energy shield': 'Energy Shield', 'evasion': 'Evasion', 'armour': 'Armour', 'spirit': 'Spirit', 'rarity': 'Rarity', 'dps': 'DPS'}
PERCENT = ('movement', 'rarity')
CALLS = os.path.join(core.AUTO, 'market_calls.json')
# (calls, seconds): the market's own limits per address (Dec 2026) with room to spare, because the player's browser counts too.
LIMITS = {'POST': [(4, 10), (12, 60), (25, 300)], 'GET': [(9, 4), (13, 12), (42, 300)]}
# Within all of those, 27 calls of both kinds in two minutes still earned a 10 minute pause, and so did 19. So: never more than this in 5 minutes.
ALL_CALLS, ONE_HUNT = 16, 12
# A clear upgrade: damage and survival together go up by CLEAR percent, and by DEAR more the closer the price comes to "max"
# (so 5% for next to nothing, 12% for the whole budget). When something the character survives or deals falls by more than SLIP, that loss counts double.
CLEAR, DEAR, SLIP = 5, 7, 2
TRY = 60       # how many the engine puts on, about half a second each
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
        d, t = read_json(CALLS, {}), time.time()
        wait, done = wait_for(1), [x for x in d.get(method, []) if t - x < 300]
        for calls, seconds in LIMITS[method]:
            recent = [x for x in done if t - x < seconds]
            if len(recent) >= calls: wait = max(wait, recent[-calls] + seconds - t + 0.1)
        if wait <= 0: break
        if wait > 20: raise pause(wait)
        time.sleep(wait)
    write_json(CALLS, {**d, method: done + [t]})


def call(method, path, body=None):
    allowed(); turn(method)
    r = urllib.request.Request(SITE + path, data=json.dumps(body).encode() if body else None, method=method, headers={'User-Agent': 'wraeclastr/1.0', 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=25) as a: return json.loads(a.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            wait = int(e.headers.get('Retry-After') or 60)
            write_json(CALLS, {**read_json(CALLS, {}), 'blocked': time.time() + wait, 'why': {k: v for k, v in e.headers.items() if k.lower().startswith(('x-rate-limit', 'retry-after'))}})
            raise pause(wait)
        raise Stop(f'The market refused the search ({e.code}): {e.read().decode(errors="replace")[:200]}')
    except (urllib.error.URLError, TimeoutError, ValueError) as e: raise Stop(f'The market did not answer: {e}')


def search(body): return call('POST', '/api/trade2/search/poe2/' + urllib.parse.quote(prices.league()), body)


def fetch(ids, query):
    out = []
    for i in range(0, len(ids), 10): out += call('GET', '/api/trade2/fetch/' + ','.join(ids[i:i + 10]) + '?query=' + query).get('result') or []
    return [r for r in out if r and r.get('item') and not r.get('gone')]


# ---------- what an item is worth to this character ----------

def value(it):
    """The numbers people compare, from one item, by the words of this file."""
    v = collections.Counter({k: 0 for k in UNIT})
    back = {p: w for w, p in PATTERN.items()}
    for text, n, _ in worth.pieces(it):
        if text in back: v[back[text]] += n
        for e in worth.resist_of(text): v[e.lower()] += n
    v['elemental'] = v['fire'] + v['cold'] + v['lightning']
    v['dps'] = now.weapon_dps(it) or 0
    hit = next((re.fullmatch(r'(\d+)-(\d+)', str(p['values'][0][0])) for p in it.get('properties') or [] if character.clean(p.get('name')) == 'Physical Damage' and p.get('values')), None)
    rate = next((float(p['values'][0][0]) for p in it.get('properties') or [] if character.clean(p.get('name')) == 'Attacks per Second' and p.get('values')), 0)
    v['physical dps'] = round((int(hit[1]) + int(hit[2])) / 2 * rate, 1) if hit else 0; v['elemental dps'] = max(v['dps'] - v['physical dps'], 0)
    v['spirit'] += totals.number_of(it, 'Spirit') if gear.weapon_type(gear.base_of(it)) else 0
    return v


def put_on(c, it, slot):
    """The character with this item on."""
    c = copy.deepcopy(c); it = dict(copy.deepcopy(it), inventoryId=slot)
    key = 'jewels' if slot == 'PassiveJewels' else 'equipment'; rest = c.get(key) or []
    worn = next((x for x in rest if x.get('inventoryId') == slot), None)
    c[key] = [x for x in rest if x is not worn] + [it]
    return c


def attributes_on(it): return sum(int(m[1]) for line in character.lines_of(it) for m in [re.fullmatch(r'\+(\d+) to (?:all Attributes|Strength|Dexterity|Intelligence).*', line)] if m)
def shown(n): return {r['element']: [r['shown'], r['goal'] if r['element'] != 'Chaos' else r['cap']] for r in n['resistances']}  # {element: [what the character sheet says, the goal]}


def wears(it):
    """What is in that slot now, for the page."""
    if not it: return None
    v, points = value(it), collections.Counter()
    has = [f"{round(v[k]):g}{'%' if k in PERCENT else ''} {n}" for k, n in NAMES.items() if v[k]]
    for line in character.lines_of(it):
        m = re.fullmatch(r'\+(\d+) to (all Attributes|Strength|Dexterity|Intelligence)', line)
        for a in (totals.SHORT.values() if m[2] == 'all Attributes' else [m[2]]) if m else (): points[a] += int(m[1])
    return dict(name=slots.name_of(it), base=it.get('baseType') or it.get('typeLine'), rarity=it.get('rarity'), icon=it.get('icon'), has=has + [f'{n} {a}' for a, n in points.items()] + worth.oddities(it)[0][:3])


def judge(c, cls, act, before, worn, it, slot):
    """An estimate of one listing against what is worn, good enough to choose what the engine tries. A plain sentence when it cannot be worn."""
    if totals.asks_level(it) > (c.get('level') or 1): return 'too high a level'
    after = totals.numbers(put_on(c, it, slot), cls, act)
    if after['spirit']['spare'] < min(0, before['spirit']['spare']): return 'not enough Spirit'
    had = totals.shortages(before); short = {a: n for a, n in totals.shortages(after).items() if n > had.get(a, 0)}
    if sum(short.values()) > ONE_NODE: return 'too little ' + ' and '.join(sorted(short))
    old, new = value(worn) if worn else collections.Counter(), value(it)
    per, a, b = worth.load().get('per', {}), worth.score(worn or {}, resist=False), worth.score(it, resist=False)
    guess = worth.total(b[0] - a[0], b[1] - a[1]) + b[2] - a[2]
    if old['dps'] and new['dps']: guess += 80 * (new['dps'] / old['dps'] - 1)
    for x, y in zip(before['resistances'], after['resistances']):  # points over the goal are worth little
        one = sum(per.get(f"+#% to {x['element']} Resistance", (0, 0))) or (.45 if x['element'] != 'Chaos' else .2)
        guess += one * ((min(y['real'], y['cap']) - min(x['real'], x['cap'])) + .1 * (max(y['real'] - y['cap'], 0) - max(x['real'] - x['cap'], 0)))
    gain, lose = [], []
    for k in NAMES:
        d = new[k] - old[k]
        if abs(d) >= 0.15 * UNIT[k]: (gain if d > 0 else lose).append((abs(d) / UNIT[k], f"{abs(round(d)):g}{'%' if k in PERCENT else ''} {NAMES[k]}"))
    wants = totals.gem_wants(c); soon = totals.closes(before, after, wants)
    guess -= 1.5 * bool(soon) + bool(short)
    points = {a: totals.least(after, a) - totals.least(before, a) for a in totals.SHORT.values()}
    words = lambda x, sign: [t for _, t in sorted(x, reverse=True)] + [f'{abs(d)} {a}' for a, d in points.items() if d * sign > 0]
    under = [f"{y['element']} drops under {y['goal']}%" for x, y in zip(before['resistances'], after['resistances']) if y['under'] and not x['under'] and y['element'] != 'Chaos']
    also, gone, unsure = worth.oddities(it, worn)
    return dict(gap=max([*short.values(), *soon.values()], default=0), score=round(guess, 2), after=shown(after), more=words(gain, 1), less=words(lose, -1) + gone[:2], also=also[:3], liked=round(worth.comfort(it) - worth.comfort(worn), 1), unsure=unsure,
                warn=[f'{n} {a} short' for a, n in short.items()] + [f'{n} {a} short for gem level {wants[1]}' for a, n in soon.items() if a not in short] + under + ([f'carries {attributes_on(it)} Attributes'] if attributes_on(it) >= 15 and not core.profile()['gear']['attributes'] else []))


# ---------- queries ----------

ORBS = {'chaos': 'Chaos Orb', 'regal': 'Regal Orb', 'alch': 'Orb of Alchemy', 'vaal': 'Vaal Orb', 'annul': 'Orb of Annulment', 'chance': 'Orb of Chance', 'aug': 'Orb of Augmentation', 'transmute': 'Orb of Transmutation', 'mirror': 'Mirror of Kalandra'}


def in_exalted(price):
    """What a listing costs in Exalted, None when that orb has no known price."""
    book = prices.load()
    one = {'exalted': 1, 'divine': book['divine']}.get(price.get('currency')) or (book['stack'].get(ORBS.get(price.get('currency'))) or [0])[0]
    return price['amount'] * one if one and price.get('amount') else None


def stat(word):
    """The number of a modifier on the trade site, from a word of this file or a part of the line. None when nothing fits."""
    mods = tables.load()['mods']
    text = PATTERN.get(word) or next((t for t in sorted(mods, key=len) if word.lower() in t.lower()), None)
    return f"explicit.stat_{mods[text]['id']}" if text in mods else None


def known(word): return word in PSEUDO or word in EQUIPMENT or bool(stat(word))


def of(word, it):
    """How much of that an item has."""
    if not it: return 0
    if word in UNIT: return value(it)[word]
    text = next((t for t in sorted(tables.load()['mods'], key=len) if word.lower() in t.lower()), None)
    return sum(n for t, n, _ in worth.pieces(it) if t == text)


def floors(c, cls, act, before, worn, slot):
    """The least a new piece has to bring, so that it is not paid for with something the character needs."""
    if not worn or slot == 'PassiveJewels': return {}
    v, off = value(worn), totals.numbers({**c, 'equipment': [x for x in c['equipment'] if x is not worn]}, cls, act)
    held = {r['element'] for r in before['resistances'] if not r['under']}  # what is short already may move around, the engine weighs that
    out = {r['element'].lower(): min(v[r['element'].lower()], r['goal'] - r['real']) for r in off['resistances'] if r['element'] != 'Chaos' and r['element'] in held}
    if act >= core.ENDGAME: out['chaos'] = min(v['chaos'], next(r['under'] for r in off['resistances'] if r['element'] == 'Chaos')) - 4  # a little less is fine when there is Life for it, the engine decides
    if off['spirit']['spare'] < 0 and not gear.weapon_type(gear.base_of(worn)): out['spirit'] = min(v['spirit'], -off['spirit']['spare'])
    if v['movement']: out['movement'] = v['movement']
    if slot in ('Boots', 'Gloves', 'Helm', 'BodyArmour'): out.update({k: round(0.7 * v[k]) for k in ('evasion', 'energy shield', 'armour') if k in core.profile()['build']['defences']})
    return {k: x for k, x in out.items() if x > 0}


def query(spec, c, least, sort=None):
    f = {'type_filters': {'filters': {'category': {'option': spec['category']}}}, 'trade_filters': {'filters': {'price': {'max': spec['ask']}}},  # no currency named: every one of them, counted in Exalted by the market
         'req_filters': {'filters': {'lvl': {'max': c['level'], **({'min': spec['min_level']} if spec.get('min_level') else {})}}}}
    eq = {EQUIPMENT[k]: {'min': v} for k, v in least.items() if k in EQUIPMENT}
    if eq: f['equipment_filters'] = {'filters': eq}
    stats = [{'id': f'pseudo.pseudo_{PSEUDO[k]}' if k in PSEUDO else stat(k), 'value': {'min': v}} for k, v in least.items() if k not in EQUIPMENT]
    key = EQUIPMENT.get(sort) or sort and f"stat.{f'pseudo.pseudo_{PSEUDO[sort]}' if sort in PSEUDO else stat(sort)}"
    if sort and sort not in EQUIPMENT and sort not in least: stats.append({'id': key[5:]})
    q = {'status': {'option': 'securable'}, 'filters': f, 'stats': [{'type': 'and', 'filters': stats}]}
    if spec.get('unique'): q['name'] = spec['unique']
    else: f['type_filters']['filters']['rarity'] = {'option': 'nonunique'}
    if spec.get('base'): q['type'] = spec['base']
    return {'query': q, 'sort': {key: 'desc'} if sort else {'price': 'asc'}}


def gather(spec, c, least, worn):
    """(listings, how many the market has, True when that is all of them). Nine calls at most.

    First everything with clearly more of the first wish, cheapest first. When that is too much to read, the best of each wish instead."""
    seen, wish = {}, spec['want']
    def take(body, most):
        d = search(body); ids = [i for i in d.get('result', []) if i not in seen]
        for r in fetch(ids[:most], d['id']): seen[r['id']] = (r, d['id'])
    more = {}
    if wish and wish[0] in UNIT:
        w = wish[0]; has = of(w, worn); unit = UNIT[w]
        # Much more of it where there is little. Where there is plenty, about as much is enough and something else has to be better.
        more = {w: max(least.get(w, 0), round(0.95 * has if 'dps' in w else 2 * unit if has < unit else 0.8 * has))}
        if w == 'life': more[w] = max(least.get(w, 0), min(more[w], c['level']))
    d = search(query(spec, c, {**least, **more})); ids, total = d.get('result', []), d.get('total', 0); every = total <= TRY
    for r in fetch(ids[:TRY if every else 20], d['id']): seen[r['id']] = (r, d['id'])
    if not every or total < 5:
        for w in wish[:2]: take(query(spec, c, least, sort=w), 20)
    return list(seen.values()), total, every


def exact_link(r):
    """A search that finds this one listing and nothing else."""
    it, price = r['item'], r['listing']['price']
    f = {'trade_filters': {'filters': {'price': {'min': price['amount'], 'max': price['amount'], 'option': price['currency']}}}}
    q = {'status': {'option': 'securable'}, 'type': it.get('baseType') or it['typeLine'], 'filters': f, 'stats': [{'type': 'and', 'filters': []}]}
    if it.get('rarity') == 'Unique': q['name'] = it['name']
    else: f['type_filters'] = {'filters': {'rarity': {'option': (it.get('rarity') or 'Rare').lower()}}}
    pins = q['stats'][0]['filters']
    for k in ('explicitMods', 'fracturedMods', 'craftedMods', 'desecratedMods', 'implicitMods'):
        for m in it.get(k) or []:
            if not isinstance(m, dict) or not m.get('hash'): continue
            text = character.clean(m['description']); nums = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', text)]
            # The market stores "adds 7 to 9" as the average, "35% reduced" as -35 and rounds 8.76, so those only have to be there.
            pins.append({'id': m['hash'].replace('stat.', '', 1), **({'value': {'min': nums[0], 'max': nums[0]}} if len(nums) == 1 and nums[0] == int(nums[0]) and ' reduced ' not in text else {})})
    d = search({'query': q, 'sort': {'price': 'asc'}})
    if r['id'] not in d.get('result', []):  # a number the market counts in another way (fractured lines do that): the same lines without their numbers
        for x in pins: x.pop('value', None)
        d = search({'query': q, 'sort': {'price': 'asc'}})
        if r['id'] not in d.get('result', []): return None, 0
    return page() + d['id'], d.get('total', 0)


def card(r, j, link, query):
    it, p, m = r['item'], r['listing']['price'], j['tried']; cost = in_exalted(p)
    lines = [x.replace('\n', ', ') for k in character.MOD_KEYS if k != 'runeMods' for x in (character.text_of(m) for m in it.get(k) or [])] + [f'{x} (rune)' for x in map(character.text_of, it.get('runeMods') or []) if not x.startswith('Bonded')]
    return dict(id=r['id'], query=query, link=link, state='open', name=slots.name_of(it), base=it.get('baseType') or it.get('typeLine'), rarity=it.get('rarity'), icon=it.get('icon'), price=f"{p['amount']:g} {p['currency'].capitalize()}", cost=round(cost) if p['currency'] != 'exalted' else None,
                amount=p['amount'], currency=p['currency'], level=totals.asks_level(it), tried=m and {k: round(m[k]) for k in ('damage', 'survival')}, mods=lines, corrupted=bool(it.get('corrupted')), **{k: j[k] for k in ('warn', 'score', 'after', 'more', 'less', 'also', 'unsure', 'liked')})


def read_spec(s=None, c=None, act=1):
    s = s or read_json(core.HUNT, None)
    if not isinstance(s, dict): raise Stop('player/hunt.json is missing or cannot be read. Its shape is explained at the top of tools/hunt.py.')
    slot = str(s.get('slot', '')).lower().strip()
    s = {**s, 'slot': gear.OTHER_WORDS.get(slot, slot), 'want': [str(w).lower() for w in s.get('want') or []], 'must': {str(k).lower(): v for k, v in (s.get('must') or {}).items()}}
    if s['slot'] not in gear.SLOTS: raise Stop(f"Slot has to be one of: {', '.join(gear.SLOTS)}.")
    s['category'] = gear.category(s['slot'], c or {})
    if not s['category']: raise Stop(f"I do not know what kind of {s['slot']} this build uses. Put it in [build] in player/build.toml.")
    odd = [w for w in s['want'] + list(s['must']) if not known(w)]
    if odd: raise Stop(f"I do not know these words: {', '.join(odd)}. Use: {', '.join(UNIT)}, or a part of a modifier.")
    plan, most = now.load_plan()[0], core.settings()['market']['budget']
    s['budget'] = s.get('budget') or plan.get('budget') or acts.budget(act)
    if not isinstance(s['budget'], (int, float)) or s['budget'] <= 0: raise Stop('Give a budget in Exalted, for example "budget": 10.')
    limit = s.get('max') or plan.get('budget_max') or most or ('1 Divine' if act >= core.ENDGAME else 3 * s['budget'])
    divine = re.fullmatch(r'([\d.]+) *divines?', str(limit).strip().lower())
    # Better gear is priced in whole Divines, so a limit in Divine gets a little air for the market's own rate.
    s['max'] = max(float(divine[1]) * prices.load()['divine'] if divine else float(limit), s['budget'])
    s['top'], s['ask'] = (f'{float(divine[1]):g} Divine', math.ceil(s['max'] * 1.04)) if divine and s['max'] > s['budget'] else (f"{s['max']:g} Exalted", s['max'])
    if s.get('unique') and not s.get('base'): raise Stop('A unique needs its base type as well.')
    return s


def wishes(c, slot, later):
    """What to look for when nobody said it: the elements that are short, and the lines the engine finds best for this slot."""
    word = next(w for w, v in gear.SLOTS.items() if v[0] == slot); have = {k: totals.least(later, v) for k, v in totals.SHORT.items()}
    base = slots.base_for(c, word, have) if word != 'jewel' else None
    if base and gear.weapon_type(base) and gear.dps(base) and gear.weapon_type(base) not in gear.CASTING: return ['dps']
    rolls = {t for t, *_ in gear.rolls(base, c.get('level') or 1)} if base else set()
    short = [r['element'].lower() for r in sorted(later['resistances'][:3], key=lambda r: -r['under']) if r['under'] >= 10 and f"+#% to {r['element']} Resistance" in rolls][:2]
    back = {p: w for w, p in PATTERN.items()}
    lines = [back.get(t) or next((e.lower() for e in worth.resist_of(t)[:1]), None) or t for _, t, *_ in (worth.best_lines(base, c.get('level') or 1) if base else [])[:4]]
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
    if not prices.load()['divine']: raise Stop(f'There are no prices for {prices.league()}, so I cannot tell what anything costs. Is the league in player/build.toml right?')
    spec, wait = read_spec(spec, c, act), wait_for(ONE_HUNT)
    if wait > 20: raise pause(wait)  # before it starts, not halfway
    worth.measure(source, act, ahead)
    before = totals.numbers(c, cls, ahead); slot = gear.SLOTS[spec['slot']][0]
    worn = next((x for x in (c.get('jewels') if slot == 'PassiveJewels' else c.get('equipment')) or [] if x.get('inventoryId') == slot), None)
    spec['want'] = spec['want'] or wishes(c, slot, before)
    least = {**({} if spec.get('unique') else floors(c, cls, ahead, before, worn, slot)), **spec['must']}
    found, total, every = gather(spec, c, least, worn)
    rated, broke = [], collections.Counter()
    for r, qid in found:
        j, cost = judge(c, cls, ahead, before, worn, r['item'], slot), in_exalted(r['listing'].get('price') or {})
        if isinstance(j, str): broke[j] += 1
        elif cost: rated.append((r, j, qid, cost))
        else: broke['priced in an orb without a known value'] += 1
    rated = sorted(rated, key=lambda x: -x[1]['score'])[:TRY]
    tried = engine.try_on(source, ahead, [dict(r['item'], inventoryId=slot, x=(worn or {}).get('x', 0), y=(worn or {}).get('y', 0)) for r, _, _, _ in rated])
    for (r, j, _, _), m in zip(rated, tried):
        j['tried'] = m and {k: m[k] for k in engine.TRIED}
        if m and m['dressed']: j['warn'].append('counted with the quality and runes yours has')
    lost = [x[0]['item'].get('name') for x in rated if not x[1]['tried']]
    rated = [x for x in rated if x[1]['tried']]
    return dict(total=total, every=every, looked=len(found), lost=lost, broke=broke, **settle(spec, worn, before, rated))


def settle(spec, worn, before, rated):
    """From everything that was measured: the cards, and the line that says what came out."""
    good = [x for x in rated if real(x[1], x[3], spec['max'])]
    # Reasonably priced: out goes what costs more than another find that is at least as good.
    good = [x for x in good if not any(y is not x and y[3] <= x[3] and total_of(y[1]) >= total_of(x[1]) and (y[3], -total_of(y[1])) != (x[3], -total_of(x[1])) for y in good)]
    good.sort(key=lambda x: asks(x[3], spec['max']) - total_of(x[1]))  # the most above what its price asks for
    cards, unlinked = [], []
    for r, j, qid, cost in good[:5]:
        if len(cards) == 3: break
        link, hits = exact_link(r)
        if link and hits == 1: cards.append(dict(card(r, j, link, qid), total=round(total_of(j), 1), paid=cost))
        else: unlinked.append(f"{r['item'].get('name')} for {r['listing']['price']['amount']:g} {r['listing']['price']['currency'].capitalize()}")
    if len(cards) > 1:  # why each one is there
        for k in cards: k['why'] = 'In between'
        for name, k in (('Cheapest', min(cards, key=lambda k: k['paid'])), ('Strongest', max(cards, key=lambda k: k['total'])), ('Best for the money', cards[0])): k['why'] = name
    top, low = spec['top'], f"{spec['budget']:g} Exalted"
    best = min((x for x in rated if x[1]['gap'] <= ONE_NODE), key=lambda x: asks(x[3], spec['max']) - total_of(x[1]), default=None)
    if not cards and unlinked: note = f'Found {unlinked[0]}, but no clean link to it. Ask your coach.'
    elif not cards:
        near = total_of(best[1]) if best else 0
        note = f'No clear upgrade up to {top}' + (f', the best adds {near:.0f}% for {best[3]:.0f}' if near >= 1 else '') + (f". Keep your {spec['slot']}." if worn else '.')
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
        alive = {r['id']: r['listing'].get('price') or {} for r in fetch([k['id'] for k in mine], query)}
        for k in mine: out[k['id']] = alive.get(k['id'], {}).get('amount') == k['amount'] and alive[k['id']].get('currency') == k['currency']
    return out


def main(argv=None):
    core.utf8()
    if '-h' in (argv or sys.argv[1:]) or '--help' in (argv or sys.argv[1:]): return print(__doc__)
    try: f = hunt()
    except Stop as e: raise SystemExit(str(e))
    spec, worn, cards = f['spec'], f['worn'], f['cards']
    print(f"{f['total']} listings with clearly more {spec['want'][0]} for {label_of(spec)}{'' if f['every'] else ', too many to read all'}. Read {f['looked']}, tried {f['tried']} on, {f['good']} are a clear upgrade." + (f" Left out {f['broke'].total()}: {', '.join(f'{n} {why}' for why, n in f['broke'].most_common(3))}." if f['broke'] else ''))
    if f['lost']: print(f"Path of Building could not measure {len(f['lost'])}: {', '.join(map(str, f['lost'][:5]))}. If that is many, look at tools/engine.py before you trust this hunt.")
    print(f"Worn now: {character.item_label({'name': worn.get('name'), 'base': worn.get('typeLine')}) if worn else 'nothing there'}\n{f['note']}")
    if not cards:
        for r, j, _, cost in sorted(f['rated'], key=lambda x: -total_of(x[1]))[:3]: print(f"  closest: {r['item'].get('name')}, {cost:.0f} Exalted, {j['tried']['damage']:+.1f}% damage, {j['tried']['survival']:+.1f}% survival, loses {', '.join(j['less']) or 'nothing'}")
        return
    show(f)
    for n, k in enumerate(cards, 1):
        print(f"\n{n}. {k['name']}, {k['base']}, level {k['level']}, {k['price']}" + (f" (about {k['cost']} Exalted)" if k['cost'] else '') + (', CORRUPTED' if k['corrupted'] else '') + f"\n   {k['tried']['damage']:+d}% damage, {k['tried']['survival']:+d}% survival"
              f"\n   gains {', '.join(k['more']) or 'nothing'}; loses {', '.join(k['less']) or 'nothing'}" + (f"; special: {', '.join(k['also'])}" if k['also'] else '') + (f"; NOBODY HAS WEIGHED THIS, judge it yourself: {', '.join(k['unsure'])}" if k['unsure'] else '') + (f"; watch out: {', '.join(k['warn'])}" if k['warn'] else '') + f"\n   {'; '.join(k['mods'])}\n   {k['link']}")
    if any(' short' in w for k in cards for w in k['warn']): print(f'\n"Short" means: one +5 travel passive for that Attribute first, then it can be worn. Say so.')
    print(f'\nThese are on the page now, numbered the same way. Damage is measured on {engine.read().get("first") or "the first main skill"}. Tell {core.name()} which one you would take and why in one or two lines, with its link. Say so if you disagree with the order. Only the player clicks and buys.')


if __name__ == '__main__': main()
