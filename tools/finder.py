"""Finds what is on this PC: Path of Building, the game's log, the folder for item filters. Windows and Linux, Steam and standalone.
It only looks at file names. Setup shows what it found and the player has the last word. Standard library only.
"""
import glob, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

GAME = 'Path of Exile 2'
HOME = os.path.expanduser('~')
MINE = os.path.join(core.DATA, 'PathOfBuilding')  # where setup puts one that it fetched
FLATPAK = 'community.pathofbuilding.PathOfBuilding'
POB_LINUX = 'RustyPathOfBuilding2'  # the folder the native port keeps Path of Building for PoE 2 in


def registry(key, name, root='HKEY_CURRENT_USER'):
    if not core.WINDOWS: return ''
    import winreg
    try:
        with winreg.OpenKey(getattr(winreg, root), key) as k: return os.path.expandvars(str(winreg.QueryValueEx(k, name)[0]))
    except OSError: return ''


def _unique(paths):
    out = []
    for p in paths:
        p = os.path.normpath(p)
        if p not in out and os.path.exists(p) and not any(os.path.samefile(p, q) for q in out): out.append(p)
    return out


# ---------- Path of Building ----------

def good_pob(folder):
    """'' when the folder holds a Path of Building for PoE 2 with a tree of 1.0 or later, otherwise what is wrong with it."""
    f = os.path.expanduser(folder or '')
    if not os.path.exists(os.path.join(f, 'Launch.lua')): return 'there is no Launch.lua in it'
    if not os.path.isdir(os.path.join(f, 'TreeData')) or not os.path.exists(os.path.join(f, 'Data', 'ModRunes.lua')): return 'that is Path of Building for the first Path of Exile'
    if not any(int(os.path.basename(os.path.dirname(t)).split('_')[0]) >= 1 for t in glob.glob(os.path.join(glob.escape(f), 'TreeData', '[0-9]*_[0-9]*', 'tree.json'))): return 'it is too old: its passive tree is from Early Access. Open it once and let it update'
    return ''


def pob_places():
    if core.WINDOWS:
        e = os.path.expandvars
        out = [e(p) for p in (r'%APPDATA%\Path of Building Community (PoE2)', r'%LOCALAPPDATA%\Path of Building Community (PoE2)', r'%ProgramData%\Path of Building Community (PoE2)', r'%ProgramFiles%\Path of Building Community (PoE2)', r'%ProgramFiles(x86)%\Path of Building Community (PoE2)')]
        for base in (os.path.join(HOME, 'Downloads'), os.path.join(HOME, 'Desktop'), 'C:\\', 'D:\\', 'E:\\'): out += glob.glob(os.path.join(base, '*Path*Building*PoE*2*')) + glob.glob(os.path.join(base, 'PathOfBuilding-PoE2*'))
        out += [registry(r'Software\Microsoft\Windows\CurrentVersion\Uninstall\Path of Building Community (PoE2)', 'InstallLocation')]
    else: out = [os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.join(HOME, '.local', 'share'), POB_LINUX), os.path.join(HOME, '.var', 'app', FLATPAK, 'data', POB_LINUX)]
    return [p for f in out + [MINE] if f for p in (f, os.path.join(f, 'src'))]


def pobs(): return [p for p in _unique(p for p in pob_places() if p and os.path.isdir(p)) if not good_pob(p)]


def pob_command(folder=''):
    """How Path of Building is started: a list for display/hidden.py, the only one that does. [] when nothing here can."""
    if core.WINDOWS: return next(([p] for p in sorted(glob.glob(os.path.join(folder, 'Path of Building*.exe')))), [])
    if FLATPAK in folder and shutil.which('flatpak'): return ['flatpak', 'run', FLATPAK, 'poe2']
    if own := shutil.which('rusty-path-of-building'): return [own, 'poe2']
    if shutil.which('flatpak') and any(os.path.isdir(p) for p in (f'/var/lib/flatpak/app/{FLATPAK}', os.path.join(HOME, '.local', 'share', 'flatpak', 'app', FLATPAK))): return ['flatpak', 'run', FLATPAK, 'poe2']
    return []


# ---------- the game ----------

def steam_roots():
    if (mine := os.environ.get('WRAECLASTR_STEAM')) is not None: return _unique([mine] if mine else [])  # for the tests
    if core.WINDOWS: return _unique(p for p in (registry(r'Software\Valve\Steam', 'SteamPath'), r'C:\Program Files (x86)\Steam', r'C:\Program Files\Steam') if p)
    return _unique(os.path.join(HOME, *p.split('/')) for p in ('.local/share/Steam', '.steam/steam', '.steam/root', '.var/app/com.valvesoftware.Steam/.local/share/Steam', '.var/app/com.valvesoftware.Steam/data/Steam', 'snap/steam/common/.local/share/Steam'))


def steam_libraries():
    """Steam's folders with games, also those on other drives."""
    out = []
    for root in steam_roots():
        out.append(root)
        try:
            with open(os.path.join(root, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f: out += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError: pass
    return _unique(out)


def prefixes():
    """Linux: the drives C: that Windows programs see. Steam's Proton makes one for each game."""
    if core.WINDOWS: return []
    steam = [os.path.join(lib, 'steamapps', 'compatdata', core.STEAM_ID, 'pfx') for lib in steam_libraries()]
    other = [os.environ.get('WINEPREFIX') or '', os.path.join(HOME, '.wine')] + glob.glob(os.path.join(HOME, 'Games', '*')) + glob.glob(os.path.join(HOME, '.local/share/lutris/runners/*/prefix'))
    return _unique(os.path.join(p, 'drive_c') for p in steam + [x for x in other if x])


def logs():
    """Every log of the game that is here, the one that was written last first. The game has to have run once."""
    own = os.path.join('Grinding Gear Games', GAME)
    places = [os.path.join(lib, 'steamapps', 'common', GAME) for lib in steam_libraries()]
    if core.WINDOWS: places += [registry(r'Software\GrindingGearGames\Path of Exile 2', 'InstallLocation')] + [os.path.join(os.path.expandvars(p), own) for p in ('%ProgramFiles(x86)%', '%ProgramFiles%')] + [f'{d}:\\{x}' for d in 'CDEFG' for x in (own, GAME, os.path.join('Games', GAME))]
    else: places += [os.path.join(c, d, own) for c in prefixes() for d in ('Program Files (x86)', 'Program Files')]
    found = _unique(os.path.join(p, 'logs', 'Client.txt') for p in places if p)
    return sorted(found, key=lambda p: -os.path.getmtime(p))


def filter_folders():
    """Where the game looks for item filters: its folder under My Games."""
    if core.WINDOWS:
        docs = registry(r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders', 'Personal') or os.path.join(HOME, 'Documents')
        places = [os.path.join(d, 'My Games', GAME) for d in (docs, os.path.join(HOME, 'Documents'), os.path.join(HOME, 'OneDrive', 'Documents'))]
    else: places = [os.path.join(u, d, 'My Games', GAME) for c in prefixes() for u in glob.glob(os.path.join(c, 'users', '*')) if os.path.basename(u) != 'Public' for d in ('Documents', 'My Documents')]
    return _unique(places)


def time_zone():
    """The name of this PC's time zone in Linux, '' in Windows, which calls them differently."""
    try: return os.path.realpath('/etc/localtime').split('/zoneinfo/')[1] if not core.WINDOWS else ''
    except IndexError: return ''


if __name__ == '__main__':
    core.utf8()
    for what, found in (('Path of Building', pobs()), ('Opens it', pob_command((pobs() or [''])[0])), ('Game log', logs()), ('Item filters', filter_folders()), ('Steam libraries', steam_libraries())): print(f"{what}: {', '.join(found) or 'nothing found'}")
