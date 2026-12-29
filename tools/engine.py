#!/usr/bin/env python3
"""Path of Building's own engine, without a window: Life, the biggest hits a character survives, and what a change would do.

  coach.py numbers            work them out for the last import and print them
  coach.py numbers --again    in any case, even when nothing changed

The engine runs in a process of its own, inside the LuaJIT of the Python package lupa, from Path of Building's folder. The same on
Windows and Linux, no DLL. It cannot write there and it cannot open Settings.xml, where the login is (engine.lua).

Damage is that of the first main skill in the build profile that deals any, minions included. Everything is counted as the build
really fights: "switches" in the profile. Survival is one number that is fair to every defence, see lasts() in engine.lua.
Percentages against now hold better than Path of Building's totals do, so those are what the coach gets.
"""
import argparse, hashlib, json, math, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, adapt, core, facts, pretend  # noqa: E402

STATS = core.Mine('auto', 'stats.json')
WANT = dict(life='Life', mana='Mana', es='EnergyShield', ward='Ward', armour='Armour', evasion='Evasion', spirit='Spirit', fire='FireMaximumHitTaken', cold='ColdMaximumHitTaken', lightning='LightningMaximumHitTaken',
            chaos='ChaosMaximumHitTaken', physical='PhysicalMaximumHitTaken', fire_res='FireResistTotal', cold_res='ColdResistTotal', lightning_res='LightningResistTotal', chaos_res='ChaosResistTotal', str='Str', dex='Dex', int='Int')
TRIED = ('damage', 'survival', 'physical', 'fire', 'cold', 'lightning', 'chaos')
PATIENCE = 180  # seconds for one run on a slow PC


class Trouble(Exception):
    """Why there are no numbers, in plain words."""


def inside():
    """The process of its own: a request comes in on stdin, the answer goes out as JSON."""
    ask = json.loads(sys.stdin.buffer.read())
    try: import lupa.luajit21 as lupa
    except ImportError: raise SystemExit(f'the Python package lupa is missing. {core.CMD} setup installs it')
    folder = core.pob_folder()
    if not os.path.exists(os.path.join(folder, 'Launch.lua')): raise SystemExit(f'there is no Path of Building in {folder or "the settings"}')
    ask['lua'] = os.path.relpath(core.pob_lua(), folder).replace('\\', '/')
    with open(os.path.join(HERE, 'engine.lua'), encoding='utf-8') as f: code = f.read()
    os.chdir(folder)
    L = lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False)
    L.globals().REQUEST = L.table_from(ask, recursive=True)

    def python(x):
        if lupa.lua_type(x) != 'table': return x
        d = {k: python(v) for k, v in x.items()}
        return [d[k] for k in sorted(d)] if d and all(isinstance(k, int) for k in d) else d
    try: answer = python(L.execute(code))
    except lupa.LuaError as e: raise SystemExit(f'Path of Building stopped: {str(e)[:400]}')
    sys.stdout.write(json.dumps({**answer, 'strange': answer['strange'] or [], 'assumed': answer['assumed'] or []}))


def run(source, act, tests=(), skills=None, ahead=None, profile=None, more=None):
    """One run: dict(stats, first, strange, assumed, gains, seen, now, trouble). tests are [key, kind, a, b], see the end of engine.lua. With "wear" a is the item.

    act is where the character is, ahead the act that changes are judged for. profile: another one than the player's. more: the Lua code of
    further kinds of tests (synergy.lua), what they find is in map."""
    p, items, plain = profile or core.profile(), [], []
    for t in tests:
        if t[1] == 'wear': items.append(t[2]); t = [t[0], 'wear', len(items), *t[3:]]
        plain.append(list(t))
    with open(source, encoding='utf-8-sig') as f: character = f.read()
    ask = dict(character=character, penalty=acts.penalty(act), ahead=acts.penalty(ahead or act), skills=list(p['build']['main_skills'] if skills is None else skills), fight=[x for x in p['fight']['switches'] if not x.startswith('-')], never=[x[1:].strip() for x in p['fight']['switches'] if x.startswith('-')], want=WANT, facts=facts.FACTS, tests=plain, items=json.dumps(items) if items else None, more=more)
    try:
        r = subprocess.run([sys.executable.replace('pythonw.exe', 'python.exe'), os.path.abspath(__file__), '--inside'], input=json.dumps(ask).encode(), capture_output=True, timeout=PATIENCE,
                           creationflags=core.HIDDEN | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0), **({} if core.WINDOWS else dict(preexec_fn=lambda: os.nice(10))))
    except subprocess.TimeoutExpired: raise Trouble('Path of Building took too long') from None
    if r.returncode: raise Trouble((r.stderr or r.stdout or b'no answer').decode(errors='replace').strip()[-400:])
    out = json.loads(r.stdout)
    out['gains'] = {k: v for k, v in (out['gains'] or {}).items() if all(math.isfinite(x) for x in v)}
    for k in ('trouble', 'left', 'seen', 'map'): out[k] = out[k] or {}  # an empty table of Lua comes out as a list or nothing
    for s in out['seen'].values():
        s['moved'] = s['moved'] or {}
        for k in ('open', 'kind', 'names', 'given') if 'line' in s else (): s['line'][k] = s['line'][k] or []
        for k in ('brought', 'gone'):
            if k in s: s[k] = s[k] or []
    return out


def percent(v): return [round(100 * x, 2) for x in v]


def measure(source, act, tests, skills=None, ahead=None):
    """Many tests, two engines at once when there are enough: about half the wait. The whole answer, gains and trouble put together."""
    jobs = max(1, min(2, int(os.environ.get('WRAECLASTR_ENGINES') or 2)))
    parts = [tests[0::2], tests[1::2]] if jobs > 1 and len(tests) * (4 if any(t[3:] for t in tests if t[1] == 'wear') else 1) > 30 else [tests]
    with ThreadPoolExecutor(jobs) as pool: done = list(pool.map(lambda t: run(source, act, t, skills, ahead), parts))
    return dict(done[0], gains={k: v for d in done for k, v in d['gains'].items()}, **{x: {k: v for d in done for k, v in d[x].items()} for x in ('trouble', 'left', 'seen')})


def plain_runes(it):
    """A listing has its runes in another shape than an import, and Path of Building stops at that."""
    if isinstance(it, list): return [plain_runes(x) for x in it]
    text = lambda m: m if isinstance(m, str) else m.get('description') or ''
    return dict(it, runeMods=[text(m) for m in it['runeMods']]) if it.get('runeMods') else it


def try_on(source, act, items, every=False):
    """What each item would do in the place of what is worn now, in percent (life and es as they would be, dressed when it was counted with
    the quality and runes of the old one, unread: the lines it does not understand and so left out, seen: what moved, for facts.told). None where Path of Building cannot tell. The items look like those in an import, with inventoryId set. A list in the place of one item: all of them on at once.

    every: a piece of gear is there for the whole fight. So damage is that of all main skills, each counting the same, less what the Mana does not
    allow. hits is the same without a look at the Mana, skills says it for each of them, and more has the words for all that (facts.whole)."""
    if not items: return []
    return answers(measure(source, act, [[str(n), 'wear', plain_runes(i), *([True] if every else [])] for n, i in enumerate(items)]), map(str, range(len(items))))


def answers(r, names):
    """What measure() found out about each item that was put on, by the names of the tests."""
    out = []
    for n in names:
        v = r['gains'].get(n)
        one = dict(zip(TRIED, percent(v[:-3]))) if v else {}; mine = (r['seen'].get(n) or {}).get('skills') or []
        by = {s['name']: 100 * s['gain'] for s in mine}
        if by: one['hits'] = sum(by.values()) / len(by); one['damage'], one['more'] = facts.whole(one['hits'], by, facts.flow([s['was'] for s in mine]), facts.flow([s['now'] for s in mine]))
        out.append(dict(one, skills=by, more=one.get('more', []), hits=one.get('hits', one.get('damage')), life=int(v[-3]), es=int(v[-2]), dressed=bool(v[-1]), unread=r['left'].get(n, []), seen=r['seen'].get(n), now=r['now']) if v else None)
    return out


def read(): return core.read_json(STATS, {})


def fresh(source, act):
    """The numbers of this very character, or {} when they were counted for another state of it."""
    import imports
    s = read()
    return s if s.get('life') and s.get('body') == imports.body(source) and s.get('act') == act else {}


def work(act, tests=(), again=False, ahead=None):
    """Numbers for the last import, kept in stats.json. A second import while Path of Building counts is caught by the next call."""
    import imports
    source = imports.newest(); p = core.profile()
    with open(os.path.join(HERE, 'engine.lua'), 'rb') as f: code = hashlib.md5(f.read()).hexdigest()
    how = [p['fight']['switches'], p['build']['main_skills'], core.pob_version(), code, ahead, list(facts.FACTS), hashlib.md5(json.dumps([[*t[:2], pretend.words(t[2])] if t[1] == 'wear' else list(t) for t in tests]).encode()).hexdigest()]
    s = fresh(source, act)
    if s and not again and s.get('how') == how: return s
    at, body = os.path.getmtime(source), imports.body(source)
    r = measure(source, act, list(tests), ahead=ahead)
    s = {k: round(v) for k, v in r['stats'].items()}
    s.update(first=r.get('first'), assumed=r['assumed'], gains={k: percent(v[:2]) for k, v in r['gains'].items()}, seen=r['seen'], now=r['now'], trouble=dict(r['trouble'], **{k: 'Path of Building has no such switch, or the word behind the = means nothing to it. See [fight] in build.toml' for k in r['strange']}))
    s.update({'import': at, 'act': act, 'body': body, 'how': how})
    core.write_json(STATS, s)
    adapt.note(s, at)
    return s


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py numbers', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--again', action='store_true'); a = ap.parse_args(argv)
    import now
    t = time.time(); trouble = now.count_again(a.again); s = read()
    if trouble or not s: raise SystemExit(trouble or 'There are no numbers yet.')
    print(f"Life {s['life']}, Energy Shield {s['es']}, Armour {s['armour']}, Evasion {s['evasion']}. Biggest hit survived: " + ', '.join(f'{k} {facts.hit(s[k])}' for k in ('fire', 'cold', 'lightning', 'chaos', 'physical')) + f". Damage is measured on {s.get('first') or 'no skill, none deals any'} ({time.time() - t:.1f} s)")
    if s.get('assumed'): print(facts.assumed(s['assumed']))
    for k, v in sorted(s.get('gains', {}).items(), key=lambda g: -max(g[1])):
        if not k.startswith('line:'): print(f"  {k}: {', '.join(facts.told(v, (s.get('seen') or {}).get(k))) or 'nothing that can be measured'}")
    for k, v in s.get('trouble', {}).items(): print(f'  {k} could not be measured: {v[:160]}')


if __name__ == '__main__': inside() if sys.argv[1:] == ['--inside'] else main()
