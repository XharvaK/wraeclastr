"""What a change really does, in words the player can check: "evade 30% to 35%", "Cold 62% to 75% (4% wasted)".

One number for "survival" hides that: +10% can be five attacks in a hundred that miss, while no hit survived gets any bigger. So everything
Path of Building works out is looked at by itself, and told from and to. The blended number stays inside, to sort gear and gems with.

A single stat line gets one of three answers. It works. It does nothing for this character: Path of Building reads it, nothing it could
change moves, for no skill, and no condition is left open. Or nobody can tell from here, and that is never the same as worthless.
"""
import re

import core

# what the coach calls it: the name in Path of Building. The first ones are told, the rest shows that a line does anything at all
FACTS = {'evade': 'MeleeEvadeChance', 'block': 'EffectiveAverageBlockChance', 'deflect': 'DeflectChance',
         'physical': 'PhysicalMaximumHitTaken', 'fire': 'FireMaximumHitTaken', 'cold': 'ColdMaximumHitTaken', 'lightning': 'LightningMaximumHitTaken', 'chaos': 'ChaosMaximumHitTaken',
         'fire_res': 'FireResist', 'cold_res': 'ColdResist', 'lightning_res': 'LightningResist', 'chaos_res': 'ChaosResist',
         'fire_over': 'FireResistOverCap', 'cold_over': 'ColdResistOverCap', 'lightning_over': 'LightningResistOverCap', 'chaos_over': 'ChaosResistOverCap',
         'life': 'Life', 'es': 'EnergyShield', 'ward': 'Ward', 'mana': 'Mana', 'armour': 'Armour', 'evasion': 'Evasion', 'spirit': 'Spirit', 'str': 'Str', 'dex': 'Dex', 'int': 'Int',
         'life_regen': 'LifeRegenRecovery', 'mana_regen': 'ManaRegenRecovery', 'recharge': 'EnergyShieldRecharge', 'delay': 'EnergyShieldRechargeDelay', 'life_leech': 'LifeLeechRateTotal', 'mana_leech': 'ManaLeechRateTotal',
         'life_recoup': 'LifeRecoupRecoveryAvg', 'mana_recoup': 'ManaRecoupRecoveryAvg', 'speed': 'EffectiveMovementSpeedMod', 'area': 'AreaOfEffectMod', 'duration': 'DurationMod', 'stun': 'StunThreshold', 'ailment': 'AilmentThreshold',
         'uses': 'Speed', 'crit': 'CritChance', 'cost': 'ManaCost', 'projectiles': 'ProjectileCount', 'stuns': 'EnemyStunDuration', 'cooldown': 'Cooldown', 'reload': 'ReloadTime',
         'minion_life': 'Minion.Life', 'minion_es': 'Minion.EnergyShield', 'minion_armour': 'Minion.Armour', 'minion_evasion': 'Minion.Evasion', 'minion_fire': 'Minion.FireResist', 'minion_cold': 'Minion.ColdResist',
         'minion_lightning': 'Minion.LightningResist', 'minion_chaos': 'Minion.ChaosResist', 'minion_uses': 'Minion.Speed', 'minion_crit': 'Minion.CritChance', 'minion_area': 'Minion.AreaOfEffectMod', 'minion_speed': 'Minion.MovementSpeedMod',
         'minions': 'ActiveMinionLimit'}
HITS = ('physical', 'fire', 'cold', 'lightning', 'chaos')
ELEMENTS = ('fire', 'cold', 'lightning', 'chaos')
CHANCES = dict(evade='evade', block='block', deflect='deflect')
# The smaller things, told only where somebody asks about one line or one passive: how to say them, and with how many digits
SMALL = dict(minions=('minions', 0), minion_life=('Life of a minion', 0), minion_es=('Energy Shield of a minion', 0), minion_armour=('Armour of a minion', 0), minion_evasion=('Evasion of a minion', 0),
             minion_fire=("% Fire Resistance of a minion", 0), minion_cold=("% Cold Resistance of a minion", 0), minion_lightning=("% Lightning Resistance of a minion", 0), minion_chaos=("% Chaos Resistance of a minion", 0),
             minion_uses=('attacks or casts of a minion a second', 2), minion_crit=('Critical Hit Chance of a minion', 1),
             life=('Life', 0), es=('Energy Shield', 0), ward=('Runic Ward', 0), mana=('Mana', 0), armour=('Armour', 0), evasion=('Evasion', 0), spirit=('Spirit', 0), str=('Strength', 0), dex=('Dexterity', 0), int=('Intelligence', 0),
             life_regen=('Life back a second', 1), mana_regen=('Mana back a second', 1), recharge=('Energy Shield recharge a second', 0), delay=('seconds until Energy Shield recharges', 2), life_leech=('Life leeched a second', 0),
             mana_leech=('Mana leeched a second', 0), life_recoup=('Life recouped a second', 0), mana_recoup=('Mana recouped a second', 0), stun=('Stun Threshold', 0), ailment=('Ailment Threshold', 0), uses=('uses a second', 2),
             crit=('Critical Hit Chance', 1), cost=('Mana cost', 0), projectiles=('projectiles', 0), stuns=('seconds of Stun', 2), cooldown=('seconds of cooldown', 2), reload=('seconds to reload', 2))
PERCENT = dict(speed='Movement Speed', area='area', duration='duration', minion_area='area of a minion', minion_speed='Movement Speed of a minion')
MOST = 3  # of the smaller things, a line of Strength moves five of them
# What a line that does nothing may be about: things Path of Building has a number for. Another name it reads means "cannot tell"
COVERED = re.compile(r'^(?:Minion\.)?(Physical|Lightning|Cold|Fire|Chaos|Elemental|NonChaos)?(Damage|Min|Max|Penetration|DamageGain\w*|DamageAs\w*|DamageConvert\w*|DotMultiplier)$|^(Crit(Chance|Multiplier)|Speed|Accuracy|AilmentMagnitude|(Bleed|Ignite|Poison)(Chance|Magnitude|Duration|Faster))$'
                     r'|^Minion\.(Life|EnergyShield|Armour|Evasion|\w*Resist|MovementSpeed|AreaOfEffect)$'
                     r'|^(Life|EnergyShield|Mana|Ward|Armour|Evasion|ArmourAndEvasion|ArmourAndEnergyShield|EvasionAndEnergyShield|Defences|BlockChance|SpellBlockChance|\w*Resist|LifeRegen\w*|ManaRegen\w*|EnergyShieldRecharge\w*|StunThreshold|MovementSpeed|DeflectionRating|AreaOfEffect|ProjectileCount)$')
IMMUNE = 1e9  # the hit survived by somebody who is immune to that kind of damage, see engine.lua
RATIO = 3  # percent apart, from there on two kinds of hits are told one by one


def moved(seen):
    """{fact: (from, to)} of a test, only what changed."""
    return {k: tuple(v) for k, v in ((seen or {}).get('moved') or {}).items()}


def hits(m):
    """{kind: percent} of how much bigger the hit survived gets."""
    return {k: 100 * (m[k][1] / m[k][0] - 1) if k in m and m[k][0] else 0 for k in HITS}


def hit(n):
    """A hit survived, as people read it."""
    return 'immune' if n >= IMMUNE else f'{n:.0f}'


def assumed(rows):
    """What counts in a fight without a switch of the player, in one sentence: [{switch, by, often}] of the engine."""
    say = lambda x: 'you have Energy Shield' if x['switch'] == 'conditionHaveEnergyShield' else f"the enemy is Blinded ({x['by']}, once it has hit you)" if x.get('struck') else f"the enemy is {x['switch'].replace('conditionEnemy', '')} ({x['by']}, about {10 * round(10 * x['often'])}% of the time)"
    return f"Counted as true in a fight: {named([say(x) for x in rows])}." if rows else ''


def skills_of(seen):
    """(gone, new): the skills that an item takes along and brings, [(name, words, counted)]. Each was taken out once, and the numbers of the
    character looked at again. Nothing moved: then no number has what it does, and that has to be said."""
    def row(x):
        d, s = 100 * x['damage'], 100 * x['survival']; much = [f'{n:.0f}% {w}' for n, w in ((d, 'damage'), (s, 'survival')) if abs(n) >= .5]; does = ' '.join(x['does'].split())
        share = 'less than 1' if (x.get('own') or 0) < .01 else round(100 * x['own'])
        alone = f", used alone it deals {share}% of the damage of {x['than']}" if x.get('own') is not None and x.get('than') else ''
        return x['name'], f"{x['name']} ({'worth ' + ' and '.join(much) + ', counted' if much else 'NOT counted' + alone + (': ' + (does if len(does) < 130 else does[:127].rsplit(' ', 1)[0] + '...') if does else '')})", bool(much)
    seen = seen or {}; new, gone = [row(x) for x in seen.get('brought') or []], [row(x) for x in seen.get('gone') or []]
    return gone, new


def named(xs):
    """'fire, cold and lightning'"""
    *most, last = xs
    return f"{', '.join(most)} and {last}" if most else last


def told(gain, seen, least=1, small=False):
    """['+10% damage', 'evade 30% to 35%', 'Chaos 60% to 75%']. gain is (damage, ...) in percent. small: with everything else that moved."""
    m = moved(seen); out = [f'{gain[0]:+.{0 if abs(gain[0]) >= 10 or least >= 1 else 1}f}% damage'] if gain and abs(gain[0]) >= least else []
    out += [f'{CHANCES[k]} {m[k][0]:.0f}% to {m[k][1]:.0f}%' for k in CHANCES if k in m and f'{m[k][0]:.0f}' != f'{m[k][1]:.0f}']
    more, said = hits(m), set()
    for k in HITS:  # a keystone can do that
        a, b = m.get(k, (0, 0))
        if max(a, b) >= IMMUNE: out.append(f"{'' if b >= IMMUNE else 'no longer '}immune to {k.capitalize()}"); more.pop(k); said.add(k)
    for e in ELEMENTS:  # a resistance says more than the hit it makes bigger, and what goes over the cap is lost
        if e in said: continue
        (was, now), (before, over) = m.get(e + '_res', (0, 0)), m.get(e + '_over', (0, 0)); lost = over - before
        if round(was) != round(now): out.append(f'{e.capitalize()} {was:.0f}% to {now:.0f}%' + (f' ({lost:.0f}% wasted)' if lost >= 1 else '')); said.add(e)
        elif lost >= 1: out.append(f'{e.capitalize()} is at its cap already ({lost:.0f}% wasted)')
    rest = {k: v for k, v in more.items() if k not in said}
    if rest:
        groups = []  # kinds that grow by about the same are told together, the most of them first
        for k in sorted(rest, key=rest.get):
            if groups and rest[k] - rest[groups[-1][0]] < RATIO and rest[k] * rest[groups[-1][0]] > 0: groups[-1].append(k)
            else: groups.append([k])
        for ks in sorted(groups, key=lambda g: -len(g)):
            v = rest[ks[len(ks) // 2]]
            if abs(v) < least: continue
            which = '' if len(ks) == len(HITS) else 'other ' if len(ks) == len(rest) > 1 else named(k for k in HITS if k in ks) + ' '
            out.append(f"{abs(v):.0f}% {'bigger' if v > 0 else 'smaller'} {which}hit{'s' * (len(ks) > 1)} survived")
    if small:
        plain = {k: f'{m[k][0]:.{n}f} to {m[k][1]:.{n}f}{"" if w[0] == "%" else " "}{w}' for k, (w, n) in SMALL.items() if k in m and f'{m[k][0]:.{n}f}' != f'{m[k][1]:.{n}f}'}
        out += ([plain.pop(k) for k in ('life', 'es') if k in plain]  # these two explain the hits above, so they never fall off the end
                + [f'{100 * (m[k][1] / m[k][0] - 1):+.0f}% {w}' for k, w in PERCENT.items() if k in m and m[k][0] and abs(m[k][1] / m[k][0] - 1) >= .005] + list(plain.values()))[:MOST]
    return out


HEAVY = dict(area=('area', .75), minion_area=('area of a minion', .75), uses=('uses a second', .85), minion_uses=('attacks of a minion a second', .85), projectiles=('projectiles', .75), life_leech=('Life leech', .6), mana_leech=('Mana leech', .6))  # what a player feels at once, and from which part of it on
MORE_IS_WORSE = ('cost', 'cooldown', 'reload', 'delay')


def heavy(seen):
    """['-50% area'] of what a change takes away so that everybody feels it, however good the damage is."""
    m = moved(seen)
    return [f'{100 * (m[k][1] / m[k][0] - 1):.0f}% {w}' for k, (w, least) in HEAVY.items() if k in m and m[k][0] > 0 and m[k][1] <= least * m[k][0]]


BUSY = .75  # the part of a fight somebody attacks in, the rest goes into walking and dodging. An estimate: Mana comes back all the time, leech only from hits


def flow(skills):
    """How much of the Mana that these skills cost comes back in a fight, each used for the same time: 1 is all of it. More when nothing costs Mana."""
    spent = sum(s['cost'] * s['uses'] for s in skills)
    return sum(s['mana_regen'] / BUSY + s['mana_leech'] + s['mana_recoup'] for s in skills) / spent if spent > 0 else 9


HOLDS = .9  # from here on somebody lives from what comes back, below it from the pool, a flask or pauses, and then a little less changes nothing


def whole(hits, by, was, now):
    """(damage in percent with what the Mana allows, words) of an item. hits: percent for all main skills together, by: for each of them, was and now:
    their flow(). Mana that holds has to go on holding: who can pay only 80% of the attacks makes 80% of them."""
    damage, words, top = hits, [], min(was, 1)
    if was >= HOLDS and now < top - .02: damage = 100 * ((1 + hits / 100) * now / top - 1); words.append(f'Mana no longer holds in a long fight, {100 * now:.0f}% of it comes back')
    elif was < HOLDS and now >= 1: words.append('Mana holds in a fight')
    order = sorted(by.items(), key=lambda x: -x[1])
    if order and order[0][1] - order[-1][1] >= SPREAD: words += [f'{n} {x:+.0f}%' for n, x in (order[0], order[-1])]
    return round(damage, 2), words


SPREAD = 4  # percent between the main skill that gets most from an item and the one that gets least, from there on both are named


def helps(seen):
    """Does anything but the damage get better?"""
    return any(((b < a) if k in MORE_IS_WORSE else b > a) and abs(b - a) >= max(.01 * abs(a), .05) for k, (a, b) in moved(seen).items() if not k.endswith('_over'))


def wasted(seen):
    """['6% Fire'] of what a change brings over a cap."""
    m = moved(seen)
    return [f"{m[e + '_over'][1] - m[e + '_over'][0]:.0f}% {e.capitalize()}" for e in ELEMENTS if e + '_over' in m and m[e + '_over'][1] - m[e + '_over'][0] >= 1]


def weakest(now):
    """The kind of hit the character survives least of."""
    return min(HITS, key=lambda k: now.get(k) or 0)


def less_often(seen):
    """Points of percent that fewer hits land: evaded, blocked and dodged together."""
    m = moved(seen); now = (seen or {}).get('land')
    return (now[0] - now[1]) if now and ('evade' in m or 'block' in m) else 0


def condition(o):
    """The words for a condition that is off: [what, kind of condition, is it about the enemy, is it a "not", Path of Building's switch]."""
    what, kind, enemy, no, _ = o; what = '"' + re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', what) + '"'
    if kind.startswith('Multiplier'): return f"{'per' if kind == 'Multiplier' else 'with enough'} {what}{' on the enemy' if enemy else ''}"
    return f"{'unless' if no else 'if'} {'the enemy is ' if enemy else ''}{what}"


def given(o):
    """The words for a condition that is true only because nobody said anything about it, the same list as for condition()."""
    what = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', o[0])
    return f'the enemy is not "{what}"' if o[2] else f'you are not on "{what}"' if re.match(r'(Full|Low) ', what) else f'not "{what}"'


def judged(gain, seen):
    """('works', 'side', 'dead' or 'unsure', why) for one stat line by itself. side: it only helps a skill the player does not fight with."""
    line = (seen or {}).get('line') or {}
    if not seen or not line.get('read'): return 'unsure', 'Path of Building cannot read it'
    if gain and abs(gain[0]) >= .05 or moved(seen): return 'works', ''
    if line.get('pierce'):  # tried against a boss, see pierced() in engine.lua
        n, skill = line['pierce']; return 'works', f"{100 * n:+.0f}% damage{f' of {skill}' if skill else ''} against a boss, nothing against enemies without resistance"
    if line.get('other'): return 'works' if line['other'][0] in core.profile()['build']['main_skills'] else 'side', f"nothing for the main skill, only for {line['other'][0]}" + (f", {100 * line['other'][1]:+.0f}% damage" if abs(line['other'][1]) >= .005 else '')
    if line.get('open'): return 'unsure', 'it counts ' + ' and '.join(dict.fromkeys(map(condition, line['open']))) + ', and that is not so here'
    if line.get('names') and all(n.endswith('ResistMax') for n in line['names']): return 'unsure', 'it only helps once that resistance is at its cap'
    if not line.get('names') or not all(COVERED.search(n) for n in line['names']): return 'unsure', 'Path of Building has no number for it'
    return 'dead', 'only for ' + ' and '.join(dict.fromkeys(re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', k) for k in line['kind'])) if line.get('kind') else ''


def dead(lines, gains, seen, key='line:{}'.format):
    """(["15% increased Chaos Damage (2 times)"] that do nothing, the same with the skill that has something from it) of the lines on a way."""
    out = dict(dead=[], side=[])
    for x in dict.fromkeys(lines):
        what, why = judged(gains.get(key(x)), seen.get(key(x)))
        if what in out: out[what].append(x + (f' ({lines.count(x)} times)' if lines.count(x) > 1 else '') + (f": {why.partition(', ')[2]}" if what == 'side' else ''))
    return out['dead'], out['side']


def best(line):
    """Path of Building counts charges, Rage and Combo as full once they are switched on. In a fight they come and go."""
    m = re.search(r'(?:per|for each|have|maximum) (?:\d+ )?(Power Charge|Frenzy Charge|Endurance Charge|Rage|Combo)', line)
    return f" (at best, with full {m[1]}{'s' if 'Charge' in m[1] else ''})" if m else ''


def answer(gain, seen):
    """One line of text for one stat line."""
    what, why = judged(gain, seen)
    if what == 'dead': return 'DOES NOTHING for this character' + (f' ({why})' if why else '')
    if what == 'unsure': return f'cannot tell: {why}'
    line = (seen or {}).get('line') or {}
    return why if what == 'side' else (', '.join(told(gain, seen, .1, True)) or why or 'a little') + (f" (counted as true: {named(list(dict.fromkeys(map(given, line['given']))))})" if line.get('given') else '')
