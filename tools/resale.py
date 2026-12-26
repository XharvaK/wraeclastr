#!/usr/bin/env python3
"""How good gear has to be before it is worth a click, the way it drops: not identified, or as a plain base. The loot filter uses it in maps.

  coach.py resale              asks the market where the bar is (about 100 questions, 40 minutes). Stop it whenever you want, it goes on later
  coach.py resale --show       where it is, without a search

Uniques and everything that stacks have real prices, on poe.ninja. Gear has none, because every piece is different. But how strong the modifiers of a
drop are ("tier"), how good its base is and how many sockets it has can be seen on the ground, and the filter can ask for that. So this asks one
question for a whole group: "rare armour of tier 4 on the best bases, not identified: how many are for sale right now, instant buyout, for less than
the least that counts?" ("least" under [filter] in build.toml). When many are, nobody pays that much, because a buyer takes the cheap ones first.
When few are, a second question counts those for that price or more. Most have to ask that much, and there have to be enough of them: none for less and
none for more means that nobody trades it, not that it is worth something. All of this is what sellers ask, not what buyers paid.

With "least_gear" that is the bar for gear, and "least" stays the one for orbs. Then drops of a special kind have to stand the question too. What has
many for sale below a lower bar has them below a higher one as well, so that is not asked again.
"""
import argparse, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, hunt, prices  # noqa: E402

FILE = os.path.join(core.DATA, 'resale.json')
MANY = 10                 # that many for less: it does not sell. Fewer than that altogether: too few to tell
FRESH = 14 * 86400        # answers older than this are asked again
APART = 20                # seconds between two questions: many at once earn a pause of 10 minutes, even within the limits
FROM, HIGH = 78, 75       # item level of the strongest modifiers, required level of the best bases
ARMOUR = ('Body Armours', 'Helmets', 'Gloves', 'Boots', 'Foci', 'Tower Shields', 'Targes', 'Crest Shields', 'Bucklers')
WEAPONS = ('Bows', 'Crossbows', 'Quarterstaves', 'Spears', 'Talismans', 'Daggers', 'One Hand Maces', 'Two Hand Maces', 'One Hand Swords', 'Two Hand Swords', 'Traps')
CASTING = ('Wands', 'Staves', 'Sceptres')
GROUPS = {'Amulets': ('accessory.amulet', ('Amulets',)), 'Rings': ('accessory.ring', ('Rings',)), 'Belts': ('accessory.belt', ('Belts',)), 'Quivers': ('armour.quiver', ('Quivers',)),
          'Armour': ('armour', ARMOUR), 'Weapons': ('weapon', WEAPONS), 'Casting weapons': ('weapon.caster', CASTING)}  # group: (the market's name, the classes of the filter)
ON_BEST = ('Armour', 'Weapons')  # here only the best bases are asked about, the others bring less
SOCKETS = {'Body Armours': ('armour.chest', 3, ('Body Armours',)), 'Gloves': ('armour.gloves', 2, ('Gloves',)), 'Boots': ('armour.boots', 2, ('Boots',)), 'Helmets': ('armour.helmet', 2, ('Helmets',)),
           'Foci': ('armour.focus', 2, ('Foci',)), 'Shields': ('armour.shield', 2, ('Tower Shields', 'Targes', 'Crest Shields')), 'Bucklers': ('armour.buckler', 2, ('Bucklers',)),
           'Two hands': ('weapon', 3, ('Bows', 'Crossbows', 'Quarterstaves', 'Talismans', 'Traps', 'Two Hand Maces', 'Two Hand Swords')), 'One hand': ('weapon.onemelee', 2, ('Daggers', 'Spears', 'One Hand Maces', 'One Hand Swords'))}
QUALITY = {'Armour': 'armour', 'Weapons': 'weapon'}
JEWELS = ('Emerald', 'Ruby', 'Sapphire', 'Time-Lost Emerald', 'Time-Lost Ruby', 'Time-Lost Sapphire')
CLASSES = tuple(k for _, x in GROUPS.values() for k in x)


def least(book=None, gear=False):
    """(the least that counts in Exalted, how the profile says it). book: the prices to count with, today's without it. gear: the bar for gear and
    uniques, which can be a higher one. Without one of the two the other counts for both."""
    mine = core.profile()['filter']; word = next((k for k in (('least_gear', 'least') if gear else ('least', 'least_gear')) if mine[k]), 'least')
    say = str(mine[word] or '').strip()
    if not say: return 0, ''
    n, _, orb = say.partition(' '); book = book or prices.load()
    orb = orb.strip().lower().removesuffix(' orbs').removesuffix(' orb')
    if not orb: raise SystemExit(f'"least" under [filter] in build.toml is "{say}". It should look like "1 chaos".')
    alias = {'exalt': 1, 'ex': 1, 'exalted': 1, 'div': book['divine'], 'divine': book['divine']}
    name_map = {'alch': 'Orb of Alchemy', 'alchemy': 'Orb of Alchemy', 'annul': 'Orb of Annulment', 'chance': 'Orb of Chance', 'chaos': 'Chaos Orb', 'regal': 'Regal Orb', 'vaal': 'Vaal Orb'}
    if orb not in alias and orb not in name_map: orb = orb.rstrip('s')
    one = alias.get(orb)
    if one is None:
        key_name = name_map.get(orb, orb.title() + ' Orb')
        stack = {k.lower(): v for k, v in book['stack'].items()}
        one = (book['stack'].get(key_name) or stack.get(key_name.lower()) or stack.get(orb) or [0])[0]
    try: val = float(n.replace(',', '.'))
    except ValueError: raise SystemExit(f'"least" under [filter] in build.toml is "{say}". It should look like "1 chaos".') from None
    if one <= 0 or val <= 0: raise SystemExit(f'"least" under [filter] in build.toml is "{say}", which I cannot price right now.')
    return val * one, say


def key(q): return '|'.join(f'{k}={q[k]}' for k in sorted(q))


def body(q, ex):
    """One question as a search. Only how many there are counts, so nothing is read after it."""
    kind = {'rarity': {'option': q['rarity']}, **({'category': {'option': q['kind']}} if q.get('kind') else {}), **{k: {'min': q[k]} for k in ('ilvl', 'quality') if q.get(k)}}
    misc = {'mirrored': {'option': 'false'}, 'corrupted': {'option': 'false'}, **({'unidentified_tier': {'min': q['tier'], 'max': q['tier']}} if q.get('tier') else {}), **({'identified': {'option': 'false'}} if q['rarity'] != 'normal' and not q.get('any') else {})}
    price = {'min': round(ex * .99, 2)} if q.get('more') else {'max': round(ex * .99, 2)}
    f = {'type_filters': {'filters': kind}, 'trade_filters': {'filters': {'price': price}}, 'misc_filters': {'filters': misc}}
    if q.get('level'): f['req_filters'] = {'filters': {'lvl': {'min': q['level']}}}
    if q.get('sockets'): f['equipment_filters'] = {'filters': {'rune_sockets': {'min': q['sockets']}}}
    return {'query': {'status': {'option': 'securable'}, 'filters': f, 'stats': [{'type': 'and', 'filters': []}], **({'type': q['base']} if q.get('base') else {})}, 'sort': {'price': 'asc'}}


def slowly(q):
    """One search, however long the market wants to rest before it."""
    while True:
        last = max((x for v in core.read_json(hunt.CALLS, {}).values() if isinstance(v, list) for x in v), default=0)
        wait = max(hunt.wait_for(1), last + APART - time.time())
        if wait > 0: time.sleep(min(wait + .5, 60)); continue
        try: return hunt.search(q)
        except hunt.Stop as e:
            if 'needs a pause' not in str(e): raise


class Bar:
    """The answers for one least price. online: ask what is missing, otherwise what nobody asked is None."""
    def __init__(self, ex, online=False, say=lambda *_: None, sure=False):
        self.sure = sure  # a bar of its own for gear: twice as many have to ask for more as for less
        d = core.read_json(FILE, {}); self.ex, self.online, self.say = ex, online, say
        lines = [x for x in ({k: v for k, v in d.items() if k != 'others'}, *d.get('others', [])) if x.get('league') == prices.league() and x.get('known')]  # one for every least price
        mine = min((x for x in lines if ex and abs(x.get('least', 0) / ex - 1) < .5), key=lambda x: abs(x['least'] / ex - 1), default=None) or dict(league=prices.league(), least=ex, known={})
        self.d = {**mine, 'others': [x for x in lines if x is not mine]}
        self.asked, self.open = bool(self.d['known']), set()  # open: what nobody asked yet

    def count(self, q, what):
        """How many are for sale for less than the least ("under") or for that much and more ("over"). None: nobody asked."""
        a = self.d['known'].get(key(q), {})
        if what == 'under' and what not in a:  # many for less than a lower price are many for less than this one
            for x in self.d['others']:
                b = x['known'].get(key(q), {})
                if x['least'] < self.ex and b.get(what, 0) >= MANY and (not self.online or time.time() - b.get(what + '_at', b.get('at', 0)) < FRESH): return b[what]
        if self.online: a = self.d['known'].setdefault(key(q), {})
        if self.online and time.time() - a.get(what + '_at', a.get('at', 0) if what in a else 0) >= FRESH:
            a[what] = slowly(body({**q, 'more': what == 'over'}, self.ex)).get('total', 0); a[what + '_at'] = int(time.time()); core.write_json(FILE, self.d)
            self.say(f"{a[what]:>6} {'for less' if what == 'under' else 'for more'}: {key(q)}")
        if what not in a: self.open.add(key(q))
        return a.get(what)

    def sells(self, **q):
        """'yes', 'no', 'few' (too few for sale to tell), or None: nobody asked."""
        q = {k: v for k, v in q.items() if v}; under = self.count(q, 'under')
        if under is None or under >= MANY: return under and 'no'
        over = self.count(q, 'over')
        return None if over is None else 'few' if under + over < MANY else 'yes' if over > under * (2 if self.sure else 1) else 'no'

    def ladder(self, rarity, tiers):
        """{group: the lowest tier that sells}. A weaker one never brings more, so the first "no" ends it, and what is better than one that sells does too."""
        out = {}
        for name, (kind, _) in GROUPS.items():
            out[name] = None
            for t in tiers:
                v = self.sells(rarity=rarity, kind=kind, tier=t, ilvl=FROM, level=HIGH if name in ON_BEST else 0)
                if v is None and rarity == 'rare': out[name] = out[name] or 4  # nobody asked: rather one too many on the ground
                if v == 'yes': out[name] = t
                elif v != 'few': break
        return out

    def plain(self, rated):
        """{base: the lowest item level from which a plain one sells, None when it does not}. rated: {base: the levels NeverSink's filter names}. Its list is
        made for everybody and a few days old, so every base has to stand the same question as the rest. What nobody asked yet still shows."""
        out = {}
        for b, levels in rated.items():
            out[b] = next((l for l in sorted(levels) if self.sells(rarity='normal', base=b, ilvl=l) in (None, 'yes')), None)
        return out

    def special(self, bases):
        """{base: the rarities worth a click} for drops of a special kind. Few people have one, and hardly anybody sells a rare one before looking at it, so
        identified ones count too. None for less is enough for a rare one: then it is seldom, or it does not drop at all. Where the rare ones are cheap, magic ones are too, and
        a plain one has to prove that it sells."""
        out = {}
        for b in bases:
            q = dict(rarity='rare', base=b, any=1); under = self.count(q, 'under')
            rare = not under or under < MANY and (over := self.count(q, 'over')) is not None and over > 2 * under
            plain = self.count(dict(rarity='normal', base=b), 'under')
            out[b] = (['Normal', 'Magic'] if rare and not plain else ['Normal'] if self.sells(rarity='normal', base=b) == 'yes' else []) + ['Rare'] * rare
        return out

    def everything(self):
        yes = lambda **q: {None: None, 'yes': True}.get(self.sells(**q), False)
        return dict(rare=self.ladder('rare', (5, 4, 3, 2)), magic=self.ladder('magic', (5, 4)),
                    sockets={k: yes(rarity='normal', kind=kind, sockets=n, level=HIGH) for k, (kind, n, _) in SOCKETS.items()},
                    quality={k: next((q for q in (21, 26) if yes(rarity='normal', kind=kind, quality=q, level=HIGH)), None) for k, kind in QUALITY.items()},
                    jewels={(b, r): r == 'rare' if v is None else v for b in JEWELS for r in ('rare', 'magic') for v in [yes(rarity=r, base=b)]})  # nobody asked: the rare ones show


def told(d, say):
    """The bar in plain words."""
    out = [f'{g}: rare from tier {t}' + (' on the best bases' if g in ON_BEST else '') if t else f'{g}: no rare one brings {say}' for g, t in d['rare'].items()]
    out += [f'{g}: magic from tier {t}' for g, t in d['magic'].items() if t]
    out += [f"{SOCKETS[k][1]} sockets, {k.lower()}: {'sells' if v else 'does not sell' if v is False else 'not asked'} plain" for k, v in d['sockets'].items()]
    out += [f"Quality, {k.lower()}: {f'from {q}%' if q else 'nothing that sells'}" for k, q in d['quality'].items()]
    return out + [f"Jewels: {', '.join(f'{r} {b}' for (b, r), v in d['jewels'].items() if v) or 'none'}"]


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py resale', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--show', action='store_true'); o = ap.parse_args(argv)
    ex, say = least(gear=True)
    if not ex: raise SystemExit('There is no least price. Put  least = "1 chaos"  under [filter] in build.toml.')
    b = Bar(ex, online=not o.show, say=lambda x: print(x, flush=True), sure=bool(core.profile()['filter']['least_gear']))
    if o.show and not b.asked: raise SystemExit(f'Nobody asked the market yet. {core.CMD} resale  does that.')
    print(f'The least is {say}, {ex:g} Exalted.', flush=True)
    import loot_filter  # here, because it needs this file itself
    try: d, plain, special = b.everything(), b.plain(loot_filter.plain_bases()), b.special(loot_filter.special_bases()) if core.profile()['filter']['least_gear'] else {}
    except hunt.Stop as e: raise SystemExit(str(e)) from None
    print('\n'.join(told(d, say)))
    print(f"Plain bases that sell: {', '.join(f'{x} from item level {l}' if l else x for x, l in plain.items() if l is not None) or 'none'}")
    if special: print(f"Drops of a special kind: {', '.join(f'{x} ({chr(32).join(r).lower()})' for x, r in special.items() if r) or 'none'}")
    if b.open: print(f'Not everything is asked yet, so some of this is a guess. {core.CMD} resale  goes on.')


if __name__ == '__main__': main()
