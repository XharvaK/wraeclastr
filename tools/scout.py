#!/usr/bin/env python3
"""The market hunt. This tool measures, the coach decides: what to look for, what counts for this player, and whether anything is good enough to be shown.

  coach.py hunt gloves                                      first: what is worn, what each line of it does, what other lines would do. Asks the market nothing
  coach.py hunt gloves --ask "energy shield=150" "critical hit chance=20" --some "2: life=60, chaos=15, attack speed=8" --max "10 divine"
  coach.py hunt gloves --ask life --from "1 divine" --max "5 divine" --sort dearest --read 40
  coach.py hunt gloves --known                              everything that was read in the last two hours, measured again. Asks the market nothing
  coach.py hunt look a3f1                                   all about one find, and which cheaper ones come close to it
  coach.py hunt look a3f1 77b2                              two pieces for different places, measured with both of them on
  coach.py hunt look a3f1 --runes "Greater Storm Rune"      with those runes in it
  coach.py hunt show a3f1 77b2 --why "Hits harder" "Safer"  what the player gets to see. Nothing reaches the page before that

--ask     what it has to have, "word=least". Without a number any of it will do
--some    "2: this=60, that=15, other=8" is any two of them. Can be given several times
--sort    cheap (as it comes), dearest, or one of the words: the most of that first
--from, --max   the prices to look between. The good ones for much money are not among the cheapest hundred
--read    how many to read, 20 as it comes. --skip 20 goes on after those
--short   how many Attribute points may be missing, 5 as it comes: one travel passive
--unique "Name", --base "Name", --min-level 60, --crit 10 (the least a weapon has), --over "Name" (the jewel it takes the place of), --wait (sleep through a pause)

Words: life, mana, fire, cold, lightning, chaos, elemental, movement, rarity, energy shield, evasion, armour, runic ward, block, spirit, dps, physical dps,
elemental dps, strength, dexterity, intelligence, attributes, sockets. And any other line as the game writes it, without its number.

Every find is measured by Path of Building on the whole character, as it would be worn: with the quality of the old piece, its sockets and runes, and with
runes that close a hole in the resistances. What that costs is in the price. Slots: weapon, offhand, helmet, body armour, gloves, boots, belt, amulet, ring,
second ring, jewel. It searches instant buyout only, far under the limits of the site, and it never buys anything.
"""
import argparse, collections, hashlib, json, math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapt, character, core, engine, facts, gear, hunt, imports, market, mend, now, pretend, prices, slots, totals, weapons, worth  # noqa: E402
from hunt import Stop  # noqa: E402

MEASURED, KEPT = core.Mine('auto', 'measured.json'), 400  # what Path of Building said about a find, as long as the character stays the same
SAME = .005   # half a percent: nobody feels less than that, and it is no reason to call one find better than another
CLOSE = .03   # a cheaper find that is no more than that behind in any number comes close to a dearer one
CHEAPER = .65 # and costs no more than that part of it
HOW_BIG = dict(physical='physical hit', chaos='chaos hit', es='Energy Shield', life='Life', ward='Runic Ward', evade='evade', block='block', deflect='deflect', speed='Movement Speed')
CHANCE = ('evade', 'block', 'deflect')


# ---------- the character ----------

class Me:
    """The character as it is now, with everything that is needed to put something else on it."""
    def __init__(self):
        imports.save(); self.source = imports.newest()
        if not self.source: raise Stop('There is no import of this character yet.')
        self.c = character.load(self.source); self.act, self.ahead = now.where(self.c); self.cls = character.class_of(self.c)
        if time.time() - prices.load()['at'] > 86400:
            try: prices.fetch()
            except (SystemExit, OSError, ValueError, KeyError): pass
        if not prices.load()['divine']: raise Stop(f'There are no prices for {prices.league()}, so nobody can tell what anything costs. Is the league in build.toml right?')
        adapt.refresh(); worth.measure(self.source, self.act, self.ahead)  # which lines Path of Building has no number for
        self.before = totals.numbers(self.c, self.cls, self.ahead); self.stats = {}

    def know(self, r):
        """What Path of Building says about the character itself comes with every answer."""
        self.stats = dict(first=r.get('first'), now=r['now'], damage=(r.get('stats') or {}).get('damage') or 0); return r


def doubts(me):
    """Where the quick sums and Path of Building disagree. A tattoo that nobody counted hid 18% Cold for days, and every hunt went by the wrong number."""
    n, b = me.stats['now'], me.before; out = [f"{r['element']} {r['shown']}% here, {n[r['element'].lower() + '_res']:.0f}% there" for r in b['resistances'] if not r['immune'] and abs(r['shown'] - n[r['element'].lower() + '_res']) >= 1]
    have = b['attributes'][0]['have'] or {}
    return out + [f'{a} {have[a]} here, {n[k.lower()]:.0f} there' for k, a in totals.SHORT.items() if a in have and abs(have[a] - n[k.lower()]) >= 1]


def place(me, slot, over=None):
    """(what is worn there, where a new one goes)."""
    at = gear.SLOTS[slot][0]
    if slot != 'jewel': worn = slots.worn_in(me.c, slot); return worn, dict(inventoryId=at, x=(worn or {}).get('x', 0), y=(worn or {}).get('y', 0))
    if over:
        worn = next((j for j in me.c.get('jewels') or [] if over.lower() in slots.name_of(j).lower()), None)
        if not worn: raise Stop(f'There is no jewel "{over}" on the tree. There: ' + ', '.join(slots.name_of(j) for j in me.c.get('jewels') or []) + '.')
        return worn, dict(inventoryId=at, x=worn.get('x', 0), y=0)
    worn, x = slots.place(me.c)
    if x is None: raise Stop('There is no Jewel Socket on the passive tree yet, so a jewel has no place to go.')
    return worn, dict(inventoryId=at, x=x, y=0)


# ---------- putting things on ----------

def slim(m):
    """What is kept of an answer: of each skill only what it gains, and how much of the Mana comes back."""
    if not m: return None
    mine = (m['seen'] or {}).get('skills') or []; flow = [round(100 * facts.flow([s[k] for s in mine])) for k in ('was', 'now')] if mine else None
    return dict({k: m[k] for k in ('skills', 'hits', 'dressed', 'unread')}, tried={k: m[k] for k in engine.TRIED}, flow=flow, moved=(m['seen'] or {}).get('moved') or {}, seen={k: (m['seen'] or {}).get(k) or [] for k in ('gone', 'brought')})


def put_on(me, things):
    """What Path of Building says about each: an item, or a list of items that go on together. From the file where it was asked before."""
    key = [imports.body(me.source), me.ahead, core.pob_version(), sorted(core.profile()['fight']['switches']), core.profile()['build']['main_skills']]
    kept = core.read_json(MEASURED, {}); kept = kept if kept.get('key') == key else dict(key=key, rows={}, stats=None)
    if kept['stats']: me.stats = kept['stats']
    name = lambda x: hashlib.md5(json.dumps([[*pretend.words(i), [r.get('typeLine') for r in i.get('socketedItems') or []]] for i in (x if isinstance(x, list) else [x])]).encode()).hexdigest()
    names = [name(x) for x in things]; new = {n: x for n, x in zip(names, things) if n not in kept['rows']}
    if new or not me.stats:
        tests = [[n, 'wear', engine.plain_runes(x), True] for n, x in new.items()]; got = me.know(engine.measure(me.source, me.ahead, tests)); kept['stats'] = me.stats
        for n, m in zip(new, engine.answers(got, list(new))): kept['rows'][n] = slim(m)
        kept['rows'] = dict(list(kept['rows'].items())[-KEPT:]); core.write_json(MEASURED, kept)
    return [kept['rows'].get(n) for n in names]


def numbers(me, m):
    """[(what, before, after)] of everything that counts: each main skill, each kind of hit, the pools and the chances."""
    mine, out = me.stats['now'], []
    for n, x in m['skills'].items(): out.append((n, 100, 100 + x) if n != me.stats['first'] else (n, me.stats['damage'], me.stats['damage'] * (1 + x / 100)))
    of = lambda k: tuple(m['moved'].get(k) or (mine.get(k, 0),) * 2)
    three = [of(k) for k in ('fire', 'cold', 'lightning')]
    if all(abs(a[n] - three[0][n]) <= SAME * abs(three[0][n]) for a in three for n in (0, 1)): out.append(('elemental hit', *three[0]))
    else: out += [(f'{k} hit', *v) for k, v in zip(('fire', 'cold', 'lightning'), three)]
    out[1 if out and out[0][0] == me.stats['first'] else 0:0] = [('physical hit', *of('physical'))]
    return out + [(w, *of(k)) for k, w in HOW_BIG.items() if k != 'physical'] + ([('Mana back', *(min(x, 100) for x in m['flow']))] if m['flow'] else [])


def changed(row): _, a, b = row; return abs(b - a) > max(SAME * abs(a), .01)


def words(me, row):
    """"physical hit 8,812 to 7,982" """
    what, a, b = row
    if what in CHANCE: return f'{what} {a:.0f}% to {b:.0f}%' if f'{a:.0f}' != f'{b:.0f}' else f'{what} {a:.1f}% to {b:.1f}%'
    if what == 'Mana back': return f'Mana that comes back in a long fight {a}% to {b}% of what the skills cost'
    if what == 'Movement Speed': return f'{what} {100 * (b - a):+.0f}%'
    if what in totals_of(me): return f'{what} {b - 100:+.1f}%'
    return f'{what} {facts.hit(a) if a >= facts.IMMUNE else f"{a:,.0f}"} to {"immune" if b >= facts.IMMUNE else f"{b:,.0f}"}' + (' damage a second' if what == me.stats['first'] else '')


def totals_of(me): return [s for s in core.profile()['build']['main_skills'] if s != me.stats['first']]


def said(me, m, all_=False):
    """The numbers that change, in one line. The other main skills only where they go another way than the first."""
    first = (m['skills'] or {}).get(me.stats['first'], 0); rows = numbers(me, m)
    return '; '.join(words(me, r) for r in rows if changed(r) and (all_ or r[0] not in m['skills'] or r[0] == me.stats['first'] or abs(r[2] - 100 - first) >= facts.SPREAD)) or 'no number changes'


# ---------- one find ----------

def tag(i): return hashlib.md5(i.encode()).hexdigest()[:4]


def fitted(me, spec, worn, at, r):
    """(what would be put on and what is to say about it, the whole price), or a plain sentence why it cannot be worn."""
    it = dict(r['item'], **at); cost = hunt.in_exalted((r.get('listing') or {}).get('price') or {})
    if not cost: return 'priced in an orb without a known value', 0
    oil = hunt.anoint_of(worn) if at['inventoryId'] == 'Amulet' else None; fit = hunt.anointed(it, worn) if oil else it
    j = hunt.mended(me.c, me.cls, me.ahead, me.before, worn, fit, at['inventoryId'], spec)
    if isinstance(j, str): return j, 0
    cost += j['extra']
    if fit is not it: again = hunt.anoint_cost(oil); cost += again or 0; j['warn'].append(f'counted with {oil} anointed again' + (f', about {again:.0f} Exalted more' if again else ', and what that costs is not known'))
    return j, cost


def finish(j, m, worn):
    """What the numbers do not say: lines nobody can measure, skills that come and go."""
    if m['dressed']: j['warn'].append('counted with the quality and runes yours has')
    bare = market.bare; read, known = {bare(x) for x in m['unread']}, {bare(x) for it in (worn or {}, *j['fit'][1:]) for x in character.lines_of(it)}
    j['unsure'] = [x for x in j['unsure'] if bare(x) in read]; known |= {bare(x) for x in j['unsure']}
    j['unsure'] += [x for x in m['unread'] if not x.startswith('Bonded') and bare(x) not in known and worth.general(x) is None]
    gone, new = facts.skills_of(m['seen'])
    for k in ('also', 'unsure'): j[k] = [x for x in j[k] if not x.startswith('Grants ')]
    j['less'] += [w for _, w, counted in gone if counted]; j['also'] += [w for _, w, _ in new]
    j['warn'] += [f'the skill {w} would be gone, and no number here has it' for _, w, counted in gone if not counted]


def measured(me, spec, worn, at, found):
    """([what was put on], Counter(why the others cannot be worn))."""
    rows, broke = [], collections.Counter()
    for r, q in found:
        j, cost = fitted(me, spec, worn, at, r)
        if isinstance(j, str): broke[j] += 1
        else: rows.append(dict(id=r['id'], tag=tag(r['id']), r=r, q=q, j=j, cost=cost))
    for x, m in zip(rows, put_on(me, [x['j']['fit'] for x in rows])):
        x['m'] = m
        if m: finish(x['j'], m, worn); x['n'] = numbers(me, m)
    lost = sum(not x['m'] for x in rows)
    if lost: broke['Path of Building cannot read it'] += lost
    return [x for x in rows if x['m']], broke


def special(x): return bool(x['j']['also'] or x['j']['unsure'])  # something no number has, so the numbers alone may not throw it out
def helps(x): return special(x) or any(b > a and changed((w, a, b)) for w, a, b in x['n'])


def beaten(x, y):
    """Is y as good as x in every single number, and no dearer?"""
    if special(x) or y['cost'] > x['cost'] or y['j']['gap'] > x['j']['gap'] or len(y['j']['lost']) > len(x['j']['lost']): return False
    a, b = {w: n for w, _, n in x['n']}, {w: n for w, _, n in y['n']}
    return a.keys() == b.keys() and all(b[w] >= a[w] - SAME * abs(a[w]) for w in a) and (y['cost'] < x['cost'] or any(b[w] > a[w] + SAME * abs(a[w]) for w in a))


def sifted(rows):
    """(worth a look, better in nothing, beaten by another one). No weighing: out goes only what is worse than the worn piece in every number, or than a
    find that costs no more."""
    good = [x for x in rows if helps(x)]; front = [x for x in good if not any(y is not x and beaten(x, y) for y in good)]
    return front, len(rows) - len(good), len(good) - len(front)


def close(x, rows):
    """Cheaper finds that are nearly as good in every number, the cheapest first."""
    of = lambda y: {w: n for w, _, n in y['n']}; a = of(x)
    fits = lambda y: y['cost'] <= CHEAPER * x['cost'] and (b := of(y)).keys() == a.keys() and all(b[w] >= a[w] - CLOSE * abs(a[w]) for w in a)
    return sorted((y for y in rows if y is not x and fits(y)), key=lambda y: y['cost'])


def cost_of(n): divine = prices.load()['divine']; return f'{n / divine:.1f} Divine' if n >= divine else f'{n:.0f} Exalted'


def price_of(x): p = x['r']['listing']['price']; return f"{p['amount']:g} {p['currency'].capitalize()}" + (f" ({cost_of(x['cost'])} in all)" if p['currency'] not in ('exalted', 'divine') or x['cost'] > 1.02 * (hunt.in_exalted(p) or 0) else '')


def lines_of(it): return [x + (f' ({kind})' if kind in ('rune', 'enchant', 'implicit', 'fractured') else '') for kind, x in character.lines(it) if not x.startswith('Bonded')] + [f'Grants {s}, level {n}' for s, n in character.grants(it)]


def tell(me, x):
    """One find in three or four lines."""
    it, j = x['r']['item'], x['j']; res = [f"{e} {me_[0]}% to {n[0]}%" for (e, n), me_ in zip(j['after'].items(), hunt.shown(me.before).values()) if n[0] != me_[0]]
    head = [f"{k} {v}" for k in worth.HEAD if (v := totals.number_of(it, k))] + [f"{v:g} {k.replace('dps', 'DPS')}" for k in ('physical dps', 'elemental dps') if (v := market.value(it).get(k))]
    return (f"{x['tag']}  {slots.name_of(it)}, {it.get('baseType') or it.get('typeLine')}, {price_of(x)}{', CORRUPTED' if it.get('corrupted') else ''}\n      {said(me, x['m'])}" + (f". {', '.join(res)}" if res else '')
            + (f"\n      no number has: {', '.join([*j['also'], *j['unsure']])}" if special(x) else '') + (f"\n      but: {', '.join(j['warn'])}" if j['warn'] else '') + f"\n      {'; '.join([*head, *lines_of(it)])}")


# ---------- the first look: what a new one has to do ----------

def without(it, line): return pretend.edited(it, **{k: [m for m in it[k] if line not in character.lines_of({'explicitMods': [m]})] for k in it if k.endswith('Mods') and k not in character.SOMETIMES and it.get(k)})


def what_lines_do(me, slot, worn):
    """(what goes when a line of the worn piece goes, what an ordinary roll of each other line would bring): [(line, gain in percent, moved, flow)]."""
    base = gear.base_of(worn) if worn else slots.base_for(me.c, slot, {k: totals.least(me.before, v) for k, v in totals.SHORT.items()}); level = me.c.get('level') or 1
    bases = [b for b in gear.in_category('jewel') if b.get('subtype') != 'Radius'] if slot == 'jewel' else [base] if base else []; new = {}
    for b in bases:
        for text, kind, _, roll in gear.rolls(b, level):
            if b.get('armour') and worth.OWN.match(text) or gear.weapon_type(b) and worth.HITS.match(text): continue  # changes the item, not the character: its head says what comes of it
            new.setdefault(gear.text_with(text, roll), kind)
    if base and base.get('armour'): new.update({f'+100 to {w}': 'on the head' for w in ('maximum Energy Shield', 'Evasion Rating', 'Armour')})
    old = list(dict.fromkeys(x for kind, x in character.lines(worn or {}) if kind not in ('rune',) and not x.startswith('Bonded')))
    tests = [['l:' + x, 'line', x] for x in new] + [['o:' + x, 'wear', engine.plain_runes(without(worn, x)), True] for x in old]
    r = me.know(engine.measure(me.source, me.ahead, tests)); gone = engine.answers(r, ['o:' + x for x in old])
    one = lambda k: (100 * r['gains'][k][0], (r['seen'].get(k) or {}).get('moved') or {}) if k in r['gains'] else None
    return [(x, slim(m)) for x, m in zip(old, gone) if m], [(x, new[x], *g) for x in new if (g := one('l:' + x))]


def moves(me, gain, moved):
    """The same as numbers(), for a line that stands on no item."""
    return dict(skills={me.stats['first']: gain} if me.stats['first'] else {}, moved=moved, flow=None)


SMALL = dict(mana='Mana', mana_leech='Mana leeched a second', mana_regen='Mana back a second', recharge='Energy Shield recharge a second', spirit='Spirit', str='Strength', dex='Dexterity', int='Intelligence', armour='Armour', evasion='Evasion', cost='Mana cost', crit='Critical Hit Chance', stun='Stun Threshold',
             fire_res='Fire', cold_res='Cold', lightning_res='Lightning', chaos_res='Chaos')


def effect(me, m, small=True):
    out = said(me, m); more = [f'{w} {a:g} to {b:g}' for k, w in SMALL.items() if (v := m['moved'].get(k)) for a, b in [[round(x, 1 if abs(x) < 100 else None) for x in v]] if a != b][:4] if small else []
    return ', '.join([*([out] if out != 'no number changes' or not more else []), *more])


def notes(slot):
    """What was decided about this slot before."""
    try:
        with open(core.HANDOFF, encoding='utf-8') as f: lines = f.read().split('\n')
    except OSError: return []
    return [x.strip('- ')[:420] for x in lines if re.search(rf"\b{slot.split()[-1].rstrip('s')}s?\b", x, re.I)][-4:]


def brief(me, slot, over=None):
    """Everything the coach needs to know before the first search. No verdict, and no question to the market."""
    worn, at = place(me, slot, over); category = gear.category(slot, me.c); old, new = what_lines_do(me, slot, worn); n = me.stats['now']; p = core.profile(); L = []
    if wrong := doubts(me): L.append(f"CAREFUL, two ways of counting disagree: {'; '.join(wrong)}. Look into that before you trust a number.")
    L += [f"THE CHARACTER, level {me.c.get('level')}: {me.stats['first']} {me.stats['damage']:,.0f} damage a second. Biggest hit survived: physical {facts.hit(n['physical'])}, fire {facts.hit(n['fire'])}, cold {facts.hit(n['cold'])}, lightning {facts.hit(n['lightning'])}, chaos {facts.hit(n['chaos'])}. "
          f"Energy Shield {n['es']:,.0f}, Life {n['life']:,.0f}. Evade {n['evade']:.0f}%, block {n['block']:.0f}%, deflect {n['deflect']:.0f}%.",
          f"  Resistances: {', '.join(totals.said(r) + (' (' + str(r['cap']) + '% counts)' if r['real'] > r['cap'] else '') for r in me.before['resistances'])}. Spirit to spare: {me.before['spirit']['spare']}."
          + ''.join(f" {a} {s['have'][a]}, {s['why'][a]} asks for {need}." for s in me.before['attributes'][:1] if s['have'] for a, need in s['need'].items() if need)]
    if adapt.now()['why']: L.append(f"  What their deaths say: {adapt.now()['why']}.")
    if worn:
        L += ['', f"WORN: {slots.name_of(worn)}, {worn.get('typeLine') or worn.get('baseType')}{', corrupted' if worn.get('corrupted') else ''}, {market.sockets(worn)} rune sockets. " + ', '.join(f'{k} {v}' for k in worth.HEAD if (v := totals.number_of(worn, k))), 'Without one of its lines:']
        L += [f'  {x}: {effect(me, m)}' for x, m in old]
        off = totals.numbers({**me.c, 'equipment': [x for x in me.c['equipment'] if x is not worn], 'jewels': [x for x in me.c.get('jewels') or [] if x is not worn]}, me.cls, me.ahead)
        gone = [f"{y['element']} {x['real']}% to {y['real']}%" for x, y in zip(me.before['resistances'], off['resistances']) if x['real'] != y['real']] + [f'{k} is {v} short' for k, v in totals.shortages(off).items() if v > totals.shortages(me.before).get(k, 0)]
        if off['spirit']['spare'] < min(0, me.before['spirit']['spare']): gone.append(f"Spirit is {-off['spirit']['spare']} short")
        L.append(f"Without the whole piece: {', '.join(gone) or 'no hole in resistances, Attributes or Spirit'}. A new one has to fill that, or runes, a passive or another piece.")
    else: L += ['', 'WORN: nothing there.']
    rows = sorted(new, key=lambda x: -x[2]); says = [(x, kind, effect(me, moves(me, g, moved))) for x, kind, g, moved in rows]
    L += ['', 'WHAT ONE MORE LINE WOULD DO, with an ordinary good roll, on top of what is worn:'] + [f'  {x} ({kind}): {e}' for x, kind, e in says if e != 'no number changes']
    if quiet := [x for x, _, e in says if e == 'no number changes']: L.append(f"  Nothing here has a number for: {', '.join(quiet)}. That is not the same as worthless.")
    L.append('  A resistance over its cap does nothing now, and counts in full where the new piece takes that much away.')
    if slot in ('weapon', 'offhand') and (w := weapons.weigh(me.source, me.ahead, worn, at['inventoryId'], category, me.c.get('level') or 1)):
        L += ['', f"AS GOOD AS YOURS is a weapon with {weapons.said(weapons.corners(w), w['kind'])}. Ask with \"{w['kind']}=...\", --crit and --some \"1: {'=.., '.join(x.replace('+# to ', '').lower() for x in w['lines'])}=..\"."]
    keep = [f"They want to keep: {', '.join(p['gear']['protect'])}."] if p['gear']['protect'] else []; no = [f"Turned down: {', '.join(p['build']['rejected'])}."] if p['build']['rejected'] else []
    asked = [f"They asked for {p['fight']['stance']} first."] if p['fight']['stance'] != 'auto' else []
    if past := keep + asked + no + notes(slot): L += ['', 'WHAT THE PLAYER SAID AND WHAT WAS TRIED:'] + [f'  {x}' for x in past]
    known = hunt.recalled(dict(category=category, ask=10 ** 9), me.c, {}, set()); wait = hunt.wait_for(3)
    L += ['', f"THE MARKET: {len(known)} listings for this slot were read in the last two hours{f' ({core.CMD} hunt {slot} --known)' if known else ''}. " + (f'The next search is possible in {math.ceil(wait / 60)} minutes.' if wait > 20 else f'About {max(hunt.ALL_CALLS - hunt.recent(), 0)} calls are free, a search with 20 listings takes 3.'),
          'NOW YOU DECIDE. What is this character missing, going by what the player said last? Which two or three lines bring that, and what must not get lost? Write a search for that, not for the longest list.',
          'Look at more than one price: the cheapest hundred are what nobody wanted, so also search from the middle of the budget up (--from). Too few found? Ask for less. All of them bad in the same way? Ask for what they lack.',
          f'{core.CMD} hunt {slot} --ask "word=least" --some "2: word=least, word=least, word=least" --from "1 divine" --max "..." --sort "word"']
    return '\n'.join(L)


# ---------- searching ----------

def parted(words):
    """{"energy shield": 150} from "energy shield=150"."""
    out = {}
    for x in words:
        k, eq, v = str(x).rpartition('=')
        try: out[(k if eq else x).strip()] = (float(v) if '.' in v else int(v)) if eq else 1
        except ValueError: raise Stop(f'"{x}" is not understood. A word has its least number behind it: "cast speed=10".') from None
        if eq and not k.strip(): raise Stop(f'"{x}" is not understood. A word has its least number behind it: "cast speed=10".')
    return out


def wanted(spec, ask=(), some=()):
    """What query() of hunt.py understands: {word: least, ((word, least), ...): how many of them}."""
    know = lambda w: hunt.understood(w, spec['category'], spec.get('unique')); least = {know(k): v for k, v in parted(ask).items()}
    for group in some:
        n, sep, rest = str(group).partition(':'); each = {know(k): v for k, v in parted(x for x in rest.split(',') if x.strip()).items()}
        if not sep or not n.strip().isdigit() or not 1 <= int(n) <= len(each): raise Stop(f'"{group}" is not understood. It looks like this: --some "2: life=60, chaos=15, cast speed=10".')
        if on := [w for w in each if hunt.where(w, spec['category'], bool(spec.get('unique')))[0] == 'printed']: raise Stop(f"{on[0].capitalize()} is printed on the head of an item, and the market counts that only with --ask.")
        least[tuple(each.items())] = int(n)
    return least


def told(spec, least):
    """What was asked for, in words."""
    one = lambda k, v: market.said(k, v) if '#' in k else f"{v:g}{'%' if k in market.PERCENT else ''} {market.NAMES.get(k, k.capitalize())}"
    return ', '.join(f"{v} of ({', '.join(one(*w) for w in k)})" if isinstance(k, tuple) else one(k, v) for k, v in least.items()) or 'nothing in particular'


def read(spec, c, least, sort=None, most=20, skip=0, crit=0):
    """One search: ([(listing, query)], how many the market has). What was read before is not asked for again."""
    if sort and sort not in ('cheap', 'dearest'):
        sort = hunt.understood(sort, spec['category'], spec.get('unique'))
        if sort not in least: least[sort] = 1
    d = hunt.find(lambda light: hunt.query(spec, c, least, None if sort == 'cheap' else sort, crit=crit, light=light)); ids = d.get('result', [])[skip:skip + most]
    old = hunt.remembered(); new = {r['id']: r for r in hunt.fetch([i for i in ids if i not in old], d['id'])}
    found = [(new[i], d['id']) if i in new else (old[i]['r'], old[i]['query']) for i in ids if i in new or i in old]
    hunt.remember([(r, d['id']) for r in new.values()], spec['category'], spec.get('slot'))
    return found, d.get('total', 0)


def patient(calls, wait):
    """Before it starts, not halfway."""
    while (left := hunt.wait_for(calls)) > 20:
        if not wait: raise hunt.pause(left)
        time.sleep(min(left + 1, 60))


def search(me, a):
    spec = hunt.read_spec({k: v for k, v in dict(slot=a.slot, max=a.max, unique=a.unique, base=a.base, min_level=a.min_level).items() if v}, me.c, me.act); worn, at = place(me, a.slot, a.over)
    if a.max: spec['top'], spec['ask'] = hunt.money_of(a.max)[1], math.ceil(hunt.money_of(a.max)[0] * 1.001)
    if a.low: spec['low'] = math.floor(hunt.money_of(a.low)[0])
    spec['reach'] = a.short; spec['can'] = {k: v + a.short - hunt.ONE_NODE for k, v in hunt.can_carry(me.c, me.cls, me.ahead, me.before, worn, spec['category']).items()}; least = {}
    if a.known: found = [x for x in hunt.recalled(spec, me.c, {}, set()) if (hunt.in_exalted(x[0]['listing']['price']) or 0) >= spec.get('low', 0)]; total = len(found)
    else:
        hunt.allowed(); patient(1 + math.ceil(a.read / 10), a.wait); least = wanted(spec, a.ask, a.some); found, total = read(spec, me.c, least, a.sort, a.read, a.skip, a.crit)
    rows, broke = measured(me, spec, worn, at, found); front, worse, dear = sifted(rows)
    return dict(spec=spec, worn=worn, least=least, found=found, total=total, rows=rows, broke=broke, front=front, worse=worse, dear=dear)


def report(me, a, f):
    spec, costs = f['spec'], sorted(hunt.in_exalted(r['listing']['price']) or 0 for r, _ in f['found']); where = f"{spec['slot']} from {a.low or 'nothing'} up to {spec['top']}"
    if a.known: print(f"{f['total']} listings for {where} that were read before.")
    else: print(f"Asked for {told(spec, f['least'])}{f', {a.crit:g}% Critical Hit Chance' if a.crit else ''}, {where}, sorted by {a.sort}. The market has {f['total']}{' or more' if f['total'] >= 10000 else ''}, read were {len(f['found'])}" + (f", priced {cost_of(costs[0])} to {cost_of(costs[-1])}." if costs else '.'))
    if not f['found']: return print('Nothing like that is for sale. Ask for less, or for something else.')
    if wrong := doubts(me): print(f"CAREFUL, two ways of counting disagree: {'; '.join(wrong)}.")
    if f['broke']: print(f"Cannot be worn: {', '.join(f'{n} {why}' for why, n in f['broke'].most_common(4))}.")
    if f['worse']: print(f"Better than yours in nothing: {f['worse']}.")
    if f['dear']: print(f"Beaten in every number by one that costs no more: {f['dear']}.")
    print(f"Yours: {slots.name_of(f['worn']) if f['worn'] else 'nothing there'}. " + ('' if f['front'] else 'None of these does anything better.'))
    order = {'cheap': lambda x: x['cost'], 'dearest': lambda x: -x['cost']}.get(a.by or a.sort) or (lambda x: -(x['m']['skills'] or {}).get(me.stats['first'], 0) if (a.by or 'damage') == 'damage' else -next((b for w, _, b in x['n'] if (a.by or '').lower() in w.lower()), 0))
    for x in sorted(f['front'], key=order)[:a.most]: print('\n' + tell(me, x))
    if len(f['front']) > a.most: print(f"\n{len(f['front']) - a.most} more, --most 40 shows them. --by damage, physical, \"energy shield\", evade or cheap sorts them.")
    if f['front']: print(f"\nThese are measurements, no verdict. What you know of the player decides: what they said, what kills them, what they turned down. \"Keep yours\" is a good answer.\nCloser: {core.CMD} hunt look <id>. On the page only what you would buy yourself: {core.CMD} hunt show <id> --why \"...\"")


# ---------- a closer look, and the page ----------

def taken(me, ids, short=hunt.ONE_NODE, slot=None):
    """[(slot, spec, worn, row)] of finds by their short names, each measured alone."""
    book, out = hunt.remembered(), []
    for i in ids:
        v = next((v for k, v in book.items() if tag(k) == i or k.startswith(i)), None)
        if not v: raise Stop(f'Nothing that was read in the last two hours is called {i}. Search again.')
        s = slot or v.get('slot') or next(w for w in gear.SLOTS if gear.category(w, me.c) == v['category']); spec = dict(hunt.read_spec(dict(slot=s), me.c, me.act), reach=short); worn, at = place(me, s)
        spec['max'] = max(spec['max'], hunt.in_exalted(v['r']['listing']['price']) or 0); rows, broke = measured(me, spec, worn, at, [(v['r'], v['query'])])
        if not rows: raise Stop(f"{v['r']['item'].get('name')} cannot be worn: {', '.join(broke)}.")
        out.append((s, spec, worn, rows[0]))
    return out


def together(me, picks):
    """Two or more pieces for different places, on at once: dict(m, cost, warn, after). Runes close what is open once all of them are on."""
    on, cost, fit = me.c, 0, {}
    for s, _, worn, x in picks:
        at = gear.SLOTS[s][0]; piece, extra, _ = mend.with_sockets(x['j']['fit'][0], worn); fit[at] = piece; cost += (hunt.in_exalted(x['r']['listing']['price']) or 0) + extra; on = hunt.put_on(on, piece, at)
    after = totals.numbers(on, me.cls, me.ahead); warn = []
    if gaps := mend.gaps(me.before, after):
        found = mend.close(on, gear.SLOTS[picks[0][0]][0], me.before, after, max(cost * .1, 3))
        if found: fit.update(found['changed']); cost += found['cost']; warn.append(f"counted with {mend.said(found)}, about {found['cost']:.0f} Exalted more"); after = totals.numbers(hunt.with_change(on, found['changed']), me.cls, me.ahead)
        else: warn += [f'{e} is {n}% short' for e, n in gaps.items()]
    had = totals.shortages(me.before); warn += [f'{n} {a} short' for a, n in totals.shortages(after).items() if n > had.get(a, 0)]
    if after['spirit']['spare'] < min(0, me.before['spirit']['spare']): warn.append('not enough Spirit')
    return dict(m=put_on(me, [list(fit.values())])[0], cost=cost, warn=warn, after=hunt.shown(after))


def with_runes(me, pick, runes):
    """The same find with other runes in it."""
    s, _, worn, x = pick; it, extra, _ = mend.with_sockets(x['r']['item'], worn); it = dict(it, **{k: x['j']['fit'][0].get(k) for k in ('inventoryId', 'x', 'y')})
    if len(runes) > mend.can_have(it): raise Stop(f'It can have {mend.can_have(it)} sockets.')
    if none := [r for r in runes if mend.does(dict(typeLine=r), (gear.base_of(it) or {}).get('type') or '') is None]: raise Stop(f'"{none[0]}" is no rune that is known for armour.')
    new = mend.filled(it, dict(enumerate(runes)))
    if not new: raise Stop('What the other runes in it do cannot be told, so this cannot be counted.')
    return put_on(me, [new])[0], totals.numbers(hunt.put_on(me.c, new, gear.SLOTS[s][0]), me.cls, me.ahead)


def look(me, a):
    picks = taken(me, a.ids, a.short, a.slot_)
    for s, spec, worn, x in picks:
        print(f"{s.upper()}: {tell(me, x)}\n      every number: {said(me, x['m'], True)}")
        if a.runes and len(picks) == 1:
            m, after = with_runes(me, picks[0], a.runes); print(f"  With {', '.join(a.runes)}: {said(me, m) if m else 'Path of Building cannot read that'}. {', '.join(totals.said(r) for r in after['resistances'])}.")
        rows, _ = measured(me, spec, worn, place(me, s)[1], hunt.recalled(dict(spec, ask=x['cost']), me.c, {}, {x['id']}))
        for y in close(x, rows)[:3]:
            b = {w: n for w, _, n in y['n']}; print(f"  CHEAPER AND CLOSE: {y['tag']} {slots.name_of(y['r']['item'])}, {price_of(y)}. The dearer one is ahead in: " + (', '.join(f'{w} {b[w]:,.0f} to {n:,.0f}' for w, _, n in x['n'] if n > b[w] + SAME * abs(b[w]) and w not in totals_of(me)) or 'nothing') + '.')
    if len({s for s, *_ in picks}) > 1:
        t = together(me, picks); print(f"\nBOTH ON AT ONCE, {cost_of(t['cost'])}: {said(me, t['m'], True) if t['m'] else 'Path of Building cannot read that'}" + (f". But: {', '.join(t['warn'])}" if t['warn'] else ''))
    if len(picks) == 1: print('  Before you name it: would a rune, a passive or something from the stash do? What does the dearer one do better than the cheaper one, in numbers the player feels?')


def card_facts(me, m):
    """Up to five facts for the page, in the numbers of the character: three that get better, two that get worse. On Dec 29, 2026 a card had only the
    two losses on it, 39 Runic Ward the biggest, and not a word of the 645 more that a hit may have. So a pool counts by its part of all of it."""
    rows = [r for r in numbers(me, m) if changed(r) and r[0] not in totals_of(me)]; have = {w: a for w, a, _ in numbers(me, m)}; pool = sum(have.get(w, 0) for w in ('Energy Shield', 'Life', 'Runic Ward')) or 1
    hit = next((b > a for w, a, b in rows if w == 'physical hit'), None)
    rows = [r for r in rows if not (r[0].endswith(' hit') and r[0] != 'physical hit' and hit == (r[2] > r[1]))]  # they move with it, and a resistance has a row of its own
    size = lambda r: abs(r[2] - r[1]) / (pool if r[0] in ('Energy Shield', 'Life', 'Runic Ward') else 1 if r[0] == 'Movement Speed' else 100 if r[0] in (*CHANCE, 'Mana back') else max(abs(r[1]), 1))
    lead = [me.stats['first'], 'physical hit', 'Mana back']; order = sorted(rows, key=lambda r: (lead.index(r[0]) if r[0] in lead else 9, -size(r)))
    better, worse = [r for r in order if r[2] > r[1]][:3], [r for r in order if r[2] < r[1] and size(r) >= .01][:2]
    return [page_words(r) for r in order if r in better or r in worse]


def page_words(r):
    w, a, b = r
    if w == 'Movement Speed': return f'{100 * (b - a):+.0f}% {w}'
    return f'{w} {a:.0f}% to {b:.0f}%' if w in (*CHANCE, 'Mana back') else f'{w} {brief_number(a)} to {brief_number(b)}'


def brief_number(n): return 'immune' if n >= facts.IMMUNE else f'{n / 1000:,.0f}K' if n >= 100000 else f'{n:,.0f}'


def show(me, a):
    """What the coach picked, with an exact link to each, on the page."""
    hunt.allowed(); picks = taken(me, a.ids, a.short, a.slot_)
    if not 1 <= len(picks) <= 3: raise Stop('One to three finds fit on the page.')
    if len(a.why) != len(picks): raise Stop('Say for each of them in a few words why it is there: --why "Hits harder" "Safer, a third of the price". The player reads that first.')
    duo = len({s for s, *_ in picks}) > 1
    if duo and len(picks) != 2: raise Stop('Two pieces for different places go together, not three.')
    patient(len(picks), a.wait); cards, before = [], hunt.shown(me.before)
    for (s, spec, worn, x), why in zip(picks, a.why):
        link, n = hunt.exact_link(x['r'])
        if not n: hunt.forget(x['id']); print(f"{x['tag']} {slots.name_of(x['r']['item'])} is sold already."); continue
        if n > 1 or not link: print(f"{x['tag']} {slots.name_of(x['r']['item'])}: no link that finds only this one."); continue
        cards.append(dict(hunt.card(x['r'], dict(x['j'], tried=x['m']['tried'], facts=card_facts(me, x['m'])), link, x['q']), why=why, slot=s)); print(f"{x['tag']} {slots.name_of(x['r']['item'])}, {price_of(x)}: {link}")
    if not cards or duo and len(cards) < 2: raise Stop('So nothing new is on the page.')
    t = together(me, picks) if duo else None; s, _, worn, _ = picks[0]
    if duo:
        for k in cards: k['after'] = None
    title = a.title or (f"{picks[0][0].capitalize()} and {picks[1][0]} together" if duo else f"{s.capitalize()} your coach picked")
    core.write_json(now.MARKET, {'id': f'market:{time.time():.0f}', 'at': time.time(), 'title': title, 'note': a.note or '', 'worn': None if duo or not worn else character.item_label({'name': worn.get('name'), 'base': worn.get('typeLine')}), 'wears': hunt.wears(None if duo else worn), 'before': before, 'cards': cards,
                                 **({'pair': dict(price=cost_of(t['cost']), facts=card_facts(me, t['m']) if t['m'] else [], after=t['after'], warn=t['warn'])} if duo else {})}, indent=1)
    wish = core.read_json(now.WISH, {})
    if wish: core.write_json(now.WISH, {})
    print(f'On the page now. Tell {core.name()} in one or two sentences which one and why, what gets worse, and the price. Only the player clicks and buys.' + (' The money for both has to be there before the first one is bought.' if duo else ''))


# ---------- the command ----------

def arguments(argv):
    ap = argparse.ArgumentParser(prog='coach.py hunt', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); many = dict(nargs='+', default=[])
    ap.add_argument('words', nargs='*', metavar='slot'); ap.add_argument('--ask', **many); ap.add_argument('--some', action='append', default=[]); ap.add_argument('--from', dest='low'); ap.add_argument('--max'); ap.add_argument('--sort', default='cheap'); ap.add_argument('--by')
    ap.add_argument('--read', type=int, default=20); ap.add_argument('--skip', type=int, default=0); ap.add_argument('--most', type=int, default=12); ap.add_argument('--short', type=int, default=hunt.ONE_NODE); ap.add_argument('--crit', type=float, default=0)
    ap.add_argument('--unique', nargs='?', const='?'); ap.add_argument('--base'); ap.add_argument('--min-level', type=int); ap.add_argument('--over'); ap.add_argument('--known', action='store_true'); ap.add_argument('--wait', action='store_true')
    ap.add_argument('--runes', **many); ap.add_argument('--why', **many); ap.add_argument('--title'); ap.add_argument('--note'); ap.add_argument('--slot', dest='slot_')
    a = ap.parse_args(argv); a.read = max(1, min(a.read, 60)); a.sort = a.sort.lower(); a.sort = {'price': 'cheap', 'cheapest': 'cheap', 'dear': 'dearest'}.get(a.sort, a.sort); a.ids = []
    if a.words[:1] in (['look'], ['show']):
        a.what, a.ids = a.words[0], a.words[1:]
        if not a.ids: raise Stop(f'Which one? {core.CMD} hunt {a.what} a3f1')
        return a
    name = ' '.join(a.words).lower(); a.slot = gear.OTHER_WORDS.get(name, name)
    if a.slot not in gear.SLOTS: raise Stop((f'"{name}" is no slot. ' if name else '') + f"Say which slot: {', '.join(gear.SLOTS)}. For example {core.CMD} hunt gloves")
    a.what = 'search' if a.ask or a.some or a.known or a.unique or a.base or a.low or a.sort != 'cheap' or a.skip else 'brief'
    return a


def main(argv=None):
    core.utf8()
    if not core.ready(): raise SystemExit(core.not_ready())
    try:
        a = arguments(sys.argv[1:] if argv is None else argv); me = Me()
        if a.what == 'brief': print(brief(me, a.slot, a.over))
        elif a.what == 'search': report(me, a, search(me, a))
        else: dict(look=look, show=show)[a.what](me, a)
    except (Stop, engine.Trouble) as e: raise SystemExit(str(e))


if __name__ == '__main__': main()
