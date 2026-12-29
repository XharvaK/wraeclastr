#!/usr/bin/env python3
"""Where does the next Divine go? Everything money can do for this character, side by side, best for the price first.

  coach.py spend                        with the budget of the market hunt
  coach.py spend --max "5 divine"       with that much

Measured are: other runes in the gear, another anoint and the next levels of the gems. It asks the market nothing. One best step for each place, because a second rune in the same socket
takes the first one out again. Prices are those of the last hour.

Not in it: new gear, which is a question for the coach (coach.py hunt gloves), quality, catalysts and new supports (coach.py card support has those), and passives, which cost nothing.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapt, card, character, core, engine, facts, gear, hunt, imports, market, mend, pretend, prices, slots, tables, totals, worth  # noqa: E402

LEAST = 1.5        # percent, all in all. Less than that nobody feels
SMALL_CHANGE = .02 # of a Divine: below that the price does not matter, otherwise a rune for nothing always wins
NODES = 6          # of the anoints: how many are measured on the amulet itself
CLEAR = 5          # percent by which a dearer step has to be ahead twice over to stand next to the cheap one


def kinds(it):
    """Which lines a rune gives on that item, by the names in tables.json."""
    b = gear.base_of(it) or {}; k = gear.weapon_type(b)
    return ('armour',) if b.get('armour') else () if not b.get('weapon') or not k else ('staff', 'caster') if k == 'Staff' else ('wand', 'caster') if k in gear.CASTING else ('weapon',)


def line_of(name, on):
    for family, by in tables.load()['runes'].items():
        for kind in on:
            for tier, (_, line) in by.get(kind, {}).items():
                if name == f'{tier} {family}'.strip(): return line
    return None


def runes(c, cls, ahead, before, most):
    """[(place, what, cost, items to wear)]: every rune in every piece that takes one. Where two sockets hold the same, one of them is tried."""
    out, level = [], c.get('level') or 1
    for it in c.get('equipment') or []:
        on = kinds(it)
        if not on or it.get('corrupted') or it.get('duplicated') or it.get('inventoryId') in totals.SETS[2]: continue
        have = {r.get('socket', n): r for n, r in enumerate(mend.inside(it))}; known = {n: [x] if (x := line_of(str(r.get('typeLine')), on)) else mend.does(r, on[0]) if on == ('armour',) else None for n, r in have.items()}
        if None in known.values(): continue
        there = market.sockets(it); open_ = mend.can_have(it) if on == ('armour',) else there; tried = set()
        for n in range(open_):
            old = str(have[n].get('typeLine')) if n in have else None
            if old in tried: continue
            tried.add(old)
            for family, by in tables.load()['runes'].items():
                for tier in ('Greater', 'Perfect', '', 'Lesser'):
                    asks, line = next((by[k][tier] for k in on if tier in by.get(k, {})), (999, '')); name = f'{tier} {family}'.strip(); cost = mend.price(name)
                    if asks > level or not cost or cost > most or name == old or re.search('Strength|Dexterity|Intelligence', line): continue
                    lines = [x for k in sorted({*known, n}) for x in ([line] if k == n else known[k])]
                    new = pretend.edited(it, sockets=[*(it.get('sockets') or []), *(dict(group=there + k, type='rune') for k in range(max(n + 1 - there, 0)))], runeMods=lines,
                                         socketedItems=[have[k] if k != n else dict(typeLine=name, baseType=name, socket=n) for k in sorted({*have, n})])
                    after = totals.numbers(hunt.with_change(c, {it['inventoryId']: new}), cls, ahead)
                    if mend.gaps(before, after): continue
                    word = next((w for w, v in gear.SLOTS.items() if v[0] == it['inventoryId']), it['inventoryId'].lower())
                    out.append((f'rune {word}', f"{name} in the {word}" + (f' over the {old}' if old else ' in the empty socket' if n < there else ', with a new socket'), cost + (0 if n < there else mend.price(mend.ORB) or 0), [new]))
                    if tier != 'Perfect' : break  # the best cheap one, and Perfect next to it
    return out


def anoints(source, c, ahead, most):
    """The notables an amulet could give for that money: all of them measured on the tree, the best ones for their price on the amulet itself."""
    worn = slots.worn_in(c, 'amulet')
    if not worn or worn.get('corrupted') or worn.get('duplicated'): return []
    taken, now_ = set(character.allocated(c)), hunt.anoint_of(worn); no = {x.lower() for x in core.profile()['build']['rejected']}
    stack = prices.load()['stack']; one = {k.rpartition('Liquid ')[2]: v[0] for k, v in stack.items() if 'Liquid ' in k and not k.startswith('Ancient')}
    found = {}
    for n in core.read_json(core.pob_file('TreeData', core.tree_version(), 'tree.json'), {}).get('nodes', {}).values():
        r = n.get('recipe'); i = n.get('skill')
        if r and n.get('isNotable') and i not in taken and n['name'] != now_ and n['name'].lower() not in no and all(x in one for x in r) and (cost := sum(one[x] for x in r)) <= most: found[str(i)] = (n['name'], cost)
    if not found: return []
    r = engine.measure(source, ahead, [[i, 'nodes', '', i] for i in found], ahead=ahead)
    good = sorted((i for i in found if i in r['gains'] and worth.total(*engine.percent(r['gains'][i][:2])) >= LEAST), key=lambda i: -per_divine(worth.total(*engine.percent(r['gains'][i][:2])), found[i][1]))
    best = sorted(good, key=lambda i: -worth.total(*engine.percent(r['gains'][i][:2])))
    rest = [x for x in worn.get('enchantMods') or [] if not hunt.anoint_of({'enchantMods': [x]})]
    return [('anoint', f"Anoint {found[i][0]}" + (f' in the place of {now_}' if now_ else ''), found[i][1], [pretend.edited(worn, enchantMods=[*rest, f'Allocates {found[i][0]}'])]) for i in dict.fromkeys([*good[:NODES], *best[:NODES]])]


def gems(h, most):
    """The next level of each gem in use, and the highest one that can be paid and carried."""
    stack = prices.load()['stack']; tests, by = [], {}
    for name, g in card.skills_of(h).items():
        level = next((int(m[0]) for p in g.get('properties') or [] if p.get('name') == 'Level' and p.get('values') and (m := re.findall(r'\d+', p['values'][0][0]))), 0)
        for kind in ('Skill', 'Spirit'):
            can = [n for n in range(level + 1, 21) if 0 < (stack.get(f'Uncut {kind} Gem (Level {n})') or [0])[0] <= most]
            for n in {*can[:1], *can[-1:]}: tests.append([f'{name}|{n}', 'gem', name, json.dumps(dict(level=n))]); by[f'{name}|{n}'] = (name, n)
    tests = [t for k, t in {t[0]: t for t in tests}.items()]
    if not tests: return []
    with open(os.path.join(HERE, 'synergy.lua'), encoding='utf-8') as f: lua = f.read()
    r = engine.run(h.source, h.act, tests, ahead=h.ahead, more=lua); out = []; main = h.main
    for k, d in r['map'].items():
        name, n = by[k]; cost = (stack.get(f"Uncut {'Spirit' if d['is_spirit'] else 'Skill'} Gem (Level {n})") or [0])[0]
        if not cost or cost > most or card.gem_stops(h, d): continue
        seen = d.get('main_seen') or {}; gain = engine.percent(seen.get('gain') or [0, 0]); own = 100 * (d.get('own_gain') or 0)
        if name in main and not d['is_buff']: gain[0] = own / len(main)  # all main skills count the same, as for gear
        out.append(('gem ' + name, f'{name} to level {n}', cost, dict(damage=gain[0], survival=gain[1]), [f"{name} itself {d['own_was']:,.0f} to {d['own_after']:,.0f} damage a second"] * (name in main and abs(own) >= .5) + [x for x in facts.told(None, dict(seen, moved=seen.get('moved') or {}), small=True) if 'damage' not in x][:2]))
    return out


def numbers(mine, m):
    """The same in the numbers of the character, before and after."""
    first, moved, out = mine.get('first'), facts.moved(m['seen']), []; gain = (m['skills'] or {}).get(first, m['damage'])
    if mine.get('damage') and first and abs(gain) >= 1: out.append(f"{first} {mine['damage']:,.0f} to {mine['damage'] * (1 + gain / 100):,.0f} damage a second")
    for k, word in (('physical', 'biggest physical hit survived'), ('es', 'Energy Shield'), ('life', 'Life')):
        if k in moved and round(moved[k][0]) != round(moved[k][1]): out.append(f'{word} {moved[k][0]:,.0f} to {moved[k][1]:,.0f}')
    return out


def per_divine(total, cost): divine = prices.load()['divine']; return total / max(cost / divine, SMALL_CHANGE)


def best_of(rows):
    """One step for each place, the best for its price first. A dearer one for the same place stays when it brings clearly more."""
    rows, by = [r for r in rows if r['total'] >= LEAST], {}
    for r in sorted(rows, key=lambda r: -per_divine(r['total'], r['cost'])): by.setdefault(r['place'], []).append(r)
    out = []
    for xs in by.values():
        more = max(xs, key=lambda r: r['total'])
        if more is not xs[0] and more['total'] >= xs[0]['total'] + CLEAR / 2: xs[0]['or'] = more
        out.append(xs[0])
    return sorted(out, key=lambda r: -per_divine(r['total'], r['cost']))


def look(most=None):
    """dict(steps, most, tried): the steps, and how much money there was."""
    imports.save(); h = card.Hero(); c, cls, act, ahead = h.c, h.cls, h.act, h.ahead
    if not prices.load()['divine']: raise SystemExit(f'There are no prices for {prices.league()}, so nobody can tell what anything costs.')
    most = hunt.read_spec({k: v for k, v in dict(slot='ring', max=most).items() if v}, c, act)['max']
    adapt.refresh(); worth.measure(h.source, act, ahead); before = totals.numbers(c, cls, ahead); mine = engine.fresh(h.source, act)
    items = [*runes(c, cls, ahead, before, most), *anoints(h.source, c, ahead, most)]; rows = []
    for (place, what, cost, _), m in zip(items, engine.try_on(h.source, ahead, [x[3] for x in items], True)):
        if not m or hunt.loss(dict(tried={k: m[k] for k in engine.TRIED})) > 0: continue  # no step that takes away what somebody would miss
        rows.append(dict(place=place, what=what, cost=cost, total=worth.total(m['damage'], m['survival']), facts=facts.told((m['damage'],), m['seen'])[:4] + facts.heavy(m['seen']), numbers=numbers(mine, m), warn=[], kind=place.split()[0]))
    rows += [dict(place=place, what=what, cost=cost, total=worth.total(g['damage'], g['survival']), facts=told, numbers=[], warn=[], kind='gem') for place, what, cost, g, told in gems(h, most)]
    return dict(steps=best_of(rows), most=most, tried=len(items))


def money(n): divine = prices.load()['divine']; return f'{n / divine:.1f} Divine' if n >= divine else f'{n:.0f} Exalted' if n >= 1 else 'less than 1 Exalted'


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py spend', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--max'); a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    try: f = look(a.max)
    except (hunt.Stop, engine.Trouble) as e: raise SystemExit(str(e))
    print(f"With up to {money(f['most'])}, best for the price first. Each is measured by itself against what is worn now, so two together may bring a bit less.")
    left = f['most']
    for n, r in enumerate(f['steps'][:8], 1):
        fits = r['cost'] <= left; left -= r['cost'] if fits else 0
        print(f"\n{n}. {r['what']}: {money(r['cost'])}{'' if fits else ' (no longer in the budget after the ones above)'}\n   {', '.join(r['facts']) or 'only the sum gets better'}" + (f"\n   in numbers: {', '.join(r['numbers'])}" if r['numbers'] else '') + (f"\n   watch out: {', '.join(r['warn'])}" if r['warn'] else '')
              + (f"\n   or for more: {r['or']['what']}, {money(r['or']['cost'])}: {', '.join(r['or']['facts'])}" if r.get('or') else ''))
    if not f['steps']: print('\nNothing that money buys here brings anything anybody would feel. Keep it.')
    print(f"\nSay the first one, with its price and what it changes, and the second in half a sentence. New gear is not in this list: {core.CMD} hunt gloves. A new piece takes the runes of its slot along, so gear before runes there. Only the player clicks and buys.")


if __name__ == '__main__': main()
