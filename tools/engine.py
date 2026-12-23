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
import argparse, json, math, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, core  # noqa: E402

STATS = os.path.join(core.AUTO, 'stats.json')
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
    sys.stdout.write(json.dumps({**answer, 'strange': answer['strange'] or []}))


def run(source, act, tests=(), skills=None, items=None):
    """One run: dict(stats, first, strange, gains, trouble). tests are [key, kind, a, b], see the end of engine.lua."""
    p = core.profile()
    with open(source, encoding='utf-8-sig') as f: character = f.read()
    ask = dict(character=character, penalty=acts.penalty(act), skills=list(p['build']['main_skills'] if skills is None else skills), fight=list(p['fight']['switches']), want=WANT, tests=[list(t) for t in tests], items=json.dumps(items) if items else None)
    try:
        r = subprocess.run([sys.executable.replace('pythonw.exe', 'python.exe'), os.path.abspath(__file__), '--inside'], input=json.dumps(ask).encode(), capture_output=True, timeout=PATIENCE,
                           creationflags=core.HIDDEN | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0), **({} if core.WINDOWS else dict(preexec_fn=lambda: os.nice(10))))
    except subprocess.TimeoutExpired: raise Trouble('Path of Building took too long') from None
    if r.returncode: raise Trouble((r.stderr or r.stdout or b'no answer').decode(errors='replace').strip()[-400:])
    out = json.loads(r.stdout)
    out['gains'] = {k: v for k, v in (out['gains'] or {}).items() if all(math.isfinite(x) for x in v)}
    out['trouble'] = out['trouble'] or {}
    return out


def percent(v): return [round(100 * x, 1) for x in v]


def measure(source, act, tests, skills=None):
    """Many tests, two engines at once when there are enough: about half the wait. (gains, trouble), both by key."""
    parts = [tests[0::2], tests[1::2]] if len(tests) > 30 else [tests]
    with ThreadPoolExecutor(2) as pool: done = list(pool.map(lambda t: run(source, act, t, skills), parts))
    return {k: v for d in done for k, v in d['gains'].items()}, {k: v for d in done for k, v in d['trouble'].items()}


def try_on(source, act, items):
    """What each item would do in the place of what is worn now, in percent (life and es as they would be, dressed when it was counted with
    the quality and runes of the old one). None where Path of Building cannot tell. The items look like those in an import, with inventoryId set."""
    if not items: return []
    if len(items) > 20:
        half = (len(items) + 1) // 2
        with ThreadPoolExecutor(2) as pool: return sum(pool.map(lambda part: try_on(source, act, part), (items[:half], items[half:])), []) if half <= 20 else [x for k in range(0, len(items), 40) for x in try_on(source, act, items[k:k + 40])]
    text = lambda m: m if isinstance(m, str) else m.get('description') or ''  # a listing has its runes in another shape than an import, and Path of Building stops at that
    items = [dict(i, runeMods=[text(m) for m in i['runeMods']]) if i.get('runeMods') else i for i in items]
    rows = run(source, act, [[str(n), 'wear', n] for n in range(1, len(items) + 1)], items=items)['gains']
    out = []
    for n in range(1, len(items) + 1):
        v = rows.get(str(n))
        out.append(dict(zip(TRIED, percent(v[:-3])), life=int(v[-3]), es=int(v[-2]), dressed=bool(v[-1])) if v else None)
    return out


def edited(it, lines, key='explicitMods'):
    """An item with other lines. Path of Building believes the ids in "mods" more than the words, so those have to go, and it needs an id of its own."""
    return {k: v for k, v in dict(it, **{key: lines}, id=f"{it.get('id', 'item')}-edited").items() if k != 'mods'}


def read(): return core.read_json(STATS, {})


def fresh(source, act):
    """The numbers of this very character, or {} when they were counted for another state of it."""
    import imports
    s = read()
    return s if s.get('life') and s.get('body') == imports.body(source) and s.get('act') == act else {}


def work(act, tests=(), again=False):
    """Numbers for the last import, kept in stats.json. A second import while Path of Building counts is caught by the next call."""
    import imports
    source = imports.newest(); tests = [list(t) for t in tests]; p = core.profile()
    how = [p['fight']['switches'], p['build']['main_skills'], core.pob_version()]
    s = fresh(source, act)
    if s and not again and s.get('tests') == tests and s.get('how') == how: return s
    at, body = os.path.getmtime(source), imports.body(source)
    r = run(source, act, tests)
    raw = {t[0] for t in tests if t[1] == 'skill'}
    s = {k: round(v) for k, v in r['stats'].items()}
    s.update(first=r.get('first'), gains={k: v if k in raw else percent(v) for k, v in r['gains'].items()}, trouble=dict(r['trouble'], **{k: 'Path of Building no longer has this switch, see [fight] in player/build.toml' for k in r['strange']}))
    s.update({'import': at, 'act': act, 'body': body, 'tests': tests, 'how': how})
    core.write_json(STATS, s)
    return s


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py numbers', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--again', action='store_true'); a = ap.parse_args(argv)
    import now
    t = time.time(); trouble = now.count_again(a.again); s = read()
    if trouble or not s: raise SystemExit(trouble or 'There are no numbers yet.')
    print(f"Life {s['life']}, Energy Shield {s['es']}, Armour {s['armour']}, Evasion {s['evasion']}. Biggest hit survived: " + ', '.join(f'{k} {s[k]}' for k in ('fire', 'cold', 'lightning', 'chaos', 'physical')) + f". Damage is measured on {s.get('first') or 'no skill, none deals any'} ({time.time() - t:.1f} s)")
    for k, v in sorted(s.get('gains', {}).items(), key=lambda g: -max(g[1])): print(f'  {k}: {v[0]:+.1f}% damage, {v[1]:+.1f}% survival')
    for k, v in s.get('trouble', {}).items(): print(f'  {k} could not be measured: {v[:160]}')


if __name__ == '__main__': inside() if sys.argv[1:] == ['--inside'] else main()
