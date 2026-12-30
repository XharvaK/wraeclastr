#!/usr/bin/env python3
"""The reference database, 1.0 and later: passives with the names of each class, ways through the tree, gems, supports, bases.

  coach.py db search "Wind Blast" [--kind skill|support|node|base|unique|area|genesis] [--class Witch]
  coach.py db supports "Raise Zombie" [--max-tier 3]     every support that fits, by Path of Building's own rules
  coach.py db gem "Brutality II"
  coach.py db path "Lord of Horrors"                     the way there from the tree of the last import
  coach.py db notables --max 5 [--grep minion]           notables near the tree of the last import
  coach.py db rewards                                    the lasting quest rewards of the campaign, act by act
  coach.py db genesis currency [--grep catalyst]         the Genesis Tree of Breach: a womb's notables and how many points away they are

The class is the one of the character in the build profile unless --class says another one. Passive names differ between classes, so never
give a name without the right class. Path of Building approximates which supports fit minions and a few special skills.
"""
import argparse, json, os, pathlib, re, sqlite3, sys, threading
from collections import defaultdict, deque

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402

_kept = {}
_kept_lock = threading.RLock()


def connect():
    if not os.path.exists(core.DB): raise SystemExit(f'The reference database is not there yet. Build it: {core.CMD} update')
    return sqlite3.connect(pathlib.Path(core.DB).as_uri() + '?mode=ro', uri=True, check_same_thread=False)


def rows(sql, *args):
    db = connect()
    try: return db.execute(sql, args).fetchall()
    finally: db.close()


def _tree():
    with _kept_lock:
        at = core.stamp(core.DB) or connect()
        if _kept.get('at') != at:
            nodes, adj = {}, defaultdict(set)
            for i, name, stats, notable, keystone, mastery, socket, attribute, quest, asc, asc_id, start, lock, x, y, other, choices in rows('SELECT * FROM nodes'):
                nodes[i] = dict(id=i, name=name, stats=json.loads(stats), notable=bool(notable), keystone=bool(keystone), mastery=bool(mastery), socket=bool(socket), attribute=bool(attribute), quest=bool(quest),
                                ascendancy=asc, ascendancy_id=asc_id, start=json.loads(start) if start else [], lock=json.loads(lock) if lock else None, x=x, y=y, other=json.loads(other) if other else {}, choices=json.loads(choices) if choices else [])
            for a, b in rows('SELECT a, b FROM edges'): adj[a].add(b); adj[b].add(a)
            _kept.update(at=at, nodes=nodes, adj=adj, classes={n: dict(str=s, dex=d, int=i, ascendancies={a['id']: a['name'] for a in json.loads(x)}) for n, s, d, i, x in rows('SELECT * FROM classes')})
        return _kept


def nodes(): return _tree()['nodes']
def adj(): return _tree()['adj']
def classes(): return _tree()['classes']


def ascendancy(code):
    """The name of 'Witch1' and the like, '' for somebody who has not ascended."""
    return next((c['ascendancies'][code] for c in classes().values() if code in c['ascendancies']), '')


def display(i, cls):
    """(name, stats) of a passive as this class sees it in the game."""
    n = nodes()[i]
    o = n['other'].get(cls) or n
    return o['name'], o['stats']


def find(name, cls):
    """Ids of the passives with this name for this class. Ascendancy passives count too."""
    all_ = nodes()
    if str(name).isdigit(): return [int(name)] if int(name) in all_ else []
    low = str(name).strip().lower()
    return [i for i, n in all_.items() if ((n['other'].get(cls) or n)['name'] or '').strip().lower() == low]


def usable(i, alloc, cls):
    """Can a road of this character go through that passive?"""
    return _usable(nodes()[i], alloc, cls)


def _usable(n, alloc, cls):
    if n['ascendancy_id'] or n['mastery'] or n['quest'] or not n['name']: return False
    if n['start']: return cls in n['start']
    lock = n['lock']
    return not lock or bool(set(lock.get('nodes') or []) & alloc)


def distances(alloc, cls):
    """({passive: points}, {passive: the one before it}) from what is allocated."""
    all_, ways = nodes(), adj(); alloc = set(alloc); start = alloc | {i for i, n in all_.items() if cls in n['start']}
    far, before, line = dict.fromkeys(start, 0), dict.fromkeys(start), deque(sorted(start))
    while line:
        u = line.popleft()
        for v in sorted(ways[u]):
            if v in far or not _usable(all_[v], alloc, cls): continue
            far[v], before[v] = far[u] + 1, u; line.append(v)
    return far, before


def walk(before, i):
    out = []
    while before.get(i) is not None: out.append(i); i = before[i]
    return out[::-1]


def path(alloc, target, cls):
    """The passives to take, in order. [] when it is there already, None when there is no way."""
    far, before = distances(alloc, cls)
    return [] if target in set(alloc) else walk(before, target) if target in far else None


def near(alloc, cls, most, least=1):
    """{id: (name, road)} of every notable and keystone within that many points."""
    alloc = set(alloc); far, before = distances(alloc, cls)
    return {i: (display(i, cls)[0].strip(), walk(before, i)) for i, d in far.items() if least <= d <= most and i not in alloc and (nodes()[i]['notable'] or nodes()[i]['keystone'])}


# ---------- for the coach ----------

def me():
    """(allocated passives, class) of the last import, or nothing."""
    import character, imports
    p = imports.newest()
    c = character.load(p) if p else None
    return (character.allocated(c), character.class_of(c)) if c else (set(), core.profile()['character']['class'])


def main(argv=None):
    import genesis
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py db', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('search', 'supports', 'gem', 'path', 'notables', 'rewards', 'genesis')); ap.add_argument('query', nargs='?', default='')
    ap.add_argument('--kind', default='any'); ap.add_argument('--class', dest='cls'); ap.add_argument('--max-tier', type=int, default=5); ap.add_argument('--max', type=int); ap.add_argument('--grep')
    a = ap.parse_args(argv)
    alloc, mine = me(); cls = a.cls or mine
    if cls and cls not in classes(): raise SystemExit(f"There is no class {cls}. The classes: {', '.join(sorted(classes()))}")
    tell = lambda i: f"{display(i, cls)[0]}{' [keystone]' if nodes()[i]['keystone'] else ' [notable]' if nodes()[i]['notable'] else ''}: {'; '.join(display(i, cls)[1])}"
    if a.what == 'search':
        q, kind = f'%{a.query}%', a.kind
        if kind in ('any', 'skill', 'support'):
            for k, n, tier, tags, weapon in rows("SELECT kind, name, tier, tags, weapon FROM gems WHERE (name LIKE ? OR tags LIKE ? OR description LIKE ?) AND (? = 'any' OR kind = ?) ORDER BY kind, tier, name", q, q, q, kind, kind):
                print(f'[{k}] {n}, tier {tier} ({tags})' + (f', weapon: {weapon}' if weapon else ''))
        if kind in ('any', 'unique'):
            for n, b in rows('SELECT DISTINCT name, base FROM uniques WHERE name LIKE ? OR text LIKE ? ORDER BY name', q, q): print(f'[unique] {n} ({b})')
        if kind in ('any', 'base'):
            for n, t, lv in rows('SELECT name, type, level FROM bases WHERE name LIKE ? ORDER BY type, level', q): print(f'[base] {n} ({t}, from level {lv})')
        if kind in ('any', 'area'):
            for n, act, lv, m in rows('SELECT name, act, level, map FROM areas WHERE name LIKE ? ORDER BY level', q): print(f"[area] {n}: {'map' if m else f'Act {act}'}, level {lv}")
        if kind in ('any', 'genesis'):
            for i in genesis.search(a.query): print(f"[Genesis Tree, {genesis.nodes()[i]['womb']} womb] {genesis.tell(i)}")
        if kind in ('any', 'node'):
            if cls: print(f'Passives by their {cls} names:')
            low = a.query.lower()
            for i in sorted(nodes(), key=lambda i: display(i, cls)[0] or ''):
                n = nodes()[i]
                if n['mastery'] or not n['name'] or low not in ' '.join([display(i, cls)[0] or '', *display(i, cls)[1]]).lower(): continue
                print(f'[passive] {tell(i)}' + (f" (ascendancy {n['ascendancy']})" if n['ascendancy'] else '') + (' (locked)' if n['lock'] and not usable(i, alloc, cls) else ''))
    elif a.what == 'gem':
        for n, k, tier, kind, tags, weapon, lv, what in rows('SELECT name, kind, tier, gem_type, tags, weapon, level_req_l1, description FROM gems WHERE name LIKE ? ORDER BY kind, tier', f'%{a.query}%'):
            print(f'{n} [{k}], tier {tier}' + (' (not in the normal uncut list)' if not tier and k == 'support' else f' (needs an uncut {k} gem of level {tier})') + f', {kind}, {tags}' + (f', weapon: {weapon}' if weapon else '') + (f'\n    {what}' if what else ''))
    elif a.what == 'supports':
        found = rows('SELECT g.tier, g.name, g.tags, g.description FROM support_compat s JOIN gems g ON g.name = s.support AND g.kind = \'support\' WHERE s.skill = ? COLLATE NOCASE AND g.tier BETWEEN 1 AND ? ORDER BY g.tier, g.name', a.query, a.max_tier)
        if not found: raise SystemExit(f'Nothing fits "{a.query}", or there is no skill with that name.')
        print(f'{len(found)} supports of tier {a.max_tier} or lower fit {a.query}:')
        for tier, n, tags, what in found: print(f"  tier {tier}  {n} [{tags}] {what or ''}")
    elif a.what == 'path':
        hits, born = find(a.query, cls), [i for i, n in genesis.nodes().items() if n['name'].lower() == a.query.strip().lower()]
        for i in sorted(born, key=lambda i: len(genesis.roads(genesis.nodes()[i]['womb'])[i])): print(f"[Genesis Tree, {genesis.nodes()[i]['womb']} womb] {genesis.tell(i)}\n  {genesis.way(i)}")
        if not hits and not born: raise SystemExit(f'No passive is called "{a.query}" for a {cls}.')
        for i in hits:
            way = path(alloc, i, cls)
            print(tell(i) + ('\n  already allocated' if way == [] else '\n  no way there for this character' if way is None else f"\n  {len(way)} points: " + ', then '.join(display(x, cls)[0] for x in way)))
    elif a.what == 'notables':
        found = near(alloc, cls, a.max or 5)
        for i, (n, way) in sorted(found.items(), key=lambda x: (len(x[1][1]), x[1][0])):
            if not a.grep or re.search(a.grep, tell(i), re.I): print(f'{len(way)}  {tell(i)}')
    elif a.what == 'genesis': genesis.show(a.query or 'currency', a.grep, a.max or 99)
    else:
        import acts
        for act, _, area, do, gives, ids in acts.REWARDS: print(f"Act {act}, {area}: {do}. {gives}" + (' (there)' if set(ids) & alloc else ''))


if __name__ == '__main__': main()
