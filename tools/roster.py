#!/usr/bin/env python3
"""The characters of this player, and which one is coached. Each has a folder of its own in player/characters.

  coach.py characters         who is there, and who is played now
  coach.py play "Name"        coach that one from now on. An open page follows by itself within seconds

A new character comes in with setup:  coach.py setup character
In the folder: build.toml, HANDOFF.md, plan.json, hunt.json, NOW.md, imports/ and auto/ (deaths, levels, measured numbers).
Next to them stays what belongs to the person and the PC: settings.toml, LEARNED.md, stash.json and auto/.
"""
import argparse, filecmp, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402

PLAYED = 'played.json'  # in auto/ of a character: [[from, to], ...], when this one was coached. The game's log does not say who is playing
SHARED = ('window.json', 'by_hand.json', 'want.txt', 'status.txt', 'timer.log', 'display.log', 'market_calls.json', 'farm.json', 'no_path_of_building.json')  # files in player/auto that are about the PC or the person
OLD = ('HANDOFF.md', 'plan.json', 'hunt.json', 'NOW.md')  # what stood in player/ itself when there was only one character, besides build.toml


# ---------- who is there ----------

def name_in(folder):
    """The character a folder belongs to. Its build.toml says so, the name of the folder is only close to it. '' when there is none."""
    path = os.path.join(folder, 'build.toml')
    try: return core.load_toml(path, core.PROFILE_SHAPE)['character']['name'] if os.path.exists(path) else ''
    except core.Broken: return os.path.basename(folder)  # it is there, with a typo in it


def everybody():
    """{name: folder} of all characters, in the order of the folders."""
    try: folders = sorted(e.path for e in os.scandir(core.CHARACTERS) if e.is_dir())
    except OSError: return {}
    return {n: f for f in folders for n in [name_in(f)] if n}


def folder_for(name):
    """The folder of this character, or the one it would get. Two names never share one, also not where Windows sees no difference."""
    there = everybody()
    if name in there: return there[name]
    taken = {os.path.basename(f).casefold() for f in there.values()}
    base = core.safe_name(name); k = 1
    while (base if k == 1 else f'{base}_{k}').casefold() in taken: k += 1
    return os.path.join(core.CHARACTERS, base if k == 1 else f'{base}_{k}')


def current():
    """The folder of the one that is played, None when nobody is. With a single character there is nothing to choose."""
    if os.path.exists(os.path.join(core.PLAYER, 'build.toml')) or os.path.isdir(os.path.join(core.PLAYER, 'builds')): carry_over()
    there, want = everybody(), core.settings()['you']['playing']
    if want in there: return there[want]
    if want and (near := next((f for f in there.values() if os.path.basename(f) == core.safe_name(want)), None)): return near  # its build.toml has a typo in it, or another name by now
    return next(iter(there.values())) if len(there) == 1 and not want else None


def why_nobody():
    """What to do when no character is chosen."""
    there, want = everybody(), core.settings()['you']['playing']
    if not there: return core.NOT_READY
    return (f'There is no folder for {want} in {core.shown(core.CHARACTERS)}. ' if want else 'Nobody is chosen yet. ') + f"There is: {', '.join(there)}. Choose with:  {core.CMD} play \"Name\""


def switched():
    """Has the player gone on to another character since this program started?"""
    want = core.settings()['you']['playing']
    return bool(want and core._hero and want != core.character() and want in everybody())


# ---------- switching ----------

def take(name):
    """This program works for that character from now on. Nothing is saved with it."""
    core._hero[:] = [folder_for(name)]
    return core._hero[0]


def _spans(folder): return core.read_json(os.path.join(folder, 'auto', PLAYED), None)


def play(name, was=''):
    """From now on that one is coached: the settings say so, and the game's log counts for that one. was: who it was until now, when the
    settings do not say. When nobody knows, the whole log counts."""
    folder, t, there = take(name), time.time(), everybody()
    was = core.settings()['you']['playing'] or was
    if was and was != name:
        if old := there.get(was): core.write_json(os.path.join(old, 'auto', PLAYED), [[a, b or t] for a, b in _spans(old) or [[0, None]]])
        core.write_json(os.path.join(folder, 'auto', PLAYED), (_spans(folder) or []) + [[t, None]])
    _remember(name)
    return folder


def _remember(name):
    """Only this one line of settings.toml changes, so that notes the player wrote into the file stay."""
    try:
        with open(core.SETTINGS, encoding='utf-8-sig') as f: text = f.read()
    except FileNotFoundError: text = ''
    line = f'playing = {core.toml_value(name)}  # {core.SETTINGS_SHAPE["you"]["playing"][1]}'
    new, n = re.subn(r'(?m)^playing\s*=.*$', lambda _: line, text, count=1)
    if not n: new, n = re.subn(r'(?m)^\[you\].*$', lambda m: m[0] + '\n' + line, text, count=1)
    try: good = n and core.tomllib.loads(new).get('you', {}).get('playing') == name
    except core.tomllib.TOMLDecodeError: good = False
    if good: core.write_text(core.SETTINGS, new); core._kept.pop(core.SETTINGS, None); return
    s = {k: dict(v) for k, v in core.settings().items()}; s['you']['playing'] = name; core.save_settings(s)


def mine(events, first=False):
    """The events of the game's log that belong to the played character: those from when it was coached. A start of the game counts for everybody.
    first: these are the oldest ones, so the moments of switching go in between."""
    spans = _spans(core.hero())
    if not spans: return events
    out = [e for e in events if e[1] == 'open' or any(a <= e[0] < (b or 1e12) for a, b in spans)]
    for at in [x for s in spans for x in s if x and first]:  # going on to another character ends a stay like leaving the game does
        out.insert(next((k for k, e in enumerate(out) if e[0] >= at), len(out)), (at, 'open'))
    return out


# ---------- a player folder from before ----------

def move(src, dst):
    """Never over another file: the one that is there stays, and this one goes to backups/ next to it."""
    if os.path.exists(dst):
        if filecmp.cmp(src, dst, shallow=False): return os.remove(src)
        (base, end), k = os.path.splitext(os.path.basename(dst)), 1
        stamp = time.strftime('%Y-%m-%d_%H%M', time.localtime(os.path.getmtime(src)))
        home = os.path.join(os.path.dirname(dst), 'backups')
        while os.path.exists(dst := os.path.join(home, f'{base} {stamp}' + (f' {k}' if k > 1 else '') + end)): k += 1
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    for left in range(20, -1, -1):
        try: return shutil.move(src, dst)
        except PermissionError:  # Windows: a page from before still reads it
            if not left: raise SystemExit(f'{core.shown(src)} is in use, so I cannot move it to {core.shown(dst)}. Close the page and try again. Nothing is lost.') from None
            time.sleep(.1)


def owner(path, otherwise):
    """Whose import that is. The file knows it itself."""
    c = core.read_json(path, {}); c = c.get('character') if isinstance(c, dict) else None
    return c.get('name') or otherwise if isinstance(c, dict) else otherwise


def carry_over():
    """Up to December 2026 the files of the character stood in player/ itself, and those of the ones before it in player/builds.
    Everything moves, nothing is thrown away. It can stop anywhere and go on the next time, because each build.toml goes last."""
    at = lambda *p: os.path.join(core.PLAYER, *p)
    files = lambda folder: sorted(e.name for e in os.scandir(folder) if e.is_file()) if os.path.isdir(folder) else []
    with core.only_one('moving'):
        if os.path.exists(at('build.toml')):
            name = core.load_toml(at('build.toml'), core.PROFILE_SHAPE)['character']['name']
            if not name: return
            home = folder_for(name)
            if not core.settings()['you']['playing']: _remember(name)
            for f in files(at('imports')): move(at('imports', f), os.path.join(folder_for(owner(at('imports', f), name)), 'imports', f))
            for f in files(at('auto')):
                if f not in SHARED and not f.endswith('.lock'): move(at('auto', f), os.path.join(home, 'auto', f))
            code = f'{core.safe_name(name)} build code.txt'
            for f in OLD + (code,):
                if os.path.exists(at(f)): move(at(f), os.path.join(home, 'build code.txt' if f == code else f))
            move(at('build.toml'), os.path.join(home, 'build.toml'))
        for f in files(at('builds')):  # the notes first, the profile that names them after that
            m = re.fullmatch(r'(.+)_(HANDOFF\.md|plan\.json)', f)
            if m: toml = at('builds', m[1] + '.toml'); move(at('builds', f), os.path.join(folder_for(core.load_toml(toml, core.PROFILE_SHAPE)['character']['name'] or m[1]) if os.path.exists(toml) else os.path.join(core.CHARACTERS, m[1]), m[2]))
        for f in files(at('builds')): move(at('builds', f), os.path.join(folder_for(name_from(at('builds', f))), 'build.toml') if f.endswith('.toml') else at('backups', f))
        for d in ('builds', 'imports'):
            if os.path.isdir(at(d)) and not os.listdir(at(d)): os.rmdir(at(d))


def name_from(path):
    try: return core.load_toml(path, core.PROFILE_SHAPE)['character']['name'] or os.path.basename(path)[:-5]
    except core.Broken: return os.path.basename(path)[:-5]


# ---------- the command ----------

def about(name, folder):
    """One line about a character from its last import."""
    import character
    saved = [os.path.join(folder, 'auto', 'last_import.json')] + sorted((os.path.join(folder, 'imports', f) for f in (os.listdir(os.path.join(folder, 'imports')) if os.path.isdir(os.path.join(folder, 'imports')) else ())), key=os.path.getmtime, reverse=True)
    for p in saved:
        data = core.read_json(p, {})
        c = data.get('character') if isinstance(data, dict) else None
        if isinstance(c, dict) and c.get('name') == name: return f"{name}, level {c.get('level')} {character.ascendancy_of(c) or character.class_of(c)}, {c.get('league')}, last import {core.local(os.path.getmtime(p)):%b %d %H:%M}"
    return f'{name}, no import yet'


def which(wish, there):
    """The character somebody means: the exact name, any case, or the start of it when only one fits."""
    if wish in there: return wish
    for fits in (lambda n: n.casefold() == wish.casefold(), lambda n: n.casefold().startswith(wish.casefold())):
        if len(got := [n for n in there if fits(n)]) == 1: return got[0]
    return None


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py play', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name', nargs='*'); ap.add_argument('--list', action='store_true', help='only show who is there'); a = ap.parse_args(argv); wish = '' if a.list else ' '.join(a.name)
    now, there = current(), everybody()
    if not there: raise SystemExit(core.NOT_READY)
    name = which(wish, there) if wish else None
    if wish and not name: print(f'There is no character called {wish} here. A new one comes in with:  {core.CMD} setup character')
    if name and there[name] != now:
        import tree_art
        take(name)
        if not tree_art.current(): print(f'Making the pictures of the tree for {name}, some seconds.'); tree_art.make(lambda *_: None)  # first, because the page follows as soon as the settings say so
        core._hero[:] = [now] if now else []
        now = play(name, name_in(now) if now else '')
        print(f'{name} is coached from now on. Folder: {core.shown(now)}. An open page follows by itself.\nRead HANDOFF.md there, then:  {core.CMD} start')
    elif name: print(f'{name} is coached already. Folder: {core.shown(now)}')
    else:
        for n, f in there.items(): print(('* ' if f == now else '  ') + about(n, f) + f'. Folder: {core.shown(f)}')
        print(f'* is coached now. Another one:  {core.CMD} play "Name"' if now else why_nobody())
    return 1 if wish and not name else 0


if __name__ == '__main__': sys.exit(main())
