#!/usr/bin/env python3
"""Which notables near the tree are worth their points? Path of Building's engine measures every one of them.

  coach.py tree                       every notable up to 6 points away, best first (in the acts 5)
  coach.py tree --points 8            further away, takes longer
  coach.py tree --skill "Spark"       measured with another skill than the first one
  coach.py tree --lines "Notable"     every stat line on the way there by itself: what it does for this character, or that it does nothing

Run --lines before you suggest a passive or plan one. Say first what does nothing and what is wasted, then what it does, in the facts it
prints. "Evasion from Equipped Body Armour" is about the chest piece, "Armour" is a stat: explain what can be misread.

Each one is measured on its own, with the small points on the way, against the tree of today, in a fight as [fight] in build.toml
describes it. The best ones are measured with the other main skills too. What the engine cannot turn into damage or survival stands apart:
zero does not mean worthless. It only prints. The road on the page stays what the player decided.
"""
import argparse, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, core, draft, engine, facts, imports, now, reference, worth  # noqa: E402

TOP = 8     # lines in each list
SKILLS = 3  # how many of the main skills the best ones are measured with
ONLY = re.compile(r'\b((?:if|while|when|during|against)\b.*)', re.I)  # counted, but is it true for this player?
OFF = re.compile(r'\b(if|while|when|during|against|per \w+ Charge|Empowered|Recently)\b', re.I)  # what the engine may have switched off
# Mechanics of the game, each with the words that belong to it. One that no gem, weapon or item of the character mentions is foreign to the build.
MECHANICS = [re.compile(x, re.I) for x in (r'\bTraps?\b', 'Hazard', r'\bShades?\b', 'Impale', 'Poison', r'\bBows?\b', 'Projectile|Arrow', 'Minion|Undead|Skelet|Zombie|Spectre', 'Companion', 'Totem', r'\bSeals?\b', 'Shock', 'Electrocut', 'Chill', 'Freez|Frozen', 'Ignit|Burn|Flammab',
             'Darkness', 'Ambush', 'Stealth', r'\bSpells?\b', r'\bCurs', 'Meta Skill', 'Infusion', 'Remnant', 'Warcr', r'(?<!Energy )Shields?\b(?! Recharge)', r'\bBlock', r'\bParr', 'Spear', r'\bMaces?\b', r'\bAxes?\b', r'\bSwords?\b', 'Flail', 'Dagger', 'Crossbow|Bolt|Ammunition', 'Grenade',
             'Quarterstaff|Quarterstaves', r'\bWands?\b', 'Sceptre', 'Talisman', 'Unarmed', 'Offering', 'Herald', 'Banner', r'\bPlants?\b|Vine|Overgrow', 'Thorns', 'Shapeshift|Werewolf|Wyvern|Bear', 'Bleed', 'Armour Break|Break Armour', 'Withered|Wither', 'Melee', r'\bMarks?\b', 'Frenzy Charge', 'Power Charge', 'Endurance Charge',
             r'Fire Damage|Fire Skills', r'Cold Damage|Cold Skills', r'Lightning Damage|Lightning Skills', r'Chaos Damage|Chaos Skills', 'Daze', 'Stun(?! Threshold)')]


def lines(i, cls): return [x for s in reference.display(i, cls)[1] for x in character.clean(s).split('\n')]


def about(c):
    """Everything the character's gems, items and profile say, to see which mechanics the build touches."""
    b, text = core.profile()['build'], []
    for g in c.get('skills') or []:
        for name in [g.get('typeLine')] + [s.get('typeLine') for s in g.get('socketedItems') or []]:
            text += [name or ''] + [' '.join(str(x or '') for x in row) for row in reference.rows('SELECT gem_type, tags, weapon, description FROM gems WHERE name = ?', name)]
    for it in (c.get('equipment') or []) + (c.get('jewels') or []): text += [it.get('typeLine') or ''] + character.lines_of(it)
    return '\n'.join(text + b['weapon'] + b['offhand'] + b['style'] + [f'{d} damage' for d in b['damage']])


def foreign(text):
    """A test for lines about nothing this build does: every mechanic they name is foreign, or the profile says to ignore them."""
    mine = [m for m in MECHANICS if m.search(text)]
    def test(line):
        named = [m for m in MECHANICS if m.search(line)]
        return worth.ignored(line) or bool(named) and not any(m in mine for m in named)
    return test


def scan(source, act, ahead, skill, found):
    """{id: (damage, survival)} in percent, {id: [whether the engine reads each line]}, {what went wrong}, the skill, {id: what moved}, the facts of today."""
    tests = [[str(i), 'nodes', '', ' '.join(map(str, road))] for i, (_, road) in found.items()] + [[f'r{i}', 'reads', str(i), ''] for i in found]
    r = engine.measure(source, act, tests, skills=[skill] if skill else None, ahead=ahead)
    return {i: tuple(engine.percent(r['gains'][str(i)][:2])) for i in found if str(i) in r['gains']}, {i: r['gains'].get(f'r{i}', []) for i in found}, r['trouble'], r.get('first'), {i: r['seen'].get(str(i)) for i in found}, r['now']


def alone(source, act, ahead, skill, texts):
    """({line: gain}, {line: what moved}) of single stat lines."""
    r = engine.measure(source, act, [['line:' + x, 'stat', x] for x in texts], skills=[skill] if skill else None, ahead=ahead)
    return {k: engine.percent(v[:2]) for k, v in r['gains'].items()}, r['seen']


def on_the_way(way, cls): return [x for i in way for x in lines(i, cls)]


WORTH_IT = 1  # percent of damage or safety that a point has to bring, before anybody is told to take a passive


def suggest(source, act, ahead, most=5):
    """Two passives for somebody who has no target yet: the most damage for its points, and the most for how the character dies. [{target, why}]
    A way with a line on it that does nothing, or with a resistance over its cap, only comes when there is no other, and never when that is a
    third of it, nor one that brings next to nothing for its points: better one good suggestion than two. What the player turned down never comes."""
    c = character.load(source); cls = character.class_of(c); no = {x.lower() for x in core.profile()['build']['rejected']}
    found = {i: v for i, v in reference.near(character.allocated(c), cls, most).items() if not reference.nodes()[i]['ascendancy_id'] and not reference.nodes()[i]['keystone'] and v[0].lower() not in no}  # a keystone changes how a build works: that is a talk, not a suggestion
    if not found: return []
    skill = next(iter(core.profile()['build']['main_skills']), None); gains, _, _, _, seen, now_ = scan(source, act, ahead, skill, found); weak = facts.weakest(now_)
    points = lambda i: len(found[i][1])
    safer = lambda i: facts.hits(facts.moved(seen[i]))[weak] + (100 * facts.less_often(seen[i]) / max(seen[i]['land'][0], 1) if seen[i] else 0)
    rank = lambda f: sorted((i for i in gains if f(i) >= WORTH_IT * points(i)), key=lambda i: -f(i) / points(i))[:4]
    hurt, live = rank(lambda i: gains[i][0]), rank(safer)
    one, by = alone(source, act, ahead, skill, dict.fromkeys(x for i in {*hurt, *live} for x in on_the_way(found[i][1], cls)))
    def idle(i):
        """Which part of the lines on the way does nothing for the first skill."""
        way = on_the_way(found[i][1], cls); return sum(facts.judged(one.get('line:' + x), by.get('line:' + x))[0] in ('dead', 'side') for x in way) / max(len(way), 1)
    out = []
    for order, why in ((hurt, 'The most damage for its points'), (live, 'The most for staying alive')):
        free = [i for i in order if idle(i) < 1 / 3 and not any(set(found[i][1]) & set(found[j][1]) for j, _ in out)]
        if free: out.append((next((i for i in free if not idle(i) and not facts.wasted(seen[i])), free[0]), why))
    return [dict(target=found[i][0], why=why) for i, why in out]


def by_line(source, act, ahead, order, alloc, cls, names):
    """Every stat line on the way to these notables, by itself. A way is only worth its points when its lines do something for this character."""
    ids = {}
    for n in names:
        hits = [i for i in reference.find(n, cls) if (reference.nodes()[i]['notable'] or reference.nodes()[i]['keystone']) and not reference.nodes()[i]['ascendancy_id'] and not reference.nodes()[i]['mastery']]
        if not hits: continue
        owned = next((i for i in hits if i in alloc), None)
        if owned is not None: ids[n.lower()] = (owned, []); continue
        ways_ = [(reference.path(alloc, i, cls), i) for i in hits]
        best = min((p for p in ways_ if p[0]), key=lambda t: len(t[0]), default=(None, hits[0]))
        ids[n.lower()] = (best[1], best[0] or [])
    if wrong := [n for n in names if n.lower() not in ids]: raise SystemExit(f"There is no notable or keystone called {', '.join(wrong)} for a {cls}.")
    ways = {ids[n.lower()][0]: ids[n.lower()][1] for n in names}
    texts = list(dict.fromkeys(x for w in ways.values() for x in on_the_way(w, cls))); runs = {}
    tests = [[str(i), 'nodes', '', ' '.join(map(str, w))] for i, w in ways.items() if w] + [['line:' + x, 'stat', x] for x in texts]
    for s in order[:2] or [None]:
        r = engine.measure(source, act, tests, skills=[s] if s else None, ahead=ahead)
        if r.get('first') not in runs and (not runs or r['stats'].get('damage')): runs[r.get('first') or 'the first skill'] = r
    first = next(iter(runs.values())); gain = lambda r, k: engine.percent(r['gains'][k][:2]) if k in r['gains'] else None
    print(f"Each line by itself, for level {character.load(source)['level']}. Damage is {', then '.join(runs)}.")
    for i, w in ways.items():
        if not w: print(f'\n{reference.display(i, cls)[0]}: allocated already, or there is no way there.'); continue
        k, on = str(i), on_the_way(w, cls); more = [(s, gain(r, k)) for s, r in list(runs.items())[1:]]
        print(f"\n{reference.display(i, cls)[0].upper()}, {len(w)} point{'s' * (len(w) > 1)}: {', '.join(facts.told(gain(first, k), first['seen'].get(k), small=True)) or 'nothing that can be measured'}" + ''.join(f', {g[0]:+.1f}% damage of {s}' for s, g in more if g and g[0]))
        got = {x: next((r for r in runs.values() if facts.judged(gain(r, 'line:' + x), r['seen'].get('line:' + x))[0] == 'works'), first) for x in dict.fromkeys(on)}
        nothing = [x for x, r in got.items() if facts.judged(gain(r, 'line:' + x), r['seen'].get('line:' + x))[0] == 'dead']
        if nothing or facts.wasted(first['seen'].get(k)): print('  SAY THIS FIRST: ' + '. '.join(filter(None, [f"{sum(on.count(x) for x in nothing)} of {len(on)} lines do nothing" if nothing else '', f"wasted over the cap: {', '.join(facts.wasted(first['seen'].get(k)))}" if facts.wasted(first['seen'].get(k)) else ''])))
        for x, r in got.items(): print(f"  - {x}{f' ({on.count(x)} times)' if on.count(x) > 1 else ''}: {'yours to choose' if 'any Attribute' in x else facts.answer(gain(r, 'line:' + x), r['seen'].get('line:' + x)) + (facts.best(x) if facts.judged(gain(r, 'line:' + x), r['seen'].get('line:' + x))[0] == 'works' else '')}")


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py tree', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--points', type=int); ap.add_argument('--skill'); ap.add_argument('--lines', nargs='+', metavar='NOTABLE'); ap.add_argument('--all', action='store_true', help='also lines about mechanics the build does not use'); a = ap.parse_args(argv)
    began, source, plan = time.time(), imports.newest(), now.load_plan()[0]
    if not source: raise SystemExit(core.not_ready())
    c = character.load(source); cls = character.class_of(c); act, ahead = now.where(c, plan); alloc = character.allocated(c)
    most = a.points or (6 if act >= core.ENDGAME else 5)
    order = [s for s in core.profile()['build']['main_skills'] if s not in now.muted(plan)]
    if a.lines:
        try: return by_line(source, act, ahead, [a.skill] if a.skill else order, alloc, cls, a.lines)
        except engine.Trouble as e: raise SystemExit(f'Path of Building could not measure anything: {e}')
    found = {i: v for i, v in reference.near(alloc, cls, most).items() if not reference.nodes()[i]['ascendancy_id']}
    if not found: raise SystemExit(f'No notable within {most} points.')
    try: gains, reads, trouble, first, seen, today = scan(source, act, ahead, a.skill or next(iter(order), None), found)
    except engine.Trouble as e: raise SystemExit(f'Path of Building could not measure anything: {e}')
    first = first or a.skill or 'the first skill'

    # What the engine leaves out but the player feels (slows, Mana, Movement Speed...): the weights the hunt uses, for the whole way there
    feels = {i: round(sum(worth.general(x) or 0 for p in road for x in lines(p, cls) if not worth.ignored(x)), 1) for i, (_, road) in found.items()}
    goal = [str(r.get('target')).lower() for r in plan.get('next_passives') or [] if isinstance(r, dict)]
    each = lambda i, n: gains[i][n] / len(found[i][1])
    weak, less, bigger = facts.weakest(today), lambda i: facts.less_often(seen[i]), lambda i: facts.hits(facts.moved(seen[i]))[weak]
    lists = [('MOST DAMAGE PER POINT', sorted((i for i in gains if gains[i][0] >= 1), key=lambda i: -each(i, 0))[:TOP]),
             ('HIT LESS OFTEN, per point', sorted((i for i in gains if less(i) >= .5), key=lambda i: -less(i) / len(found[i][1]))[:TOP]),
             (f'SURVIVES A BIGGER {weak.upper()} HIT, the weakest side, per point', sorted((i for i in gains if bigger(i) >= 1), key=lambda i: -bigger(i) / len(found[i][1]))[:TOP]),
             ('THE ROAD OF TODAY, each on its own', sorted((i for i in gains if found[i][0].lower() in goal), key=lambda i: goal.index(found[i][0].lower())))]
    shown = {i: found[i] for _, l in lists for i in l}; others = {}
    for s in [s for s in order if s != first][:SKILLS - 1] if shown else []:
        got = scan(source, act, ahead, s, shown)[0]
        if any(g[0] for g in got.values()): others[s] = got
    one, by = alone(source, act, ahead, a.skill or next(iter(order), None), dict.fromkeys(x for _, w in shown.values() for x in on_the_way(w, cls))) if shown else ({}, {})
    settled = re.compile('|'.join(draft.SWITCHES[s] for s in core.profile()['fight']['switches'] if s in draft.SWITCHES) or r'(?!)', re.I)
    strange = foreign(about(c))

    print(f"{len(found)} notables within {most} points of level {c['level']}, measured in a fight ({time.time() - began:.0f} s). Damage is {first}" + (f", then {' and '.join(others)}" if others else '') + '.')
    many = lambda i: f"{found[i][0]}, {len(found[i][1])} point{'s' * (len(found[i][1]) > 1)}"
    for title, l in lists:
        print(f'\n{title}')
        for i in l:
            each_skill = [gains[i][0]] + [got[i][0] if i in got else None for got in others.values()]
            damage = ' / '.join('?' if x is None else f'{x:+.1f}%' for x in each_skill) + ' damage' if any(each_skill) else 'no damage'
            at = now.route(set(alloc), dict(target=found[i][0]), cls)['where']
            print(f'- {many(i)}: {damage}' + ''.join(f', {x}' for x in facts.told(None, seen[i])) + (f', about {feels[i]:+.1f}% the engine leaves out' if abs(feels[i]) >= 0.5 else '') + (f'. {at[0].upper()}{at[1:]}' if at else ''))
            dead, side = facts.dead(on_the_way(found[i][1], cls), one, by)
            if dead: print(f"    DOES NOTHING for this character: {'; '.join(dead)}")
            if side: print(f"    only for a side skill: {'; '.join(side)}")
            for x in on_the_way(found[i][1], cls):
                if facts.best(x) and facts.judged(one.get('line:' + x), by.get('line:' + x))[0] == 'works': print(f'    {x}{facts.best(x)}')
            if facts.wasted(seen[i]): print(f"    wasted over the cap: {', '.join(facts.wasted(seen[i]))}")
            only = [m[1] for x in lines(i, cls) for m in [ONLY.search(x)] if m]
            asks, knows = [x for x in only if not settled.search(x)], [x for x in only if settled.search(x)]
            if asks: print(f"    counted as true: {'; '.join(asks)}. Does that hold?")
            if knows: print(f"    counted as in a fight: {'; '.join(knows)}")
        if not l: print('- none')
    flat = {i for i in found if i not in gains or max(map(abs, gains[i])) < 0.1 and not facts.told(None, seen[i])}
    fits = lambda x: a.all or not strange(x)
    print(f'\nWHAT THE NUMBERS MISS. The engine measures nothing on {len(flat)} of them, which is not the same as worthless.')
    worthy = sorted((i for i in flat if feels[i] >= 1), key=lambda i: -feels[i] / len(found[i][1]))
    if worthy: print('Worth something by the weights the hunts use:')
    for i in worthy: print(f"- {many(i)}: about {feels[i]:+.1f}% ({'; '.join(lines(i, cls))})")
    off = {i: x for i in found if i not in shown and i not in worthy for x in [[x for x, ok in zip(lines(i, cls), reads[i]) if ok and OFF.search(x) and not settled.search(x) and fits(x)]] if x}
    if off: print('The engine may have the condition switched off, so it can be worth more than it measured:')
    for i, x in off.items(): print(f"- {many(i)}: {'; '.join(x)}" + (f" (measured {', '.join(facts.told(gains[i], seen[i])) or 'nothing'})" if i in gains else ''))
    odd = {i: x for i in found for x in [[x for x, ok in zip(lines(i, cls), reads[i]) if not ok and fits(x)]] if x}
    if odd: print('The engine cannot read these lines at all:')
    for i, x in odd.items(): print(f"- {many(i)}: {'; '.join(x)}")
    if not a.all: print('Lines about mechanics the build does not use are left out, --all shows them.')
    for k, v in trouble.items(): print(f'TROUBLE {found[int(k)][0] if k.isdigit() and int(k) in found else k}: {v[:160]}')


if __name__ == '__main__': main()
