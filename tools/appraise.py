#!/usr/bin/env python3
"""What an item would sell for: what things like it are listed for right now. Reads the text the game copies (Ctrl+Alt+C), one item or many.

  coach.py sell items.txt      the text is in a file. Without a file it is read from the input

What stacks and what every unique costs comes from the price list. For gear it asks the market: who sells one that has all of the good lines of
this one, at most a tenth weaker? When there are many, nobody pays more than the cheapest of them ask. When there are hardly any, it asks again with one
good line less, and that price is the least to start from. From a quarter of a Divine on it asks once more, for those that are every bit as good, and on a special base once for those on the same one. Two to eight questions for an item, and the market allows 14 in five minutes, hunts included.
All of it is what sellers ask, not what buyers paid. It lists nothing and buys nothing.
"""
import json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, gear, hunt, market, prices, tables, worth  # noqa: E402

ENOUGH = 4        # that many listings make a price
FEW = 10          # with fewer than that the price is only what a handful of sellers hope for
STEPS = 3         # searches for one item at most
SHARE = .9        # of a total or a number in the head the others need as much as that
FITS = 3          # what the market takes in one search when it calls more too complex: a line is one, a number in the head two
STRICT = 3600     # seconds it is taken to stay that strict
TWINS = .25       # of a Divine: from there on it also asks what those that are every bit as good cost
GOOD = 4          # a line of that tier or better counts as one buyers look at
# the least of a total that somebody pays for
ALONE = 75        # that much Elemental Resistance in all sells by itself, and then each of them is asked for
HIGH = 3          # a start is at most that much above the cheapest offers, each of them can be bought with one click
LEAST = {'life': 50, 'mana': 80, 'elemental': 25, 'chaos': 13, 'movement': 20, 'strength': 20, 'dexterity': 20, 'intelligence': 20, 'spirit': 15}
DULL = re.compile(r'per enemy killed|Light Radius|Stun Threshold|Attribute Requirements|Life Regeneration|Thorns|Stun Buildup|Freeze Buildup|Ignite|Shock|Bleed|Poison|Recharge Rate of|Charges', re.I)
HEAD = ('Armour', 'Evasion Rating', 'Energy Shield', 'Runic Ward', 'Block chance', 'Spirit', 'Physical Damage', 'Fire Damage', 'Cold Damage', 'Lightning Damage', 'Chaos Damage', 'Elemental Damage', 'Critical Hit Chance', 'Attacks per Second', 'Quality')
CRIT = re.compile(r'^\+?[\d.]+% (?:increased|to) Critical Hit Chance$')  # the line of the weapon itself
RANGE = re.compile(r'(-?[\d.]+)\((-?[\d.]+)-(-?[\d.]+)\)')
# What a line is good for, when that is only one kind of character. Two that differ hardly ever meet in one.
FOR = {k: re.compile(p, re.I) for k, p in {
    **{w: rf'\b{w}\b' for w in ('Quarterstaves', 'Bows?', 'Crossbows', 'Spears', 'Maces', 'Swords', 'Axes', 'Daggers', 'Flails', 'Claws')}, 'Unarmed Attacks': r'\bUnarmed\b', 'Plant Skills': r'\bPlants?\b', 'Warcries': r'\bWarcr(?:y|ies)\b',
    'Minions': r'\bMinions?\b|\bOfferings?\b', 'Banners': r'\bBanners?\b', 'Totems': r'\bTotems?\b', 'Grenades': r'\bGrenades?\b', 'Shapeshifting': r'Shapeshift|\b(?:Bear|Wolf|Werewolf|Wyvern) ', 'Traps': r'\bTraps?\b', 'Ballistas': r'\bBallistas?\b',
    'Spells': r'\bSpells?\b|Cast Speed', 'Attacks': r'\b(?:Melee|Attacks?)\b'}.items()}
KEYS = ('Djinn Barya', 'Inscribed Ultimatum')  # what opens a trial. On Dec 29, 2026 a Barya of level 60 asked 40 Chaos and one of level 80 asked 1 Exalted


# ---------- reading ----------

def read(text):
    """[one dict for each item]: kind, rarity, name, base, stack, corrupted, lines [dict(text, tier, low, wide, best, where)] and it, the shape of an import."""
    return [one(t) for t in re.split(r'(?m)^(?=Item Class:)', text.replace('\r', '')) if t.startswith('Item Class:')]


def one(text):
    blocks = [[l.strip() for l in b.split('\n') if l.strip()] for b in re.split(r'(?m)^-{4,}\s*$', text)]; top = blocks[0]
    said = lambda word: next((l.partition(':')[2].strip() for b in blocks for l in b if l.startswith(word + ':')), None)
    names = [l for l in top if not l.startswith(('Item Class:', 'Rarity:'))]; rarity = said('Rarity') or ''
    out = dict(kind=said('Item Class'), rarity=rarity, name=names[0] if names else '?', base=names[-1] if names else '', stack=int(re.sub(r'\D', '', (said('Stack Size') or '1').split('/')[0]) or 1), corrupted=any(b == ['Corrupted'] for b in blocks),
               hidden=any(b == ['Unidentified'] for b in blocks), sockets=len(re.findall(r'\bS\b', said('Sockets') or '')), text=text, lines=[])
    out['area'] = int(re.sub(r'\D', '', said('Area Level') or '') or 0) if out['base'] in KEYS else 0
    if out['area']: out['name'] += f" (Level {out['area']})"  # the level makes the price, and the shop book tells two of them apart by it
    props, head = [], None
    for b in blocks[1:]:
        for l in b:
            name, colon, value = l.partition(':')
            if colon and name in HEAD: props.append(dict(name=name, values=[[re.sub(r'\s*\(.*?\)', '', x).strip(), 1] for x in value.split(',')])); continue
            if l.startswith('{'): head = l; continue
            if head is None and market.bare(l) not in market.book(): continue
            if re.search(r'\((?:rune|enchant)\)$', l): continue
            m = RANGE.search(l); plain = re.sub(r'\s*(?:— Unscalable Value|\((?:implicit|crafted|fractured|desecrated)\))$', '', RANGE.sub(r'\1', l))
            if market.bare(plain) not in market.book() and market.bare(market.turned(plain)) not in market.book(): continue
            tier = re.search(r'Tier: (\d+)', head or '')
            out['lines'].append(dict(text=plain, tier=int(tier[1]) if tier else None, low=low_of(l), wide=bool(m and m[2] != m[3]), best=bool(m and m[2] != m[3] and float(m[1]) >= max(float(m[2]), float(m[3]))), where='implicit' if 'Implicit' in (head or '') or l.endswith('(implicit)') else 'explicit'))
        head = None
    said_ = lambda w: [dict(description=x['text']) for x in out['lines'] if x['where'] == w]
    out['it'] = dict(name=out['name'], typeLine=out['base'], baseType=out['base'], rarity=rarity, properties=props, implicitMods=said_('implicit'), explicitMods=said_('explicit'), sockets=[dict(type='rune')] * out['sockets'])
    return out


def low_of(line):
    """The least of the tier a line rolled in, the middle of both numbers for "Adds 16(16-20) to 25(25-31)". Without a printed range nine tenths of what it has, but +2 levels are +2 levels."""
    r = RANGE.findall(line)
    if r: return sum(min(float(a), float(b)) for _, a, b in r) / len(r)
    n = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', line)]
    n = sum(n) / len(n) if n else None
    return n if n is None or n < 10 else SHARE * n


# ---------- what buyers look at ----------

def points(x, category, share=SHARE):
    """(what the head has to have {filter: least}, [(words, id, least)] for the lines) of a rare or magic item."""
    v, it = market.value(x['it']), x['it']; head, lines = {}, []
    weapon = v['dps'] > 0
    if weapon:
        head['dps'] = round(v['dps'] * share)
        if v['physical dps'] >= .7 * v['dps']: head['pdps'] = round(v['physical dps'] * share)
        crit = next((float(p['values'][0][0].rstrip('%')) for p in it['properties'] if p['name'] == 'Critical Hit Chance'), 0)  # no damage number has it in it, and it makes the price of a weapon many times over
        if crit and any(CRIT.search(l['text']) and (not l['tier'] or l['tier'] <= GOOD) for l in x['lines'] if l['where'] == 'explicit'): head['crit'] = round(crit * share, 1)
    own = [l for l in x['lines'] if worth.OWN.match(tables.pattern(l['text']))] if (gear.base_of(it) or {}).get('armour') else []  # Energy Shield on an amulet is in no head: there it is a line like any other
    for word in ('armour', 'evasion', 'energy shield', 'runic ward') if any(not l['tier'] or l['tier'] <= GOOD for l in own) else ():  # with nothing on it that raises them they are only those of the base
        n = market.has(it, word, category) if market.printed_on(word, category) else 0
        if n: head[market.PRINTED[word][0]] = round(n * share)
    if x['sockets'] > ((gear.base_of(it) or {}).get('socketLimit') or 9): head['rune_sockets'] = x['sockets']  # one more than usual
    for word, least in LEAST.items():
        place = market.where(word, category); n = market.has(it, word, category) if place else 0
        if n < least: continue
        if place[0] == 'printed': head[place[1]] = round(n * share)
        else: lines.append((f'{n:g} {market.NAMES.get(word, word.capitalize() + (" Resistance" if word in ("elemental", "chaos") else ""))}', place[1] if place[0] == 'total' else place[1][0][0], round(n * share)))
    for l in x['lines']:
        text = tables.pattern(l['text'])
        if l['where'] != 'explicit' or DULL.search(text) or market.gives(text) or market.bare(text) == market.bare(market.LINES['spirit']): continue
        if (l in own and not weapon) or weapon and worth.HITS.match(text) or l['tier'] and l['tier'] > GOOD or l['low'] is None: continue
        ids = market.ids_of(l['text'], category)
        if ids and ids[0][1] > 0: lines.append((l['text'], ids[0][0], l['low']))
    return head, lines


def kind_of(text):
    """The only kind of character a line is good for, None when many can use it. "Attack and Cast Speed" is good for both."""
    if re.search(r'Attacks? and (?:Cast|Spell)', text, re.I): return None
    return next((k.rstrip('?') for k, p in FOR.items() if p.search(text)), None)


def buyers(lines):
    """[(what they play, the lines they can use)] when no single character uses all of the lines, else []. On Dec 29, 2026 a jewel with Plant Skills and
    Quarterstaves on it was to ask 2 Divine, because the six others with both did. Without the plants 378 asked 1 Exalted."""
    kinds = {w: kind_of(w) for w, _, _ in lines}; found = list(dict.fromkeys(k for k in kinds.values() if k)); named = [k for k in found if k not in ('Attacks', 'Spells')]
    weapon = lambda k: list(FOR).index(k if k in FOR else k + '?') <= list(FOR).index('Unarmed Attacks')
    fits = lambda k, other: other in (None, k) or other == 'Attacks' and k != 'Spells' or other == 'Spells' and k != 'Attacks' and not weapon(k)
    who = named if len(named) > 1 else found if 'Spells' in found and any(k == 'Attacks' or k in named and weapon(k) for k in found) else []
    out = [(k, [l for l in lines if fits(k, kinds[l[0]])]) for k in who if k != 'Attacks' or not any(map(weapon, named))]
    return out if len(out) > 1 else []


def question(category, head, lines, need, corrupted=False, rarity='nonunique', **more):
    """One search. Something clean is only held against clean ones: corrupted ones cost next to nothing and may have lost the line that counts."""
    f = {} if 'name' in more else dict(type_filters=dict(filters=dict(category=dict(option=category), rarity=dict(option=rarity))))
    if not corrupted: f['misc_filters'] = dict(filters=dict(corrupted=dict(option='false')))
    if head: f['equipment_filters'] = dict(filters={k: dict(min=n) for k, n in head.items()})
    stats = [dict(type='count', filters=[dict(id=i, **({'value': dict(min=n)} if n is not None else {})) for _, i, n in lines], value=dict(min=need))] if lines else [dict(type='and', filters=[])]
    return dict(query=dict(status=dict(option='securable'), filters=f, stats=stats, **more), sort=dict(price='asc'))


PICTURES = {}  # {base: its picture}, from the listings that were read, for the page


left, strict, itself = [0], [0], ['']  # itself: the name of the rare item that is being priced. Listed already, it is no rival of its own
last = [None]  # the newest question with what came back, so that the shop book can ask the same again and see which listings are gone


def short(q):
    """(the same question with as much as the market takes when it is strict, how many conditions are missing). On Dec 30, 2026 it refused in the middle of the
    morning what it had answered an hour before: three lines were fine, four were not, and "clean" and "not unique" count as well. Fewer conditions
    find more and cheaper ones, so the price is the least the thing is worth."""
    q = json.loads(json.dumps(q)); f, group = q['query']['filters'], q['query']['stats'][0]; head = f.get('equipment_filters', {}).get('filters', {}); lines, gone, room = group['filters'], 0, FITS
    if f.pop('misc_filters', None): gone += 1
    if f.get('type_filters', {}).get('filters', {}).pop('rarity', None): gone += 1
    keep = next((k for k in ('dps', 'rune_sockets', 'es', 'ev', 'ar') if k in head), None)
    if keep and (keep in ('dps', 'rune_sockets') or len(lines) < 2): gone += len(head) - 1; f['equipment_filters'] = dict(filters={keep: head[keep]}); room -= 2
    elif head: gone += len(head); del f['equipment_filters']
    gone += max(len(lines) - room, 0); q['query']['stats'] = [dict(type='and', filters=lines[:room])]
    return q, gone


def listed(q):
    """(how many there are, [(Exalted, days it has waited)] of the ten cheapest). left[0]: how many conditions had to be left out of the question."""
    left[0], last[0] = 0, None
    if time.time() < strict[0]: q, left[0] = short(q)
    try: d = hunt.search(q)
    except hunt.Stop as e:
        if left[0] or 'too complex' not in str(e): raise
        strict[0] = time.time() + STRICT; q, left[0] = short(q); d = hunt.search(q)
    ids = (d.get('result') or [])[:10]; out, own, kept = [], 0, []
    for r in hunt.fetch(ids, d['id']) if ids else []:
        if itself[0] and r.get('item', {}).get('name') == itself[0]: own += 1; continue
        if r.get('item', {}).get('icon') and r['item'].get('rarity') != 'Unique': PICTURES[r['item'].get('baseType')] = r['item']['icon']
        ex = hunt.in_exalted(r['listing'].get('price') or {}); at = r['listing'].get('indexed') or ''
        try: days = (time.time() - time.mktime(time.strptime(at[:19], '%Y-%m-%dT%H:%M:%S')) + time.timezone) / 86400
        except ValueError: days = 0
        if ex: out.append((ex, max(days, 0))); kept.append([r.get('id'), round(ex, 1)])
    n = max((d.get('total') or 0) - own, 0); last[0] = dict(q=q, query=d['id'], ids=sorted(kept, key=lambda x: x[1]), total=n, strict=bool(left[0]))
    return n, sorted(out)


# ---------- the answer ----------

def money(ex):
    b = prices.load(); chaos = (b['stack'].get('Chaos Orb') or [0])[0]
    if b['divine'] and ex >= .9 * b['divine']: n = ex / b['divine']; return f'{n:.1f}'.rstrip('0').rstrip('.') + ' Divine'
    if chaos and ex >= chaos: return f'{ex / chaos:.0f} Chaos'
    return f'{max(ex, .1):.0f} Exalted' if ex >= 1 else 'less than 1 Exalted'


def verdict(ex, least=False):
    chaos = (prices.load()['stack'].get('Chaos Orb') or [15])[0]
    if ex < chaos and not least: return f'NOT WORTH A LISTING, the likes of it start at {money(ex)}. A vendor or a Salvage Bench'
    return f"ASK {money(ex)}{' OR MORE, and go down when nobody comes' if least else ''}"


def judge(x):
    """The card of one item, as lines."""
    itself[0] = x['name'] if x['rarity'] == 'Rare' else ''; x['asked'] = None; b = prices.load(); title = f"{x['name']}{', ' + x['base'] if x['base'] != x['name'] else ''}"
    if x['name'] in b['stack'] and x['rarity'] not in ('Rare', 'Magic', 'Unique'):
        ex, vol, _ = b['stack'][x['name']]; n = x['stack']
        return [title, f"VERDICT: SELL ON THE EXCHANGE, {money(ex * n)}{f' for {n}' if n > 1 else ''}", f'FACTS: {ex:g} Exalted each, {vol:.0f} Divine traded a day' + (', so it may take a while' if vol < 20 else '')]
    if x['area']: return [x['name'], *trial(x)]
    if x['hidden']: return [title, 'VERDICT: IDENTIFY IT first, nothing on it can be read.']
    if x['rarity'] == 'Unique': return [title, *unique(x, b)]
    base = gear.base_of(x['it']); category = gear.base_category(base) if base else None
    if not category or x['rarity'] not in ('Rare', 'Magic'): return [title, f"VERDICT: NO PRICE. {x['kind']} of that kind cannot be looked up."]
    blue = x['rarity'] == 'Magic' and category.startswith(('accessory', 'armour', 'weapon')); own = dict(rarity='magic', type=base['name']) if blue else {}  # bought to be made into more, for its base and its free places
    head, lines = points(x, category); lines = blue and not head and by_line(x, category) or lines; good = [w for w, _, _ in lines]
    counted = lambda h: 'Counted as good: ' + ('; '.join(good) or 'none of its lines') + (f". In the head at least {', '.join(f'{n} {k}' for k, n in h.items())}" if h else '')
    looks = counted(head)
    if len(lines) + bool(head) < 2 and market.has(x['it'], 'elemental', category) >= ALONE: lines = each(x, category) or lines
    if len(lines) + bool(head) < 2 and not any(k in head for k in ('dps', 'rune_sockets')) and not (blue and any(l['tier'] and l['tier'] <= 2 and l['where'] == 'explicit' for l in x['lines'])): return [title, 'VERDICT: NOT WORTH A LISTING, it has less than two things that buyers look for. A vendor or a Salvage Bench', f'FACTS: {looks}. The market was not asked.']
    full, some = None, 0
    for step in range(STEPS):
        need = len(lines) - step
        if step and need < 2: break
        total, cheap = listed(question(category, head, lines, max(need, 0), x['corrupted'], **own))
        if full is None: full = total
        if some := left[0]: need = len(lines); break  # the lines that were asked are the first ones, one less would be the same question
        if total >= ENOUGH: break
    if not cheap: return [title, 'VERDICT: NO PRICE, nobody sells anything like it. Start high and go down', f'FACTS: {looks}']
    chaos = (b['stack'].get('Chaos Orb') or [15])[0]; ex, days = cheap[min(2, len(cheap) - 1)]
    if ex >= chaos and (who := buyers(lines)): return [title, *apart(x, category, head, who, total, ex)]
    less = len(lines) - need if total >= ENOUGH or step else 0; x['found'], x['asked'] = dict(ex=ex, sure=not less and not some and total >= ENOUGH), last[0]  # for the shop book
    out = [title, f'VERDICT: {verdict(ex, bool(less or some) or total < ENOUGH)}', f"FACTS: {total if total < 10000 else 'more than 10000'} for sale {'with the most of that the market lets me ask for' if some else 'with all of that' if not less else f'with all but {less} of that, {full} with all of it'}. The cheapest: {', '.join(money(e) for e, _ in cheap[:6])}", looks]
    if total < FEW and ex >= chaos: out.append(f'CATCH: only {total} for sale, so that is what sellers hope for, and nobody knows what one went for')
    if some: out.append(f'CATCH: the market is strict right now and took {some} condition{"s" * (some > 1)} less, so this is the least it is worth. Look again in an hour when it is something good')
    divine = b['divine'] or 0
    if not blue and not less and not some and divine and ex >= TWINS * divine:  # on Dec 29, 2026 a sword sold for 5 Divine that way: a tenth weaker ones asked 3, the ones as good asked 15 and more
        strong, same = points(x, category, 1); many, twins = listed(question(category, strong, same, len(same), x['corrupted']))
        if left[0]: x['found']['sure'] = False; out[1] = f'VERDICT: {verdict(ex, True)}'; out.append('CATCH: those are up to a tenth weaker, and the market is too strict right now to ask for those as good as this')
        elif not twins: x['found']['sure'] = False; out[1] = f'VERDICT: {verdict(ex, True)}'; out.append('CATCH: those are up to a tenth weaker. Nobody sells one as good as this, so start clearly higher')
        else:
            top, days = twins[min(2, len(twins) - 1)]
            if top > ex * 1.2:
                x['found'], x['asked'] = dict(ex=top, sure=many >= ENOUGH), last[0]; out[1] = f'VERDICT: {verdict(top, many < ENOUGH)}'
                out[2] = f"FACTS: {many} for sale are at least as good in everything. The cheapest: {', '.join(money(e) for e, _ in twins[:6])}"; out[3] = counted(strong); out.append(f'CATCH: up to a tenth weaker ones start at {money(ex)}, so go down slowly when nobody comes, and never below that'); ex = top
    if total < FEW and not less and not some and len(lines) > 2 and divine and ex >= TWINS * divine: out, ex, days = handful(x, out, question(category, head, lines, len(lines) - 1, x['corrupted'], **own), ex, days)
    if x['base'] in seldom() and lines: out, ex, days = on_its_base(x, out, question(category, head, lines, len(lines), x['corrupted'], type=x['base']), ex, days)
    if days >= 2 and ex >= 15: out.append(f'CATCH: the one at {money(ex)} has waited for {days:.0f} days, so less than that sells faster')
    return out


def each(x, category):
    """Fire, Cold and Lightning Resistance one by one. Buyers look for a belt with all three: on Jan 2, 2027 those asked 3 Chaos and more, while 81% of
    any two asked 3 Exalted."""
    return [(l['text'], ids[0][0], round(float(n[1]) * SHARE)) for l in x['lines'] if l['where'] == 'explicit' and (n := re.match(r'\+(\d+)(?:\([^)]*\))?% to (?:Fire|Cold|Lightning) Resistance$', l['text'])) and (ids := market.ids_of(l['text'], category))]


def by_line(x, category):
    """Every good line of a blue item for itself, as low as its tier goes. On Jan 2, 2027 a Gold Ring with Life and all Resistances was "too dear" at 45
    Chaos, because any yellow ring with as much costs 1 Exalted. Blue ones on that base asked 3 Divine."""
    return [(l['text'], ids[0][0], l['low']) for l in x['lines'] if l['where'] == 'explicit' and l['low'] is not None and (not l['tier'] or l['tier'] <= GOOD) and (ids := market.ids_of(l['text'], category)) and ids[0][1] > 0]


def handful(x, out, q, ex, days):
    """The card again, when only a few sell one with all of its lines: those with one line less say what there is to pay. On Jan 2, 2027 a ring was to ask
    22 Divine because three others with the same odd mix did. Any four of its five lines asked a few Exalted."""
    n, cheap = listed(q)
    if len(cheap) < ENOUGH: return out, ex, days
    near, waits = cheap[min(2, len(cheap) - 1)]; top = max(HIGH * near, (prices.load()['stack'].get('Chaos Orb') or [15])[0])  # a place in the shop costs nothing, and now and then somebody wants just that mix
    if left[0] or ex <= top: return out, ex, days
    x['found'], x['asked'] = dict(ex=top, sure=False), last[0]
    return [out[0], f'VERDICT: {verdict(top)}', f"FACTS: {n if n < 10000 else 'more than 10000'} for sale have all but one of its lines. The cheapest: {', '.join(money(e) for e, _ in cheap[:6])}", *out[3:4],
            f'CATCH: the few with all of it hope for {money(ex)}. Start with this and watch it, it is at most {HIGH} times what the others ask'], top, 0


def seldom():
    """The bases that bring something no other has, as the loot filter knows them."""
    try: import loot_filter; return loot_filter.special_bases()
    except (Exception, SystemExit): return []  # without the filter's file the price is that of a plain base, as before


def on_its_base(x, out, q, ex, days):
    """The card again, with what the same lines cost on the same base. On Jan 2, 2027 a Grasping Ring was told at 1 Divine, like any ring with its
    resistances, while the ones on that base asked 9, 20 and 55."""
    n, own = listed(q); plain = money(ex)
    if not own:
        x['found'] = dict(ex=ex, sure=False); out[1] = f'VERDICT: {verdict(ex, True)}'
        return [*out, f"CATCH: that is the price on any base. Nobody sells one like it on a {x['base']}, which is a special one, so start clearly higher"], ex, days
    here, waits = own[0 if n < FEW else 2]  # in a handful the third one is only a hope
    if here <= ex * 1.2: return out, ex, days
    x['found'], x['asked'] = dict(ex=here, sure=n >= ENOUGH and not left[0]), last[0]
    facts = f"FACTS: {n} for sale on the same base, a {x['base']}{' with all of that' if not left[0] else ''}. The cheapest: {', '.join(money(e) for e, _ in own[:6])}"
    few = [f'CATCH: only {n} for sale, so that is what sellers hope for, and nobody knows what one went for'] if n < FEW else []
    return [out[0], f'VERDICT: {verdict(here, n < ENOUGH)}', facts, *out[3:4], f"CATCH: it is the base that makes it dear, the same lines on any other start at {plain}", *few], here, waits


def apart(x, category, head, who, total, hope):
    """What it is worth to somebody who can use only a part of it: the best of those prices. What sellers of the same odd mix ask is a hope."""
    rows = []
    for k, lines in who[:3]:
        if len(lines) + bool(head) < 2: rows.append((0, 0, k)); continue
        n, cheap = listed(question(category, head, lines, len(lines), x['corrupted'])); rows.append((cheap[min(2, len(cheap) - 1)][0] if cheap else 0, n, k))
    ex, n, k = max(rows); names = ' and '.join(k for k, _ in who[:3]); x['found'] = dict(ex=ex or 1, sure=False)
    first = f'VERDICT: {verdict(ex)}' if ex else 'VERDICT: NOT WORTH A LISTING, without the other half it has less than two things that buyers look for. A vendor or a Salvage Bench'
    return [first, f"FACTS: priced for somebody who plays {k} and has no use for the rest" + (f": {n if n < 10000 else 'more than 10000'} for sale, from {money(ex)}" if n else ''),
            f'CATCH: hardly anybody plays {names} together. {total} with that mix ask {money(hope)}, that is a hope and no price']


def trial(x):
    """A key to a trial: only those of the very same level say what it brings."""
    total, cheap = listed(dict(query=dict(status=dict(option='securable'), type=x['base'], filters=dict(type_filters=dict(filters=dict(ilvl=dict(min=x['area'], max=x['area'])))), stats=[dict(type='and', filters=[])]), sort=dict(price='asc')))
    if not cheap: return ['VERDICT: NO PRICE, nobody sells one of that level. Start high and go down']
    ex = cheap[min(2, len(cheap) - 1)][0]; x['found'], x['asked'] = dict(ex=ex, sure=total >= ENOUGH), last[0]
    return [f'VERDICT: {verdict(ex, total < ENOUGH)}', f"FACTS: {total if total < 10000 else 'more than 10000'} of that level for sale. The cheapest: {', '.join(money(e) for e, _ in cheap[:6])}"]


def unique(x, b):
    known = {base: (ex, n) for name, base, ex, n in b['uniques'] if name == x['name']}; ex, n = known.get(x['base'], (None, 0)); x['found'] = dict(ex=ex, sure=True) if ex else None
    if ex is None: return ['VERDICT: NO PRICE, the list does not have it.']
    chaos = (b['stack'].get('Chaos Orb') or [15])[0]; fact = f'FACTS: {money(ex)} on the price list, {n} for sale'
    anvil = None if x['corrupted'] else prices.forged(b, x['name'], x['base'])
    more = [f'CATCH: runeforged ones ask {money(anvil[0])}, {anvil[1]} for sale. The Verisium Anvil shows what it costs'] if anvil else []
    luck = max(((e, name) for name, base, e, _ in b['uniques'] if base == x['base'] and name != x['name'] and b['divine'] and e >= b['divine']), default=None)
    if ex < chaos and not any(l['best'] for l in x['lines']): return [f'VERDICT: {verdict(ex)}', fact, *([] if RANGE.search(x['text']) else ['CATCH: that is what most of them bring. Copied with Ctrl+Alt+C, how well this one rolled counts too']), *([f'CATCH: this base can also be {luck[1]}, {money(luck[0])}, and only that one is worth the sound'] if luck else []), *more]
    category = 'map.tablet' if x['kind'] == 'Tablet' else gear.base_category(gear.base_of(x['it'])) if gear.base_of(x['it']) else None; rolls = []
    for l in x['lines'] if category else []:
        ids = market.ids_of(l['text'], category); m = [float(k) for k in re.findall(r'\d+(?:\.\d+)?', l['text'])]
        if l['where'] != 'explicit' or not ids or ids[0][1] < 0 or 'reduced' in l['text']: continue
        if not m: rolls.append((l['text'], ids[0][0], None))  # a line that some of them have and others do not
        elif l['wide']: rolls.append((l['text'], ids[0][0], .97 * sum(m) / len(m)))
    if not rolls: return [f'VERDICT: {verdict(ex)}', fact, *more]
    total, cheap = listed(question(category, {}, rolls, len(rolls), x['corrupted'], name=x['name'], type=x['base']))
    if not cheap: return [f'VERDICT: {verdict(ex, True)}', fact + '. Nobody sells one that rolled as well in everything', *more]
    here = cheap[min(2, len(cheap) - 1)][0]; x['found'], x['asked'] = dict(ex=here, sure=total >= ENOUGH), last[0]; out = [f'VERDICT: {verdict(here, total < ENOUGH)}', fact, f"{total} rolled at least as well in everything. The cheapest: {', '.join(money(e) for e, _ in cheap[:6])}"]
    if not .5 < here / ex < 2: out.append('CATCH: the price list and the market are far apart. Look at the listings before you decide')
    return out + more


def main(argv=None):
    core.utf8(); words = sys.argv[1:] if argv is None else argv
    if words[:1] in (['-h'], ['--help']): return print(__doc__)
    try: text = open(words[0], encoding='utf-8-sig').read() if words else sys.stdin.buffer.read().decode('utf-8-sig')
    except OSError as e: raise SystemExit(f'That file cannot be read: {e}')
    items = read(text)
    if not items: raise SystemExit('No item in there. The game copies one with Ctrl+Alt+C, it starts with "Item Class:".')
    if time.time() - prices.load()['at'] > 86400: prices.fetch()
    for i, x in enumerate(items):
        try: print('\n'.join(judge(x)) + '\n', flush=True)
        except hunt.Stop as e: return print(f"{x['name']}: {e} {len(items) - i} of {len(items)} are still open.")


if __name__ == '__main__': main()
