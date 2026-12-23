#!/usr/bin/env python3
"""Which notables near the tree are worth their points? Path of Building's engine measures every one of them.

  coach.py tree                       every notable up to 6 points away, best first (in the acts 5)
  coach.py tree --points 8            further away, takes longer
  coach.py tree --skill "Spark"       measured with another skill than the first one

Each one is measured on its own, with the small points on the way, against the tree of today, in a fight as [fight] in player/build.toml
describes it. The best ones are measured with the other main skills too. What the engine cannot turn into damage or survival stands apart:
zero does not mean worthless. It only prints. The road on the page stays what the player decided.
"""
import argparse, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, core, draft, engine, imports, now, reference, worth  # noqa: E402

TOP = 8     # lines in each list
SKILLS = 3  # how many of the main skills the best ones are measured with
ONLY = re.compile(r'\b((?:if|while|when|during|against)\b.*)', re.I)  # counted, but is it true for this player?
OFF = re.compile(r'\b(if|while|when|during|against|per \w+ Charge|Empowered|Recently)\b', re.I)  # what the engine may have switched off
# Mechanics of the game, each with the words that belong to it. One that no gem, weapon or item of the character mentions is foreign to the build.
MECHANICS = [re.compile(x, re.I) for x in (r'\bTraps?\b', 'Hazard', r'\bShades?\b', 'Impale', 'Poison', r'\bBows?\b', 'Projectile|Arrow', 'Minion|Undead|Skelet|Zombie|Spectre', 'Companion', 'Totem', r'\bSeals?\b', 'Shock', 'Electrocut', 'Chill', 'Freez|Frozen', 'Ignit|Burn|Flammab',
             'Darkness', 'Ambush', 'Stealth', r'\bSpells?\b', r'\bCurs', 'Meta Skill', 'Infusion', 'Remnant', 'Warcr', r'(?<!Energy )Shields?\b(?! Recharge)', r'\bBlock', r'\bParr', 'Spear', r'\bMaces?\b', r'\bAxes?\b', r'\bSwords?\b', 'Flail', 'Dagger', 'Crossbow|Bolt|Ammunition', 'Grenade',
             'Quarterstaff|Quarterstaves', r'\bWands?\b', 'Sceptre', 'Talisman', 'Unarmed', 'Offering', 'Herald', 'Banner', r'\bPlants?\b|Thorns|Vine', 'Shapeshift|Werewolf|Wyvern|Bear', 'Bleed', 'Armour Break|Break Armour', 'Withered|Wither', 'Melee', r'\bMarks?\b', 'Frenzy Charge', 'Power Charge', 'Endurance Charge',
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
    """{id: (damage, survival)} in percent, {id: [whether the engine reads each line]}, {what went wrong}."""
    tests = [[str(i), 'nodes', '', ' '.join(map(str, road))] for i, (_, road) in found.items()] + [[f'r{i}', 'reads', str(i), ''] for i in found]
    r = engine.measure(source, act, tests, skills=[skill] if skill else None, ahead=ahead)
    return {i: tuple(engine.percent(r['gains'][str(i)][:2])) for i in found if str(i) in r['gains']}, {i: r['gains'].get(f'r{i}', []) for i in found}, r['trouble'], r.get('first')


def suggest(source, act, ahead, most=5):
    """Two passives for somebody who has no target yet: the ones that give the most damage and survival for their points. [{target, why}]"""
    c = character.load(source); cls = character.class_of(c)
    found = {i: v for i, v in reference.near(character.allocated(c), cls, most).items() if not reference.nodes()[i]['ascendancy_id'] and not reference.nodes()[i]['keystone']}  # a keystone changes how a build works: that is a talk, not a suggestion
    if not found: return []
    gains = scan(source, act, ahead, next(iter(core.profile()['build']['main_skills']), None), found)[0]; weight = core.profile()['fight']['damage_weight']
    order, out = sorted((i for i in gains if weight * gains[i][0] + gains[i][1] >= 1), key=lambda i: -(weight * gains[i][0] + gains[i][1]) / len(found[i][1])), []
    for i in order:
        if len(out) < 2 and not any(set(found[i][1]) & set(found[j][1]) for j in out): out.append(i)
    return [dict(target=found[i][0], why='The most for its points right now') for i in out]


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py tree', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--points', type=int); ap.add_argument('--skill'); ap.add_argument('--all', action='store_true', help='also lines about mechanics the build does not use'); a = ap.parse_args(argv)
    began, source, plan = time.time(), imports.newest(), now.load_plan()[0]
    if not source: raise SystemExit(core.NOT_READY)
    c = character.load(source); cls = character.class_of(c); act, ahead = now.where(c, plan); alloc = character.allocated(c)
    most = a.points or (6 if act >= core.ENDGAME else 5)
    order = [s for s in core.profile()['build']['main_skills'] if s not in now.muted(plan)]
    found = {i: v for i, v in reference.near(alloc, cls, most).items() if not reference.nodes()[i]['ascendancy_id']}
    if not found: raise SystemExit(f'No notable within {most} points.')
    try: gains, reads, trouble, first = scan(source, act, ahead, a.skill or next(iter(order), None), found)
    except engine.Trouble as e: raise SystemExit(f'Path of Building could not measure anything: {e}')
    first = first or a.skill or 'the first skill'

    # What the engine leaves out but the player feels (slows, Mana, Movement Speed...): the weights the hunt uses, for the whole way there
    feels = {i: round(sum(worth.general(x) or 0 for p in road for x in lines(p, cls) if not worth.ignored(x)), 1) for i, (_, road) in found.items()}
    goal = [str(r.get('target')).lower() for r in plan.get('next_passives') or [] if isinstance(r, dict)]
    each = lambda i, n: gains[i][n] / len(found[i][1])
    lists = [('MOST DAMAGE PER POINT', sorted((i for i in gains if gains[i][0] >= 1), key=lambda i: -each(i, 0))[:TOP]),
             ('MOST SURVIVAL PER POINT', sorted((i for i in gains if gains[i][1] >= 1), key=lambda i: -each(i, 1))[:TOP]),
             ('THE ROAD OF TODAY, each on its own', sorted((i for i in gains if found[i][0].lower() in goal), key=lambda i: goal.index(found[i][0].lower())))]
    shown = {i: found[i] for _, l in lists for i in l}; others = {}
    for s in [s for s in order if s != first][:SKILLS - 1] if shown else []:
        got = scan(source, act, ahead, s, shown)[0]
        if any(g[0] for g in got.values()): others[s] = got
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
            print(f'- {many(i)}: {damage}, {gains[i][1]:+.1f}% survival' + (f', about {feels[i]:+.1f}% the engine leaves out' if abs(feels[i]) >= 0.5 else '') + (f'. {at[0].upper()}{at[1:]}' if at else ''))
            only = [m[1] for x in lines(i, cls) for m in [ONLY.search(x)] if m]
            asks, knows = [x for x in only if not settled.search(x)], [x for x in only if settled.search(x)]
            if asks: print(f"    counted as true: {'; '.join(asks)}. Does that hold?")
            if knows: print(f"    counted as in a fight: {'; '.join(knows)}")
        if not l: print('- none')
    flat = {i for i in found if i not in gains or max(map(abs, gains[i])) < 0.1}
    fits = lambda x: a.all or not strange(x)
    print(f'\nWHAT THE NUMBERS MISS. The engine measures nothing on {len(flat)} of them, which is not the same as worthless.')
    worthy = sorted((i for i in flat if feels[i] >= 1), key=lambda i: -feels[i] / len(found[i][1]))
    if worthy: print('Worth something by the weights the hunts use:')
    for i in worthy: print(f"- {many(i)}: about {feels[i]:+.1f}% ({'; '.join(lines(i, cls))})")
    off = {i: x for i in found if i not in shown and i not in worthy for x in [[x for x, ok in zip(lines(i, cls), reads[i]) if ok and OFF.search(x) and not settled.search(x) and fits(x)]] if x}
    if off: print('The engine may have the condition switched off, so it can be worth more than it measured:')
    for i, x in off.items(): print(f"- {many(i)}: {'; '.join(x)}" + (f' (measured {gains[i][0]:+.1f}% damage, {gains[i][1]:+.1f}% survival)' if i in gains else ''))
    odd = {i: x for i in found for x in [[x for x, ok in zip(lines(i, cls), reads[i]) if not ok and fits(x)]] if x}
    if odd: print('The engine cannot read these lines at all:')
    for i, x in odd.items(): print(f"- {many(i)}: {'; '.join(x)}")
    if not a.all: print('Lines about mechanics the build does not use are left out, --all shows them.')
    for k, v in trouble.items(): print(f'TROUBLE {found[int(k)][0] if k.isdigit() and int(k) in found else k}: {v[:160]}')


if __name__ == '__main__': main()
