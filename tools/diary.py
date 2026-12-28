#!/usr/bin/env python3
"""The diary of the maps: how long each took, how often the player died in it, what killed them, and what the loot was worth.

  coach.py diary                 today, and which maps bring the most
  coach.py diary --days 7        the last seven days
  coach.py diary --died swarm    what killed them the last time: frozen, hit (one big hit), swarm or ground. For an older one: --at 14:32

Time and deaths come from the game's own log. What the loot was worth comes from the looks into the bag (coach.py bag): what is new since the look
before belongs to the maps in between, when there were three at most. What killed somebody only the player knows: the page shows four buttons after a
death. The answers count: a waystone with more of what killed them twice weighs more, and a death on burning ground is no reason for more armour.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import core, gamelog, prices  # noqa: E402

RUNS, BAGS, WHY = core.Mine('auto', 'diary.json'), core.Mine('auto', 'bags.json'), core.Mine('auto', 'died.json')
CAUSES = dict(frozen='Frozen', hit='One big hit', swarm='A swarm', ground='The ground')
KEEP = 1500          # maps
TOO_MANY = 3         # maps between two looks into the bag: with more of them nobody knows where it came from
SHORT = 120          # seconds: shorter ones were only looked into
OFTEN, LATELY = 2, 10  # so many of the last ten deaths with an answer make a habit
FEW = 3              # maps with a price of the loot before one kind is called the best


def runs():
    """{key: dict(name, code, level, at, end, seconds, deaths)} of every map, those the log has forgotten included."""
    gamelog.update(); old, new = core.read_json(RUNS, {}), gamelog.run_times(gamelog.visits(gamelog._state['events']), True)
    out = dict(old)
    for k, r in new.items():
        if k not in old or r['seconds'] >= old[k]['seconds']: out[k] = r  # the log is only read from some hours back, so the first map in it can be half a map
    out = dict(sorted(out.items(), key=lambda x: x[1]['at'])[-KEEP:])
    if out != old: core.write_json(RUNS, out)
    return out


def note_bag(found):
    """A look into the bag: [(name, how many, sure)]. What is new since the one before, in Exalted, or None when that was the first one."""
    stack, looks = prices.load()['stack'], core.read_json(BAGS, []); have = {}
    for name, n, _ in found:
        if name in stack: have[name] = have.get(name, 0) + n
    was = looks[-1]['have'] if looks else None
    emptied = was is not None and any(have.get(k, 0) < n for k, n in was.items())  # something went to the stash, so all of this is new
    new = None if was is None else round(sum(stack[k][0] * (n - (0 if emptied else was.get(k, 0))) for k, n in have.items()), 1)
    core.write_json(BAGS, (looks + [dict(at=time.time(), have=have, new=new)])[-500:]); return new


def priced(all_):
    """The maps with what their loot was worth, by the looks into the bag: {key: Exalted}."""
    out, looks = {}, core.read_json(BAGS, [])
    for a, b in zip(looks, looks[1:]):
        mine = [(k, max(min(r['end'] or b['at'], b['at']) - max(r['at'], a['at']), 0)) for k, r in all_.items() if r['at'] < b['at'] and (r['end'] or b['at']) > a['at']]
        mine = [(k, s) for k, s in mine if s > 30]; whole = sum(s for _, s in mine)
        if b['new'] is None or not mine or len(mine) > TOO_MANY: continue
        for k, s in mine: out[k] = out.get(k, 0) + b['new'] * s / whole
    return out


# ---------- what killed them ----------

def deaths(): return [d['at'] for d in (gamelog.session() or {}).get('deaths', [])]


def answers(): return {int(k): v for k, v in core.read_json(WHY, {}).items() if v in CAUSES}


def died(cause, at=None):
    """The answer of the player. at: when it was, the last death without it. Returns what it changes, in words."""
    if cause not in CAUSES: raise SystemExit(f"What killed them is one of: {', '.join(CAUSES)}.")
    there = [round(x) for x in deaths()]; at = round(at) if at else there[-1] if there else None
    if at is None or at not in there: raise SystemExit('The log of this session has no such death.')
    new = {**answers(), at: cause}; core.write_json(WHY, {str(k): v for k, v in sorted(new.items())[-300:]})
    return CAUSES[cause] + '. ' + taught(cause)


def habits():
    """{cause: how often} among the last ten answers, only what happened twice or more."""
    last = [v for _, v in sorted(answers().items())][-LATELY:]
    return {k: last.count(k) for k in CAUSES if last.count(k) >= OFTEN}


def taught(cause):
    n = habits().get(cause)
    if not n: return 'Noted, one alone changes nothing yet'
    return {'frozen': f'{n} of the last times, so waystones with Freeze and Chill weigh more now', 'hit': f'{n} of the last times, so waystones with bigger hits weigh more now',
            'swarm': f'{n} of the last times, so waystones with more or faster monsters weigh more now', 'ground': f'{n} of the last times, so waystones with bad ground weigh more. It is no reason for tougher gear'}[cause]


def by_ground(a, b):
    """How many deaths between two moments were bad ground or an explosion on it: no gear would have helped, so adapt.py leaves them out."""
    return sum(v == 'ground' and a <= at <= b for at, v in answers().items())


def to_ask():
    """What the coach has to know about the answers, or None: a death nobody has explained, or a habit that gear could stop."""
    said, there = answers(), deaths()
    if habits().get('frozen') and not any('freeze' in x.lower() or 'frozen' in x.lower() for x in core.profile()['gear']['protect']):
        return f'Frozen to death {habits()["frozen"]} times lately. Ask whether no item may take protection against it away. After a yes:  {core.CMD} plan protect "Freeze Duration"'
    if there and round(there[-1]) not in said and time.time() - there[-1] < 3600:
        return f"Nobody said what killed them at {core.clock(there[-1])}. When they tell you:  {core.CMD} diary --died {'|'.join(CAUSES)}"
    return None


# ---------- the answer ----------

def money(ex):
    d = prices.load()['divine']; return f'{ex / d:.1f} Divine' if d and ex >= d else f'{ex:.0f} Exalted'


def many(n, word): return f'{n} {word}{"s" * (n != 1)}'


def look(since, till=None):
    """dict(maps, minutes, deaths, why, loot, priced, kinds) of a time. kinds: one dict per kind of map, what brings the most in an hour first."""
    till = till or time.time(); all_ = {k: r for k, r in runs().items() if since <= r['at'] < till and r['seconds'] >= SHORT}; worth = priced(all_); kinds = {}
    for k, r in all_.items():
        x = kinds.setdefault(r['name'], dict(name=r['name'], maps=0, seconds=0, deaths=0, loot=0, priced=0, paid=0))
        x['maps'] += 1; x['seconds'] += r['seconds']; x['deaths'] += r['deaths']
        if k in worth: x['loot'] += worth[k]; x['priced'] += 1; x['paid'] += r['seconds']
    for x in kinds.values(): x['hour'] = x['loot'] / x['paid'] * 3600 if x['paid'] else None
    paid = sum(x['paid'] for x in kinds.values()); loot = sum(x['loot'] for x in kinds.values())
    why = [v for at, v in answers().items() if since <= at < till]
    return dict(maps=len(all_), seconds=sum(r['seconds'] for r in all_.values()), deaths=sum(r['deaths'] for r in all_.values()), why={k: why.count(k) for k in CAUSES if k in why},
                loot=loot, priced=len(worth), hour=loot / paid * 3600 if paid else None, kinds=sorted(kinds.values(), key=lambda x: (x['hour'] or 0, x['maps']), reverse=True))


def today():
    """Since when: the start of this session, or five in the morning, whichever was first."""
    t = time.localtime(time.time() - 5 * 3600); s = gamelog.session()
    return min(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 5, 0, 0, 0, 0, -1)), s['start'] if s else time.time())


def said(d):
    """The lines about all of a time."""
    if not d['maps']: return ['No maps in that time.']
    out = [f"{many(d['maps'], 'map')}, about {d['seconds'] / d['maps'] / 60:.0f} minutes each, {many(d['deaths'], 'death')}" + (f" ({', '.join(f'{CAUSES[k].lower()} {n}' for k, n in d['why'].items())})" if d['why'] else '')]
    out.append(f"Loot in the bag from {many(d['priced'], 'map')}: {money(d['loot'])}, {money(d['hour'])} an hour in maps" if d['hour'] is not None else 'What the loot was worth is not known: it takes a look into the bag before and after a map')
    return out


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py diary', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--days', type=int); ap.add_argument('--died', choices=list(CAUSES)); ap.add_argument('--at'); a = ap.parse_args(argv)
    if a.died:
        at = next((x for x in reversed(deaths()) if core.clock(x) == a.at), None) if a.at else None
        if a.at and not at: raise SystemExit(f'No death at {a.at} in this session.')
        return print(died(a.died, at))
    d = look(time.time() - a.days * 86400 if a.days else today()); print('\n'.join(said(d)))
    sure = [x for x in d['kinds'] if x['priced'] >= FEW]
    if len(sure) > 1: print(f"BEST: {sure[0]['name']}, {money(sure[0]['hour'])} an hour over {many(sure[0]['priced'], 'map')}. LEAST: {sure[-1]['name']}, {money(sure[-1]['hour'])}")
    elif d['kinds']: print(f'Too early to say which map brings the most: that takes {FEW} maps of a kind with a look into the bag.')
    for x in d['kinds'][:25]:
        print(f"  {x['name']}: {many(x['maps'], 'map')}, {x['seconds'] / x['maps'] / 60:.0f} minutes each, {many(x['deaths'], 'death')}" + (f", {money(x['hour'])} an hour ({many(x['priced'], 'map')} with a price)" if x['priced'] else ''))
    print('Only what stacks and has a price counts as loot, no gear.')


if __name__ == '__main__': main()
