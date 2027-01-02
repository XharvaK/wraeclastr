#!/usr/bin/env python3
"""One question, one card: the verdict, the numbers behind it, what it costs, and the catch. Everything is worked out here, so that a coach only
has to say it. Made for the assistant with the smallest head as well: nothing has to be added up, compared or remembered.

  coach.py card now                              what to do next, what is broken, how the character stands
  coach.py card passive "Notable"                is that passive worth its points, and what would be better?
  coach.py card support "Skill"                  the supports that would do most for that skill, by the tier of gem they need
  coach.py card support "Skill" "Support"        is that support good there?
  coach.py card gem "Skill" 19                   is that gem level worth it? What changes, requirements, uncut gem and price
  coach.py card item boots "+30 to maximum Life" "35% increased Movement Speed" --base "Iron Greaves"
                                                 wear, stash or sell? Type every line as it is printed on the item
  coach.py card craft "Gold Ring"                does that craft pay with the prices of today, and when to stop?

Lines of a card: VERDICT, FACTS (measured by Path of Building against the character of now), COSTS, CATCH, RULE OF THE GAME (checked: say it like
that), COUNTED AS TRUE (does that hold for this player?), NOT SURE, NEXT, MORE. Say the verdict and one or two facts, and never a number that is not on the card. "Path of Building has no
number for it" means nobody can tell from here, it does not mean worthless.

A card is kept until the character, the act, the profile, the plan or Path of Building changes. --again makes it new.
"""
import argparse, collections, difflib, hashlib, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, adapt, character, core, engine, facts, gamelog, gear, imports, market, mechanics, now, pretend, prices, reference, slots, todo, totals, tree_scan, worth  # noqa: E402

FILE = core.Mine('auto', 'cards.json')
REACH = 8       # points: further away than that nobody compares notables
CLEAR = 3       # percent from which a change is worth the trouble
SMALL = 6       # less than that from the best swap of all: nobody has to look for that gem
IDLE = 1 / 3    # so much of a way may do nothing before the way is called a bad one
# What a support asks for in a fight, by its own text. Path of Building counts the damage as if that was always so.
ONLY = re.compile(r'only be used|Usage Condition|Cooldown|Glory|Flask|spend Rage|consum|Low Life|Full Life|\bwhile\b|\bwhen\b|\bagainst\b|over time|accumulat|Recently|\bif\b|\bfirst\b|every (?:second|third|few)', re.I)
# Supports whose own text says they act while a skill is active/socketed, even if the player does not press it.
PASSIVE_SUPPORT = re.compile(r'while (?:the )?(?:supported )?skill is active|while .*socketed|even if .*not|when not used|while active', re.I)


class Unknown(Exception):
    """A name nobody knows, with the names that are close to it."""


def close(name, there):
    near = difflib.get_close_matches(name.lower(), {x.lower(): x for x in there}, 4, .5); by = {x.lower(): x for x in there}
    return f" Close to it: {', '.join(by[x] for x in near)}." if near else ''


class Hero:
    """The character of the last import, and everything a card needs to know about it once."""
    def __init__(self, source=None, c=None, cls=None, plan=None, act=None, ahead=None, n=None):
        self.source = source or imports.newest()
        if not self.source: raise SystemExit(core.not_ready())
        self.c = c if c is not None else character.load(self.source)
        self.cls = cls or character.class_of(self.c)
        self.plan = plan if plan is not None else now.load_plan()[0]
        if act is None or ahead is None: self.act, self.ahead = now.where(self.c, self.plan)
        else: self.act, self.ahead = act, ahead
        self.alloc = character.allocated(self.c)
        self.profile = core.profile()
        self.main = [s for s in self.profile['build']['main_skills'] if s not in now.muted(self.plan)]
        self.n = n if n is not None else totals.numbers(self.c, self.cls, self.ahead)
        self.no = {str(x).lower() for x in [*self.profile['build']['rejected'], *now.muted(self.plan)]}

    def stamp(self):
        """Changes with everything a card depends on."""
        code = hashlib.md5()
        for n in ('card.py', 'facts.py', 'engine.py', 'engine.lua', 'synergy.lua', 'tree_scan.py'):
            with open(os.path.join(HERE, n), 'rb') as f: code.update(f.read())
        profile = {**self.profile, 'build': {k: v for k, v in self.profile['build'].items() if k not in ('rejected', 'openers')}, 'fight': {k: v for k, v in self.profile['fight'].items() if k != 'full'}}  # they decide what is said, not what is measured
        said = [imports.body(self.source), self.act, self.ahead, profile, self.main, core.pob_version(), code.hexdigest()]
        return hashlib.md5(json.dumps(said, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def kept(self, key, make, again=False):
        """What make() gives, from the file while it still holds. Several cards share the slow part that way."""
        at = self.stamp(); old = core.read_json(FILE, {}); old = old if old.get('for') == at else dict(at={}, **{'for': at})
        if key in old['at'] and not again: return old['at'][key]
        new = json.loads(json.dumps(make())); new_file = core.read_json(FILE, {}); new_file = new_file if new_file.get('for') == at else old  # another card may have been made meanwhile
        new_file['at'][key] = new; core.write_json(FILE, new_file)
        return new

    def drops(self):
        """The highest tier of support gem that drops where somebody of this level plays, or a few areas on. Better ones are for later."""
        return max((t for t, lv in gamelog.SUPPORT_DROPS.items() if lv <= (self.c.get('level') or 1) + 5), default=1)

    def side(self, weak):
        """'lightning hits are the weakest side in Act 6': the act belongs to it, because the next one lowers the resistances."""
        return f"{weak} hits are the weakest side" + (f' in {acts.act_name(self.ahead)}' if self.ahead != self.act else '')

    def fits(self): return f"level {self.c.get('level')} {character.ascendancy_of(self.c) or self.cls}, judged for {acts.act_name(self.ahead)}"


def text(title, **rows):
    """The card as it is printed. A row is a sentence or a list of them, empty ones stay away."""
    names = dict(verdict='VERDICT', facts='FACTS', gem_text='GEM TEXT (not measured)', costs='COSTS', catch='CATCH', rule='RULE OF THE GAME', true='COUNTED AS TRUE', unsure='NOT SURE', next='NEXT', more='MORE'); out = [title]
    for k, name in names.items():
        v = [x for x in (rows.get(k) if isinstance(rows.get(k), list) else [rows.get(k)]) if x]
        if len(v) == 1: out.append(f'{name}: {v[0]}')
        elif v: out += [f'{name}:'] + [f'  - {x}' for x in v]
    return '\n'.join(out)


def many(n, word): return f"{n} {word}{'s' * (n != 1)}"


def percent(x): return f'{x:+.{0 if abs(x) >= 10 else 1}f}%'


# ---------- a passive ----------

def field(h, most, ascended=False, again=False):
    """Every notable within that many points, measured: {id: dict(name, way, gain, seen)} and the facts of today."""
    def make():
        found = {i: v for i, v in reference.near(h.alloc, h.cls, most).items() if not reference.nodes()[i]['ascendancy_id']} if not ascended else rises(h)
        gains, _, _, first, seen, today = tree_scan.scan(h.source, h.act, h.ahead, next(iter(h.main), None), found)
        return dict(first=first, now=today, all={str(i): dict(name=n, way=w, gain=gains.get(i), seen=seen.get(i)) for i, (n, w) in found.items()})
    old = core.read_json(FILE, {}); old = old.get('at', {}) if old.get('for') == h.stamp() and not again else {}
    wide = next((k for k in sorted(old) if k.startswith('field:') and k.endswith(f':{ascended}') and int(k.split(':')[1]) >= most), f'field:{most}:{ascended}')  # a wider look has the nearer ones in it
    r = h.kept(wide, make, again); r['all'] = {k: v for k, v in r['all'].items() if len(v['way']) <= most}; return {**r, 'all': {int(k): v for k, v in r['all'].items()}}


def rises(h):
    """The same for the ascendancy: its passives hang together among themselves, and no road from the tree leads there."""
    nodes = reference.nodes(); mine = {nodes[i]['ascendancy_id'] for i in h.alloc if i in nodes and nodes[i]['ascendancy_id']}
    near = collections.deque(i for i in h.alloc if i in nodes and nodes[i]['ascendancy_id']); before = {i: None for i in near}
    while near:
        u = near.popleft()
        for v in reference.adj()[u]:
            if v not in before and v in nodes and nodes[v]['ascendancy_id'] in mine: before[v] = u; near.append(v)
    def way(i):
        out = []
        while i is not None and i not in h.alloc: out.append(i); i = before[i]
        return out[::-1]
    return {i: (reference.display(i, h.cls)[0], way(i)) for i in before if i not in h.alloc and nodes[i]['notable']}


def lines_on(h, ways):
    """{line: (gain, seen)} of every stat line on those ways, each by itself."""
    old = core.read_json(FILE, {}); have = old.get('at', {}).get('lines', {}) if old.get('for') == h.stamp() else {}
    want = [x for x in dict.fromkeys(x for w in ways for x in tree_scan.on_the_way(w, h.cls)) if x not in have]
    if want:
        gains, seen = tree_scan.alone(h.source, h.act, h.ahead, next(iter(h.main), None), want)
        have = h.kept('lines', lambda: {**have, **{x: [gains.get('line:' + x), seen.get('line:' + x)] for x in want}}, True)
    return have


def idle(h, way, lines):
    """([lines that do nothing], [only for a side skill], how many there are in all)"""
    on = tree_scan.on_the_way(way, h.cls); dead, side = facts.dead(on, {'line:' + x: lines[x][0] for x in on}, {'line:' + x: lines[x][1] for x in on})
    return dead, side, sum(on.count(re.sub(r' \(\d+ times\)$', '', x)) for x in dead), len(on)


def passive(h, name, again=False):
    nodes = reference.nodes(); ids = [i for i in reference.find(name, h.cls) if not nodes[i]['mastery']]
    if not ids: raise Unknown(f"There is no passive called \"{name}\" for a {h.cls}." + close(name, {reference.display(i, h.cls)[0] for i, n in nodes.items() if n['notable'] or n['keystone']}))
    name = reference.display(ids[0], h.cls)[0]; title = f'PASSIVE {name} ({h.fits()})'
    if any(i in h.alloc for i in ids): return text(title, verdict='The character has it already.', more=f'{core.CMD} card now')
    up = bool(nodes[ids[0]]['ascendancy_id']); r = now.route(h.alloc, dict(target=name), h.cls); ways = {i: w for i, (_, w) in rises(h).items()} if up else {}
    way = min((ways[i] for i in ids if i in ways), key=len, default=None) if up else r['ids'][1:] if r['found'] else None
    if not way: return text(title, verdict='Out of reach: no way leads there from this character.' if not up else 'Out of reach: it belongs to another ascendancy, or the first ascension is still to come.')
    goal, points, key = way[-1], len(way), nodes[way[-1]]['keystone']; most = points if up else max(min(points, REACH), 6 if h.act >= core.ENDGAME else 5)
    f = field(h, most, up, again); all_ = f['all']
    if goal not in all_:  # a small passive, or one far away: measured by itself, against the others
        g, _, _, _, s, _ = h.kept(f'way:{goal}', lambda: [{str(k): v for k, v in x.items()} if isinstance(x, dict) else x for x in tree_scan.scan(h.source, h.act, h.ahead, next(iter(h.main), None), {goal: (name, way)})], again)
        all_ = {**all_, goal: dict(name=name, way=way, gain=g.get(str(goal)), seen=s.get(str(goal)))}
    me, weak = all_[goal], facts.weakest(f['now'])
    hurt = lambda x: (x['gain'] or [0])[0] / len(x['way'])
    live = lambda x: (facts.hits(facts.moved(x['seen']))[weak] + (100 * facts.less_often(x['seen']) / max(x['seen']['land'][0], 1) if x['seen'] else 0)) / len(x['way'])
    others = [x for i, x in all_.items() if i != goal and x['gain'] and not nodes[i]['keystone'] and x['name'].lower() not in h.no]
    best = {k: sorted((x for x in others if k(x) > max(k(me), .2)), key=lambda x: -k(x))[:4] for k in (hurt, live)}
    lines = lines_on(h, [way] + [x['way'] for l in best.values() for x in l]); dead, side, nothing, of = idle(h, way, lines)
    def better(k):  # the first one whose own way is clean
        return next((x for x in best[k] if idle(h, x['way'], lines)[2] < IDLE * max(idle(h, x['way'], lines)[3], 1) and not facts.wasted(x['seen'])), None)
    safer = better(live)  # fewer hits that land is safety too, but nobody may read it as the cure for the weak side
    rivals = [(better(hurt), hurt, 'damage'), (safer, live, 'staying alive' + (f' ({h.side(weak)})' if safer and facts.hits(facts.moved(safer['seen']))[weak] >= CLEAR else ''))]
    gain = facts.told(me['gain'], me['seen'], small=True); place = {k: 1 + sum(k(x) > k(me) for x in others) for k in (hurt, live)}; good = [k for k in (hurt, live) if k(me) >= tree_scan.WORTH_IT and place[k] <= 3]
    worth_it = max(((k(me) / max(k(x), .01), x, what) for x, k, what in rivals if x), key=lambda t: t[0], default=None)
    where = f". {r['where'][0].upper()}{r['where'][1:]}" if r.get('where') and not up else ''
    on, own = tree_scan.on_the_way(way, h.cls), tree_scan.lines(goal, h.cls); foreign = tree_scan.foreign(tree_scan.about(h.c)); open_ = [x for x in dict.fromkeys(on) if facts.judged(*lines[x])[0] == 'unsure' and 'any Attribute' not in x]
    alien = [x for x in open_ if foreign(x)]; useless = own and all(x in alien or facts.judged(*lines[x])[0] == 'dead' for x in own)
    if name.lower() in h.no: verdict = 'The player turned this one down before. Do not bring it up again by yourself.'
    elif key: verdict = 'Talk about it first: a keystone changes how the whole build works. Name both sides, then let the player choose.'
    elif useless: verdict = 'Skip it: what it does is about something this character does not use.'
    elif nothing >= max(of / 2, 1): verdict = f'Skip it: {nothing} of {of} stat lines on the way do nothing for this character.'
    elif good: verdict = f"Take it. {' and '.join(dict.fromkeys(('One of the best three for its points in ' + ('damage' if k is hurt else 'staying alive')) for k in good))}" + (f', among {len(others) + 1} within {many(most, "point")}.' if len(others) > 3 else '.')
    elif not gain: verdict = 'Your call: Path of Building has no number for it. Read its lines and judge whether this player needs that.'
    elif worth_it and worth_it[0] < .6: verdict = f"Not now: {worth_it[1]['name']} gives more for its points."
    else: verdict = 'Fine, but nothing special for its points.'
    show = lambda x: f"{x['name']}, {many(len(x['way']), 'point')}: {', '.join(facts.told(x['gain'], x['seen'])) or 'little'}"
    works = [x for x in dict.fromkeys(on) if facts.judged(*lines[x])[0] == 'works']; true = [w for x in works for w in map(facts.given, ((lines[x][1] or {}).get('line') or {}).get('given') or [])]
    fight = [m[1] for x in works for m in [tree_scan.ONLY.search(x)] if m]; rule = mechanics.about(*own, most=1)
    told = [f"{'All of it' if points > 1 else 'It gives'}: {', '.join(gain[:5]) or 'nothing that can be measured'}"] + ([f"The keystone says: {'; '.join(own)}"] if key else []) + [f"Better for {what}: {show(x)}" for x, k, what in rivals if x and (k not in good)][:2]
    if any('% damage' in x for x in told): told[0] += f". Damage is that of {f['first'] or 'no skill, none deals any'}"
    return text(title, verdict=verdict, facts=told,
                costs=f"{many(points, 'ascension point' if up else 'point')}{where}",
                catch=([f"{nothing} of {of} lines do nothing for this character: {'; '.join(dead[:3])}"] if dead else []) + ([f"About something the build does not use: {'; '.join(alien[:2])}"] if alien else []) + ([f"Only for a side skill: {'; '.join(side[:2])}"] if side else []) + ([f"Over the cap and lost: {', '.join(facts.wasted(me['seen']))}"] if facts.wasted(me['seen']) else [])
                + [f'{x}{facts.best(x)}' for x in works if facts.best(x)][:2] + (['It is counted by itself. A keystone often breaks something else, so go through its words with the player'] if key else []),
                rule=rule, true='; '.join(dict.fromkeys(true + fight)) if true or fight else None, unsure=[f'{x}: {facts.judged(*lines[x])[1]}' for x in open_ if x not in alien][:3],
                next=f"If the player wants it:  {core.CMD} plan next \"{name}\"  puts the way on the page" if not up else None, more=f'{core.CMD} tree --lines "{name}"  shows every line' if not up else None)


# ---------- a gem level ----------

def _price_age(at):
    if not at: return 'no saved prices yet'
    secs = max(0, time.time() - at)
    if secs < 3600: return f'{max(1, int(secs // 60))} min ago'
    if secs < 86400: return f'{int(secs // 3600)} h ago'
    days = int(secs // 86400)
    return f"{days} day{'s' * (days != 1)} ago, old"


def _money(ex, divine):
    if divine and ex >= divine: return f'{ex / divine:.1f} Divine'
    return f'{ex:.0f} Exalted' if ex >= 10 else f'{ex:.1f} Exalted'


def _line_pattern(line): return re.sub(r'\d+(?:\.\d+)?', '#', line)


def _diff_lines(before, after):
    """(changed descriptions, unchanged lines) comparing PoB's rendered lines for two gem levels."""
    a_map = {}
    for line in before: a_map.setdefault(_line_pattern(line), []).append(line)
    b_map = {}
    for line in after: b_map.setdefault(_line_pattern(line), []).append(line)
    changed, same = [], []
    for pat in dict.fromkeys([*a_map, *b_map]):
        xs, ys = a_map.get(pat, []), b_map.get(pat, [])
        for k in range(max(len(xs), len(ys))):
            old = xs[k] if k < len(xs) else None
            new = ys[k] if k < len(ys) else None
            if old == new and old is not None: same.append(old)
            elif old is None: changed.append(f'Added: {new}')
            elif new is None: changed.append(f'Removed: {old}')
            else:
                nums_a = re.findall(r'\d+(?:\.\d+)?', old)
                nums_b = re.findall(r'\d+(?:\.\d+)?', new)
                if len(nums_a) == 1 and len(nums_b) == 1:
                    changed.append(f'{new} instead of {nums_a[0]}')
                else:
                    changed.append(f'{new} (was: {old})')
    return changed, same


def _meta_changes(m1, m2):
    out, raw = [], []
    specs = (('baseMultiplier', 'Attack Damage', lambda v: f'{100 * v:.0f}%'),
             ('critChance', 'Critical Hit Chance', lambda v: f'{v:.2f}%'),
             ('mana', 'Mana cost', lambda v: f'{v:.0f}'),
             ('cooldown', 'Cooldown', lambda v: f'{v:g} seconds'),
             ('spirit', 'Spirit', lambda v: f'{v:.0f}'),
             ('spiritPct', 'Spirit reservation', lambda v: f'{v:g}%'))
    for key, label, fmt in specs:
        a, b = m1.get(key) or 0, m2.get(key) or 0
        if a != b and (a or b):
            out.append(f'{label}: {fmt(b)} instead of {fmt(a)}')
            if key not in ('mana',): raw.append((key, a, b))
    return out, raw


def _gem_measure(h, skill, target, again=False):
    def make():
        with open(os.path.join(HERE, 'synergy.lua'), encoding='utf-8') as f: lua = f.read()
        r = engine.run(h.source, h.act, [['g', 'gem', skill, json.dumps(dict(level=target))]], ahead=h.ahead, more=lua)
        if 'g' not in r['map']: raise engine.Trouble('; '.join(r['trouble'].values()) or 'no answer')
        return dict(r['map']['g'], assumed=r['assumed'])
    return h.kept(f'gem:{skill}:{target}', make, again)


def gem_stops(h, d):
    """What keeps the player from using that level: the character's own level, Attributes (both weapon sets) and Spirit. d: what _gem_measure() gives."""
    lv_req = (d['main_target']['meta'] or {}).get('levelReq') or 0
    blockers = []
    if lv_req > (h.c.get('level') or 1):
        blockers.append(f"needs character level {lv_req}, you are {h.c.get('level') or 1}")
    req_base = d.get('reqs') or [0, 0, 0]
    for (short_k, full_a), base_req in zip(totals.SHORT.items(), req_base):
        if not base_req: continue
        need_a = totals.attribute_need(lv_req, base_req)
        sets = [s for s in h.n['attributes'] if s.get('have')]
        if sets:
            low_have = min(s['have'][full_a] for s in sets)
            if low_have < need_a: blockers.append(f'{need_a - low_have} {full_a} short (needs {need_a}, has {low_have})')
    sp_delta = d.get('spirit_delta') or 0
    spare = max(h.n['spirit']['spare'], 0)
    if sp_delta > spare: blockers.append(f'{sp_delta:.0f} more Spirit, {spare} are free')
    return blockers


def gem(h, skill, target, again=False):
    mine = skills_of(h); skill = {k.lower(): k for k in mine}.get(skill.lower())
    if not skill: raise Unknown(f"{core.character()} has no such skill. In use: {', '.join(mine)}.")
    if not (1 <= target <= 40): raise Unknown('Give a gem level from 1 to 40.')
    d = _gem_measure(h, skill, target, again)
    now_lv = d['now_level']
    title = f'GEM {skill} level {now_lv} to {target} ({h.fits()})'
    uncut = f"Uncut {'Spirit' if d['is_spirit'] else 'Skill'} Gem"
    if target <= now_lv:
        return text(title, verdict=f'Already at level {now_lv}.', more=f'{core.CMD} card now')
    m_now, m_to = d['main_now'], d['main_target']
    changed, same = _diff_lines(m_now['lines'] or [], m_to['lines'] or [])
    meta_changed, meta_raw = _meta_changes(m_now['meta'] or {}, m_to['meta'] or {})
    raw_a, raw_b = m_now.get('raw') or {}, m_to.get('raw') or {}
    stat_changes = list(meta_raw)
    for k in sorted(set(raw_a) | set(raw_b)):
        a, b = raw_a.get(k, 0), raw_b.get(k, 0)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a != b:
            stat_changes.append((k, a, b))
    seen = d['main_seen'] or {}
    gain = [100 * v for v in (seen.get('gain') or [0, 0])]
    own_gain = 100 * (d.get('own_gain') or 0)
    def_facts = [x for x in facts.told(None, dict(seen, moved=seen.get('moved') or {}), small=True) if 'damage' not in x and 'Mana cost' not in x]
    worth_it, why = todo.gem_worth(bool(d['is_buff']), stat_changes, main_gain=gain[0], surv_gain=gain[1], own_gain=own_gain, defence_facts=def_facts)

    blockers = gem_stops(h, d); lv_req, sp_delta = (m_to['meta'] or {}).get('levelReq') or 0, d.get('spirit_delta') or 0

    # Uncut gem price and age (live, never cached inside the engine output).
    book = prices.load(); age = _price_age(book.get('at') or 0)
    if target > 20:
        price_line = f'No {uncut} of level {target}: uncut gems stop at level 20 (higher needs corruption or +level gear).'
    else:
        item_name = f'{uncut} (Level {target})'
        entry = (book.get('stack') or {}).get(item_name)
        if entry:
            price_line = f'{item_name}: {_money(entry[0], book.get("divine") or 0)} (prices from {age})'
        else:
            price_line = f'{item_name}: price not in saved list ({age})'

    # Extra granted effect (for example Wind Dancer's triggered Gale Force).
    extra_notes = []
    if d.get('extra_now') and d.get('extra_target'):
        e_name = d['extra_now'].get('name') or 'Triggered skill'
        e_meta, _ = _meta_changes(d['extra_now'].get('meta') or {}, d['extra_target'].get('meta') or {})
        e_lines, _ = _diff_lines(d['extra_now'].get('lines') or [], d['extra_target'].get('lines') or [])
        if e_meta or e_lines:
            extra_notes.append(f"Triggered {e_name} (not the main buff): {'; '.join((e_meta + e_lines)[:2])}")

    if not worth_it:
        verdict = f'Not worth buying an {uncut} of level {target}: {why}.'
    elif blockers:
        verdict = f"Not yet: {'; '.join(blockers)}. Worth upgrading once you meet those."
    else:
        verdict = f'Worth it: upgrade {skill} to level {target}.'

    measured = facts.told(gain, seen, small=True)
    if not d['is_buff'] and d.get('first') and d['first'].lower() != skill.lower() and abs(own_gain) >= 1:
        measured.insert(0, f'{skill} itself: {percent(own_gain)} damage')
    fact_rows = ([f"Changes: {'; '.join(meta_changed + changed)}"] if (meta_changed or changed) else ['Changes: none on the main effect'])
    if same:
        fact_rows.append(f"Unchanged: {'; '.join(same[:4])}")
    if measured:
        fact_rows.append(f"Measured: {', '.join(measured[:5])}" + (f". Damage is that of {d['first']}" if any('% damage' in x for x in measured) and d.get('first') else ''))
    else:
        fact_rows.append('Measured: no change to damage or defence in Path of Building')
    fact_rows += extra_notes

    catch = []
    if d.get('corrupted'): catch.append('This gem is corrupted, so it cannot be upgraded directly: you need a fresh uncut gem')
    if blockers and not worth_it: catch.append(f"Also blocked: {'; '.join(blockers)}")
    costs = [price_line] + ([f'{sp_delta:+.0f} Spirit reserved'] if sp_delta else []) + ([f'needs level {lv_req}'] if lv_req else [])
    true = facts.assumed(d.get('assumed') or []).replace('Counted as true in a fight: ', '').rstrip('.') or None
    return text(title, verdict=verdict, facts=fact_rows, costs=costs, catch=catch, true=true, more=f'{core.CMD} card support "{skill}"')


# ---------- a support ----------

def skills_of(h): return {g.get('typeLine'): g for g in h.c.get('skills') or [] if g.get('typeLine')}


# How many sockets a skill has, the orb that gives it one more, and the level of the areas where that orb begins to drop.
ORBS = {2: ("Lesser Jeweller's Orb", 25), 3: ("Greater Jeweller's Orb", 45), 4: ("Perfect Jeweller's Orb", 65)}


def ranked(h, skill, again=False, engines=2):
    """Every support that fits that skill, counted in its free socket or in the place of its weakest one: dict(now=[...], new=[...], free).
    more: the best of them once again, in a socket that is not there yet, orb: what makes that socket."""
    g = skills_of(h)[skill]; sockets = len(g.get('gemSockets') or []); free = sockets > len(g.get('socketedItems') or []); orb, lv = ORBS.get(sockets, ('', 0)); orb = '' if free or lv > (h.c.get('level') or 1) + 5 else orb
    engines = max(1, min(engines, int(os.environ.get('WRAECLASTR_ENGINES') or engines)))
    def make():
        from concurrent.futures import ThreadPoolExecutor
        with open(os.path.join(HERE, 'synergy.lua'), encoding='utf-8') as f: lua = f.read()
        ask = lambda k: engine.run(h.source, h.act, [['s', 'supports', skill, json.dumps(dict(on=[], free=free, grow=bool(orb), part=k, parts=engines))]], skills=[skill], ahead=h.ahead, more=lua)
        with ThreadPoolExecutor(engines) as pool: got = list(pool.map(ask, range(engines)))
        for r in got:
            if 's' not in r['map']: raise engine.Trouble('; '.join(r['trouble'].values()) or 'no answer')
        gems = {n: (tier, re.sub(r'\s+', ' ', d or '').strip()) for n, tier, d in reference.rows("SELECT name, tier, description FROM gems WHERE kind = 'support'")}
        def row(x):
            s = x['seen']; need = x.get('needs') or [0, 0, 0]; b = x.get('grown') or {}
            say = lambda s: dict(gain=[round(100 * v, 1) for v in s['gain']], told=facts.told(None, dict(s, moved=s['moved'] or {}), 1, True), heavy=facts.heavy(s), helps=facts.helps(s))
            return dict(say(s), name=x['name'], blank=bool(x.get('blank')), side=bool(x.get('side')), grown=dict(what=b['what'], most=round(b['most']), all=round(100 * b['all'], 1) if b.get('all') is not None else None, full=say(b['full']) if b.get('full') else None, at=[dict(say(y['seen']), n=y['n']) for y in b['at'] or []]) if b.get('at') else None, over=x.get('over'), spirit=s['spirit'], colour=list(totals.SHORT.values())[need.index(max(need))] if any(need) else None,
                        open=[facts.condition(o) for o in s.get('open') or []], full=bool(x.get('full')), only=bool(x.get('usage') or x.get('cooldown')), cooldown=bool(x.get('cooldown')), lineage=bool(x.get('lineage')), tier=gems.get(x['name'], (0, ''))[0], text=gems.get(x['name'], (0, ''))[1])
        return dict(now=[row(x) for x in got[0]['map']['s']['now'] or []], new=[row(x) for r in got for x in r['map']['s']['new'] or []], more=[row(x) for r in got for x in r['map']['s'].get('more') or []], damage=got[0]['stats']['damage'], assumed=got[0]['assumed'])
    return dict(h.kept('supports:' + skill, make, again), free=free, orb=orb)


def opens(h, skill): return skill.lower() in {x.lower() for x in h.profile['build']['openers']}


def as_played(h, skill, x):
    """A support that counts what the player builds up is worth what it does in a fight, not what it does with all of it: with nothing when the
    skill starts the fight, with all of it when the player said that the opener fills it, else with two fifths."""
    if x['grown'] and not opens(h, skill) and x['grown']['what'].lower() in {y.lower() for y in h.profile['fight']['full']}:
        full = x['grown'].get('full') or {}
        return {**x, **full, 'gain': full.get('gain') or [x['all'], *x['gain'][1:]], 'ready': True}
    return dict(x, **{k: v for k, v in x['grown']['at'][0 if opens(h, skill) else -1].items() if k != 'n'}) if x['grown'] else x


def by_steps(x):
    """'-12% damage with no Combo, +9% with 4, +34% with all 10'"""
    g = x['grown']; first, *rest = g['at']
    return ', '.join([f"{percent(first['gain'][0])} damage with no {g['what']}"] + [f"{percent(y['gain'][0])} with {y['n']}" for y in rest] + [f"{percent(x['all'])} with all {g['most']}"])


def lightest(there):
    """The first one that takes nothing away the player would feel, if there is any: nobody halves the area of a slam without being asked."""
    return next((x for x in there if not x['heavy']), next(iter(there), None))


def plain(x):
    """The gem's own text without what only says which skills it fits."""
    said = ' '.join(s for s in re.split(r'(?<=\.) ', x['text']) if not re.match(r'(?:This Gem )?Cannot (?:be )?Support', s, re.I))
    return re.sub(r'^Supports [^,.]*\. (?=\S)', '', said)


def later(x): return f"a tier {x['tier']} gem drops from areas of level {gamelog.SUPPORT_DROPS[x['tier']]} on"


def waits(x): return x['cooldown'] or x['full'] or bool(x['open']) if x.get('ready') else x['only'] or x['full'] or bool(x['grown']) or bool(ONLY.search(re.sub(r'^Supports [^,.]*', '', plain(x)))) or bool(x['open'])


def room(h, x, out=()):
    """What stops that support from working at once: Attributes and Spirit."""
    s, stop = h.n['attributes'][0], []; colour = {y['name']: y['colour'] for y in out}
    if x['colour'] and s['have']:
        used = s['supports'][x['colour']] + 5 - 5 * (colour.get(x['over']) == x['colour'])
        if used > s['have'][x['colour']]: stop.append(f"{used - s['have'][x['colour']]} {x['colour']} short, each support takes 5")
    if x['spirit'] > max(h.n['spirit']['spare'], 0): stop.append(f"{x['spirit']:.0f} Spirit, {max(h.n['spirit']['spare'], 0)} are free")
    return stop


def catches(x):
    out = []
    if x['tier'] == 0 and not x['lineage']: out.append('Not in the normal list for an Uncut Support Gem, nobody here knows where it comes from')
    if x['lineage']: out.append('A Lineage support: not in the list for an ordinary Uncut Support Gem')
    if x['full'] and not x['grown']: out.append('It builds up over time, and it is counted as built up already')
    if x['gain'][0] >= CLEAR and x['gain'][3] >= .7 * x['gain'][0]: out.append('Nearly all of that is damage over time: nothing against what dies at once')
    if x['heavy']: out.append(f"The price for it: {', '.join(x['heavy'])}")
    if x['open']: out.append(f"It counts {' and '.join(dict.fromkeys(x['open']))}, and that is not so here, so it is measured without")
    return out


def picks_from(h, skill, r, most=3):
    """Clean support names for an empty socket from a ranked() result, best first."""
    if not r or not r.get('damage'): return []
    now_list = [as_played(h, skill, dict(x, all=x['grown']['all'] if x['grown'] and x['grown']['all'] is not None else x['gain'][0])) for x in r['now']]
    new = sorted((as_played(h, skill, dict(x, all=x['grown']['all'] if x['grown'] and x['grown']['all'] is not None else x['gain'][0])) for x in r['new']), key=lambda x: (-x['gain'][0], -x['tier'], x['name']))
    good = [x for x in new if x['name'].lower() not in h.no and 0 < x['tier'] <= h.drops() and not x['lineage'] and not waits(x) and not room(h, x, now_list) and x['gain'][0] >= CLEAR]
    pool = [x for x in good if not x['heavy']] or good
    seen, out = set(), []
    for x in pool:
        stem = re.sub(r' [IV]+$', '', x['name'])
        if stem in seen: continue
        seen.add(stem); out.append(x['name'])
        if len(out) >= most: break
    return out


def cached_picks(h, skill, most=3):
    """Best support names from the card cache only; never starts Path of Building."""
    old = core.read_json(FILE, {})
    r = old.get('at', {}).get('supports:' + skill) if old.get('for') == h.stamp() else None
    return picks_from(h, skill, r, most) if r else []


def _attr_stop(h, x, out=()):
    s = h.n['attributes'][0]; colour = {y['name']: y['colour'] for y in out}
    if x['colour'] and s['have']:
        used = s['supports'][x['colour']] + 5 - 5 * (colour.get(x['over']) == x['colour'])
        if used > s['have'][x['colour']]: return f"{used - s['have'][x['colour']]} {x['colour']} short, each support takes 5"
    return ''


def _utility_support_card(h, title, skill, r, now_list, new, name=None, muted_note=None):
    """Support card for always-on skills: utility supports that fit free sockets, Spirit and Attributes, keeping measured facts and gem text apart."""
    import tables
    spare = max(h.n['spirit']['spare'], 0); reach = h.drops()
    sup_meta = tables.load().get('supports') or {}
    fam_of = lambda nm: (sup_meta.get(nm) or [0, re.sub(r' [IV]+$', '', nm), 0])[1]
    in_fams = {fam_of(x['name']) for x in now_list}
    more = f'{core.CMD} card support "{skill}" "Name"  for one of them'
    measured_of = lambda xs: [f"{x['name']}: {', '.join(x['told'][:3])}" for x in xs if x.get('told')]
    text_of = lambda x: f"{x['name']} ({x['spirit']:.0f} Spirit" + (f", 5 {x['colour']}" if x['colour'] else '') + f"): {plain(x)}"
    catch = ([muted_note] if muted_note else [])

    if name:
        x = next((x for x in now_list if x['name'].lower() == name.lower()), None)
        if x:
            m_lines = measured_of([x]) or ['Path of Building measures no numeric change for this support']
            return text(title, verdict='It is in there already. Keep it if you want what its text says.', facts=m_lines, gem_text=[f"{x['name']}: {plain(x)}"], catch=catch, rule=mechanics.about(x['text'], most=1), more=f'{core.CMD} card support "{skill}"')
        x = next((x for x in new if x['name'].lower() == name.lower()), None)
        if not x: return text(title, verdict=f'It does not fit: {name} cannot support {skill}.', more=f'{core.CMD} card support "{skill}"')
        attr = _attr_stop(h, x, now_list); sp_short = int(round(x['spirit'] - spare)) if x['spirit'] > spare else 0
        if x['name'].lower() in h.no: verdict = 'The player turned this one down before. Do not bring it up again by yourself.'
        elif sp_short and attr: verdict = f"Nothing fits yet, you are {sp_short} Spirit short and {attr}."
        elif sp_short: verdict = f"Not yet: you are {sp_short} Spirit short ({x['spirit']:.0f} Spirit, {spare} are free)."
        elif attr: verdict = f'Not yet: {attr}.'
        else: verdict = f"It fits {skill} ({x['spirit']:.0f} Spirit). Judge by its text."
        m_lines = [f'Spirit free: {spare}'] + (measured_of([x]) or ['Path of Building does not measure utility effects'])
        if x['tier'] > reach: catch.append(f'Most players have to wait for it: {later(x)}')
        return text(title, verdict=verdict, facts=m_lines, gem_text=[text_of(x)], costs=[f"{x['spirit']:.0f} Spirit" if x['spirit'] else '', f"5 {x['colour']}" if x['colour'] else ''], catch=catch, rule=mechanics.about(x['text'], most=1), more=f'{core.CMD} card support "{skill}"')

    cands = [x for x in new if x['name'].lower() not in h.no and 0 < x['tier'] <= reach and not x['lineage'] and fam_of(x['name']) not in in_fams]
    dedup = lambda xs: sorted({fam_of(x['name']): x for x in sorted(xs, key=lambda y: (y['tier'], -y['spirit'], y['name']))}.values(), key=lambda y: (y['spirit'], -y['tier'], y['name']))
    fitting = dedup([x for x in cands if not _attr_stop(h, x, now_list) and x['spirit'] <= spare])
    spirit_only = dedup([x for x in cands if not _attr_stop(h, x, now_list) and x['spirit'] > spare])
    attr_only = [x for x in cands if _attr_stop(h, x, now_list)]
    if not r['free']:
        m_lines = [f'Spirit free: {spare}'] + (measured_of(now_list) or ['Path of Building measures no numeric change for the socketed supports'])
        g_lines = [f"{x['name']}: {plain(x)}" for x in now_list[:4]]
        return text(title, verdict=f'All sockets of {skill} are filled. Judge by the gem texts below.', facts=m_lines, gem_text=g_lines, catch=catch, more=more)
    if not fitting and spirit_only:
        short = int(round(spirit_only[0]['spirit'] - spare))
        m_lines = [f'Spirit free: {spare}'] + (measured_of(spirit_only[:3]) or ['Path of Building does not measure utility effects'])
        return text(title, verdict=f'Nothing fits yet, you are {short} Spirit short.', facts=m_lines, gem_text=[text_of(x) for x in spirit_only[:3]], catch=catch, more=more)
    if fitting:
        shown = fitting[:4]
        m_lines = [f'Spirit free: {spare}'] + (measured_of(shown) or ['Path of Building does not measure utility effects'])
        if spirit_only: catch.append(f"More open up with {int(round(spirit_only[0]['spirit'] - spare))} more Spirit (for example {spirit_only[0]['name']}).")
        return text(title, verdict=f"{many(len(shown), 'utility support')} fit{'s' * (len(shown) == 1)} {skill} right now. Pick by what you want from the gem text.", facts=m_lines, gem_text=[text_of(x) for x in shown], catch=catch, more=more)
    if attr_only:
        return text(title, verdict=f'Nothing fits yet: short on Attributes for the compatible supports of {skill}.', facts=[f'Spirit free: {spare}'], catch=catch, more=f'{core.CMD} db supports "{skill}" --max-tier 5')
    return text(title, verdict=f'No reachable utility supports fit {skill} right now.', facts=[f'Spirit free: {spare}'], catch=catch, more=f'{core.CMD} db supports "{skill}" --max-tier 5')


def support(h, skill, name=None, again=False):
    mine = skills_of(h); skill = {k.lower(): k for k in mine}.get(skill.lower())
    if not skill: raise Unknown(f"{core.character()} has no such skill. In use: {', '.join(mine)}.")
    title = f"SUPPORT {name + ' for ' if name else 'for '}{skill} ({h.fits()})"
    known = {n.lower(): n for n, in reference.rows("SELECT name FROM gems WHERE kind = 'support'")}
    if name and name.lower() not in known: raise Unknown(f'There is no support called "{name}".' + close(name, known.values()))
    skill_meta = reference.rows("SELECT gem_type, tags FROM gems WHERE kind = 'skill' AND name = ?", skill)
    gem_type, tag_str = skill_meta[0] if skill_meta else ('', '')
    is_persistent = 'Persistent' in (tag_str or '') or totals.reserved(mine[skill]) > 0
    is_buff = gem_type == 'Buff' and is_persistent
    is_muted = skill.lower() in {x.lower() for x in now.muted(h.plan)}
    muted_note = None
    if is_muted:
        unmute = f'Unmute it only if you started using it again:  {core.CMD} plan unmute "{skill}"'
        if name:
            desc_row = reference.rows("SELECT description FROM gems WHERE kind = 'support' AND lower(name) = ?", name.lower())
            desc = re.sub(r'\s+', ' ', (desc_row[0][0] if desc_row else '') or '').strip()
            if not PASSIVE_SUPPORT.search(desc):
                return text(title, verdict=f'You muted {skill}, so {known[name.lower()]} does nothing here.', facts=['Measured: skipped because this skill is muted'], gem_text=[f"{known[name.lower()]}: {plain(dict(text=desc))}"] if desc else [], next=unmute)
            muted_note = f'{skill} is muted, though the gem text says it acts while the skill is active (only if kept toggled on).'
        else:
            socketed = [x.get('typeLine') for x in mine[skill].get('socketedItems') or [] if x.get('typeLine')]
            acting = []
            for sname in socketed:
                drow = reference.rows("SELECT description FROM gems WHERE kind = 'support' AND name = ?", sname)
                ddesc = re.sub(r'\s+', ' ', (drow[0][0] if drow else '') or '').strip()
                if PASSIVE_SUPPORT.search(ddesc): acting.append((sname, plain(dict(text=ddesc))))
            if not (acting and is_persistent):
                return text(title, verdict=f'You muted {skill}, so its supports do nothing.', facts=['Measured: skipped because this skill is muted'], next=unmute)
            return text(title, verdict=f"{skill} is muted, so active supports do nothing, though {facts.named([n for n, _ in acting])} say{'s' * (len(acting) == 1)} it works while the skill is active.",
                        facts=['Measured: skipped because this skill is muted'], gem_text=[f'{n}: {t}' for n, t in acting[:4]], catch=['Only works if you keep the skill toggled on.'], next=unmute)
    r = ranked(h, skill, again); into = 'a free socket' if r['free'] or not r['now'] else None
    now_list = [as_played(h, skill, dict(x, all=x['grown']['all'] if x['grown'] and x['grown']['all'] is not None else x['gain'][0])) for x in r['now']]
    new, grown = (sorted((as_played(h, skill, dict(x, all=x['grown']['all'] if x['grown'] and x['grown']['all'] is not None else x['gain'][0])) for x in r[k]), key=lambda x: -x['gain'][0]) for k in ('new', 'more'))
    place = lambda x: 'in ' + into if into and not x['over'] else f"in place of {x['over']}" if x['over'] else 'in a free socket'
    if not r['damage'] or is_buff:
        return _utility_support_card(h, title, skill, r, now_list, new, known[name.lower()] if name else None, muted_note)
    good = lambda xs: [x for x in xs if x['name'].lower() not in h.no and x['tier'] and not x['lineage'] and not waits(x) and not room(h, x, now_list) and x['gain'][0] >= CLEAR]
    fine = good(new); reach = h.drops(); free = [x for x in fine if x['tier'] <= reach]; extra = lightest([x for x in good(grown) if x['tier'] <= reach])
    steps, top, light = [], 0, lightest(free)  # the best one of each tier, when it beats all that is easier to get
    for t in range(1, 6):
        x = lightest([x for x in free if x['tier'] == t and (light['heavy'] or not x['heavy'])])
        if x and x['gain'][0] > top + 1: steps.append(x); top = x['gain'][0]
    stem = lambda x: re.sub(r' [IV]+$', '', x['name'])
    line = lambda x: f"{x['name']} (tier {x['tier']}): {by_steps(x) + ',' if x['grown'] else percent(x['gain'][0]) + ' damage'} {place(x)}" + (f", {', '.join(dict.fromkeys(x['heavy'] + x['told'][:2]))}" if x['told'] else '')
    weakest = min((x for x in now_list if not x['blank'] and not x['side']), key=lambda x: -x['gain'][0], default=None); mute = [x for x in now_list if x['blank']]; true = facts.assumed(r['assumed']).replace('Counted as true in a fight: ', '').rstrip('.') or None
    more = f'{core.CMD} card support "{skill}" "Name"  for one of them'
    ask = lambda xs: next((f'Ask once which skill starts the fights, and whether {w} is full after it. Then:  {core.CMD} plan opener "Skill"  and, if it is,  {core.CMD} plan full "{w}"  and look again' for x in xs if x['grown'] and not x.get('ready') for w in [x['grown']['what']]), None) if not h.profile['build']['openers'] else None
    ready = lambda xs: '; '.join([true] * bool(true) + list(dict.fromkeys(f"{x['grown']['what']} is full by the time {skill} hits" for x in xs if x.get('ready')))) or None
    starts = lambda xs: [f"{skill} starts the fights of this player: what builds up is counted as not there yet"] if opens(h, skill) and any(x['grown'] for x in xs) else []
    dear = ''.join(f', {t}' for t in extra['heavy'] + [t for t in extra['told'] if 'cost' in t]) if extra else ''
    socket = [f"One more socket, with a {r['orb']}, and {extra['name']} (tier {extra['tier']}) in it: {percent(extra['gain'][0])} damage{dear}. Nothing has to go for it"] if extra else []
    others = [f"In there for something else than damage, so that is no reason to take it out: {'; '.join(x['name'] + ' (without it ' + ', '.join(x['heavy'] or x['told'][:1]) + ')' for x in now_list if x['side'])}"] if any(x['side'] for x in now_list) else []
    unknown = [f"Path of Building does not count what {x['name']} does, so it is not the one to take out. It says: {plain(x)}" for x in mute[:1]]
    if not name:
        cond = [x for x in new if x['name'].lower() not in h.no and 0 < x['tier'] <= reach and not x['lineage'] and waits(x) and not room(h, x, now_list) and x['gain'][0] >= max(CLEAR, .8 * top)]; cond = list({stem(x): x for x in cond[::-1]}.values())[::-1][:2]
        best = steps[-3:][::-1]; also = list({stem(x): x for x in free[::-1] if stem(x) not in {stem(y) for y in best}}.values())[::-1][:5 - len(best)]; also.sort(key=lambda x: -x['gain'][0])
        then = next((x for x in fine if x['tier'] > reach and x['gain'][0] >= top + CLEAR), None); short = lambda x: f"{x['name']} (tier {x['tier']}) {percent(x['gain'][0])}" + (f" but {', '.join(x['heavy'])}" if x['heavy'] else '')
        price = f" It has a price the player feels: {', '.join(steps[-1]['heavy'])}. Ask whether that is fine." if steps and steps[-1]['heavy'] else ''
        first = extra and extra['gain'][0] >= top + CLEAR and f"One more socket does the most: a {r['orb']}, then {extra['name']} in it, {percent(extra['gain'][0])} damage{dear}. " + (f"Without the orb: {steps[-1]['name']} {place(steps[-1])}." if top >= SMALL else f"The {len(now_list)} in there can stay as they are.")
        little = steps and 0 < top < SMALL and into is None and f"Leave it as it is. The best swap, {steps[-1]['name']}, is only {percent(top)} damage."
        return text(title, verdict=first or little or f"{steps[-1]['name']} is the best pick, {'when the player has a gem of tier ' + str(steps[-1]['tier']) + '. Otherwise the best one of a lower tier' if len(steps) > 1 else 'a tier ' + str(steps[-1]['tier']) + ' gem'}.{price}" if steps else 'Nothing without a catch does clearly more than what is in there now.',
                    facts=[line(x) for x in best] + ([] if first else socket) + ([f"Next best: {'; '.join(map(short, also))}. Each is measured by itself: two together can do more or less"] if also else []) + ([f"For later: {short(then)}, {later(then)}"] if then else []) + ([f"The weakest one in it now: {weakest['name']}, worth {max(-weakest['gain'][0], 0):.0f}% damage" + (f". Without it: {', '.join(weakest['heavy'] or weakest['told'][:1])}" if weakest['told'] else '')] if weakest and not r['free'] else []) + others,
                    catch=[f"{line(x)}. {'It has to be built up first' if x['grown'] else 'ONLY when this holds: ' + plain(x)}" for x in cond], rule=mechanics.about(*(x['text'] for x in [*best, *cond, *now_list]), most=1), true=ready([*best, *cond]), next=ask(cond),
                    unsure=unknown + ['Only damage is compared. A support for area, speed or safety can be the better choice for this player.'], more=more)
    x = next((x for x in now_list if x['name'].lower() == name.lower()), None)
    if x:
        swap = next(iter(steps[::-1]), None); rule = mechanics.about(x['text'], most=1)
        if x['blank']: return text(title, verdict='It is in there already. Your call: Path of Building does not count what it does.', facts=[f'The gem says: {plain(x)}'], rule=rule, more=more)
        keep = (x is not weakest) or r['free'] or not swap or swap.get('over') != x['name'] or swap['gain'][0] < SMALL
        return text(title, verdict=f"It is in there already. {'Keep it.' if keep else 'It is the weakest one of this skill.'}", facts=[f"Without it: {percent(x['gain'][0])} damage" + (f", {', '.join(x['told'][:3])}" if x['told'] else '')] + ([f'Better there: {line(swap)}'] if not keep else []) + socket, rule=rule, more=more)
    x = next((x for x in new if x['name'].lower() == name.lower()), None)
    if not x: return text(title, verdict=f'It does not fit: {known[name.lower()]} cannot support {skill}.', more=more)
    stop, there = room(h, x, now_list), [y for y in free if y['tier'] <= max(x['tier'], 1) and y['name'] != x['name']]; best = lightest(there)
    cut = f"it cuts the damage of {skill} by {-x['gain'][0]:.0f}%"
    if x['name'].lower() in h.no: verdict = 'The player turned this one down before. Do not bring it up again by yourself.'
    elif x['gain'][0] <= -CLEAR: verdict = f'Skip it: {cut}.' if not x['helps'] else f'Not for damage: {cut}. Only for what else it does, when the player wants that.'
    elif stop: verdict = f"Not yet: {'; '.join(stop)}."
    elif x['gain'][0] < CLEAR and x['helps']: verdict = 'Not for damage. Only for what else it does, when the player wants that.'
    elif x['gain'][0] < CLEAR: verdict = 'Skip it: it does nothing good here that can be measured.' if not x['open'] and not waits(x) else 'Your call: what it does cannot be measured here.'
    elif waits(x): verdict = 'Good only when its condition holds in the fights of this player. Ask, or skip it.'
    elif x['heavy'] and best and not best['heavy'] and best['gain'][0] >= x['gain'][0] - CLEAR: verdict = f"Rather {best['name']}: as much damage, and it does not cost {', '.join(x['heavy']).lstrip('-')}."
    elif best and best['gain'][0] > 1.25 * x['gain'][0]: verdict = f"Fine, but {best['name']} does more and is as easy to get."
    else: verdict = 'Put it in.' if not x['heavy'] else f"Good damage, for a price the player feels: {', '.join(x['heavy'])}. Ask whether that is fine."
    return text(title, verdict=verdict, facts=[line(x)] + ([f'The best of the same tier or lower: {line(best)}'] if best else []) + (socket if extra and extra['name'] == x['name'] else []), costs=[f"5 {x['colour']}" if x['colour'] else ''], catch=starts([x]) + catches(x) + ([f'Most players have to wait for it: {later(x)}'] if x['tier'] > reach else []) + [f'The gem says: {plain(x)}'], rule=mechanics.about(x['text'], most=1), next=ask([x]), true=ready([x]), more=f'{core.CMD} card support "{skill}"  for the best ones')


# ---------- an item ----------

def typed(lines):
    """The lines of an item as the game copies them, without what is only said about them: { Prefix Modifier ... }, the range in 52(51-53), (rune)."""
    return [x for l in lines if (x := re.sub(r'\s*\((?:rune|implicit|enchant|crafted|fractured|desecrated)\)$', '', re.sub(r'(?<=\d)\(-?[\d.]+--?[\d.]+\)', '', l)).strip()) and not x.startswith(('{', '--'))]


def made(h, slot, lines, base=None, quality=None, level=None, name=None, unique=False, sockets=0):
    """(the item in the shape of an import, what was taken for granted about it)"""
    in_it = any(re.search(r'\(rune\)\s*$', x) for x in lines); lines = typed(lines)
    worn = slots.worn_in(h.c, slot); have = now.attributes_short(h.c, h.n); took = []
    if base:
        b = gear.bases().get(base) or next((x for n, x in gear.bases().items() if n.lower() == base.lower()), None)
        if not b: raise Unknown(f'There is no base called "{base}".' + close(base, gear.bases()))
        fits = b['type'] == gear.SLOTS[slot][1] if gear.SLOTS[slot][1] else bool(gear.weapon_type(b)) if slot == 'weapon' else (b['type'] in gear.OFFHANDS or (bool(gear.weapon_type(b)) and not gear.WEAPONS[gear.weapon_type(b)][3]))
        if not fits: raise Unknown(f"{b['name']} is no {slot}, it is a {b['type']}.")
    else:
        b = gear.base_of(worn) if worn else slots.base_for(h.c, slot, have)
        if not b: raise Unknown('Give the base as well: --base "Name", the line under the name of the item.')
        took.append(f"no base was given, so it is counted as {'the one that is worn now' if worn else 'an ordinary one'}, {b['name']}")
    low = {re.sub(r'[\d.]+', '#', x.lower()) for x in lines}; own = [x for x in (b.get('implicit') or '').split('\n') if x and 'Grants Skill' not in x]
    mean = [re.sub(r'\((\d+)-(\d+)\)', lambda m: str((int(m[1]) + int(m[2])) // 2), x) for x in own]
    mean = [x for x in mean if re.sub(r'[\d.]+', '#', x.lower()) not in low]
    if mean and any('(' in x for x in own): took.append(f"the line every {b['name']} has is counted with a middle roll: {'; '.join(mean)}")
    if quality is None and worn and character.quality(worn) and (b.get('weapon') or b.get('armour')): quality = character.quality(worn); took.append(f'{quality}% quality like yours')
    it = pretend.item(b['name'], gear.SLOTS[slot][0], lines, level=level or b['level'], implicit=mean, name=name or 'This one', quality=quality or 0, needs=gear.needs(b), rarity='Unique' if unique else 'Rare', x=slots.place(h.c)[1] if slot == 'jewel' else 0, sockets=0 if in_it else sockets)
    runes = market.sockets(worn) and [r.get('typeLine') for r in worn.get('socketedItems') or []]
    if runes and not in_it: took.append(f"its {many(sockets, 'socket')} take the runes of the old one: {', '.join(dict.fromkeys(runes))}" if sockets else f'it has no rune in it, and what is worn has {len(runes)}. Empty sockets on it? Ask again with --sockets and how many')
    if worn and worn.get('grantedSkills') and 'Grants Skill' in (b.get('implicit') or '') and gear.base_of(worn) and gear.base_of(worn)['type'] == b['type']: it['grantedSkills'] = worn['grantedSkills']
    return it, took


def item(h, slot, lines, base=None, quality=None, level=None, name=None, unique=False, sockets=0, keep=None):
    """keep: a dict that gets what was measured, for whoever wants more than the words."""
    import hunt
    slot = 'weapon' if slot.lower() in map(str.lower, gear.WEAPONS) else gear.OTHER_WORDS.get(slot.lower(), slot.lower())
    if slot not in gear.SLOTS: raise Unknown(f"The slot has to be one of: {', '.join(gear.SLOTS)}.")
    if slot == 'jewel' and slots.place(h.c)[1] is None: raise Unknown('There is no Jewel Socket on the passive tree yet, so a jewel has no place to go.')
    if not lines: raise Unknown('Type every line of the item in quotes, as it is printed.')
    worth.measure(h.source, h.act, h.ahead); rows = []
    for s in ['ring', 'second ring'] if slot == 'ring' else [slot]:  # an empty one too: that is where a ring does most
        it, took = made(h, s, lines, base, quality, level, name, unique, sockets); worn = slots.worn_in(h.c, s)
        rows.append(dict(slot=s, it=it, took=took, worn=worn, after=totals.numbers(hunt.put_on(h.c, it, gear.SLOTS[s][0]), h.cls, h.ahead)))
    for r, m in zip(rows, engine.try_on(h.source, h.ahead, [r['it'] for r in rows], True)): r['m'] = m; r['feel'] = worth.comfort(r['it']) - worth.comfort(r['worn']); r['total'] = worth.total(m['damage'], m['survival']) + r['feel'] if m else 0
    r = max(rows, key=lambda r: r['total']); it, m, worn, after = r['it'], r['m'], r['worn'], r['after']; title = f"ITEM for {r['slot']} ({h.fits()})"
    if keep is not None: keep.update(m=m, slot=r['slot'], after=after)
    if not m: return text(title, verdict='Path of Building cannot count this item, so judge it by its lines.', next='Is the base right? Give it with --base "Name"')
    had, lv = totals.shortages(h.n), h.c.get('level') or 1
    short = {a: n for a, n in totals.shortages(after).items() if n > had.get(a, 0)}; soon = totals.closes(h.n, after, totals.gem_wants(h.c))
    falls = [f"{y['element']} drops to {y['real']}%" for x, y in zip(h.n['resistances'], after['resistances']) if y['under'] and y['under'] > x['under'] and y['element'] != 'Chaos']
    holes = [f"{y['element']} drops to {y['real']}%, {y['goal']}% is what {acts.act_name(h.ahead)} asks for" for x, y in zip(h.n['resistances'], after['resistances']) if y['under'] and y['under'] > x['under'] and y['element'] != 'Chaos']
    stop = ([f"it asks for level {totals.asks_level(it)}"] if totals.asks_level(it) > lv else []) + [f'{n} {a} short' for a, n in short.items()] + ([f"{-after['spirit']['spare']} Spirit too much is reserved then, a buff goes off"] if after['spirit']['spare'] < min(0, h.n['spirit']['spare']) else [])
    before = {k: m['now'][k] for k in facts.HITS}; then = {**before, **{k: v[1] for k, v in facts.moved(m['seen']).items() if k in before}}; weak, low = min(before, key=before.get), min(then, key=then.get); side = 100 * (then[low] / max(before[weak], 1) - 1)  # where the character dies first
    better = r['total'] >= CLEAR; much = r['total'] >= 4 * CLEAR; one_node = short and sum(short.values()) <= hunt.ONE_NODE and totals.asks_level(it) <= lv and after['spirit']['spare'] >= min(0, h.n['spirit']['spare']) and (much or not falls); mend = ' Then fix the resistance it takes away.' if falls else ''; old = slots.name_of(worn) if worn else None
    lose = hunt.loss(dict(tried={k: m[k] for k in engine.TRIED}))
    if better and not stop and lose >= 4 * CLEAR and r['total'] - lose < CLEAR:  # evading more often is no comfort to somebody who dies from one hit
        worst = f"the biggest {low} hit survived goes from {facts.hit(before[low])} to {facts.hit(then[low])}" if then[low] < before[low] else f'something gets {lose:.0f}% worse'
        verdict = f"A REAL CHOICE: better in sum, but {worst}. Say both sides and ask."
    elif stop and better: verdict = f"WEAR IT after one travel passive for the Attribute: {'; '.join(stop)}.{mend}" if one_node else f"STASH IT: better than what is worn, but not yet: {'; '.join(stop + falls)}."
    elif better and holes and not much: verdict = 'STASH IT until another piece brings the resistance back.'
    elif better: verdict = 'WEAR IT.' + mend
    elif side >= 4 * CLEAR and not stop: verdict = f"A REAL CHOICE: the weakest side, {weak} hits, gets {side:.0f}% better, and the character dies there first. But {facts.named(falls) if falls else 'in sum ' + (old or 'an empty slot') + ' is better'}. Say both sides and ask."
    elif r['total'] > -CLEAR and worn: verdict = f'KEEP {old}: this one is about the same.'
    else: verdict = f'SELL IT: {old} is better for this character.' if worn else 'SELL IT: it does nothing here.'
    if worn and worn.get('rarity') == 'Unique' and better: holes.append(f'{old} is a unique, worn for what it does. Its special line goes')
    gains = facts.told((m['damage'],), m['seen'], small=True); gains[1:1] = m['more']; gone = [[x for x in l if worth.general(x)] for l in worth.oddities(it, worn)[:2]]
    lost, new = facts.skills_of(m['seen']); holes += [f'The skill {w} goes, and no number here has it' for _, w, counted in lost if not counted]
    skills = ' and '.join(x for x in ('loses ' + facts.named([w for _, w, c in lost if c]) if any(c for *_, c in lost) else '', 'brings ' + facts.named([w for _, w, _ in new]) if new else '') if x)
    return text(title, verdict=verdict,
                facts=[f"Against {old or 'nothing in that slot'}: {', '.join(gains[:8]) or 'no difference that can be measured'}" + (f". Damage is that of {facts.named(list(m['skills'])) if m['skills'] else 'the first skill'}{' together' if len(m['skills']) > 1 else ''}" if abs(m['damage']) >= 1 else '')] + ([f"The weakest side {'gets better' if side > 0 else 'gets worse'}: from a {weak} hit of {before[weak]:.0f} to a {low} hit of {then[low]:.0f}, the biggest one survived"] if abs(side) >= CLEAR else []) + ([f"What the numbers leave out: {', '.join((['gains ' + ', '.join(gone[0][:2])] if gone[0] else []) + (['loses ' + ', '.join(gone[1][:2])] if gone[1] else []))}"] if gone[0] or gone[1] else []) + ([f'Skills of the items: {skills}'] if skills else []),
                catch=holes + [f'{n} {a} short for the next gem level' for a, n in soon.items() if a not in short],
                true='; '.join(r['took'] + ([f"how much safety counts, learned from the deaths in the log: {adapt.now()['why']}"] if adapt.now()['why'] else [])) or None, unsure=[f"Path of Building cannot read, so not counted: {'; '.join(m['unread'][:3])}"] if m['unread'] else [],
                next='What it would bring on the market is not known here, only what it does for this character. coach.py sell asks the market.' if verdict.startswith('SELL') else None)


# ---------- now ----------

def standing(s):
    """The card for "what now?", out of the state that now.py worked out."""
    jobs = [j for j in s['jobs'] if j['kind'] not in ('done',)]; say = lambda j: j['a'] + (f": {j['b']}" if j['b'] else '') + (f" ({j['gain']})" if j.get('gain') else '')
    fix = [j for j in jobs if j['kind'] == 'fix']; rest = [j for j in jobs if j not in fix and j['kind'] != 'goal']; first = (fix + rest or [None])[0]; p = s['pool'] if s['pool'] and not s['pool']['old'] else None
    r = next(iter(s['routes']), None); slot = next((x for x in s['swaps'] if not x['new'] and x['gain'] and x['gain'] >= slots.CLEAR), None); weak = facts.weakest(p) if p else None
    hole = next((k for k in s['skills'] if k['empty'] and k['kind'] == 'attack'), None)
    road = r and f"Next passive{' (a suggestion, nobody chose it)' if r.get('suggested') else ''}: {r['target']}, {many(r['points'], 'point')}, {r['where']}" + (f": {r['gain']}" if r['gain'] else '') + now.wasted(r)
    act = f"In {acts.act_name(s['act'])} the" if s['ahead'] != s['act'] else 'The'; soon = f". Gear and passives are judged for {acts.act_name(s['ahead'])} already" if s['ahead'] != s['act'] else ''
    return text('NOW', verdict=f"{'Fix this first' if first in fix else 'The best next step'}: {say(first)}." if first else 'All is well. Play on.',
                facts=([f'After that: {say(j)}' for j in (fix + rest)[1:3]]) + ([road] if road else []) + ([f"The slot that would gain most: {slot['slot']}, an ordinary good one gives {', '.join(slot['facts'][:3]) or 'a bit of everything'}"] if slot else [])
                + ([f"{act} weakest side is {weak}: {p[weak]} is the biggest hit survived{soon}"] if weak else []),
                catch=[f'The goal "{g}" has stood for hours: done, dropped or still right?' for g, at in s['goals'] if core.time.time() - at > 2 * 3600][:1] + s['tight'][:1],
                true=facts.assumed(p.get('assumed') or []).replace('Counted as true in a fight: ', '').rstrip('.') if p and p.get('assumed') else None,
                more=[f'{core.CMD} card passive "{r["target"] if r else "Name"}"', f'{core.CMD} card support "{hole["name"] if hole else "Skill"}"' + ('  for its empty socket' if hole else ''), f'{core.CMD} card item {slot["slot"] if slot else "boots"} "line" "line"  for something that was found']
                + ([f'{core.CMD} hunt {slot["slot"]}  when the player asks for the market'] if slot and s['market'] else []) + [f'{core.CMD} now --show gear  (or road, skills, slots, notables, todo, changes, all)'])


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py card', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('now', 'passive', 'support', 'item', 'gem', 'craft')); ap.add_argument('words', nargs='*'); ap.add_argument('--again', action='store_true')
    ap.add_argument('--base'); ap.add_argument('--quality', type=int); ap.add_argument('--level', type=int, help='the level the item asks for'); ap.add_argument('--name'); ap.add_argument('--unique', action='store_true'); ap.add_argument('--sockets', type=int, default=0, help='how many empty rune sockets the item has')
    if (sys.argv[1:] if argv is None else argv)[:1] == ['craft']: import craft; return craft.main((sys.argv[1:] if argv is None else argv)[1:])
    words = list(sys.argv[1:] if argv is None else argv); own = [x for a in ap._actions for x in a.option_strings]
    a = ap.parse_args([x if x.split('=')[0] in own or not x.startswith('-') else ' ' + x for x in words]); a.words = [x.strip() for x in a.words]  # a line of an item may start with a minus
    if not core.ready(): raise SystemExit(core.not_ready())
    if a.what == 'now': return now.main(['--card'])
    if not a.words: raise SystemExit(f'Which one? {core.CMD} card --help shows how to ask.')
    imports.save(); h = Hero()
    try:
        if a.what == 'passive': print(passive(h, ' '.join(a.words), a.again))
        elif a.what == 'support': print(support(h, a.words[0], ' '.join(a.words[1:]) or None, a.again))
        elif a.what == 'gem':
            if len(a.words) < 2 or not a.words[-1].isdigit(): raise Unknown(f'Say the skill and the target level, for example: {core.CMD} card gem "Wind Dancer" 19')
            print(gem(h, ' '.join(a.words[:-1]), int(a.words[-1]), a.again))
        else:
            n = 2 if ' '.join(a.words[:2]).lower() in {*gear.SLOTS, *gear.OTHER_WORDS} else 1  # "second ring", "body armour"
            print(item(h, ' '.join(a.words[:n]), a.words[n:], a.base, a.quality, a.level, a.name, a.unique, a.sockets))
    except Unknown as e: raise SystemExit(str(e))
    except engine.Trouble as e: raise SystemExit(f'Path of Building could not measure it: {e}')


if __name__ == '__main__': main()
