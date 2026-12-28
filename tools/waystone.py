#!/usr/bin/env python3
"""Is this waystone safe for this character? Type the lines as they are printed on the item.

  coach.py waystone "Monster Damage Penetrates 12% Elemental Resistances" "-8% maximum Player Resistances" --mods 5 --revives 1

Works out how much harder each kind of hit lands with the character's real resistances in maps, says RUN, CAREFUL or CHANGE IT, and puts a
card on the page. It trusts only what is printed on the item: every list of waystone modifiers there is comes from before 1.0.
--mods is how many modifiers the item has (default: one per line). --revives is the number the game shows, when it is readable.
--no-card leaves the page alone, --clear takes the card off. Words under [waystones] in build.toml always count as bad.
"""
import argparse, math, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character, core, diary, engine, imports, now, totals  # noqa: E402

ELEMENTAL = ('Fire', 'Cold', 'Lightning')
KINDS = ELEMENTAL + ('Chaos',)
CAPPED = 25  # what a character at the 75% cap takes of a hit of 100: the yardstick for every danger here
CRIT, CRIT_BONUS = .05, .30  # monsters: how often, and how much more (Path of Building 1.0, monster constants)
# What a number cannot say: (line, what to do, how bad, who it is about). Who: a word from the build profile (style or defences), "hits" for
# everybody who hits themselves, "crit" for main skills that lean on critical hits, or nothing for everybody.
WATCH = [
    (r'less Recovery|no .*Regeneration|cannot (?:Leech|Regenerate|Recover)', 'Slow recovery: back off between packs', 2, None),
    (r'reduced Flask Charges', 'Fewer flask charges: save them for rares', 1, None),
    (r'increased Accuracy', 'They hit more often: Evasion does less', 1, 'evasion'),
    (r'reduced Extra Damage from Critical', 'Your critical hits do less here', 1, 'hits'),
    (r'Physical Damage Reduction', 'They shrug off physical hits: slower kills', 1, 'physical'),
    (r'less Cooldown Recovery', 'Skills with a cooldown come back slower', 1, None),
    (r'increased (?:Monster )?(?:Attack|Movement|Cast)|increased Attack, Cast', 'Fast monsters: dodge earlier', 1, None),
    (r'less Accuracy', 'You miss more often', 1, 'attack'),
    (r'Players are Cursed with .*Elemental Weakness', 'The whole map curses you: lower resistances, not counted here', 3, None),
    (r'Players are Cursed with .*Temporal Chains', 'The whole map curses you: you are slower', 3, None),
    (r'Players are Cursed with .*(?:Vulnerability|Enfeeble|Despair|Punishment)', 'The whole map curses you', 2, None),
    (r'^(?!Players are Cursed).*Elemental Weakness', 'The curse lowers your resistances: leave its area', 2, None),
    (r'^(?!Players are Cursed).*(?:Vulnerability|Enfeeble|Despair)', 'You get cursed: leave its area', 1, None),
    (r'^(?!Players are Cursed).*Temporal Chains', 'The curse slows you: leave its area first', 2, None),
    (r'(?:Burning|Ignited|Chilled|Shocked|Caustic|Desecrated|Profane|Poisonous)[\w ]* Ground', 'Bad ground: do not fight on it', 1, None),
    (r'additional Projectile', 'More projectiles: come in from the side', 1, None),
    (r'(?:less|reduced) .*(?:Evasion)', 'Your Evasion is lower here', 2, 'evasion'),
    (r'(?:less|reduced) .*(?:Energy Shield)', 'Your Energy Shield is lower here', 2, 'energy shield'),
    (r'(?:less|reduced) .*Armour|Armour Break|Break .*Armour|Overwhelm', 'Your Armour does less here', 2, 'armour'),
    (r'reduced .*Block|cannot Block', 'You block less here', 2, 'block'),
    (r'(?:Poison|Bleed|Wither)', 'Damage over time or Wither: get out after a hit', 1, None),
    (r'(?:Ignite|Freeze|Shock|Chill|Electrocute)(?! .*Ground)', 'More ailments: keep a charm ready', 1, None),
    (r'increased (?:Monster )?Area of Effect', 'Bigger slams: dodge further', 1, None),
    (r'Stun Build', 'They stun you more easily', 1, None),
    (r'Stun Threshold|Monsters cannot be Stunned', 'They are harder to stun', 1, 'melee'),
]
KILLS = {  # what killed them again and again (coach.py diary): these lines weigh more then
    'frozen': r'Freeze|Chill|Temporal Chains', 'hit': r'as Extra|Critical|increased (?:Monster )?Damage|Area of Effect',
    'swarm': r'increased (?:Monster )?(?:Attack|Movement|Cast)|additional .*Pack|increased .*(?:Pack Size|Magic Monsters|Rare Monsters)|more .*Monsters', 'ground': r'Ground'}
CHAOS_HURTS = 'energy shield'  # Chaos empties Energy Shield twice as fast


def watching():
    """The lines that matter to this build, and the player's own."""
    b = core.profile()['build']; mine = {*b['style'], *b['defences'], *b['damage']}
    if {'melee', 'ranged'} & mine: mine |= {'attack', 'hits'}
    if 'spell' in mine: mine.add('hits')
    if {'Shield', 'Tower Shield', 'Targe', 'Crest Shield', 'Buckler'} & set(b['offhand']): mine.add('block')
    own = [(re.escape(w), f'{w}: your profile says this build cannot stand it', 5) for w in core.profile()['waystones']['watch']]
    own += [(KILLS[k], f"{diary.CAUSES[k]}: that killed you {n} times lately, and this brings more of it", 2) for k, n in diary.habits().items()]
    return own + [(rx, words, bad) for rx, words, bad, who in WATCH if who is None or who in mine]


def read(lines, act_maps, es_double=1.25):
    """(how much harder each kind of hit lands than in a plain map, how dangerous each is, things to watch, their weight, lines nobody understood)"""
    top, pen, more, extra, from_physical, less, crit = 0, dict.fromkeys(KINDS, 0), 0, *(dict.fromkeys(KINDS + ('Physical',), 0) for _ in range(3)), [0, 0]
    watch, odd = [], []
    for line in lines:
        known, n = False, [float(x) for x in re.findall(r'\d+(?:\.\d+)?', line)] or [0]
        which = [k for k in KINDS if re.search(k, line, re.I)] or list(ELEMENTAL)
        if re.search(r'maximum .*Resistance', line, re.I): top, known = top + n[0], True
        elif re.search(r'Penetrat', line, re.I):
            for k in which: pen[k] += n[0]
            known = True
        elif re.search(r'as Extra', line, re.I):
            gains = line[re.search(r'as Extra', line, re.I).end():]  # "Physical Damage as Extra Fire" gains Fire, "as Extra Physical" gains Physical
            for k in [k for k in KINDS + ('Physical',) if re.search(k, gains, re.I)] or ELEMENTAL:
                (from_physical if re.search('Physical Damage as Extra', line, re.I) else extra)[k] += n[0]
            known = True
        elif re.search(r'-\d+%? to .*Resistance|reduced .*Player.*Resistance', line, re.I):
            for k in which: less[k] += n[0]
            known = True
        elif re.search(r'increased (?:Monster )?Damage', line, re.I): more, known = more + n[0], True
        elif re.search(r'Critical Hit Chance', line, re.I): crit[0], known = crit[0] + n[0], True
        if re.search(r'Critical Damage Bonus', line, re.I): crit[1], known = crit[1] + n[-1], True
        for pattern, words, weight in watching():
            if re.search(pattern, line, re.I): watch.append((weight, words)); known = True
        known = known or any(re.search(rx, line, re.I) for rx, *_ in WATCH)  # it is only about another kind of build
        # Good for the player, or harmless
        if re.search(r'Quantity|Rarity|Pack|Waystones|more .*Monsters|Experience|Gold|Monster (?:Elemental|Chaos|Fire|Cold|Lightning) Resistance|(?:more|increased) Monster Life', line, re.I): known = True
        if not known: odd.append(line)
    res = {r['element']: r for r in act_maps}
    hit = (1 + more / 100) * (1 + min(CRIT * (1 + crit[0] / 100), 1) * (CRIT_BONUS + crit[1] / 100)) / (1 + CRIT * CRIT_BONUS)

    def lands(real):
        """What a hit of 100 does with these resistances: (in a plain map, in this one). Chaos empties Energy Shield twice as fast."""
        now_r = {k: min(real[k], res[k]['cap']) for k in KINDS}
        then_r = {k: min(real[k] - less[k], res[k]['cap'] - top) - pen[k] for k in KINDS}
        takes = lambda k, r: 100 if k == 'Physical' else 0 if res[k]['immune'] else (100 - r[k]) * (es_double if k == 'Chaos' else 1)
        added = lambda e: sum(e[k] * takes(k, then_r) / 100 for k in e)  # what the hit brings along as another kind
        here = {k: hit * (takes(k, then_r) + added(extra)) for k in KINDS}
        here['Physical'] = hit * (100 + added(extra) + added(from_physical))
        return {k: takes(k, now_r) for k in here}, here

    def risk(real):
        plain, here = lands(real)
        return {k: 5 * (here[k] - plain[k]) / (CAPPED if k in ELEMENTAL else 100) + ((2 * max(plain[k] / CAPPED - 1, 0) * min((here[k] - plain[k]) / max(plain[k], 1) * 4, 1) if here[k] > plain[k] else 0) if k in ELEMENTAL else 0) for k in here}

    mine = {k: res[k]['real'] for k in KINDS}
    plain, here = lands(mine)
    harder = {k: here[k] / plain[k] - 1 if plain[k] else 0 for k in here}
    # A gap in the character's own resistance never makes a map look safer than it is for a capped one.
    own, best = risk(mine), risk({k: max(v, res[k]['cap']) if k in ELEMENTAL else v for k, v in mine.items()})
    danger = {k: max(own[k], best[k]) for k in own}
    if crit[0] or crit[1]: watch.append((1, 'Big critical hits: never stand still in a pack'))
    return harder, danger, [w for _, w in sorted(set(watch), key=lambda x: -x[0])], sum({w: n for n, w in watch}.values()), odd


def main(argv=None):
    core.utf8(); words = sys.argv[1:] if argv is None else list(argv)
    ap = argparse.ArgumentParser(prog='coach.py waystone', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('lines', nargs='*'); ap.add_argument('--mods', type=int); ap.add_argument('--revives', type=int)
    ap.add_argument('--no-card', action='store_true'); ap.add_argument('--clear', action='store_true')
    # Lines may start with a minus, which argparse would take for an option.
    own = ('--mods', '--revives', '--no-card', '--clear', '-h', '--help')
    a = ap.parse_args([x if x.split('=')[0] in own or not x.startswith('-') else ' ' + x for x in words])
    if a.clear:
        if os.path.exists(now.MAPCARD): os.remove(now.MAPCARD)
        return print('The map card is off the page.')
    if not a.lines: raise SystemExit(f'Type every line of the waystone in quotes. {core.CMD} waystone --help shows an example.')
    lines, source = [x.strip() for x in a.lines], imports.newest()
    if not source: raise SystemExit(core.not_ready())
    c = character.load(source); act, _ = now.where(c)
    maps = totals.numbers(c, character.class_of(c), core.ENDGAME)['resistances']
    pool = engine.fresh(source, act) or engine.read()
    harder, danger, watch, trouble, odd = read(lines, maps, (pool['life'] + pool['es']) / (pool['life'] + pool['es'] / 2) if pool.get('life') else 1)
    mods = a.mods if a.mods is not None else len(lines)
    lives = a.revives if a.revives is not None else max(0, 5 - max(mods - 1, 0))
    k = max(danger, key=danger.get)
    points = danger[k] + trouble + (2 if lives == 0 else 1 if lives == 1 else 0)
    verdict = 'RUN' if points < 3 else 'CAREFUL' if points < 7 else 'CHANGE IT'
    worst = sorted((k for k, v in harder.items() if v >= .05), key=lambda k: -danger[k])[:3]  # the three that hurt this character most, the biggest number first
    names = ', '.join(f'{k} +{math.floor(100 * harder[k] + .5)}%' for k in sorted(worst, key=lambda k: -harder[k]))
    card = [f"{lives} revive{'s' if lives != 1 else ''}" + (': one mistake ends the map' if lives == 0 else '')]
    if names: card.append('Hits harder: ' + names)
    gap = max((r for r in maps if r['element'] in ELEMENTAL), key=lambda r: r['short'])
    if gap['short'] >= 10: card.append(f"Your {gap['element']} is only {gap['shown']}%: respect it in any map")
    card += watch[:4]
    print(f"{verdict}\n" + '\n'.join(f'  - {x}' for x in card))
    print('  Resistances in maps: ' + ', '.join(totals.said(r, 'shown') for r in maps))
    if a.revives is None: print(f'  Revives are worked out from {mods} modifiers (a wiki page from before 1.0). The number on the item wins: --revives N')
    if odd: print('NOT UNDERSTOOD, so not counted. Judge these yourself, and lower the verdict when one is bad for this build:\n' + '\n'.join(f'  - {x}' for x in odd))
    if not a.no_card:
        title = {'RUN': 'This map: run it', 'CAREFUL': 'This map: play it careful', 'CHANGE IT': 'This map: change it first'}[verdict]
        core.write_json(now.MAPCARD, {'id': f'map:{time.time():.0f}', 'at': time.time(), 'title': title, 'lines': card})
        print('This is on the page now. It leaves by itself after 25 minutes.')
    print(f'Tell {core.name()} the verdict first, then the one thing to respect in this map. Under 40 words.')


if __name__ == '__main__': main()
