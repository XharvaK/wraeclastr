#!/usr/bin/env python3
"""Build data/reference.sqlite from your own Path of Building: passives with each class's names, gems, supports, bases, uniques, areas.

  coach.py update            all of it, together with the pictures and the tables (once per patch, after Path of Building was updated)

It only reads Path of Building's folder. The database stays on your PC. Needs the Python package lupa.
"""
import collections, glob, json, math, os, re, sqlite3, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import core  # noqa: E402

VERSION = 1  # raise it when the shape of the database changes: setup and the start of a chat then build it again


def clean(s): return re.sub(r'\[([^\]|]*)\|([^\]]*)\]', r'\2', s).replace('[', '').replace(']', '') if isinstance(s, str) else s


class Lua:
    """Reads Path of Building's data files."""
    def __init__(self):
        import lupa.luajit21 as lupa
        self.kind, self.L = lupa.lua_type, lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False)
        with open(core.pob_file('Data', 'Global.lua'), encoding='utf-8') as f: enum = re.search(r'SkillType = \{(.*?)\n\}', f.read(), re.S)
        self.types = {name: int(v) for name, v in re.findall(r'(\w+)\s*=\s*(\d+)', enum[1])}
        self.L.execute('SkillType = {' + ', '.join(f'{k} = {v}' for k, v in self.types.items()) + '''}
            local zero = {__index = function() return 0 end}
            setmetatable(_G, {__index = function(t, k) local v = setmetatable({}, zero) rawset(t, k, v) return v end})
            bit = {bor = function() return 0 end, band = function() return 0 end, bnot = function() return 0 end}''')

    def python(self, x):
        if self.kind(x) != 'table': return x if not callable(x) else None
        d = {k: self.python(v) for k, v in x.items()}
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)): return [d[i] for i in range(1, len(d) + 1)]
        return {str(k): v for k, v in d.items()}

    def file(self, *path):
        with open(core.pob_file('Data', *path), encoding='utf-8') as f: return self.L.execute(f.read())

    def filled(self, *path, more=0):
        """For the files that are a function which fills a table."""
        t, nothing = self.L.table(), self.L.eval('function() return {} end')
        self.file(*path)(t, *[nothing] * more)
        return self.python(t)


def names(folder, pattern): return sorted(os.path.relpath(p, core.pob_file('Data', folder)) for p in glob.glob(core.pob_file('Data', folder, pattern), recursive=True))


# ---------- the passive tree ----------

def tree():
    """(nodes by id, classes) from Path of Building's tree of the patch."""
    with open(core.pob_file('TreeData', core.tree_version(), 'tree.json'), encoding='utf-8') as f: t = json.load(f)
    con, groups, classes, short = t['constants'], t['groups'], [], {}
    for c in t['classes']:
        classes.append(dict(name=c['name'], str=c.get('base_str'), dex=c.get('base_dex'), int=c.get('base_int'),
                            ascendancies=[dict(id=a.get('internalId') or a.get('id'), name=a.get('name')) for a in c.get('ascendancies') or [] if a.get('name')]))
        short.update({a['name']: a['id'] for a in classes[-1]['ascendancies']})
    known, nodes = {c['name'] for c in classes}, {}
    for k, n in t['nodes'].items():
        if not str(k).isdigit(): continue
        spot = None
        if n.get('group') is not None and n.get('orbit') is not None:
            g, r, a = groups[n['group'] - 1], con['orbitRadii'][n['orbit']], con['orbitAnglesByOrbit'][n['orbit']][n['orbitIndex']]
            spot = g['x'] + math.sin(a) * r, g['y'] - math.cos(a) * r
        options = n.get('options') or {}
        choice = [dict(name=clean(o.get('name')), stats=[clean(s) for s in o.get('stats') or []]) for o in (options if isinstance(options, list) else options.values()) if isinstance(o, dict)]
        other = {c: dict(name=clean(o.get('name') or n.get('name')), stats=[clean(s) for s in o.get('stats') or n.get('stats') or []]) for c, o in options.items() if c in known} if isinstance(options, dict) else {}
        asc = n.get('ascendancyName')
        nodes[int(k)] = dict(name=clean(n.get('name')), stats=[clean(s) for s in n.get('stats') or []], links={int(q['id']) for q in n.get('connections') or [] if str(q['id']).isdigit()},
                             notable=bool(n.get('isNotable')), keystone=bool(n.get('isKeystone')), mastery=bool(n.get('isMastery') or n.get('isOnlyImage')), socket=bool(n.get('isJewelSocket')),
                             attribute=bool(n.get('isAttribute')), quest=bool(n.get('isQuestReward')), ascendancy=asc, ascendancy_id=short.get(asc) or asc, start=n.get('classesStart') or None,
                             lock=n.get('unlockConstraint'), spot=spot, other=other, choice=choice if n.get('isAttribute') or n.get('isQuestReward') or n.get('isMultipleChoice') else [])
    return nodes, classes


# ---------- gems ----------

def matches(check, types, op):
    """Path of Building's little stack language that says which skills a support fits."""
    stack = []
    pop = lambda: stack.pop() if stack else False
    for t in check or []:
        if t == op['OR']: b, a = pop(), pop(); stack.append(a or b)
        elif t == op['AND']: b, a = pop(), pop(); stack.append(a and b)
        elif t == op['NOT']: stack.append(not pop())
        else: stack.append(t in types)
    return any(stack)


def gems(lua):
    """(rows for the table gems, {skill: supports that fit})"""
    skills = {}
    for f in names('Skills', '*.lua'):
        if 'SkillAssets' in f: continue
        skills.update({k: v for k, v in lua.filled('Skills', f, more=3).items() if isinstance(v, dict)})
    rows, active, supports = [], [], []
    for gid, g in lua.python(lua.file('Gems.lua')).items():
        sk, tags = skills.get(g.get('grantedEffectId')) or {}, g.get('tags') or {}
        support = g.get('gemType') == 'Support' or bool(tags.get('support'))
        levels = sk.get('levels') or {}
        first = levels[0] if isinstance(levels, list) and levels else levels.get('1') if isinstance(levels, dict) else None
        rows.append((g.get('name'), 'support' if support else 'skill', g.get('Tier'), g.get('gemType'), g.get('tagString'), g.get('weaponRequirements'), gid, g.get('grantedEffectId'), sk.get('description'),
                     None if support or not first else first.get('levelRequirement'), g.get('reqStr') or 0, g.get('reqDex') or 0, g.get('reqInt') or 0, int('Lineage' in (g.get('tagString') or '')), json.dumps(sorted(k for k, v in tags.items() if v))))
        types = {int(k) for k, v in (sk.get('skillTypes') or {}).items() if v and str(k).isdigit()} if isinstance(sk.get('skillTypes'), dict) else {k for k, v in enumerate(sk.get('skillTypes') or [], 1) if v}
        (supports if support else active).append((g.get('name'), sk, types))
    fits = collections.defaultdict(set)
    for name, sk, types in active:
        if sk.get('cannotBeSupported'): continue
        for other, s, _ in supports:
            if s.get('excludeSkillTypes') and matches(s['excludeSkillTypes'], types, lua.types): continue
            if s.get('requireSkillTypes') and not matches(s['requireSkillTypes'], types, lua.types): continue
            fits[name].add(other)
    return rows, fits


# ---------- items and areas ----------

def bases(lua):
    for f in names('Bases', '*.lua'):
        for key, b in lua.filled('Bases', f).items():
            if not isinstance(b, dict): continue
            name, need = b.get('name') or key, b['req'] if isinstance(b.get('req'), dict) else {}
            yield name, b.get('type'), b.get('subType'), need.get('level') or 0, int(bool(b.get('hidden'))), json.dumps(dict(b, name=name, req=need), ensure_ascii=False)


def uniques():
    for f in names('Uniques', '**/*.lua'):
        with open(core.pob_file('Data', 'Uniques', f), encoding='utf-8') as h: text = h.read()
        for block in re.findall(r'\[\[(.*?)\]\]', text, re.S):
            l = [x.strip() for x in block.strip().split('\n') if x.strip()]
            if len(l) >= 2: yield l[0], l[1], '\n'.join(l[2:])


def areas(lua):
    for code, a in lua.filled('WorldAreas.lua').items():
        yield code, a.get('baseName') or a.get('name'), a.get('act'), a.get('level'), int(bool(a.get('isMap')))


SHAPE = '''
CREATE TABLE about(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE classes(name TEXT PRIMARY KEY, str INT, dex INT, int INT, ascendancies TEXT);
CREATE TABLE nodes(id INTEGER PRIMARY KEY, name TEXT, stats TEXT, notable INT, keystone INT, mastery INT, jewel_socket INT, attribute INT, quest INT,
  ascendancy TEXT, ascendancy_id TEXT, class_start_for TEXT, unlock_constraint TEXT, x REAL, y REAL, class_overrides TEXT, choices TEXT);
CREATE TABLE edges(a INTEGER, b INTEGER);
CREATE TABLE gems(name TEXT, kind TEXT, tier INT, gem_type TEXT, tags TEXT, weapon TEXT, gem_id TEXT, granted_effect TEXT, description TEXT, level_req_l1 INT,
  req_str INT, req_dex INT, req_int INT, lineage INT, tag_names TEXT);
CREATE TABLE support_compat(skill TEXT, support TEXT);
CREATE TABLE bases(name TEXT, type TEXT, subtype TEXT, level INT, hidden INT, json TEXT);
CREATE TABLE uniques(name TEXT, base TEXT, text TEXT);
CREATE TABLE areas(code TEXT PRIMARY KEY, name TEXT, act INT, level INT, map INT);
'''


def build(say=print):
    if not os.path.exists(core.pob_file('Launch.lua')): raise SystemExit(f"There is no Path of Building in {core.pob_folder() or 'the settings'}. {core.CMD} setup finds it.")
    os.makedirs(core.DATA, exist_ok=True)
    with core.only_one('reference_db', wait=120, folder=core.DATA):
        lua, (nodes, classes) = Lua(), tree()
        rows, fits = gems(lua)
        new = core.temp_path(core.DB, '.new')
        db = sqlite3.connect(new); j = lambda x: json.dumps(x, ensure_ascii=False) if x else None
        db.executescript(SHAPE)
        db.executemany('INSERT INTO about VALUES (?, ?)', [('version', str(VERSION)), ('pob', core.pob_version()), ('tree', core.tree_version())])
        db.executemany('INSERT INTO classes VALUES (?, ?, ?, ?, ?)', [(c['name'], c['str'], c['dex'], c['int'], json.dumps(c['ascendancies'])) for c in classes])
        db.executemany(f"INSERT INTO nodes VALUES ({', '.join('?' * 17)})", [(i, n['name'], json.dumps(n['stats'], ensure_ascii=False), n['notable'], n['keystone'], n['mastery'], n['socket'], n['attribute'], n['quest'], n['ascendancy'], n['ascendancy_id'],
                                                                            j(n['start']), j(n['lock']), *(n['spot'] or (None, None)), j(n['other']), j(n['choice'])) for i, n in nodes.items()])
        links = {tuple(sorted((a, b))) for a, n in nodes.items() for b in n['links'] if b in nodes and a != b}
        db.executemany('INSERT INTO edges VALUES (?, ?)', sorted(links))
        db.executemany(f"INSERT INTO gems VALUES ({', '.join('?' * 15)})", rows)
        db.executemany('INSERT INTO support_compat VALUES (?, ?)', [(k, s) for k, v in sorted(fits.items()) for s in sorted(v)])
        db.executemany('INSERT INTO bases VALUES (?, ?, ?, ?, ?, ?)', bases(lua))
        db.executemany('INSERT INTO uniques VALUES (?, ?, ?)', uniques())
        db.executemany('INSERT INTO areas VALUES (?, ?, ?, ?, ?)', areas(lua))
        db.executescript('CREATE INDEX ix_edges ON edges(a); CREATE INDEX ix_gems ON gems(name); CREATE INDEX ix_compat ON support_compat(skill); CREATE INDEX ix_bases ON bases(type);')
        db.commit()
        count = {t: db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('nodes', 'edges', 'gems', 'support_compat', 'bases', 'uniques', 'areas')}
        db.close()
        core.replace(new, core.DB); core.made_new()
    say('Reference database: ' + ', '.join(f"{n} {t.replace('support_compat', 'fits of supports').replace('edges', 'connections').replace('nodes', 'passives')}" for t, n in count.items()) + '.')
    return count


def current():
    """Is the database there, of this shape, and from the Path of Building that is installed now?"""
    try:
        db = sqlite3.connect(f'file:{core.DB}?mode=ro', uri=True)
        try: a = dict(db.execute('SELECT key, value FROM about'))
        finally: db.close()
    except sqlite3.Error: return False
    return a.get('version') == str(VERSION) and a.get('pob') == core.pob_version()


if __name__ == '__main__': core.utf8(); build(core.say)
