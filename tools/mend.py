"""What a new item takes away, brought back with runes, in any piece of armour the character wears.

On Dec 28, 2026 good gloves without Lightning Resistance sent the hunt after new boots for 15 Divine Orbs. Two runes for 2 Exalted did the same: one
in the gloves, one in the boots that were worn already. So a find that lets a resistance fall is not thrown away any more. This file says which runes
close the gap, where they go and what they cost, and the engine measures the find together with them: a rune that goes over another one costs what
that one did.

Only resistances. A gap in an Attribute is closed by a travel passive, and hunt.py knows that already.
"""
import copy, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, gear, market, pretend, prices, tables, totals, worth  # noqa: E402

ORB = "Artificer's Orb"
# How many sockets that orb can add up to: two on a body armour, one on every other piece (wiki, Augment socket, Dec 12, 2026). More come from drops and corruption.
UP_TO = {'Body Armour': 2}
SMALL = 5      # percent a resistance that was short already may fall further
MOST_RUNES = 3  # more than that is no small fix any more


def price(name):
    """What one costs in Exalted, None when nobody knows."""
    return (prices.load()['stack'].get(name) or [0])[0] or None


def runes(level):
    """{element: [(name, percent, price)]} of every rune that gives a resistance on armour, that the character can use and that has a price."""
    out = {}
    for family, kinds in tables.load()['runes'].items():
        for tier, (asks, line) in kinds.get('armour', {}).items():
            hits, name = worth.resist_of(tables.pattern(line)), f'{tier} {family}'.strip()
            if len(hits) == 1 and asks <= level and price(name): out.setdefault(hits[0], []).append((name, int(re.search(r'\d+', line)[0]), price(name)))
    return out


def inside(it): return [r for r in (it or {}).get('socketedItems') or [] if not str(r.get('baseType')) in ('Diamond', 'Emerald', 'Ruby', 'Sapphire')]


def does(rune, kind):
    """The lines a rune gives on that kind of armour, or None when that cannot be told."""
    name = str(rune.get('typeLine') or rune.get('baseType'))
    for family, kinds in tables.load()['runes'].items():
        for tier, (_, line) in kinds.get('armour', {}).items():
            if name == f'{tier} {family}'.strip(): return [line]
    said = [character.clean(m if isinstance(m, str) else m.get('description') or '').partition(': ') for m in rune.get('explicitMods') or []]
    return [text for where, _, text in said if where == 'Armour' or where.rstrip('s') == kind.rstrip('s')] or None


def can_have(it):
    """How many sockets the player can bring this item up to."""
    kind, now = (gear.base_of(it) or {}).get('type'), market.sockets(it)
    return now if it.get('corrupted') or it.get('duplicated') else max(now, UP_TO.get(kind, 1))


def with_sockets(it, worn):
    """(the item with as many sockets as the worn one has, as far as an orb can add them; what that costs with the same runes in it, in Exalted; the
    words for it). The engine puts the runes of the old item into empty sockets, so a find without a socket used to lose against its own twin with one."""
    b = gear.base_of(it) or {}
    if not worn or not (b.get('armour') or b.get('weapon')): return it, 0, None
    two = b.get('weapon') and b.get('socketLimit') == 4
    limit = can_have(it) if b.get('armour') else max(market.sockets(it), 0 if it.get('corrupted') else 2 if two else 1)
    more = max(min(limit, market.sockets(worn)) - market.sockets(it), 0); mine = inside(worn); free = market.sockets(it) + more - len(inside(it))
    if more: it = pretend.edited(it, sockets=[*(it.get('sockets') or []), *(dict(group=len(it.get('sockets') or []) + k, type='rune') for k in range(more))])
    cost = more * (price(ORB) or 0) + sum(price(str(r.get('typeLine'))) or 0 for r in mine[:max(free, 0)])
    return it, cost, f"{more} socket{'s' if more > 1 else ''} added" if more else None


def filled(it, new):
    """The item with those runes in it: {number of the socket: name}. None when the ones that stay cannot be told apart."""
    kind = (gear.base_of(it) or {}).get('type') or ''; have = {r.get('socket', n): r for n, r in enumerate(inside(it))}; lines = []
    for n in sorted({*have, *new}):
        line = does(dict(typeLine=new[n]) if n in new else have[n], kind)
        if line is None: return None
        lines += line
    more = max(max(new) + 1 - len(it.get('sockets') or []), 0)
    return pretend.edited(it, sockets=[*(it.get('sockets') or []), *(dict(group=len(it.get('sockets') or []) + k, type='rune') for k in range(more))], runeMods=lines,
                          socketedItems=[have[n] if n not in new else dict(typeLine=new[n], baseType=new[n], socket=n) for n in sorted({*have, *new})])


def places(c, slot):
    """[(slot, number of the socket, what the place costs)] where a rune can go, the ones that cost the character least first: empty sockets, sockets an
    orb adds, then over a rune that gives no resistance. The new item comes before the others."""
    out = []
    for it in c.get('equipment') or []:
        b = gear.base_of(it) or {}; at = it.get('inventoryId')
        if not b.get('armour') or at in totals.SETS[2] or it.get('rarity') == 'Unique' and at != slot: continue
        have = {r.get('socket', n): r for n, r in enumerate(inside(it))}; known = {n: does(r, b['type']) for n, r in have.items()}
        if None in known.values(): continue
        there = market.sockets(it)
        for n in range(can_have(it)):
            if n not in have: out.append((0 if n < there else 1, at != slot, at, n, 0 if n < there else price(ORB) or 0))
            elif not any(worth.resist_of(tables.pattern(x)) or re.search(r'Strength|Dexterity|Intelligence|Attributes|Spirit', x) for x in known[n]): out.append((2, at != slot, at, n, 0))
    return [(at, n, cost) for *_, at, n, cost in sorted(out)]


def gaps(before, after):
    """{element: percent to bring back} where the goal was reached before and is not any more, or where a small gap of before becomes a big one.
    Chaos has no goal that has to be reached."""
    return {y['element']: y['under'] - x['under'] for x, y in zip(before['resistances'], after['resistances']) if y['under'] - x['under'] > (SMALL if x['under'] else 0) and y['element'] != 'Chaos'}


def close(c, slot, before, after, most):
    """The runes that close every gap a new item tears: dict(changed={slot: the item with them}, cost, runes=[(rune, slot)]). None when there is no way
    for up to most Exalted. c wears the new item already. As few runes as the money allows, because each may go over one that did something."""
    need, book, free, out, cost = gaps(before, after), runes(c.get('level') or 1), places(c, slot), [], 0
    for e, n in sorted(need.items(), key=lambda x: -x[1]):
        for k in range(1, min(len(free), MOST_RUNES - len(out)) + 1):
            fit = [(k * p + sum(x[2] for x in free[:k]), name) for name, percent, p in book.get(e, []) if k * percent >= n]
            if fit and cost + min(fit)[0] <= most: break
        else: return None
        paid, name = min(fit); cost += paid; out += [(name, at, i) for at, i, _ in free[:k]]; free = free[k:]
    changed = {}
    for it in c.get('equipment') or []:
        mine = {i: name for name, at, i in out if at == it.get('inventoryId')}
        if mine: changed[it['inventoryId']] = filled(it, mine)
    return None if None in changed.values() else dict(changed=changed, cost=cost, runes=[(name, at) for name, at, _ in out])


def reach(c, slot, most):
    """{element: percent} that runes could bring for a new item in that slot, so that the search may ask for that much less. Counted with two places at
    most, and one of them is the new item's own."""
    here = next((x for x in c.get('equipment') or [] if x.get('inventoryId') == slot), None)
    own = bool((gear.base_of(here) or {}).get('armour')); n = min(own + sum(at != slot for at, *_ in places(c, slot)), 2)
    return {e: n * max((percent for _, percent, p in x if n * p <= most), default=0) for e, x in runes(c.get('level') or 1).items()}


def said(found):
    """"Greater Storm Rune in the gloves and the boots" """
    word = {v[0]: w for w, v in gear.SLOTS.items()}; by = {}
    for name, at in found['runes']: by.setdefault(name, []).append('the ' + word.get(at, at.lower()))
    return ', '.join(f"{name} in {' and '.join(dict.fromkeys(xs))}" for name, xs in by.items())
