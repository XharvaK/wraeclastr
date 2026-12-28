"""What a stat is worth to this character, in percent of damage and of survival. Nobody typed that in for a build: Path of Building gets
one line more ("+30 to maximum Life") and says what changes. So it is right for a Witch with minions in Act 2 and for a Warrior in maps.

  coach.py worth             the lines that help this character most, for each slot
  coach.py worth --again     measure once more

What the engine cannot turn into damage or survival (walking speed, a slow, Mana) has a small general weight in GENERAL. [worth] in
build.toml wins over both. Measured again when the character is three levels further, reaches another act, or plays another skill, support,
keystone, unique, weapon or fight, when a resistance falls short or gets full, and when one kind of defence doubles or halves: each of them can turn a line that did nothing into a good one.
"""
import math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, adapt, character, core, engine, gear, imports, reference, tables, totals  # noqa: E402

FILE = core.Mine('auto', 'worth.json')
LEVELS = 3
# (line, percent for each 1 of its number, why). "life" behind the number: for each 1% of the character's own Life. All of it is a judgement.
GENERAL = (
    (r'(\d+)% increased Movement Speed', .6, 'you feel it all the time, and it carries you out of trouble'),
    (r'\+(\d+) to maximum Mana', .02, 'comfort, more of it for spells'),
    (r'(\d+)% increased Mana Regeneration Rate', .04, 'comfort'),
    (r'(\d+)% increased Rarity of Items found', .05, 'more loot'),
    (r'(\d+)% reduced Slowing Potency of Debuffs on You', .1, 'slows get people killed'),
    (r'(\d+)% reduced (?:Freeze Duration|Chill Duration|Effect of Chill) on you', .05, 'the same'),
    (r'()Cannot be (?:Frozen|Chilled|Slowed)', 3, 'the same, for good'),
    (r'\+(\d+) to Stun Threshold', ('life', .12), 'fewer interruptions'),
    (r'(\d+)% increased Stun Threshold', .08, 'fewer interruptions'),
    (r'(\d+)% reduced (?:Shock duration|Ignite Duration|Duration of Bleeding|Poison Duration) on you', .02, 'short trouble'),
    (r'(\d+)% reduced (?:effect of Shock|Magnitude of Ignite|effect of Curses) on you', .04, 'less damage while it lasts'),
    (r'([\d.]+) Life Regeneration per second', ('life', 2), 'back up between fights'),
    (r'Regenerate ([\d.]+)% of maximum Life per second', 1.5, 'the same'),
    (r'Leech(?:es)? ([\d.]+)% of Physical (?:Attack )?Damage as Life', .3, 'back up in a fight'),
    (r'Leech(?:es)? ([\d.]+)% of Physical (?:Attack )?Damage as Mana', .1, 'comfort'),
    (r'Gain (\d+) Life per enemy killed', ('life', .5), 'packs only'),
    (r'Gain (\d+) Mana per enemy killed', .04, 'packs only'),
    (r'(?:Grants|Gain) (\d+) Life per Enemy Hit(?: with Attacks)?', ('life', 3), 'every hit gives some back'),
    (r'(\d+)% increased Energy Shield Recharge Rate', .04, 'works in quiet seconds'),
    (r'(\d+)% increased Spirit Reservation Efficiency of Skills', .15, 'room for another buff'),
    (r'\+(\d+) to Spirit', .1, 'room for another buff or minion'),
    (r'Causes (\d+)% increased Stun Buildup', .02, 'more openings'),
    (r'(\d+)% chance to Daze on Hit', .02, 'helps the stun along'),
    (r'Has (\d+) Charm Slots?', 1, 'another Charm that can run'),
    (r'(\d+)% increased (?:Charm|Flask) Charges gained', .03, 'packs fill them anyway'),
    (r'(\d+)% reduced (?:Charm|Flask) Charges used', .03, 'the same'),
    (r'(\d+)% increased Flask (?:Life|Mana) Recovery rate', .03, 'a bit faster back up'),
    (r'(\d+)% of Damage taken Recouped as Life', .25, 'gives a part of every hit back'),
    (r'(\d+)% of Damage taken Recouped as Mana', .05, 'comfort'),
    (r'Minions Revive (\d+)% faster', .1, 'they are back sooner'),
    (r'Minions have (\d+)% increased (?:maximum Life|Movement Speed)', .06, 'they last and they arrive'),
    (r'Minions have \+(\d+)% to all Elemental Resistances', .05, 'they last'),
    (r'(\d+)% reduced Attribute Requirements', .02, 'easier to wear'),
)
MINIONS = re.compile(r'\bMinions?\b|Allies in your Presence')
HEAD = {'Armour': '+# to Armour', 'Evasion Rating': '+# to Evasion Rating', 'Energy Shield': '+# to maximum Energy Shield', 'Runic Ward': '+# to maximum Runic Ward'}  # what stands in the head of a piece of armour, as a line
OWN = re.compile(r'^\+?#%? (?:to (?:Armour|Evasion Rating|maximum (?:Energy Shield|Runic Ward))$|increased (?:Armour|Evasion|Energy Shield|(?:maximum )?Runic Ward))')  # is in the head already
HITS = re.compile(r'^Adds # to # \w+ [Dd]amage$|^#% increased (?:Physical Damage|Attack Speed|Critical Hit Chance)$|^\+#% to Critical Damage Bonus$')  # lines of a weapon that only change the weapon
JEWELS = {'strjewel', 'dexjewel', 'intjewel'}  # a jewel has no numbers of its own, so "increased Evasion Rating" on it is for the whole character
RADIUS = re.compile(r'(?:Small|Notable) Passive Skills in Radius')  # worth something only in a socket, so the engine has to put the jewel in
ELEMENTS = ('Fire', 'Cold', 'Lightning')
ALWAYS = {'+# to maximum Life': 30, '+# to maximum Energy Shield': 20, '+# to maximum Runic Ward': 20, '+# to Armour': 60, '+# to Evasion Rating': 60, '+#% to Chaos Resistance': 6, '+# to Strength': 10, '+# to Dexterity': 10, '+# to Intelligence': 10,
          '#% increased Attack Speed': 6, '#% increased Critical Hit Chance': 10, '#% increased Cast Speed': 6, 'Adds # to # Physical Damage to Attacks': 5, '#% increased Spell Damage': 10, '+# to Level of all Minion Skills': 1, '+# to Level of all Spell Skills': 1,
          '+# to Level of all Melee Skills': 1, '+# to Level of all Projectile Skills': 1}


def stage(c, act, ahead):
    """What the weights hang on, exactly as it comes back out of the file. counts: one up when the engine counts something new for everybody."""
    p = core.profile(); main, nodes = p['build']['main_skills'], reference.nodes()
    gems = sorted([g.get('typeLine') or '', sorted(s.get('typeLine') or '' for s in g.get('socketedItems') or [])] for g in c.get('skills') or [] if g.get('typeLine') in main or not main)
    rules = sorted(nodes[i]['name'] for i in character.allocated(c) if i in nodes and nodes[i]['keystone']) + sorted(i.get('name') or '' for i in c.get('equipment') or [] if i.get('rarity') == 'Unique')
    return dict(gems=gems, rules=rules, fight=sorted(p['fight']['switches']), worth=[list(x) for x in sorted(p['worth'].items())], counts=3, name=c.get('name'), cls=c.get('class'), level=(c.get('level') or 1) // LEVELS, ahead=ahead, act=act, skills=p['build']['main_skills'][:1], tables=tables.SHAPE, weapon=(gear.base_of(next((i for i in c.get('equipment') or [] if i.get('inventoryId') == 'Weapon'), {})) or {}).get('type'), pob=core.pob_version(), standing=standing(c, ahead))


def standing(c, ahead):
    """What gear changes about the weights, in big steps, so that not every new ring costs half a minute: the resistances that are short, and each kind of
    defence. On Dec 28, 2026 the weights were from before a new helmet and body armour, and Cold, 3% short by then, still counted as nothing."""
    heads = {n: sum(totals.number_of(i, n) or 0 for i in c.get('equipment') or [] if i.get('inventoryId') not in ('Weapon2', 'Offhand2')) for n in HEAD}
    return dict(short=[r['element'] for r in totals.numbers(c, character.class_of(c), ahead)['resistances'] if r['shown'] < r['goal']], heads={n: round(math.log2(v)) for n, v in heads.items() if v >= 1})


def lines_to_try(level):
    """{pattern: the number to try it with}: every modifier that works for the whole character, with a roll of this level."""
    out = dict(ALWAYS)
    for text, m in tables.load()['mods'].items():
        tags = {s for t in m['tiers'] for s in t[3]}
        if (HITS.match(text) or OWN.match(text)) and text not in ALWAYS and not tags & JEWELS or RADIUS.match(text) or text.startswith(('+#% to Fire', '+#% to Cold', '+#% to Lightning', '+#% to all Elemental')) or 'Fish' in text or tags <= {'fishing_rod', 'weapon'}: continue
        fit = [t for t in m['tiers'] if t[0] <= max(level, 1)]
        if fit: out.setdefault(text, max(t[1] for t in fit))
    return {k: v for k, v in out.items() if not general(gear.text_with(k, v), 1000)}


def tests(tried):
    """One test for each line, and for each element what 5% less of it would cost."""
    return [['w:' + k, 'line', gear.text_with(k, v)] for k, v in tried.items()] + [[f'w:-{e}', 'line', f'-5% to {e} Resistance'] for e in ELEMENTS]


def measure(source, act, ahead, again=False):
    """The weights for this character, from the file when they still hold. Otherwise some seconds of quiet work, every line once more."""
    c = character.load(source); at = stage(c, act, ahead); old = core.read_json(FILE, {})
    if old.get('stage') == at and not again: return old
    tried = lines_to_try(c.get('level') or 1)
    r = engine.measure(source, act, tests(tried), ahead=ahead)
    per = {k: [round(100 * x / n, 5) for x in r['gains'].get('w:' + k, [0, 0])[:2]] for k, n in tried.items()}
    per.update({f'+#% to {e} Resistance': [round(-100 * x / 5, 5) for x in r['gains'].get(f'w:-{e}', [0, 0])[:2]] for e in ELEMENTS})
    new = dict(stage=at, at=time.time(), life=round(r['stats'].get('life') or 0), per={k: v for k, v in per.items() if any(abs(x) > .0005 for x in v)})
    core.write_json(FILE, new)
    return new


def load(): return core.read_json(FILE, {})


def fresh(c, act, ahead): return load().get('stage') == stage(c, act, ahead)


def custom(line):
    """The player's own weight for a line under [worth], or None."""
    low = line.lower()
    for words, per in core.profile()['worth'].items():
        if words.lower() in low:
            n = re.search(r'\d+(?:\.\d+)?', line)
            return float(per) * float(n[0] if n else 1)
    return None


def general(line, life=None):
    """Percent for a line the engine cannot measure, by the player's own [worth] or the general list. None when neither knows it."""
    if (own := custom(line)) is not None: return own
    for rx, per, *_ in GENERAL:
        m = re.fullmatch(rx, line)
        if not m: continue
        if MINIONS.search(line) and 'minion' not in core.profile()['build']['style']: return 0
        n = float(m[1] or 1)
        return n * per if not isinstance(per, tuple) else per[1] * 100 * n / max(life or load().get('life') or 1000, 50)
    return None


def ignored(line): return any(re.search(rf'\b{re.escape(w)}\b', line, re.I) for w in core.profile()['build']['ignore'])


def pieces(it):
    """[(pattern, number, the line)] of everything on an item that counts for the whole character."""
    out, weapon = [], bool(totals.number_of(it, 'Physical Damage') or totals.number_of(it, 'Attacks per Second'))
    head = {n: totals.number_of(it, n) for n in HEAD}
    out += [(HEAD[n], v, f'{v} {n}') for n, v in head.items() if v]
    armour = any(head.values())
    for line in character.lines_of(it):
        if line.startswith('Bonded'): continue
        text = tables.pattern(line)
        if armour and OWN.match(text) or weapon and HITS.match(text): continue
        nums = [abs(float(x)) for x in re.findall(r'-?\d+(?:\.\d+)?', line)]
        out.append((text, (sum(nums) / 2 if text.count('# to #') == 1 and len(nums) == 2 else nums[0] if nums else 1) * (-1 if line.startswith('-') else 1), line))
    return out


def resist_of(text):
    """The elements a resistance line is about."""
    m = re.fullmatch(r'\+#% to (.+?) Resistances?', text)
    if not m or 'aximum' in m[1]: return []
    return [e for e in (*ELEMENTS, 'Chaos') if e in m[1] or m[1] == 'all' or 'Elemental' in m[1] and e != 'Chaos']


def score(it, per=None, resist=True):
    """(damage, survival, comfort) in percent that the lines of an item bring. An estimate, good enough to choose what the engine tries on."""
    per, d, s, more = per if per is not None else load().get('per', {}), 0, 0, 0
    for text, n, line in pieces(it):
        if ignored(line): continue
        if (own := custom(line)) is not None: more += own; continue
        hits = resist_of(text)
        if hits:
            if resist:
                for e in hits: a = per.get(f'+#% to {e} Resistance', (0, 0)); d += a[0] * n; s += a[1] * n
        elif text in per: d += per[text][0] * n; s += per[text][1] * n
        else: more += general(line) or 0
    return d, s, more


def total(damage, survival):
    """Both as one number. What survival counts is learned from how the player fares (adapt.py), the weight in the profile is theirs to set."""
    return damage * core.profile()['fight']['damage_weight'] + survival * adapt.now()['safety']


def comfort(it):
    """Percent for what the engine leaves out."""
    per = load().get('per', {})
    out = 0
    for text, _, line in pieces(it or {}):
        if ignored(line): continue
        if (own := custom(line)) is not None: out += own
        elif text not in per and not resist_of(text): out += general(line) or 0
    return out


def oddities(new, old=None):
    """(lines worth a word that the plain numbers leave out, the ones that would go, those nobody has weighed yet)."""
    per, known = load().get('per', {}), tables.load()['mods']
    def named(it): return {tables.pattern(x): x for x in (f'Grants {s}, level {n}' for s, n in character.grants(it or {}))} | {text: line for text, _, line in pieces(it or {}) if text not in per and text not in HEAD.values() and not resist_of(text) and not re.search(r'to (?:maximum (?:Life|Mana)|all Attributes|Strength|Dexterity|Intelligence|Spirit)$|Movement Speed$|Rarity of Items', text)}
    a, b = named(new), named(old)
    sort = lambda d: [line for _, line in sorted(((general(x) or 0, x) for x in d), reverse=True)]
    return sort([x for t, x in a.items() if t not in b and general(x) != 0]), sort([x for t, x in b.items() if t not in a and general(x)]), [x for t, x in a.items() if t not in b and general(x) is None and t not in known]


def best_lines(slot_base, level, per=None):
    """[(worth in percent, pattern, roll, prefix or suffix, group)] of what can be on that base, best first."""
    per, out = per if per is not None else load().get('per', {}), []
    for text, kind, group, roll in gear.rolls(slot_base, level):
        if text not in ALWAYS and (slot_base.get('armour') and OWN.match(text) or gear.weapon_type(slot_base) and HITS.match(text)): continue  # changes the item, not the character
        d, s, more = score(dict(explicitMods=[gear.text_with(text, roll)]), per)
        if total(d, s) + more > 0: out.append((total(d, s) + more, text, roll, kind, group))
    return sorted(out, reverse=True)


def main(argv=None):
    core.utf8(); import now
    source = imports.newest()
    if not source: raise SystemExit(f'No import yet. {core.CMD} sync says how to get one.')
    c = character.load(source); act, ahead = now.where(c)
    w = measure(source, act, ahead, '--again' in (argv or sys.argv[1:]))
    have = now.attributes_short(c)
    print(f"{c['name']}, level {c['level']}, judged for {acts.act_name(ahead)}. What an ordinary roll brings, in percent of damage and survival:")
    for slot in ('weapon', 'offhand', 'helmet', 'body armour', 'gloves', 'boots', 'belt', 'amulet', 'ring'):
        worn = next((i for i in c.get('equipment') or [] if i.get('inventoryId') == gear.SLOTS[slot][0]), None)
        base = gear.base_of(worn) if worn else gear.best_base(gear.SLOTS[slot][1], c['level'], have) if gear.SLOTS[slot][1] else None
        if base: print(f'  {slot}: ' + ', '.join(f'{gear.text_with(t, r)} ({x:.1f})' for x, t, r, *_ in best_lines(base, c['level'], w['per'])[:6]))


if __name__ == '__main__': main()
