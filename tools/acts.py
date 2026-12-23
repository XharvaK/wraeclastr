"""The campaign: which act it is, what resistances have to be there, and which lasting quest rewards were left behind.

Acts are 1 to 6, 7 stands for the endgame. Levels, area codes and penalties are Path of Building's for 1.0. Where a reward
waits comes from the wiki pages "Quest item" and "Act 1" to "Act 6", all edited after 1.0 came out. Standard library only.
"""
import re

import core

STARTS = (1, 16, 33, 46, 54, 61, 65)          # area level at which each act begins, then the endgame
QUEST_POINTS = (0, 4, 8, 12, 16, 20, 24)      # passive points from quests at the start of each act, then in the endgame
PENALTY = (0, -10, -20, -30, -40, -50, -60)   # on Fire, Cold and Lightning Resistance. Chaos has none
GOAL = (0, 30, 45, 60, 65, 75, 75)            # Elemental Resistance that keeps an act comfortable. A judgement: only maps really ask for 75%
BUDGET = (1, 1, 2, 3, 5, 5, 10)                # Exalted Orbs for one item, when the player names no number. A judgement
LOOKS_AHEAD = 0.5                             # past this part of an act the next one counts too

# Rewards that stay with the character. The number is the passive that Path of Building's tree has for it, so an import shows whether it is there.
REWARDS = (
    (1, 2, 'Clearfell', 'kill Beira of the Rotten Pack, use what she drops', '+10% Cold Resistance', (34570,)),
    (1, 11, 'Freythorn', 'kill The King in the Mists, use the skull', '+30 Spirit', (46213,)),
    (1, 15, 'Ogham Manor', 'kill Candlemass, use the essence', '+20 Life', (17386,)),
    (2, 21, 'Valley of the Titans', 'bring a clan relic to the altar', 'a Charm slot', (22820,)),
    (2, 30, 'The Spires of Deshar', 'touch the Sisters of Garukhan', '+10% Lightning Resistance', (49308,)),
    (3, 35, 'The Venom Crypts', 'find the venom, bring it to Servi', 'a draught of your choice', (52660,)),
    (3, 37, "Jiquani's Machinarium", 'kill Blackjaw, use The Flame Core', '+10% Fire Resistance', (49123,)),
    (3, 40, 'The Azak Bog', 'kill Ignagduk, use the skull', '+30 Spirit', (14354,)),
    (4, 46, 'Whakapanu Island', 'kill the Great White One, bring the fin to Kaimana', 'a lesson of your choice', (61963,)),
    (4, 46, 'Abandoned Prison', 'use the Goddess of Justice', 'more from your flasks', (64768,)),
    (4, 46, 'Eye of Hinekora', "visit Navali's Rest", '5% maximum Mana', (9654,)),
    (4, 47, 'Halls of the Dead', 'bring in the blank tattoos', '5% to a resistance or 5 to an Attribute, three times', (7855, 30762, 61559)),
    (5, 55, 'The Cisterns', 'use the Mysterious Vial', '5% maximum Life', (48343,)),
    (5, 58, 'Blighted Crypt', 'kill the Heart of the Blight, use the skull', '+40 Spirit', (55625,)),
)


def act_name(act): return 'the endgame' if act >= core.ENDGAME else f'Act {act}'


def of_level(level):
    """The act an area of this level belongs to."""
    return max((k for k, lv in enumerate(STARTS, 1) if lv <= (level or 1)), default=1)


def of_area(code, level=None):
    """The act of one area by the code the game's log prints, or None when it says nothing (a hideout, a league area without a level)."""
    m = re.match(r'G(\d)_', code or '')
    if m: return int(m[1])
    if (code or '').startswith(('Map', 'G_Endgame')): return core.ENDGAME
    if re.search(r'hideout|town|campsite|^Sanctum|CharacterSelect', code or '', re.I) or not level: return None
    return of_level(level)


def of_character(c):
    """Without a log: the act somebody of this level is usually in. Players are about as high as the areas they walk through."""
    return of_level(c.get('level') or 1)


def current(plan=None, c=None, stays=()):
    """The act now. What the coach wrote in plan.json wins, then the furthest area in the game's log, then the character's level.

    A look back into an old area does not turn the clock back, so the furthest act counts. The log knows nothing about who was
    playing, so areas far above the character's level belong to another one. Without a usable log the level decides."""
    try:
        wish = int((plan or {}).get('act') or 0)
        if wish: return min(max(wish, 1), core.ENDGAME)
    except (TypeError, ValueError): pass
    level = (c or {}).get('level')
    seen = [a for v in stays if v['level'] <= (level or 100) + 7 for a in [of_area(v['code'], v['level'])] if a]
    if seen: return max(*seen, of_level((level or 1) - 10))  # and nobody is that far above the areas they walk through
    return of_character(c) if c else 1


def penalty(act): return PENALTY[min(max(act, 1), core.ENDGAME) - 1]


def ahead(act, area=None):
    """The act that gear is judged for. Late in an act the next one is around the corner, and in Act 6 the maps are."""
    if act >= 6: return core.ENDGAME
    if not area: return act
    start, end = STARTS[act - 1], STARTS[act]
    return act + 1 if area >= start + (end - start) * LOOKS_AHEAD else act


def goal(act): return GOAL[min(max(act, 1), core.ENDGAME) - 1]


def budget(act): return BUDGET[min(max(act, 1), core.ENDGAME) - 1]


def owed_points(act): return QUEST_POINTS[min(max(act, 1), core.ENDGAME) - 1]


def missed(c, act, area=None):
    """Rewards the character walked past: [(act, area, what to do, what it gives)], the most useful first.

    Certain for the acts that are done. In the act of today only what lies two area levels or more behind."""
    have = set((c.get('passives') or {}).get('hashes') or [])
    if not have: return []
    out = [r[0:1] + r[2:5] for r in REWARDS if not have & set(r[5]) and (r[0] < act or r[0] == act and area and act < core.ENDGAME and area >= r[1] + 2)]
    rank = lambda r: next((k for k, w in enumerate(('Spirit', 'Resistance', 'Charm', 'Life', 'resistance')) if w in r[3]), 9)
    return sorted(out, key=rank)


def gap(resistances, act):
    """How far each element is from the goal of that act: {'Fire': 12}. Only what is short by 5 or more counts, nobody shops for 2%."""
    want = goal(act)
    return {r['element']: want - r['real'] for r in resistances if r['element'] != 'Chaos' and want - r['real'] >= 5}


def level_against(level, area):
    """What the character's level means where he is: ('low' or 'high' or None, how many levels)."""
    if not area or not level: return None, 0
    d = level - area
    return ('low', -d) if d <= -4 else ('high', d) if d >= 5 and area < STARTS[-1] else (None, d)
