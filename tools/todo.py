"""What the To do list on the page can hold, from Act 1 to the last map. Everything comes from the import, the game's log and
data/tables.json (tables.py).

A line is dict(key, kind, a, b, icon, where, test): a is the short title, b the detail. where 'do' is for town, 'look' is something to
find while playing. test tells engine.py how to measure what it would do.
kind 'fix'  something is broken: it stays on top until it is solved
     'next' an improvement: these take turns on the page
     'goal' the coach's own lines, they take turns too
     'done' solved since the import before: it gets a tick for ten minutes
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acts, core, facts, gamelog, slots, tables  # noqa: E402
from totals import SHORT, attribute_need  # noqa: E402

GEMS_AT_ONCE = 2  # gems to level: the ones used most, not the whole bar
TIERS = ('Lesser', '', 'Greater', 'Perfect')
ELEMENTS = ('Fire', 'Cold', 'Lightning')
LOW_CHAOS = 35    # Chaos needs no cap, but in maps it is worth a line of its own under this
REWARDS = 2       # walked past quest rewards at once
TICK = {'broken': 'Fixed', 'anoint': 'Anointed', 'points': 'Spent', 'level': 'Gem level is up to date', 'socket': 'Socket filled', 'quality': 'Quality finished', 'swap': 'Replaced', 'rune': 'New rune is in',
        'flask': 'Found it', 'attribute': 'You have them', 'resist': 'Much better', 'ascend': 'Ascended', 'reward': 'Got it', 'base': 'New base', 'empty': 'Filled'}
# The way to ascension points: (points it leads to, character level it starts to make sense, where, how). Trial levels are from wiki pages
# last edited before 1.0 ("Ascension trials", "Djinn Barya"), so the coach calls them unconfirmed.
TRIALS = ((2, 22, 'Trial of the Sekhemas', 'Act 2, with the Barya from the Traitor\'s Passage'),
          (4, 38, 'Trial of Chaos', 'Act 3, or a Djinn Barya of level 45'),
          (6, 60, 'third trial', 'With a Djinn Barya of level 60 or higher'),
          (8, 75, 'fourth trial', 'With a Djinn Barya of level 75 or higher'))


def many(n, word): return f"{n} {word}{'s' if n > 1 else ''}"


def empty_detail(empty, picks):
    if not picks: return many(empty, 'empty support socket')
    head, shown, limit = f'{empty} empty: ', [], min(max(empty, 2), 3)
    for name in picks[:limit]:
        if shown and len(head + ', '.join([*shown, name])) > 46: break
        shown.append(name)
    return head + ', '.join(shown)


def room(skill, spare, level=None, attr_room=None, rejected=()):
    """Supports for an empty socket of a buff, cheapest first: (those the free Spirit pays for, the cheapest of all). A support on a buff
    reserves Spirit too, so an empty socket there is only something to do when there is some. None for attacks and spells, theirs are free."""
    t = tables.load(); names = t['fits'].get(skill['name'])
    if skill['kind'] != 'buff' or not names: return None
    has = {t['supports'][s['name']][1] for s in skill['supports'] if s['name'] in t['supports']}
    free = [n for n in names if t['supports'][n][1] not in has]
    tier = lambda n: t['supports'][n][2] if len(t['supports'][n]) > 2 else 1
    reach = max((x for x, lv in gamelog.SUPPORT_DROPS.items() if lv <= level + 5), default=1) if level is not None else None
    low = {str(x).lower() for x in rejected}
    can = []
    for n in free:
        if t['supports'][n][0] > spare or n.lower() in low: continue
        if reach is not None and not (0 < tier(n) <= reach): continue
        col = t['colour'].get(n)
        if attr_room and col and col in attr_room and attr_room[col] < 5: continue
        can.append(n)
    by_family = {}
    for n in can:
        fam = t['supports'][n][1]
        if fam not in by_family or (tier(n), -t['supports'][n][0], n) > (tier(by_family[fam]), -t['supports'][by_family[fam]][0], by_family[fam]):
            by_family[fam] = n
    picks = sorted(by_family.values(), key=lambda n: (t['supports'][n][0], -tier(n), n))
    return picks, min((t['supports'][n][0] for n in free), default=0)


def gem_now(s):
    """(the gem's own level, what it asks for), or None for a gem no list knows."""
    t = tables.load(); g = t['gems'].get(s['name'])
    return (t['levels'].index(s['asks']) + 1, g) if g and s['kind'] != 'item' and not s['corrupted'] and s['asks'] in t['levels'] else None


def gem_steps(skills, level, have, cap=None):
    """Skill gems that could be a higher level right now, in the order of the list. cap is the highest gem that drops where the character plays."""
    levels, out = tables.load()['levels'], []
    for s in skills:
        g = gem_now(s)
        if not g: continue
        best = max((k for k, lv in enumerate(levels, 1) if lv <= level and all(have.get(a, 0) >= attribute_need(lv, g[1][a]) for a in SHORT)), default=0)
        best = min(best, cap or best)
        if best > g[0]: out.append(dict(key=f"level:{s['name']}", kind='next', a=s['name'], b=f"An Uncut {'Spirit' if s['kind'] == 'buff' else 'Skill'} Gem of level {best}", icon=s['icon'], where='look', test=['gemlevel', s['name'], best - g[0]]))
    return out


TIMING_STAT = re.compile(r'_ms$|duration|cooldown|interval|delay|frequency|every_x|\bevery\b', re.I)
META_STAT = re.compile(r'deal_no_damage|actorLevel|statInterpolation|levelRequirement|storedUses|mana|cost', re.I)
TRIFLE_PCT = 0.05  # under 5% relative change on a timing/interval stat is a trifle


def gem_worth(is_buff, changes, main_gain=0, surv_gain=0, own_gain=0, defence_facts=()):
    """Shared measure for card.gem() and todo.attribute_step(): (worth_it, reason).
    changes: [(stat_name_or_line, old_num, new_num)] on the gem's main effect (not hidden triggered procs)."""
    if main_gain >= 3 or surv_gain >= 3 or defence_facts: return True, 'measured'
    if not is_buff and own_gain >= 3: return True, 'own damage grows'
    meaningful = []
    for key, old, new in changes:
        if META_STAT.search(str(key)): continue
        if not isinstance(old, (int, float)) or not isinstance(new, (int, float)) or old == new: continue
        pct = abs(new - old) / max(abs(old), 1e-6)
        if TIMING_STAT.search(str(key)) and pct < TRIFLE_PCT: continue
        meaningful.append(key)
    if meaningful: return True, 'core stats improve'
    return False, ('only trifles change' if changes else 'nothing on the main effect changes')


def gem_level_worth(name, cur_lv, target_lv, main_gain=0, surv_gain=0, own_gain=0, defence_facts=()):
    """Fast worthiness check from tables.json (using the same gem_worth rule as card.gem())."""
    if target_lv <= cur_lv: return False, 'already at that level'
    t = tables.load()
    bs = t.get('buff_stats') or {}
    if name not in bs: return True, 'active skill scales with level'
    series = bs[name]
    changes = []
    for st, vals in series.items():
        if 1 <= cur_lv <= len(vals) and 1 <= target_lv <= len(vals):
            a, b = vals[cur_lv - 1], vals[target_lv - 1]
            if a is not None and b is not None and a != b: changes.append((st, a, b))
    return gem_worth(True, changes, main_gain, surv_gain, own_gain, defence_facts)


def doors(skills, level, have, cap=None):
    """[({attribute: points short}, gem level, skill)]: the next level of each gem that only the Attributes keep shut."""
    levels, out = tables.load()['levels'], []
    for s in skills:
        g = gem_now(s)
        if not g: continue
        for k in range(g[0], len(levels)):
            lv = levels[k]
            if lv > level or cap and k + 1 > cap: break
            short = {a: v for a in SHORT for v in [attribute_need(lv, g[1][a]) - have.get(a, 0)] if v > 0}
            if short: out.append((short, k + 1, s['name'])); break
    return out


NEAR = 10  # so many points of an Attribute are one or two travel nodes. More than that is not a step but a plan


def attribute_step(skills, level, have, cap=None, gains=None):
    """The few points of one Attribute that would let worthwhile gems go a level higher."""
    by_name = {s['name']: s for s in skills}
    opens = {}
    for short, k, name in doors(skills, level, have, cap):
        if len(short) != 1: continue
        s = by_name.get(name); g = gem_now(s) if s else None
        if g:
            measured = (gains or {}).get(f'level:{name}') or (0, 0)
            worth, _ = gem_level_worth(name, g[0], k, main_gain=measured[0], surv_gain=measured[1])
            if not worth: continue
        opens.setdefault((*short.items(), k), []).append(name)
    if not opens: return []
    ((a, n), k), names = max(opens.items(), key=lambda o: (len(o[1]), -o[0][0][1]))
    if n > NEAR: return []
    return [dict(key=f'attribute:{a}', kind='next', a=f'{n} more {SHORT[a]}', b=f"Opens gem {k} for {names[0]}{f' and {len(names) - 1} more' if len(names) > 1 else ''}", icon=None, where='look')]


def rune_steps(gear, level):
    """Runes two tiers or more below the best that can be used. One tier is hardly worth a rune."""
    out, runes = [], tables.load()['runes']
    for g in gear:
        old = []
        for name in g['runes']:
            tier = next((x for x in TIERS if x and name.startswith(x + ' ')), '')
            plain = name[len(tier):].strip()
            entry = runes.get(plain, {})
            w = (g['weapon'] or '').lower()
            slot = next((k for k in (w, 'caster' if g['weapon'] in ('Wand', 'Staff', 'Sceptre') else '', 'weapon' if g['weapon'] else '', 'armour') if k and k in entry), 'armour')
            can = {k: v for k, v in entry.get(slot, {}).items() if v[0] <= level}
            best = max(can, key=TIERS.index, default='')
            if tier in can and TIERS.index(best) >= TIERS.index(tier) + 2: old.append((name, best, can[tier][1], can[best][1], plain))
        if not old: continue
        name, best, was, new, plain = old[0]
        a, b = (re.search(r'\d+(?:\s+to\s+\d+|%)?', x) for x in (was, new))
        out.append(dict(key=f"rune:{g['label']}", kind='next', a=f"{g['label']}: {'two old runes' if len(old) > 1 else 'an old rune'}", b=f"{name}{f' {a[0]}' if a and b else ''}, a {best} one gives {b[0] if a and b else 'more'}", icon=g['icon'], where='look',
                        test=['rune', g['name'], f'{name}|{best} {plain}']))
    return out


def resist_lines(res, act, ahead, everything):
    """In the acts: what the act asks for. In maps: the cap, and Chaos."""
    gaps = sorted((r for r in res if r['element'] in ELEMENTS and r['under'] >= (15 if ahead >= core.ENDGAME else 10)), key=lambda r: -r['under'])
    out = []
    for r in gaps if everything else gaps[:1]:
        where = acts.act_name(ahead) if ahead != act else 'this act' if act < core.ENDGAME else 'maps'
        out.append(dict(key=f"resist:{r['element']}", kind='next', where='look', a=f"{r['element']} is {r['real']}%" + (f' for {where}' if ahead != act else ''), b=f"{r['goal']}% is a good number there" if act < core.ENDGAME else f"You take {(100 - r['shown']) / (100 - r['cap']):.1f} times what you would at {r['cap']}%", icon=None))
    chaos = next((r for r in res if r['element'] == 'Chaos'), None)
    if act >= core.ENDGAME and chaos and chaos['shown'] < LOW_CHAOS: out.append(dict(key='resist:Chaos', kind='next', where='look', a=f"Chaos is only {chaos['shown']}%", b='Nothing takes it off in maps, but hits get bigger', icon=None))
    return out


def ascend_line(level, points, ascended=False):
    if ascended and not points: return [dict(key='ascend:spend', kind='next', a='Your Ascendancy points', b='Not spent yet, in the tree of your ascendancy', icon=None)]
    step = next((t for t in TRIALS if t[0] > points), None)
    if not step or level < step[1]: return []
    to, _, what, how = step
    return [dict(key=f'ascend:{to}', kind='next', a='Your first ascension' if not points else 'Ascend again', where='look', b=f'{what[0].upper()}{what[1:]}: {how}' if len(how) < 26 else how, icon=None)]


# Keep every detail under 46 characters: that is one line on the page.
def lines(s, everything=False):
    """All open lines. s: skills, gear, level, have, act, ahead, area, points (ascension), traps, owed, lacking, weak (slots.weakest), base (slots.new_base),
    empty (slots with nothing in them), res (the resistances of the act that gear is judged for), missed (acts.missed), road, goals, cap, spare. everything leaves out no gem, which the ticks need."""
    skills, gear, level, act, ahead, weak = s['skills'], s['gear'], s['level'], s['act'], s['ahead'], s['weak']
    out = [dict(key='broken:' + re.sub(r'\d+', '#', t), kind='fix', a=t.split(': ')[0], b=': '.join(t.split(': ')[1:]), icon=None) for t in s['traps']]
    if s['owed']: out.append(dict(key='points', kind='fix', a=f"{many(s['owed'], 'passive point')} to spend", b=f"Next on your road: {s['road']}" if s['road'] else '', icon=None))
    elif s['lacking'] > 0: out.append(dict(key='campaign', kind='next', a=f"{many(s['lacking'], 'passive point')} missing", b='Not spent, or not collected in the campaign', icon=None))
    for a, area, do, gives in s['missed'] if everything else s['missed'][:REWARDS]:
        out.append(dict(key='reward:' + area, kind='next', where='look', a=gives[0].upper() + gives[1:] if len(gives) < 34 else f'A reward in {area}', b=f'{acts.act_name(a)}, {area}: {do}', icon=None))
    if act < core.ENDGAME and s['area'] and not everything:
        what, n = acts.level_against(level, s['area'])
        if what == 'low': out.append(dict(key='slow', kind='next', a=f'You are {n} levels under this area', b='A side area or two makes the boss easier', icon=None))
    out += resist_lines(s['res'], act, ahead, everything)
    if len(s['empty']) == 1: out.append(dict(key='empty:' + s['empty'][0], kind='next', where='look', a=f"Nothing in your {s['empty'][0]} slot", b='Anything you can wear is better than that', icon=None))
    elif s['empty']: out.append(dict(key='empty:several', kind='next', where='look', a=f"{len(s['empty'])} slots are empty", b=', '.join(s['empty'])[:1].upper() + ', '.join(s['empty'])[1:], icon=None))
    if s['base']:
        name, gain, now = s['base']
        out.append(dict(key='base:' + name, kind='next', where='look', a=f'Look for a {name}' if name[0] not in 'AEIOU' else f'Look for an {name}', b=f'With your modifiers it does {gain}% more' + ('' if now else ', next level'), icon=next((g['icon'] for g in gear if g['weapon']), None)))
    for k in skills:
        r = room(k, s['spare'], level, s.get('attr_room'), s.get('rejected', ()))
        if k['empty'] and (everything or r is None or r[0]):
            picks = [] if everything else (r[0] if r is not None else (s.get('picks') or {}).get(k['name'], []))
            out.append(dict(key=f"socket:{k['name']}", kind='next', a=k['name'], b=empty_detail(k['empty'], picks), icon=k['icon']))
    for g in gear:
        if g['open']: out.append(dict(key=f"socket:{g['label']}", kind='next', a=g['label'], b=many(g['open'], 'empty rune socket'), icon=g['icon']))
    for g in gear:  # an anoint gives a notable from anywhere on the tree, without a passive point
        if act >= 6 and g['slot'] == 'Amulet' and not g['corrupted'] and not any(m.startswith('Allocates') for m in g['mods']):
            out.append(dict(key='anoint:Amulet', kind='next', a='Amulet: no anoint yet', b='A notable without a passive point', icon=g['icon']))
    gems = gem_steps(skills, level, s['have'], s['cap'])
    out += gems if everything else gems[:GEMS_AT_ONCE]
    out += attribute_step(skills, level, s['have'], s['cap'], s.get('gains'))
    if weak and not weak['empty']:
        import gear as gearing, market
        worn_g = next((g for g in gear if g['slot'] == weak['at']), None)
        cat = gearing.base_category(gearing.bases().get(worn_g['base'])) if worn_g else gearing.SLOTS[weak['slot']][2]
        fits_cat = lambda w: not cat or bool(market.where(w.lower(), cat))
        gaps = [r['element'] for r in sorted(s['res'], key=lambda r: -r['under']) if r['under'] >= 10 and fits_cat(r['element'])][:1]
        look = (['Life'] if weak['life'] < (30 + level if weak['slot'] != 'weapon' else 0) and fits_cat('Life') else []) + gaps + weak['needs']
        if weak['slot'] in ('weapon', 'offhand') or not look: look = weak['wish'][:1] + (gaps if weak['slot'] == 'offhand' else [])
        keep = f". Keep {' and '.join(weak['keep'])}" if weak['keep'] else ''
        hunt = dict(slot=weak['slot'], want=[w.lower() for w in look if w in ('Life', *ELEMENTS, 'Chaos') and fits_cat(w)], must={k.split('% ')[1].lower(): int(k.split('%')[0]) for k in weak['keep'] if fits_cat(k.split('% ')[1])})
        out.append(dict(key='swap:' + weak['slot'], kind='next', where='look', hunt=hunt, a=slots.better(weak['slot']), b=(f"With {' and '.join(look)}" if look else 'An ordinary good one helps') + keep, icon=next((g['icon'] for g in gear if g['slot'] == weak['at']), None), gains=weak['gain']))
    for k in skills:
        if 0 < k['quality'] < 20 and not k['corrupted']: out.append(dict(key=f"quality:{k['name']}", kind='next', a=k['name'], b=f"Quality {k['quality']} of 20%", icon=k['icon'], test=['gemquality', k['name'], 20]))
    out += ascend_line(level, s['points'], s.get('ascended'))
    flasks = tables.load()['flasks']
    for g in gear:
        if g['label'] != 'Flask': continue
        kind = next((k for k in flasks if f'{k} Flask' in g['base']), None)
        row = next((r for r in flasks.get(kind, []) if r[1] in g['base']), None)
        best = max((r for r in flasks.get(kind, []) if r[0] <= level), key=lambda r: r[2], default=None)
        if row and best[2] >= 1.3 * row[2]:
            out.append(dict(key=f'flask:{kind}', kind='next', a=f'Find an {best[1]}' if best[1][0] in 'AEIOU' else f'Find a {best[1]}', b=f"{round(100 * (best[2] / row[2] - 1))}% more {kind} than your {row[1].split()[0]} one", icon=g['icon'], where='look'))
    for g in gear:  # polish only what was begun or what hits, and nothing that goes out next
        if g['corrupted'] or weak and g['slot'] == weak['at'] or s['base'] and g['weapon']: continue
        if 0 < g['quality'] < 20 and g['label'] != 'Flask' or g['weapon'] and g['quality'] < 20 and g['hits']:
            out.append(dict(key=f"quality:{g['label']}", kind='next', a=g['label'], b=f"Quality {g['quality']} of 20%", icon=g['icon'], test=['itemquality', g['name'], 20]))
    out += rune_steps([g for g in gear if not (weak and g['slot'] == weak['at'])], level)
    if everything: return out
    said = ' '.join(s['goals']).lower()  # the coach said it already: no second line about the same piece
    named = {k['name'] for k in skills if k['name'].lower() in said} | {g['label'] for g in gear if g['name'] and g['name'].lower() in said}
    return [j for j in out if not (j['key'].startswith(('quality:', 'rune:', 'level:')) and j['key'].partition(':')[2] in named)]


# What a line is worth when the engine cannot measure it, in percent of damage or survival. A judgement, only used to sort.
WORTH = dict(anoint=8, resist=12, swap=7, socket=5, ascend=11, attribute=3, flask=2, goal=9, campaign=15, reward=6, slow=4, base=8, empty=16)
REWARD = (('Spirit', 14), ('Charm', 8), ('Resistance', 7))
NOTHING = 1  # under this a measured line is not worth anybody's time


def ranked(jobs, gains, main=(), seen=None):
    """The open lines with what they are worth, best first. What is broken stays on top, what does nothing goes. main: the skills that win
    the fights. A line about another skill says so, and counts for a third."""
    out = []
    for j in jobs:
        g, what = gains.get(j['key']), j['key'].partition(':')[0]
        if g and j['kind'] == 'next' and what != 'base':
            if max(g) < NOTHING: continue
            side = bool(main) and what in ('level', 'quality') and 'gem' in str(j.get('test')) and j['key'].partition(':')[2] not in main
            # damage is a percent, everything else is told by what it does: evade 30% to 35%
            j = dict(j, gain=f"+{max(g):.0f}% {'for this skill' if side else 'damage'}" if side or g[0] >= g[1] else next(iter(facts.told(None, (seen or {}).get(j['key']))), ''))
            if side: g = [x / 3 for x in g]
        worth = max(g) if g else j.get('gains') or next((n for w, n in REWARD if what == 'reward' and w in j['a']), WORTH.get(what, 1))
        out.append((worth, j))
    return [j for _, j in sorted(out, key=lambda x: (x[1]['kind'] != 'fix', -x[0]))]


def solved(old, new, worn_old, worn_new, at):
    """Lines of the import before that are gone now because something was done about them."""
    there, out = {j['key'] for j in new}, []
    skills, names = {s['name'] for s in worn_new[0]}, lambda worn: {g['label']: (g['name'], g['base']) for g in worn[1]}
    for j in old:
        what, _, about = j['key'].partition(':')
        if j['key'] in there or what in ('campaign', 'slow', 'base', 'swap', 'empty'): continue  # these come and go with the numbers
        if what in ('level', 'quality', 'socket') and about not in skills and about not in names(worn_new): continue  # taken off, not solved
        out.append(dict(j, kind='done', b=TICK.get(what, 'Done'), at=at))
    return out
