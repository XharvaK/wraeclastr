#!/usr/bin/env python3
"""Where the character stands right now. One command for any coach, and the brain behind the page.

  coach.py now                    fetch the character if possible, then print the short version: what changed since a coach last
                                  looked, what it did, the traps, and where things stand
  coach.py now --show gear,road   the same, plus those parts of NOW.md: road, skills, gear, slots, notables, todo, changes, or all
  coach.py now --watch            wait silently until something is broken or a point stays unspent, print it and stop. Run it in the
                                  background: when it ends, that is the coach's cue to speak
  coach.py now --check            the same question asked once: prints the news, or NOTHING TO SAY
  coach.py now --ring-test        end after 20 seconds, to prove that an ending background command wakes the coach
  coach.py now --peek             like the first, but fetches nothing and does not count as the coach having looked

Facts come from the import and the game's log. Choices (next passives, goals, messages) come from plan.json, the build from build.toml in the folder of the character.
"""
import argparse, hashlib, json, math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'display')]
import acts, adapt, character, core, diary, engine, draft, facts, farm, gamelog, gear as gearing, imports, prices, reference, roster, slots, sync, todo, totals, trends, worth  # noqa: E402
from core import clock, read_json, write_json  # noqa: E402
from totals import SHORT  # noqa: E402

_auto = lambda name: core.Mine('auto', name)
SEEN = _auto('coach_seen.json')
GOOD_PLAN = _auto('plan_last_good.json')
WATCH = _auto('watch.json')
PATCH = os.path.join(core.DATA, 'patch.json')  # patch.py writes it, one for all characters
SAID = _auto('said.json')
CLOSED = _auto('closed.json')
MARKET = _auto('market.json')      # what the last hunt found
MAPCARD = _auto('map.json')        # the last waystone
COPIED = _auto('copied.json')      # the verdict about the item the player copied last (verdict.py)
BAG = _auto('bag.json')            # what the last look into the bag found
AWAY = _auto('away.json')          # to-do lines that were clicked away, and until when
GOALS = _auto('goals.json')        # since when each of the coach's goals has stood
XPLOG = _auto('xp_log.json')       # [time, level, XP] of the imports, for XP per hour
ALARMS = _auto('alarms.json')      # what is broken: since when, and whether a coach was woken for it
HEADS = _auto('heads.json')        # when each heads-up was first shown
FILTER_ASKED = _auto('filter_asked.json')  # what the coach was told to ask about it, and when
FILTER = _auto('filter.json')      # a loot filter that would fit better than the installed one
WISH = _auto('wish.json')          # the slot whose "Find one" was clicked, until the coach has looked
HUNTING = _auto('hunting.json')    # what the market search that was clicked is doing
SUGGEST = _auto('suggest.json')    # passives worth taking, measured, for when nobody has set a target
STEPS = _auto('steps.json')        # how many steps of the coach's step card are done


# ---------- the plan ----------

def load_plan():
    """The coach's choices and, when the file cannot be read, why. The last good version keeps the page right meanwhile."""
    try:
        with open(core.PLAN, encoding='utf-8-sig') as f: plan = json.load(f)
        if not isinstance(plan, dict): raise ValueError('it must be one { } object')
    except FileNotFoundError: return {}, None
    except (OSError, ValueError) as e: return read_json(GOOD_PLAN, {}), f'{core.shown(core.PLAN)} cannot be read, so the page shows the previous version. Fix it: {e}'
    if read_json(GOOD_PLAN, None) != plan: write_json(GOOD_PLAN, plan, indent=2)
    return plan, None


def where(c=None, plan=None, session=None):
    """(the act now, the act that gear is judged for)."""
    c = c or character.load(imports.newest()); s = session or gamelog.session()
    act = acts.current(load_plan()[0] if plan is None else plan, c, s['stays'] if s else ())
    return act, acts.ahead(act, field(s, c, act) or c.get('level'))


def field(session, c, act):
    """The level of the last area with monsters in it, when it can have been this character that was there."""
    area = (session or {}).get('field')
    return area if area and area <= (c.get('level') or 1) + 7 and acts.of_level(area) <= act else None


def attributes_short(c, n=None):
    n = n or totals.numbers(c, character.class_of(c), 1)
    return {k: totals.least(n, v) for k, v in SHORT.items()}


# ---------- passives ----------

def pos(i):
    n = reference.nodes().get(i) or {}
    return (n['x'], n['y']) if n.get('x') is not None else None


def compass(a, b):
    """Screen direction from a to b, in words."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    side, up = ('right' if dx > 0 else 'left'), ('down' if dy > 0 else 'up')
    if abs(dx) > 2.4 * abs(dy): return f'straight {side}'
    if abs(dy) > 2.4 * abs(dx): return f'straight {up}'
    return f'{up} and to the {side}'


def route(alloc, want, cls):
    hits = reference.find(want['target'], cls)
    r = dict(target=want['target'], why=want.get('why', ''), found=bool(hits), done=False, points=0, steps=[], ids=[], where='')
    if not hits: return r
    if any(i in alloc for i in hits): return dict(r, done=True)
    paths = [(p, i) for i in hits for p in [reference.path(alloc, i, cls)] if p]
    if not paths: return dict(r, found=False)
    way, goal = min(paths, key=lambda t: len(t[0]))
    nodes = reference.nodes()
    anchor = next((i for i in reference.adj()[way[0]] if i in alloc), None)
    owned = [i for i in alloc if pos(i) and i in nodes and nodes[i]['notable'] and not nodes[i]['ascendancy_id']]
    if owned and pos(way[0]):
        mark = min(owned, key=lambda i: math.dist(pos(i), pos(way[0])))
        r.update(mark=mark, landmark=reference.display(mark, cls)[0])
        r['where'] = f"{compass(pos(mark), pos(goal))} from {r['landmark']}"
    elif start := next((i for i, n in nodes.items() if cls in n['start'] and pos(i)), None): r['where'] = f'{compass(pos(start), pos(goal))} from where your class starts'
    return dict(r, points=len(way), ids=([anchor] if anchor else []) + way, goal=goal, steps=[dict(name=n, stats=[character.clean(s) for s in st]) for n, st in (reference.display(i, cls) for i in way)])


def tree_map(c):
    """What the page needs to colour the tree: the passives, and which Attribute was chosen where. The tree itself is in data/tree."""
    chosen = {i: v.get('name') if isinstance(v, dict) else v for i, v in ((c['passives'].get('skill_overrides') or {}).items())}
    return dict(own=sorted(character.allocated(c)), chosen={i: n for i, n in chosen.items() if n in SHORT.values()})


# ---------- the whole picture ----------

def muted(plan):
    """Skills the player does not care about: they stay out of the page, the traps and the messages."""
    return tuple(str(x) for x in plan.get('muted') or [])


def about(change, names):
    return change['kind'] in ('skill', 'quality', 'socket', 'support') and bool(re.search(rf"(?:^|skill )(?:{'|'.join(map(re.escape, names))})\b", change['text'])) if names else False


_changes = {}


def changes_between(older, newer):
    """What changed between two saved imports. They never change themselves, so each pair is read once."""
    key = tuple((os.fspath(p), os.path.getmtime(p)) for p in (older, newer)) + (core.stamp(core.DB),)
    if key not in _changes:
        if len(_changes) > 200: _changes.clear()
        _changes[key] = character.changes(character.load(older), character.load(newer))
    return _changes[key]


def journal(snaps, names=(), limit=9):
    """Latest changes across the saved imports, newest first. Pure XP gains are skipped."""
    out = []
    for older, newer in reversed(list(zip(snaps, snaps[1:]))[-12:]):
        out += [dict(at=os.path.getmtime(newer), kind=e['kind'], text=e['text']) for e in changes_between(older, newer) if e['kind'] != 'xp' and not about(e, names)]
        if len(out) >= limit: break
    out += [dict(at=d['at'], kind='death', text=f"Died in {d['where']}" if d['where'] else 'Died') for d in (gamelog.session() or {}).get('deaths', [])[-5:]]
    return sorted(out, key=lambda e: -e['at'])[:limit]


def said(plan):
    """The coach's line for the page, with the time it was written."""
    text = str(plan.get('say') or '').strip(); old = read_json(SAID, {})
    if old.get('text') != text: old = {'text': text, 'at': time.time()}; write_json(SAID, old)
    return old if text else None


def board(plan, gear):
    """What takes the place of the tree on the page: market finds or a short list from the coach. None shows the tree."""
    closed, m, b = read_json(CLOSED, []), read_json(MARKET, {}), read_json(BAG, {})
    if isinstance(b, dict) and b.get('lines') and b.get('id') and b['id'] not in closed and time.time() - b.get('at', 0) < 60:
        if b.get('things'): return dict(kind='bag', quiet=True, **{k: b.get(k) for k in ('id', 'at', 'total', 'old', 'new', 'things', 'other', 'strange')})
        return dict(kind='focus', id=b['id'], title=b.get('title', ''), lines=b['lines'][:7], quiet=True)  # the player asked for it this moment
    x = read_json(COPIED, {})
    if isinstance(x, dict) and x.get('word') is not None and x.get('id') and x['id'] not in closed and time.time() - x.get('at', 0) < 60: return dict(x, kind='item', quiet=True)  # so did they for this
    cards, names = m.get('cards') or [], {g['name'] for g in gear}
    # The trade is over once one of the three is worn, or anything else than what they were compared with.
    if m.get('pair'): cards = [dict(k, state='worn') if k['name'] in names else k for k in cards]  # there is still the other one to buy
    over = not m.get('pair') and any(k['name'] in names for k in cards) or bool(m.get('worn')) and m['worn'] not in {character.item_label(g) if g['name'] != g['base'] else g['base'] for g in gear}
    if cards and not over and m.get('id') not in closed and time.time() - m.get('at', 0) < 3600 and any(k.get('state', 'open') == 'open' for k in cards):
        return dict(kind='market', quiet=bool(m.get('quiet')), **{k: m.get(k) for k in ('id', 'title', 'note', 'at', 'worn', 'wears', 'before', 'pair')}, cards=cards)
    k = read_json(MAPCARD, {})
    if isinstance(k, dict) and k.get('lines') and k.get('id') and k['id'] not in closed and time.time() - k.get('at', 0) < 1500: return dict(kind='focus', id=k['id'], title=k.get('title', ''), lines=k['lines'][:7])
    f = plan.get('focus')
    if not isinstance(f, dict) or not f.get('title'):
        p = (read_json(PATCH, {}) or {}).get('card') or {}  # the short version of a patch brief, for the rest of the evening
        return dict(kind='focus', id=p['id'], title=p.get('title', ''), lines=p['lines'][:7]) if isinstance(p, dict) and p.get('lines') and p.get('id') and p['id'] not in closed and time.time() - p.get('at', 0) < 3 * 3600 else None
    if f.get('steps'):  # one step at a time, with a Done button
        key, all_ = 'steps:' + hashlib.sha256(json.dumps(f, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12], [x if isinstance(x, dict) else dict(do=str(x)) for x in f['steps']]
        n = read_json(STEPS, {}); n = n.get('done', 0) if n.get('id') == key else 0
        if key in closed or n >= len(all_): return None
        return dict(kind='step', id=key, title=str(f['title']), n=n + 1, of=len(all_), do=str(all_[n].get('do', '')), how=str(all_[n].get('how', '')))
    key = 'focus:' + json.dumps(f, ensure_ascii=False, sort_keys=True)
    return dict(kind='focus', id=key, title=str(f['title']), lines=[re.sub(r'^\s*(?:\d+[.)]|[-*\u2022])\s+', '', str(x)) for x in f.get('lines') or []][:7]) if key not in closed else None


def pool(act=None):
    """Life, Energy Shield and the biggest hits, worked out by Path of Building's engine. 'old' when a newer import is still being counted, None when there are none."""
    s, source = engine.read(), imports.newest()
    return dict(s, old=not source or s.get('body') != imports.body(source) or (act is not None and s.get('act') != act)) if s.get('life') else None


def stats_body():
    """Changes when the character does, but not with XP alone."""
    return engine.read().get('body')


def count_again(again=False):
    """Life, hits, and what every open line, passive and slot would do. Some seconds, and only when more than XP changed. Returns what went wrong, if anything."""
    source = imports.newest()
    if not source: return 'there is no import yet'
    try:
        with core.only_one('counting'):
            c = character.load(source); act, ahead = where(c)
            worth.measure(source, act, ahead, again)
            s = build(); n = totals.numbers(c, character.class_of(c), ahead)
            asked = dict(body=imports.body(source), ahead=ahead, no=core.profile()['build']['rejected']); old = read_json(SUGGEST, {})
            if all(r.get('suggested') for r in s['routes']) and (again or any(old.get(k) != v for k, v in asked.items())):
                import tree_scan
                write_json(SUGGEST, dict(asked, take=tree_scan.suggest(source, act, ahead))); s = build()
            tests = [[j['key'], *j['test']] for j in s['open'] if j.get('test')]
            tests += [['node:' + r['target'], 'nodes', r['target'], ' '.join(map(str, r['ids'][1:]))] for r in s['routes'][:4]]  # each on its own, against the tree of today
            tests += [['line:' + x, 'stat', x] for x in dict.fromkeys(x for r in s['routes'][:4] for x in lines_of(r))]  # does each line on the way do anything?
            adapt.refresh(); engine.work(act, tests + slots.tests(c, attributes_short(c, n), n), again, ahead)
            import card
            open_sockets = {j['key'].partition(':')[2] for j in s['open'] if j['key'].startswith('socket:')}
            want_supports = [k['name'] for k in s['skills'] if k['name'] in open_sockets and k['kind'] != 'buff']
            if want_supports:
                h = card.Hero()
                for name in want_supports:
                    try: card.ranked(h, name, again)
                    except (card.Unknown, engine.Trouble): pass
    except (Exception, SystemExit) as e: return str(e)[:300]


def lines_of(r): return [x for st in r['steps'] for y in st['stats'] for x in y.split('\n')]


def wasted(r):
    """What a route brings that does nothing for this character. The coach says it before the player finds out."""
    return (f". DOES NOTHING for this character: {', '.join(r['dead'])}" if r.get('dead') else '') + (f". Only for a side skill: {', '.join(r['side'])}" if r.get('side') else '') + (f". Wasted over the cap: {', '.join(r['waste'])}" if r.get('waste') else '')


def watching(): return time.time() - read_json(WATCH, {}).get('beat', 0) < 40


def worn(c, plan):
    """(skills, gear) of an import, the way the page and the lists use them."""
    order, shaman = {n: k for k, n in enumerate(core.profile()['build']['main_skills'])}, character.bonded(c)
    skills = []
    for g in c.get('skills') or []:
        socks = [dict(name=x.get('typeLine'), icon=x.get('icon')) for x in g.get('socketedItems') or []]; holds = totals.reserved(g)
        skills.append(dict(name=g.get('typeLine'), icon=g.get('icon'), level=character.gem_level(g), quality=character.quality(g), supports=socks, empty=max(len(g.get('gemSockets') or []) - len(socks), 0), spirit=holds,
                           corrupted=bool(g.get('corrupted')), asks=totals.asks_level(g), kind='buff' if holds else 'item' if not g.get('inventoryId') else 'attack'))
    skills = sorted((s for s in skills if s['name'] not in muted(plan)), key=lambda s: (order.get(s['name'], 99), s['name'] or ''))
    gear = []
    for raw, it in zip((c.get('equipment') or []) + (c.get('jewels') or []), character.items(c)):
        base = gearing.base_of(raw) or {}
        gear.append(dict(slot=it['slot'], pos=it['pos'], label=character.slot_label(it), name=(it['name'] or it['base'] or '').strip(), base=it['base'], rarity=it['rarity'], quality=it['quality'], mods=[m for m in it['mods'] if shaman or not m.startswith('Bonded')],
                         runes=it['runes'], weapon=gearing.weapon_type(base), hits=bool(base.get('weapon')), dps=weapon_dps(raw), icon=raw.get('icon'), w=raw.get('w'), h=raw.get('h'), corrupted=bool(raw.get('corrupted')),
                         open=max(len(raw.get('sockets') or []) - len(raw.get('socketedItems') or []), 0)))
    return skills, gear


def weapon_dps(it):
    """Damage a second of a weapon as it is, every type of damage together. None for what does not hit."""
    p = {character.clean(x.get('name')): [v[0] for v in x['values']] for x in it.get('properties') or [] if x.get('values')}
    if 'Attacks per Second' not in p: return None
    hits = [(int(m[1]) + int(m[2])) / 2 for k, v in p.items() if k.endswith('Damage') for x in v for m in [re.fullmatch(r'(\d+)-(\d+)', str(x))] if m]
    m = re.search(r'\d+(?:\.\d+)?', str(p['Attacks per Second'][0])) if p['Attacks per Second'] else None
    return round(sum(hits) * float(m[0]), 1) if hits and m else None


def to_do(c, plan, cls, act, ahead, snaps, now_worn, road, area, gains, rated, cap=None):
    """The To do list: what is open, what was solved in the last minutes, and what the coach wrote."""
    dropped = {str(x).lower() for k in ('muted', 'later') for x in plan.get(k) or []}  # later: only the line goes, changes to it still count
    goals = [str(g) for g in plan.get('goals') or []]
    rejected = {str(x).lower() for x in [*core.profile()['build']['rejected'], *muted(plan)]}

    def lines(c, both, history, everything):
        n, later = totals.numbers(c, cls, act), totals.numbers(c, cls, ahead)
        sets = [x for x in n['attributes'] if x['have']]
        attr_room = {a: min(x['have'][a] - x['supports'][a] for x in sets) for a in SHORT.values()} if sets else {}
        picks = {}
        if not everything and any(k['empty'] and k['kind'] != 'buff' for k in both[0]):
            try:
                import card
                h = card.Hero(imports.newest(), c, cls, plan, act, ahead, later)
                picks = {k['name']: card.cached_picks(h, k['name']) for k in both[0] if k['empty'] and k['kind'] != 'buff'}
            except Exception: picks = {}
        spent, weak = totals.quest_points(c), None if everything else slots.weakest(rated, c)
        return todo.lines(dict(skills=both[0], gear=both[1], level=c.get('level') or 1, have=attributes_short(c, n), act=act, ahead=ahead, area=area, points=totals.ascension_points(c), ascended=bool(character.ascendancy_of(c)), traps=totals.number_traps(n),
                               owed=max([totals.quest_points(x) for x in history] + [spent]) - min(totals.points_over_level(c), spent), lacking=acts.owed_points(act) - spent, weak=weak, base=None if everything or weak and weak['slot'] == 'weapon' else slots.new_base(c, gains),
                               empty=[] if everything else [r['slot'] for r in rated if r['empty']], res=later['resistances'], missed=acts.missed(c, act, area), road=road, goals=goals, cap=cap, spare=n['spirit']['spare'],
                               picks=picks, attr_room=attr_room, rejected=rejected, gains=gains), everything)
    old = [character.load(p) for p in snaps[-9:]]
    out, done = lines(c, now_worn, old, False), []
    for k in range(max(len(old) - 3, 1), len(old)):  # only what is fresh enough for a tick
        at = os.path.getmtime(snaps[-9:][k])
        if time.time() - at > 900: continue
        a, b = worn(old[k - 1], plan), worn(old[k], plan)
        done += todo.solved(lines(old[k - 1], a, old[:k - 1], True), lines(old[k], b, old[:k], True), a, b, at)
    out += [dict(key='goal:' + g, kind='goal', a=g.split(': ')[0], b=': '.join(g.split(': ')[1:]), icon=None) for g in goals]
    still = {j['key'] for j in out}
    return [j for j in done if j['key'] not in still] + [j for j in out if j['a'].lower() not in dropped]


def lights(n, skills, level, cap=None, hidden=()):
    """The three Attributes for the page, as a traffic light. "up": too little for what is worn and used, or a few more would let a gem go a level
    higher, "more" says how many. "ok": enough, but not for one more support, which takes 5. "well": there is room. With two weapon sets the
    one that is closer to too little counts. Nothing when no list knows the character's own Attributes."""
    sets, out = [s for s in n['attributes'] if s['have']], []
    if not sets: return out
    by_name = {s['name']: s for s in skills}
    shut = []
    for short, k, name in todo.doors(skills, level, {k: min(s['have'][a] for s in sets) for k, a in totals.SHORT.items()}, cap):
        if max(short.values()) > todo.NEAR: continue
        s = by_name.get(name); g = todo.gem_now(s) if s else None
        if g and not todo.gem_level_worth(name, g[0], k)[0]: continue
        shut.append(short)
    for k, a in totals.SHORT.items():
        have, room = min(((s['have'][a], s['have'][a] - s['need'][a]) for s in sets), key=lambda x: x[1])
        more = -room if room < 0 else 0 if f'attribute:{k}' in hidden else min((short[k] for short in shut if k in short), default=0)
        out.append(dict(name=k, have=have, room=room, more=more, light='up' if more else 'ok' if room < 5 else 'well'))
    return out


def away():
    """{key: until} of the lines that were clicked away."""
    return {k: v for k, v in read_json(AWAY, {}).items() if v > time.time()}


def put_away(key, hours=12):
    """Click: away with it for a while. Click again: back."""
    old = away()
    if not old.pop(key, None): old[key] = time.time() + hours * 3600
    write_json(AWAY, old)


def standing(goals):
    """[(goal, since when)], so a coach sees which goals have grown old."""
    old = read_json(GOALS, {}); new = {str(g): old.get(str(g), time.time()) for g in goals}
    if new != old: write_json(GOALS, new)
    return list(new.items())


def deaths():
    """Every death that cost XP: when, on which level, and the XP bar before and after."""
    out = []
    for d in imports.deaths():
        a, b = (totals.xp(d['level'], d[k]) for k in ('before', 'after'))
        if a is not None and b is not None: out.append(dict(d, was=a, now=b, text=f"Died: the XP bar of level {d['level']} went from {a:g}% to {b:g}%"))
    return out


def pace(stays, c, start, died=()):
    """XP per hour of real play and the time to the next level: dict(rate in % of this level, left in seconds, from_xp), as far as known.
    died: the deaths in maps, by the game's log."""
    rows, lv, have = read_json(XPLOG, []), c.get('level') or 1, c.get('experience') or 0
    if c.get('logged'): rows.append([c['logged'], lv, have])  # a level up is an exact point too
    table = totals.xp_table()
    first = next((r for r in reversed(rows) if r[0] <= start), None) or next((r for r in rows), None)
    out = dict(rate=None, left=None, from_xp=(totals.xp(lv, first[2]) if first[1] == lv else 0) if first else None)
    if not first or lv + 1 not in table or not rows: return out
    # the last hour of play says more than the whole evening
    base = next((r for r in reversed(rows) if r[0] >= first[0] and gamelog.played(stays, r[0], rows[-1][0]) >= 3600), first)
    window = [r for r in rows if r[0] >= base[0]]
    steps = [(b[0], gamelog.played(stays, max(a[0], start), b[0]), b[2] - a[2]) for a, b in zip(window, window[1:])]
    # a stretch with a death says nothing about the pace. Less XP than one import ago gives it away, but a fast hour can hide
    # the loss: then it is the slowest stretch the server reported in the quarter of an hour after it
    for at in died:
        near = [s for s in steps if at <= s[0] <= at + 900]
        if near and min(s[2] for s in near) >= 0: steps.remove(min(near, key=lambda s: s[2] / max(s[1], 1)))
    steps = [s for s in steps if s[2] >= 0]
    seconds, gained = sum(s[1] for s in steps), sum(s[2] for s in steps)
    if seconds >= 480 and gained > 0: out.update(rate=round(100 * gained / (table[lv + 1] - table[lv]) * 3600 / seconds, 1), left=round((table[lv + 1] - have) * seconds / gained))
    return out


def playing(c, s):
    """This session for the page, from the game's own log: where the character is, maps, deaths, XP per hour."""
    if not s: return None
    s = dict(s); stays = s.pop('mine'); s.pop('stays')
    s.update(pace(stays, c, s['start'], [d['at'] for d in s['deaths'] if d['map']]))
    lost, said = deaths(), diary.answers()
    for d in s['deaths']:  # what it cost is known after the next import
        hit = next((x for x in lost if 0 <= x['at'] - d['at'] < 600), None)
        if hit: d['lost'] = round(hit['was'] - hit['now'], 1)
        why = said.get(round(d['at']))
        if why: d['why'], d['taught'] = diary.CAUSES[why], diary.taught(why)
    return s


SHOW_HEAD = 25 * 60  # seconds a heads-up stays before it makes room


def farm_area(play):
    """The area level of the maps in this session. 65 is the lowest map there is."""
    return max((play or {}).get('area') or 65, 65)


def heads(c, jobs, play, act, ahead, area, res, busy=False):
    """Heads-ups that fit the level and the moment, best first. Only in town: between monsters there are other things to do.

    A dict per line: key, a (what), b (why), hunt (what a click looks for on the market) or None. busy: a step card is up, one thing at a time."""
    if busy or not play or not play['here'] or not play['here']['town'] or time.time() - play['last'] > 6 * 3600: return []
    out, lv, market = [], c.get('level') or 1, core.market_on()
    for j in jobs:
        if j['key'].startswith('base:'): out.append(dict(key='head:' + j['key'], a=j['a'], b=j['b'], hunt=dict(slot='weapon', want=[], must={}) if market and 'next level' not in j['b'] else None))
    if act < ahead < core.ENDGAME + 1:
        low = sorted((r for r in res if r['under'] >= 10 and r['element'] != 'Chaos'), key=lambda r: -r['under'])
        if low: out.append(dict(key=f'head:next:{ahead}', a=f"{acts.act_name(ahead)[0].upper()}{acts.act_name(ahead)[1:]} takes 10% off every element", b=f"{low[0]['element']} would be {low[0]['real']}% then, {low[0]['goal']}% is a good number", hunt=None))
    if act < core.ENDGAME and area and acts.level_against(lv, area)[0] == 'high':
        out.append(dict(key=f'head:move:{area}', a='You are far enough for the next area', b=f'Level {lv} in areas of level {area}: monsters give little XP now', hunt=None))
    cap = gamelog.gem_cap(play['area'])
    if act >= core.ENDGAME and cap and cap < 20:
        need, opens = next(a for a, g in gamelog.GEM_DROPS if g == cap + 1), todo.tables.load()['levels']
        if len(opens) > cap and opens[cap] <= lv and need - play['area'] <= 5 and any(j['key'].startswith('level:') for j in jobs):
            out.append(dict(key=f'head:maps:{cap + 1}', a='Try higher maps', b=f"From area level {need} on gem {cap + 1} should drop, yours are {play['area']}", hunt=None))
    f = read_json(FILTER, None)
    if f and f.get('key'): out.append(dict(key=f['key'], a=f.get('a') or 'Your loot filter can follow your gear', b=f['b'], hunt=None, filter=True))
    tips = farm.tips(farm_area(play), jobs) if act >= core.ENDGAME else []
    out += tips[:1]
    for x in ((trends.signals() or {}).get('sell') or [])[:1] if act >= core.ENDGAME else []:
        out.append(dict(key='head:sell:' + x['name'], a=f"Sell your {x['n']} {x['name']}", b=f"{-x['week']}% down in a week, {x['worth']:.0f} Exalted for all of them", hunt=None))
    import shop
    out += [dict(key=n['key'], a=n['a'], b=n['b'], hunt=None) for n in shop.nudges()[:1]]
    for j in jobs:
        if j.get('hunt') and market: out.append(dict(key='head:' + j['key'], a=j['a'], b=j['b'], hunt=j['hunt']))
        elif j['key'].startswith('reward:'): out.append(dict(key='head:' + j['key'], a='You left something behind', b=f"{j['a']}. {j['b']}", hunt=None))
    out += tips[1:]
    old, gone, t = read_json(HEADS, {}), away(), time.time()
    first = {h['key']: old[h['key']] if h['key'] in old and old[h['key']] >= play['start'] else None for h in out}
    left = [h for h in out if h['key'] not in gone and (not first[h['key']] or t - first[h['key']] < SHOW_HEAD)]
    if left and not first[left[0]['key']]: write_json(HEADS, {**{k: v for k, v in old.items() if t - v < 7 * 86400}, left[0]['key']: t})  # only the one that is on the screen starts to count
    return left


def build(note=None):
    newest = imports.newest()
    if not newest: raise SystemExit(f'There is no import of {core.character()} yet. {sync.advice() or sync.BY_HAND}' if core.character() else core.not_ready())
    snaps = imports.snapshots(); c, (plan, broken) = character.load(newest), load_plan()
    session = gamelog.session(); act, ahead = where(c, plan, session); area = field(session, c, act)
    cls = character.class_of(c); n, later = totals.numbers(c, cls, act), totals.numbers(c, cls, ahead)
    alloc = character.allocated(c)
    wants = [w for w in plan.get('next_passives') or [] if isinstance(w, dict) and w.get('target')]
    routes, taken = [], set(alloc)
    for w in wants:
        routes.append(route(taken, w, cls))
        if len(wants) > 2: taken |= set(routes[-1]['ids'])  # a road in order: each one starts where the one before it ended
    if not any(r['found'] and not r['done'] for r in routes):  # nobody set a target, or all of them are taken
        routes += [dict(route(alloc, w, cls), suggested=True) for w in read_json(SUGGEST, {}).get('take') or [] if w['target'] not in core.profile()['build']['rejected']]
    spare, need = acts.QUEST_POINTS[-1] - totals.quest_points(c), 0  # campaign points still to come, or not spent yet
    for r in routes:
        need = need + r['points'] if len(wants) > 2 else r['points']
        r['level'] = (c.get('level') or 1) + max(need - spare, 0)
    skills, gear = worn(c, plan); hero = totals.ahead(c)
    play, hits = playing(hero, session), pool(act); gains, seen = (hits or {}).get('gains') or {}, (hits or {}).get('seen') or {}
    for r in routes:
        key = 'node:' + r['target']; r['gains'] = facts.told(gains.get(key), seen.get(key)); r['gain'] = ', '.join(r['gains'])
        r['waste'] = facts.wasted(seen.get(key)); r['dead'], r['side'] = facts.dead(lines_of(r), gains, seen)
    rated, kept = slots.order(c, later, cls, ahead, gains, slots.just_bought(snaps, c), seen)
    jobs = to_do(c, plan, cls, act, ahead, snaps, (skills, gear), next((r['target'] for r in routes if r['found'] and not r['done']), None), area, gains, rated, cap := gamelog.gem_cap(play['area'] or area) if play else None)
    hidden, wrong = away(), [f"The plan names a passive that does not exist or cannot be reached: {r['target']}" for r in routes if not r['found']]
    every, jobs, card = jobs, todo.ranked(jobs, gains, [hits['first']] + core.profile()['build']['main_skills'][:1] if hits and hits.get('first') else (), seen), board(plan, gear)
    open_ = [j for j in jobs if j['key'] not in hidden]
    say = lambda j: j['a'] + (f": {j['b']}" if j['b'] else '') + (f" ({j['gain']})" if j.get('gain') else '')
    nodes = reference.nodes()
    return dict(
        character=dict(name=c.get('name'), cls=cls, ascendancy=character.ascendancy_of(c), level=hero.get('level'), xp=totals.xp(hero.get('level'), hero.get('experience')), logged=hero.get('logged')),
        import_time=os.path.getmtime(newest), snapshot=os.path.relpath(newest, core.hero()), note=note, plan_error=broken, act=act, act_name=acts.act_name(act), ahead=ahead, ahead_name=acts.act_name(ahead), area=area,
        penalty=n['penalty'], resistances=n['resistances'], later=later['resistances'] if ahead != act else None, lost=next((d['was'] for d in deaths()[-1:] if d['after'] == hero.get('experience')), None), pool=hits, session=play, open=every,
        spirit=n['spirit'], attributes=n['attributes'], lights=lights(n, skills, c.get('level') or 1, cap, hidden), tight=totals.tight(n), passive_count=len(alloc), notables=sorted(reference.display(i, cls)[0] for i in alloc if i in nodes and nodes[i]['notable']),
        skills=skills, gear=gear, uncounted=draft.missing(c), routes=[r for r in routes if r['found'] and not r['done']], done=[r['target'] for r in routes if r['done']], map=tree_map(c), jobs=open_,
        traps=wrong + [say(j) for j in open_ if j['kind'] == 'fix' or j['kind'] != 'done' and j['key'].startswith(('socket:', 'campaign', 'empty:'))], todo=[say(j) for j in open_ if j['kind'] != 'done'], away=[say(j) for j in jobs if j['key'] in hidden],
        goals=standing(plan.get('goals') or []), heads=heads(hero, open_, play, act, ahead, area, later['resistances'], bool(card) and card['kind'] == 'step'), hunting=next((h for h in [read_json(HUNTING, {})] if time.time() - h.get('at', 0) < 90), None),
        sound=core.settings()['display']['sound'], hourly=core.settings()['display']['hourly'], market=core.market_on(), said=said(plan), board=card, coach=watching(), auto=sync.status(), journal=journal(snaps, muted(plan)), swaps=rated, kept=kept, rates=prices.rates() if act >= core.ENDGAME else None, signals=trends.signals() if act >= core.ENDGAME else None, zone=core.settings()['you']['time_zone'])


# ---------- for the coach ----------

def capped(r): return '' if r['immune'] else ' (capped)' if not r['short'] else f" ({r['under']} short of {r['goal']})" if r['under'] else ''


def markdown(s):
    c, sp, p = s['character'], s['spirit'], core.profile()
    L = [f"# NOW: {c['name']}, level {c['level']} {c['ascendancy'] or c['cls']}", '', 'Written by `tools/now.py`. Do not edit: changes would be overwritten. Choices live in `plan.json`, the build in `build.toml`, both next to this file.', '',
         f"- **Where:** {s['act_name']}" + (f", areas of level {s['area']}" if s['area'] else '') + (f". Gear is judged for {s['ahead_name']} already" if s['ahead'] != s['act'] else ''),
         *([f"- **Build:** {p['build']['summary']}"] if p['build']['summary'] else []),
         f"- **Import:** {core.local(s['import_time']):%b %d}, {core.when(s['import_time'])} (`{s['snapshot']}`)" + (f". Newer file ignored: {s['note']}" if s['note'] else ''),
         f"- **XP:** level {c['level']} since {clock(c['logged'])} by the game's log, the import is still behind" if c['logged'] else f"- **XP:** {c['xp']}% into level {c['level']}" if c['xp'] is not None else '- **XP:** unknown',
         f"- **Resistances in {s['act_name']}** ({s['penalty']}% elemental): " + ', '.join(totals.said(r) + capped(r) for r in s['resistances']),
         *([f"- **Resistances in {s['ahead_name']}**, hunts and the slot list count with these: " + ', '.join(totals.said(r) + capped(r) for r in s['later'])] if s['later'] else []),
         *([f"- **What the character survives** (Path of Building's engine, the game may differ a little): {s['pool']['life']} Life, {s['pool']['es']} Energy Shield, {s['pool']['armour']} Armour, {s['pool']['evasion']} Evasion. Biggest hits: " + ', '.join(f"{k} {facts.hit(s['pool'][k])}" for k in ('fire', 'cold', 'lightning', 'chaos', 'physical'))
             + (f". Damage is measured on {s['pool']['first']}" + (', minions included' if s['pool'].get('minions') else '') if s['pool'].get('first') else '')] if s['pool'] and not s['pool']['old'] else []),
         f"- **Spirit:** {sp['reserved']} of {sp['total']} reserved, **{sp['spare']} spare**",
         *[f"- **Attributes, weapon set {x['set']}** (have, highest need): " + ', '.join(f"{k} {v} of {x['need'][k]}" for k, v in x['have'].items()) for x in s['attributes'] if x['have']], *[f'- **No room:** {x}' for x in s['tight']], '', '## Next passives']
    for r in s['routes']:
        L.append(f"- **{r['target']}**, {r['points']} point{'s' if r['points'] != 1 else ''}, done at level {r['level']}, {r['where']}. {r['why']}" + (f". Path of Building says {r['gain']}" if r['gain'] else '') + wasted(r))
        L += [f"  {k}. {st['name']}: {'; '.join(st['stats'])}" for k, st in enumerate(r['steps'], 1)]
    if not s['routes']: L.append(f'- Nothing planned. `{core.CMD} tree` finds the best notables near, `{core.CMD} plan next "Name"` puts one on the page.')
    if s['done']: L.append(f"- Already allocated, so remove from the plan: {', '.join(s['done'])}")
    L += ['', '## Skills']
    for k in s['skills']:
        extra = (f", +{k['quality']}% quality" if k['quality'] else '') + (f", {k['spirit']} Spirit" if k['spirit'] else '') + (f", **{k['empty']} EMPTY**" if k['empty'] else '')
        L.append(f"- **{k['name']}** level {k['level']}{extra}: {', '.join(x['name'] for x in k['supports']) or 'no supports'}")
    L += ['', '## Gear'] + [f"- {g['label']}: **{g['name']}**{' ' + g['base'] if g['base'] != g['name'] else ''}" + (f", +{g['quality']}% quality" if g['quality'] else '') + (f", {g['dps']} DPS" if g['dps'] else '')
                            + (f". {'; '.join(m.replace(chr(10), ', ') for m in g['mods'])}" if g['mods'] else '') + (f". Socketed: {', '.join(g['runes'])}" if g['runes'] else '') for g in s['gear']]
    L += ['', '## Which slot to replace first (where an ordinary good item helps most, a hunt can use these words)']
    L += [f"{k}. {r['slot']}: " + (f"an ordinary good one brings {', '.join(r['facts'])}. " if r['facts'] else '') + f"Now: {r['gives']}" + (f". A new one has to bring {' and '.join(r['needs'] + r['keep'])}" + (f", or gem level {r['gems']} stays closed" if r['gems'] else '') if r['needs'] or r['keep'] else '') + ('. New, so leave it for now' if r['new'] else '') for k, r in enumerate(s['swaps'], 1)]
    L += [f"- Leave alone: {k['slot']}, {k['why']}" for k in s['kept']] + ['- Not rated: charms, flasks, jewels']
    L += ['', f"## Notables allocated ({s['passive_count']} passives in total)", ', '.join(s['notables']) or 'none yet']
    L += ['', '## To do (the page shows a few at a time, they take turns)'] + [f'- {t}' for t in s['todo']] + [f'- Clicked away, so leave it alone: {t}' for t in s['away']]
    return '\n'.join(L + ['', '## Latest changes'] + [f"- {clock(j['at'])}: {j['text']}" for j in s['journal']]) + '\n'


def refresh():
    """Keep a new import if there is one, rewrite NOW.md, return the state."""
    _, reason = imports.save(); newest = imports.newest()
    if newest:
        c, at, rows = character.load(newest), os.path.getmtime(newest), read_json(XPLOG, [])
        if not rows or at > rows[-1][0] and [c.get('level'), c.get('experience')] != rows[-1][1:]: write_json(XPLOG, (rows + [[round(at), c.get('level'), c.get('experience')]])[-600:])
    s = build(reason); text = markdown(s)
    try:
        with open(core.NOW_MD, encoding='utf-8') as f: old = f.read()
    except OSError: old = None
    if text != old: core.write_text(core.NOW_MD, text)
    return s


def unseen(mark=True):
    """What changed since a coach last looked: (list of changes, effect on the totals, time they last looked at)."""
    snaps = imports.snapshots() or [imports.newest()]
    seen = read_json(SEEN, {}).get('snapshot')
    old = next((p for p in snaps if os.path.basename(p) == seen), snaps[-2] if len(snaps) > 1 else snaps[-1])
    found, effect = [], []
    if old != snaps[-1]:
        a, b, plan = character.load(old), character.load(snaps[-1]), load_plan()[0]
        found = [e for e in character.changes(a, b) if e['kind'] != 'xp' and not about(e, muted(plan))]
        cls, act = character.class_of(b), where(b, plan)[0]
        effect = totals.effects(totals.numbers(a, cls, act), totals.numbers(b, cls, act))
        gained = (b.get('level') or 0) - (a.get('level') or 0)
        if gained > 0 and totals.spent_points(b) - totals.spent_points(a) < gained: effect.append('A passive point from the level up is not spent yet')
    if os.path.exists(SEEN): found += [dict(kind='death', text=f"Died in {d['where'] or 'an area'} at {clock(d['at'])}") for d in (gamelog.session() or {}).get('deaths', []) if d['at'] > os.path.getmtime(SEEN)]
    if mark: write_json(SEEN, {'snapshot': os.path.basename(snaps[-1])})
    return found, effect, os.path.getmtime(old)


def many(n, word): return f"{n} {word}{'s' * (n != 1)}"


def standing_now(s, short=False):
    """Where the character is right now, in a few lines. short: without what to do next, a card has it."""
    c, p, x = s['character'], s['session'], s['pool']
    L = [f"NOW: level {c['level']}, {s['act_name']}, " + (f"since {clock(c['logged'])} by the game's log, the server is still behind. " if c['logged'] else f"{c['xp']}% in. ") + ', '.join(totals.said(r, 'shown') for r in s['resistances']) + f". Spirit left {s['spirit']['spare']}"
         + (f". {x['life']} Life, {x['es']} Energy Shield, biggest hit survived: physical {x['physical']}, chaos {facts.hit(x['chaos'])}, elemental {min(x[k] for k in ('fire', 'cold', 'lightning'))}" if x and not x['old'] else '') + '.']
    if p and p['here'] and time.time() - p['last'] < 6 * 3600:
        L.append(f"PLAYING: in {p['here']['name']} (area level {p['here']['level']}) since {clock(p['here']['since'])}. This session: {many(p['played'] // 60, 'minute')}, " + (f"{many(p['maps'], 'map')}, " if s['act'] >= core.ENDGAME else '') + many(len(p['deaths']), 'death')
                 + (f", {p['rate']}% XP an hour, next level in {many(p['left'] // 60, 'minute')} of play" if p['rate'] else '') + (f". Gems up to level {gamelog.gem_cap(p['area'] or s['area'])} should drop there" if p['area'] or s['area'] else '') + '.')
    if short: return '\n'.join(L)
    if s['routes']: r = s['routes'][0]; L.append(f"NEXT PASSIVE: {r['target']}, {many(r['points'], 'point')}, {r['where']}." + (f" Path of Building says {r['gain']}" if r['gain'] else '') + wasted(r) + ('.' if r['gain'] or wasted(r) else ''))
    if s['board'] and s['board']['kind'] == 'step': L.append(f"STEP CARD: at {s['board']['n']} of {s['board']['of']}: {s['board']['do']}")
    if s['heads']: L.append(f"HEADS-UP on the page now: {s['heads'][0]['a']}: {s['heads'][0]['b']}")
    return '\n'.join(L + ['TO DO, best first: ' + ('; '.join(s['todo'][:5]) or 'nothing, all is well')])


PARTS = dict(road='Next passives', skills='Skills', gear='Gear', slots='Which slot', notables='Notables', todo='To do', changes='Latest changes')


def parts(text, names):
    """The asked parts of NOW.md, so a coach does not read all of it for one ring."""
    if 'all' in names: return text
    want = [PARTS.get(n.strip(), n.strip()) for n in names]
    return '\n'.join('## ' + x for x in text.split('\n## ')[1:] if any(x.lower().startswith(h.lower()) for h in want))


def uncounted(s):
    if not s['uncounted']: return ''
    return (f"NOT COUNTED: the character makes {', '.join(f'{k} ({v})' for k, v in s['uncounted'].items())}, and the build profile does not know. So nothing that depends on it is measured. In a quiet moment ask the player whether it is there in most "
            f"fights. If so:  {core.CMD} profile --write  counts it as full. If not: a minus in front of its switch in build.toml keeps it off for good.")


def report(s, found, effect, since, short=False):
    """The part a coach reads first. short: without what is broken and what is for the coach alone, the card and private() have that."""
    same_day = core.local(since).date() == core.local(time.time()).date()
    stamp = clock(since) if same_day else f"{core.local(since):%b %d}, {clock(since)}"
    L = [f'CHANGED SINCE YOU LAST LOOKED (import of {stamp}):'] + [f"  - {e['text']}" for e in found] if found else ['NOTHING NEW since you last looked.']
    if effect: L += ['WHAT IT DID:'] + [f'  - {x}' for x in effect]
    if short: return '\n'.join(L + ([f"  - {s['plan_error']}"] if s['plan_error'] else []))
    if s['traps'] or s['tight'] or s['plan_error']: L += ['TRAPS:'] + [f'  - {x}' for x in ([s['plan_error']] if s['plan_error'] else []) + s['traps'] + s['tight']]
    if s['uncounted']: L.append(uncounted(s))
    old = [f'  - "{g}", since {clock(at)}' for g, at in s['goals'] if time.time() - at > 2 * 3600]
    if old: L += [f'GOALS THAT HAVE STOOD FOR HOURS. Done, dropped or still right? Give one that can be finished in this session ({core.CMD} plan done "..."  and  plan goal "..."):'] + old
    return '\n'.join(L)


def ring(s, news, wrong):
    """Text for the coach when something needs the player."""
    return '\n'.join(['SOMETHING NEEDS THE PLAYER:'] + [f'  - {x}' for x in wrong] + [report(s, *news), standing_now(s), '',
        f'{core.name()} is playing. Send ONE short message, under 40 words, warm and plain: what is wrong and the one thing that fixes it. No recap, no list. Put the\n'
        f'same thought on the page, under 90 characters:  {core.CMD} plan say "..."  and look with  {core.CMD} plan  whether the rest there still holds. For more: {core.CMD} now --show gear (or road, skills, all).'])


AGAIN = f'Last step, every time: start  {core.CMD} now --watch  again as a background command that wakes you when it ends.'
PATIENCE = 420  # seconds something may stay broken before a coach is woken: it may be in work already, and a new point is often spent at once


def alarms(s):
    """What is broken for longer than a moment and nobody was woken for yet. Everything else is on the page, for free."""
    old, t = read_json(ALARMS, {}), time.time()
    wrong = {j['key']: j['a'] + (f": {j['b']}" if j['b'] else '') for j in s['jobs'] if j['kind'] == 'fix'}
    good, step = old.get('good', []) if old.get('act') == s['act'] else [], 3 if s['act'] >= core.ENDGAME else 10  # a new act lowers everything, that is no alarm
    three = [r for r in s['resistances'] if r['element'] != 'Chaos']
    wrong.update({f"fell:{r['element']}": f"{r['element']} Resistance fell under {'the cap' if r['goal'] >= r['cap'] else 'what this act asks for'}: {r['real']}%" for r in three if r['under'] >= step and r['element'] in good})
    good = sorted({r['element'] for r in three if not r['under']} | {e for e in good if f'fell:{e}' in wrong})
    new = {k: dict(old.get(k) or dict(since=t, told=False)) for k in wrong}
    due = [k for k, v in new.items() if not v['told'] and t - v['since'] >= PATIENCE]
    for k in due: new[k]['told'] = True
    new.update(good=good, act=s['act'])
    if new != old: write_json(ALARMS, new)
    return [wrong[k] for k in due]


def news():
    """(state, changes, what is wrong) when a coach should speak, otherwise None. Marks it as seen."""
    s = refresh(); wrong = alarms(s)
    return (s, unseen(), wrong) if wrong else None


def wished():
    """The player clicked "Find one" on the page: once, for the coach."""
    w = read_json(WISH, {})
    if not w.get('slot') or w.get('told') or time.time() - w.get('at', 0) > 1800: return None
    write_json(WISH, dict(w, told=True))
    return f"{core.name().upper()} CLICKED \"FIND ONE\" FOR: {w['slot']}. Start with  {core.CMD} hunt {w['slot']}  and do what it says. Found something you would buy yourself? {core.CMD} hunt show <id> --why \"...\"  puts it on the page. Nothing worth it is a good answer too: say so in one sentence."


def shop_news():
    """What the looks at the market say about the player's shop, each word once."""
    import shop
    told = shop.verdicts(); return 'THE SHOP BOOK HAS A WORD ON A PRICE. Tell the player, one line each, and what to do:\n  ' + '\n  '.join(told) if told else None


def watch():
    """Wait without a word until something needs the player. The newest watcher wins."""
    me, end = f'{os.getpid()}-{time.time():.0f}', time.time() + 12 * 3600
    if imports.newest() and not os.path.exists(SEEN): unseen()
    write_json(WATCH, {'id': me, 'beat': time.time()})
    live, looked = None, 0
    while time.time() < end:
        if read_json(WATCH, {'id': me}).get('id') != me: return print('Another chat is watching now. End your turn without writing a message, and do not start the watcher again.')
        write_json(WATCH, {'id': me, 'beat': time.time()})
        if roster.switched(): return print(f"{core.name()} plays another character now: {core.settings()['you']['playing']}. Do not write a message. Run  {core.CMD} start , read the HANDOFF.md it names, then start the watcher again.")
        if told := wished(): return print(told + '\n' + AGAIN)
        if told := shop_news(): return print(told + '\n' + AGAIN)
        stamp = os.path.getmtime(core.answers()) if os.path.exists(core.answers()) else 0
        if stamp != live:
            _, reason = imports.save()
            if not (reason and 'still writing' in reason): live = stamp
        if imports.newest() and time.time() - looked >= 60:
            looked = time.time(); found = news()
            if found: return print(ring(*found) + '\n' + AGAIN)
            import patch, pc  # the log was read just now, so this costs one small file of Steam
            if told := patch.ring(gamelog.session(), pc.game_open()): return print(told + '\n' + AGAIN)
        time.sleep(5)
    print('Nothing happened for 12 hours. End your turn without writing a message.')


OLD = 20  # minutes from which the age of an import is worth a word


def about_the_filter():
    """What to ask the player about the loot filter, each thing once in half a day: a coach who asks with every card is a nuisance."""
    import loot_filter
    try: q = loot_filter.question()
    except (Exception, SystemExit): return None  # it is no reason to stay without a card
    told = {k: at for k, at in read_json(FILTER_ASKED, {}).items() if time.time() - at < 12 * 3600}
    if not q or q[0] in told: return None
    write_json(FILTER_ASKED, {**told, q[0]: time.time()}); return q[1] + '.'


def private(s, trouble):
    """What only the coach needs, in one block with a name, so that nobody reads it out to the player."""
    age = round((time.time() - s['import_time']) / 60); state = s['auto']['state']; by_hand = state == 'manual'; L = []
    if age >= OLD or state in ('login', 'signing', 'error', 'off'):
        L.append(f"The import is {many(age, 'minute')} old." + (f" Note: {s['note']}." if s['note'] else '') + (' Ask for a new one only when gear, a gem or a level changed since.' if by_hand else '') + (' ' + sync.advice(s['auto'])).rstrip())
    if trouble: L.append(f'The numbers could not be worked out: {trouble}')
    if s['uncounted']: L.append(uncounted(s))
    if not core.settings()['you']['input']: L.append(f'Ask first of all: a gamepad, or mouse and keyboard? Then  {core.CMD} start --plays gamepad  (or keyboard), and word every step for that.')
    import night
    if first := night.morning(): L.append(first)
    if ask := diary.to_ask(): L.append(ask)
    if ask := about_the_filter(): L.append(ask)
    if not s['coach']: L.append(f'Your watcher is not running. {AGAIN}')
    return 'NOTES FOR YOU, never read them out:\n' + '\n'.join(f'  - {x}' for x in L) if L else ''


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py now', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for x in ('peek', 'card', 'watch', 'check', 'ring-test'): ap.add_argument('--' + x, action='store_true')
    ap.add_argument('--show', default=''); a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    if a.watch: return watch()
    if a.ring_test: time.sleep(20); return print(f'RING TEST: you were woken by a background command that ended. Tell {core.name()} in one line that your wake-up works.')
    imports.save()
    if a.check:
        found = news()
        return print(ring(*found) if found else 'NOTHING TO SAY. Nothing is broken and no point stands unspent. End your turn now and do not write a message.')
    if not a.peek: sync.import_now()
    imports.save(); trouble = count_again(); s = refresh()
    print(report(s, *unseen(mark=not a.peek), short=a.card)); print(standing_now(s, a.card))
    if a.card: import card; return print('\n' + '\n\n'.join(filter(None, [card.standing(s), private(s, trouble)])))
    print(f"The import is {many(round((time.time() - s['import_time']) / 60), 'minute')} old." + (f" Note: {s['note']}." if s['note'] else '') + (' ' + sync.advice(s['auto'])).rstrip())
    if trouble: print(f'The numbers could not be worked out: {trouble}')
    if not s['coach']: print(f'Your watcher is not running. {AGAIN}')
    print('\n' + parts(markdown(s), a.show.split(',')) if a.show else f"For more: --show {', '.join(PARTS)} or all.")


if __name__ == '__main__': main()
