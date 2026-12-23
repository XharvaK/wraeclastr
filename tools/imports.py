#!/usr/bin/env python3
"""Keeps the imports. Path of Building writes every answer of GGG's server into one file: the list of characters too, and any
character you import. Only a full import of the character in the build profile is ever kept, everything else is named and left alone.

  coach.py sync           fetch the character now, when Path of Building can, and say what is there
"""
import hashlib, json, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character, core  # noqa: E402

LAST = os.path.join(core.AUTO, 'last_import.json')
DEATHS = os.path.join(core.AUTO, 'deaths.json')


def why_not_usable(path, name=None):
    """None when the file is a full import of our character, otherwise the reason in plain words."""
    want = name or core.character()
    try:
        with open(path, encoding='utf-8-sig') as f: d = json.load(f)
    except FileNotFoundError: return 'Path of Building has not saved an import yet'
    except (ValueError, OSError): return 'Path of Building is still writing the file, or it is damaged'
    c = d.get('character') if isinstance(d, dict) else None
    if not isinstance(c, dict): return 'Path of Building only loaded the character list, no character was imported yet'
    if want and c.get('name') != want: return f"the last import was {c.get('name')}, not {want}"
    if not isinstance(c.get('equipment'), list) or not isinstance(c.get('passives'), dict) or 'hashes' not in c['passives']: return 'the import has no gear or passives in it'
    return None


def characters(path=None):
    """The list of characters when that is what Path of Building saved last: [{name, class, level, league}]. Only those of PoE 2."""
    try:
        with open(path or core.answers(), encoding='utf-8-sig') as f: d = json.load(f)
    except (OSError, ValueError): return []
    return [dict(name=c.get('name'), cls=c.get('class') or '', level=c.get('level') or 0, league=c.get('league') or '') for c in (d.get('characters') if isinstance(d, dict) else None) or [] if c.get('name') and c.get('realm', 'poe2') == 'poe2']


def snapshots():
    """Saved imports of this character, oldest first (their file time is the time of the import)."""
    head = core.safe_name(core.character()) + '_'
    try: files = [os.path.join(core.IMPORTS, f) for f in os.listdir(core.IMPORTS) if f.startswith(head) and re.fullmatch(r'\d{4}-\d\d-\d\d_\d{4,6}\.json', f[len(head):])]
    except OSError: return []
    return sorted(files, key=lambda p: (os.path.getmtime(p), p))


def newest():
    """The newest usable import, whether or not it was worth a snapshot."""
    snaps = snapshots()
    if os.path.exists(LAST) and why_not_usable(LAST) is None and (not snaps or os.path.getmtime(LAST) >= os.path.getmtime(snaps[-1])): return LAST
    return snaps[-1] if snaps else None


def copy(source, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = f'{dest}.{os.getpid()}.tmp'
    shutil.copy2(source, tmp)
    for left in range(20, -1, -1):
        try: return os.replace(tmp, dest)
        except PermissionError:  # the engine or the page is reading it right now
            if not left: os.remove(tmp); raise
            time.sleep(.1)


def deaths(): return core.read_json(DEATHS, [])


def note_death():
    """Only a death in the endgame takes XP away, so less XP on the same level than one import ago means a death."""
    live = core.answers()
    if not os.path.exists(LAST) or os.path.getmtime(LAST) > os.path.getmtime(live): return
    a, b = character.load(LAST), character.load(live)
    if a.get('name') != b.get('name') or a.get('level') != b.get('level') or not (b.get('experience') or 0) < (a.get('experience') or 0): return
    at, seen = os.path.getmtime(live), deaths()
    if any(abs(d['at'] - at) < 1 for d in seen): return
    core.write_json(DEATHS, (seen + [dict(at=at, level=b['level'], before=a['experience'], after=b['experience'])])[-50:])


def digest(path):
    with open(path, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()


def save():
    """Keep the live import. Returns (path of a new snapshot or None, reason it was ignored or None).

    Every usable import becomes LAST. Only one that changed more than XP also becomes a snapshot, so that the automatic ones do not pile up."""
    live = core.answers(); reason = why_not_usable(live)
    if reason: return None, reason
    if not os.path.exists(LAST) or os.path.getmtime(LAST) != os.path.getmtime(live): note_death(); copy(live, LAST)
    snaps = snapshots()
    if snaps and (digest(snaps[-1]) == digest(LAST) or all(e['kind'] == 'xp' for e in character.changes(character.load(snaps[-1]), character.load(LAST)))): return None, None
    at = time.localtime(os.path.getmtime(LAST))  # named after the time of the import, so two programs that save at once write the same file
    dest = os.path.join(core.IMPORTS, f"{core.safe_name(core.character())}_{time.strftime('%Y-%m-%d_%H%M', at)}.json")
    if os.path.exists(dest): dest = dest[:-5] + time.strftime('%S', at) + '.json'
    copy(LAST, dest)
    return dest, None


def body(source):
    """What the numbers depend on: the character without its XP, so an import that only brought XP costs nothing."""
    c = character.load(source)
    return hashlib.md5(json.dumps([c.get(k) for k in ('name', 'level', 'equipment', 'jewels', 'passives', 'skills')], sort_keys=True).encode()).hexdigest()


def main(argv=None):
    import sync
    core.utf8()
    fresh = sync.import_now(wait=20)
    path, reason = save(); at = newest()
    if at:
        c = character.load(at); print(f"{c['name']}, level {c['level']} {character.ascendancy_of(c) or character.class_of(c)}, imported at {core.when(os.path.getmtime(at))}." + (' Something changed, so it was saved.' if path else ''))
    if reason: print(f'Not used: {reason}.')
    if not fresh: print(sync.advice())


if __name__ == '__main__': main()
