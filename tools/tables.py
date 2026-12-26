"""Numbers the to-do list, the hunt and the loot filter need, read from your own Path of Building into data/tables.json: what a gem
level asks for, rune tiers, flask tiers, what each support costs in Spirit, and every modifier with its tiers and its number on the
trade site. Made by  coach.py update  together with the database.
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'db')]
import build, core, reference  # noqa: E402

TIERS = ('Lesser ', '', 'Greater ', 'Perfect ')
SHAPE = 6  # one more whenever tables.json holds something new, then everybody's is made again
ROLLS = ('ModItem.lua', 'ModJewel.lua')  # what drops with it. Jewels have a file of their own
LATER = ('ModCorrupted.lua', 'ModVeiled.lua')  # what an item can get afterwards
NUMBER = re.compile(r'[+-]?\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?\))?')


def read(*path):
    with open(core.pob_file('Data', *path), encoding='utf-8') as f: return f.read()


def pattern(line):
    """'+(20-29) to maximum Life' and '+25 to maximum Life' are both '+# to maximum Life'."""
    return NUMBER.sub(lambda m: ('+' if m[0][0] == '+' else '') + '#', line)


def modifiers(lua, files=ROLLS):
    """{pattern: dict(ids={number on the trade site: where that one is}, kind, group, tiers=[[item level, lowest, highest, where]])} of what can roll on
    normal items and jewels. "Adds 3 to 7" counts as 5."""
    out = {}
    for m in (m for f in files for m in lua.python(lua.file(f)).values()):
        if not isinstance(m, dict) or not isinstance(m.get('tradeHashes'), dict): continue
        slots = [k for k, v in zip(m.get('weightKey') or [], m.get('weightVal') or []) if v]
        if not slots: continue
        for number, lines in m['tradeHashes'].items():
            for line in lines:
                parts = [[float(x) for x in re.findall(r'\d+(?:\.\d+)?', n)] for n in NUMBER.findall(line)]
                if not parts: continue
                x = out.setdefault(pattern(line), dict(ids={}, kind=(m.get('type') or '').lower(), group=m.get('group') or '', tiers={})); x['ids'].setdefault(number, set()).update(slots)
                if len(parts) == 2 and pattern(line).count('# to #') == 1: lo, hi = ((parts[0][k] + parts[1][k]) / 2 for k in (0, -1))
                else: lo, hi = parts[0][0], parts[0][-1]
                for s in slots: x['tiers'].setdefault((m.get('level') or 1, lo, hi), set()).add(s)
    return {k: dict(v, ids={n: sorted(s) for n, s in v['ids'].items()}, tiers=[[*t, sorted(s)] for t, s in sorted(v['tiers'].items())]) for k, v in out.items()}


def sockets():
    """The Jewel Sockets of the tree in the order an import counts them: a jewel with x = 3 sits in the fourth."""
    with open(core.pob_file('TreeData', core.tree_version(), 'tree.json'), encoding='utf-8') as f: return json.load(f)['jewelSlots']


def make(say=print):
    lua = build.Lua()
    needs = {n: dict(Str=s, Dex=d, Int=i) for n, s, d, i in reference.rows("SELECT name, req_str, req_dex, req_int FROM gems WHERE kind = 'skill'") if s or d or i}
    gems, shared, spirit_gems, buff_stats, efficiency = {}, collections.Counter(), [], {}, {}  # efficiency: what 1% quality takes off the Spirit of a gem
    def _lv(tbl, idx):
        if isinstance(tbl, list) and idx - 1 < len(tbl): return tbl[idx - 1]
        if isinstance(tbl, dict): return tbl.get(str(idx))
        return None
    full_skills = {}
    for f in build.names('Skills', 'act_*.lua'):
        full_skills.update({k: v for k, v in lua.filled('Skills', f, more=3).items() if isinstance(v, dict)})
        for b in re.split(r'\nskills\["', read('Skills', f))[1:]:
            name, rows = re.search(r'\bname = "([^"]+)"', b), re.findall(r'\n\t\t\[(\d+)\] = \{[^\n]*?levelRequirement = (\d+)', b)
            if not name or name[1] not in needs or name[1] in gems or len(rows) < 20: continue
            shared[tuple(int(r[1]) for r in rows[:20])] += 1
            per = re.search(r'\n\tqualityStats = \{(?:(?!\n\t\}).)*?"base_(?:spirit_)?reservation_efficiency_\+%", ([\d.]+)', b, re.S)
            if per: efficiency[name[1]] = float(per[1])
            gems[name[1]] = needs[name[1]]
    for gid, g in lua.python(lua.file('Gems.lua')).items():
        if g.get('gemType') == 'Support' or (g.get('tags') or {}).get('support'): continue
        nm, sk = g.get('name'), full_skills.get(g.get('grantedEffectId')) or {}
        if not nm or not sk: continue
        lv_tbl = sk.get('levels') or {}
        has_sp = any(isinstance(v, dict) and (v.get('spiritReservationFlat') or v.get('spiritReservationPercent'))
                     for v in (lv_tbl if isinstance(lv_tbl, list) else lv_tbl.values()))
        if has_sp and nm not in spirit_gems:
            spirit_gems.append(nm)
            if g.get('gemType') == 'Buff' and nm not in buff_stats:
                ss_list = sk.get('statSets') or []
                if isinstance(ss_list, dict): ss_list = list(ss_list.values())
                series = {}
                for k in ('baseMultiplier', 'critChance', 'damageEffectiveness'):
                    vals = [(_lv(lv_tbl, lv) or {}).get(k) if isinstance(_lv(lv_tbl, lv), dict) else None for lv in range(1, 21)]
                    if any(v is not None for v in vals) and len({v for v in vals if v is not None}) > 1: series[k] = vals
                for ss in ss_list:
                    if not isinstance(ss, dict): continue
                    names, slevels = ss.get('stats') or [], ss.get('levels') or {}
                    for idx, st in enumerate(names, 1):
                        if re.search(r'deal_no_damage|actorLevel|statInterpolation', st, re.I): continue
                        vals = [(_lv(slevels, lv) or {}).get(str(idx)) if isinstance(_lv(slevels, lv), dict) else None for lv in range(1, 21)]
                        if any(isinstance(v, (int, float)) for v in vals) and len({v for v in vals if v is not None}) > 1:
                            series[st] = vals
                buff_stats[nm] = series
    spirit_gems.sort()
    levels, many = shared.most_common(1)[0]
    if many < 0.9 * sum(shared.values()): raise SystemExit('The gems no longer share one level table. Path of Building changed its files, so this version of Wraeclastr needs an update.')

    runes = collections.defaultdict(dict)
    for b in re.split(r'\n\t\["', read('ModRunes.lua'))[1:]:
        name = b[:b.index('"')]
        tier = next((t for t in TIERS if t and name.startswith(t)), '')
        for slot, body in re.findall(r'\n\t\t\["([^"]+)"\] = \{(.*?)\n\t\t\}', b, re.S):
            stat, lv = re.search(r'\n\t\t\t\t"([^"]+)",', body), re.search(r'levelReq = (\d+)', body)
            if stat and lv: runes[name[len(tier):]].setdefault(slot, {})[tier.strip()] = [int(lv[1]), stat[1]]
    runes = {n: s for n, s in runes.items() if any('Perfect' in t and '' in t for t in s.values())}

    flasks = collections.defaultdict(list)
    for name, kind, lv, raw in reference.rows("SELECT name, subtype, level, json FROM bases WHERE type = 'Flask'"):
        if kind in ('Life', 'Mana') and name.endswith(f' {kind} Flask'): flasks[kind].append([lv, name, json.loads(raw)['flask'][kind.lower()]])

    tiers = {n: tier or 0 for n, tier in reference.rows("SELECT name, tier FROM gems WHERE kind = 'support'")}
    supports = {}  # name: [Spirit, family, tier]. Lineage supports are too rare to plan with
    for f in build.names('Skills', 'sup_*.lua'):
        for b in re.split(r'\nskills\["', read('Skills', f))[1:]:
            name = re.search(r'\bname = "([^"]+)"', b)
            if not name or 'isLineage = true' in b: continue
            cost, family = re.search(r'spiritReservationFlat = (\d+)', b), re.search(r'gemFamily = \{ ?"([^"]+)"', b)
            supports[name[1]] = [int(cost[1]) if cost else 0, family[1] if family else name[1], tiers.get(name[1], 0)]
    fits = {}
    for buff, in reference.rows("SELECT DISTINCT name FROM gems WHERE tags LIKE '%Persistent%' AND kind = 'skill'"):
        fits[buff] = sorted((s for s, in reference.rows('SELECT DISTINCT support FROM support_compat WHERE skill = ?', buff) if s in supports), key=lambda s: (supports[s][0], s))
    used = {s for v in fits.values() for s in v}
    colour = {n: max((('Strength', s), ('Dexterity', d), ('Intelligence', i)), key=lambda x: x[1])[0] for n, s, d, i in reference.rows("SELECT name, req_str, req_dex, req_int FROM gems WHERE kind = 'support'") if s or d or i}
    mods = modifiers(lua); later = {k: sorted({s for t in m['tiers'] for s in t[3]}) for k, m in modifiers(lua, LATER).items()}
    os.makedirs(core.DATA, exist_ok=True)
    with core.only_one('tables', wait=120, folder=core.DATA):
        core.write_text(core.TABLES, json.dumps(dict(pob=core.pob_version(), shape=SHAPE, levels=levels, gems=gems, spirit_gems=spirit_gems, buff_stats=buff_stats, efficiency=efficiency, runes=runes, flasks={k: sorted(v) for k, v in flasks.items()}, supports={k: v for k, v in supports.items() if k in used}, fits=fits, colour=colour, mods=mods, later=later, sockets=sockets()), ensure_ascii=False, separators=(',', ':')))
        core.made_new()
    say(f'Tables: {len(gems)} gems, {len(runes)} rune families, {sum(map(len, flasks.values()))} flasks, {len(mods)} modifiers.')


def current():
    t = core.read_json(core.TABLES, {})
    return t.get('pob') == core.pob_version() and t.get('shape') == SHAPE


_kept = {}
EMPTY = dict(levels=[], gems={}, spirit_gems=[], buff_stats={}, efficiency={}, runes={}, flasks={}, supports={}, fits={}, colour={}, mods={}, later={}, sockets=[])


def load():
    """The tables, read once for each version of the file. Without them the lists are shorter, nothing breaks."""
    at = core.stamp(core.TABLES)
    if not at: return EMPTY
    if _kept.get('at') != at: _kept.update(at=at, t={**EMPTY, **core.read_json(core.TABLES, {})})
    return _kept['t']
