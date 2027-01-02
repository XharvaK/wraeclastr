"""Where everything is, who is playing, what is being played, and what time it is. Every other tool starts here.

Nothing personal stands in the code: the player and the PC are in player/settings.toml, every character has a folder of its own in
player/characters with its build in build.toml. Both are plain text. Setup writes them, and everybody may edit them. Standard library only.
"""
import contextlib, datetime, json, os, re, shutil, sys, threading, time, tomllib, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAYER = os.path.abspath(os.environ.get('WRAECLASTR_PLAYER') or os.path.join(ROOT, 'player'))  # the tests bring folders of their own
DATA = os.path.abspath(os.environ.get('WRAECLASTR_DATA') or os.path.join(ROOT, 'data'))
AUTO = os.path.join(PLAYER, 'auto')  # what the page and the import need on this PC, whoever is played
SETTINGS = os.path.join(PLAYER, 'settings.toml')
LEARNED = os.path.join(PLAYER, 'LEARNED.md')
CHARACTERS = os.path.join(PLAYER, 'characters')
DB = os.path.join(DATA, 'reference.sqlite')
TABLES = os.path.join(DATA, 'tables.json')
TREE_ART = os.path.join(DATA, 'tree')
WIKI = os.path.join(DATA, 'wiki')
WINDOWS = os.name == 'nt'
STEAM_ID = '2694490'
ENDGAME = 7  # acts are 1 to 6, 7 stands for the endgame
CMD = ('py -3' if shutil.which('py') else 'python') + ' coach.py' if WINDOWS else 'python3 coach.py'
HIDDEN = getattr(__import__('subprocess'), 'CREATE_NO_WINDOW', 0)  # no console pops up over the game

NOT_READY = f'Setup has not run here yet. Run it first: {CMD} setup'


# ---------- the character that is played ----------

_hero = []


def hero():
    """The folder of the character that is coached. A program stays with the one it started with, so that nothing lands in the wrong
    folder when the player switches meanwhile. roster.py finds the folder, and moves this one on when it switches."""
    if not _hero:
        import roster
        folder = roster.current()
        if not folder: return os.path.join(CHARACTERS, '-')  # nobody yet: nothing is there, and nothing gets written there
        _hero.append(folder)
    return _hero[0]


class Mine(os.PathLike):
    """A file of that character. It can stand at the top of a module like any other path."""
    def __init__(self, *path): self.path = path
    def __fspath__(self): return os.path.join(hero(), *self.path)
    __str__ = __fspath__


PROFILE = Mine('build.toml')
HANDOFF = Mine('HANDOFF.md')
PLAN = Mine('plan.json')
NOW_MD = Mine('NOW.md')
IMPORTS = Mine('imports')


def shown(path):
    """A path the way a text names it: from this folder on when it is in here, always with /."""
    p = os.path.abspath(os.fspath(path))
    return (os.path.relpath(p, ROOT) if os.path.normcase(p).startswith(os.path.normcase(ROOT) + os.sep) else p).replace(os.sep, '/')


# ---------- files ----------

def read_json(path, default):
    try:
        with open(path, encoding='utf-8-sig') as f: return json.load(f)
    except (OSError, ValueError): return default


_stamps = {}


def stamp(path):
    """When a file of data/ was made, 0 when it is not there. Asked once a second at most: the tree is looked up a million times in a scan."""
    at, was = _stamps.get(path, (0, 0)); now = time.monotonic()
    if not was or now - at > 1:
        try: was = os.stat(path).st_mtime_ns
        except OSError: was = 0
        _stamps[path] = now, was
    return was


def made_new(): _stamps.clear()  # whoever writes one of those files says so


def temp_path(path, suffix='.tmp'):
    """A temporary file name next to path that no other thread or process will pick."""
    return f'{path}.{os.getpid()}.{threading.get_ident()}.{time.monotonic_ns()}{suffix}'


def replace(tmp, path):
    """Replace path with tmp, retrying briefly while Windows holds a reader open."""
    for i in range(12):
        try: return os.replace(tmp, path)
        except PermissionError:  # Windows: somebody is reading it this very moment
            if i == 11: os.remove(tmp); raise
            time.sleep(0.03 * (i + 1))


def write_text(path, text):
    """All or nothing, so that a reader never sees half a file."""
    if parent := os.path.dirname(path): os.makedirs(parent, exist_ok=True)
    tmp = temp_path(path)
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f: f.write(text)
    return replace(tmp, path)


def write_json(path, value, **how): write_text(path, json.dumps(value, ensure_ascii=False, **how))


def grab(path):
    """The open file while nobody else holds it, None when somebody does. The system holds the lock, so it is gone the moment its program is,
    however that ended."""
    f = open(path, 'a+b'); f.seek(0)
    try:
        if WINDOWS: import msvcrt; msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else: import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError: f.close()


@contextlib.contextmanager
def only_one(what, wait=100, folder=None):
    """The page and a coach may want the same slow thing at once: the second waits, and then finds it done. After that time it goes ahead anyway."""
    where = os.fspath(folder) if folder else AUTO
    end = time.time() + wait; os.makedirs(where, exist_ok=True)
    while not (held := grab(os.path.join(where, what + '.lock'))) and time.time() < end: time.sleep(.3)
    try: yield
    finally:
        if held: held.close()


# ---------- the two TOML files ----------

# section: key: (default, what it means). The order is the order in the file.
SETTINGS_SHAPE = {
    'you': {'name': ('', 'what the coach calls you'),
            'language': ('en', 'en or tr: the language of setup'),
            'coach': ('claude-code', 'the AI assistant you use: claude-code, codex, gemini, antigravity or other'),
            'time_zone': ('', 'empty for the time of this PC, or a name like "Europe/Paris"'),
            'input': ('', 'gamepad or keyboard: the coach words steps for it. Empty: the coach asks'),
            'playing': ('', 'the character that is coached now, exactly as in the game. "coach.py play" switches')},
    'pob': {'folder': ('', 'the folder of Path of Building for PoE2 that holds Launch.lua'),
            'update': ('', 'yes or no: may the coach fetch a new version after a patch? Only for the copy that setup downloaded. Empty: nobody asked yet'),
            'start': ([], 'the command that opens Path of Building, when it is not simply its .exe'),
            'answers': ('', 'where it saves an import. Empty: found by itself'),
            'sync': ('auto', 'auto: imports every five minutes while the page is open. manual: you press Import')},
    'game': {'log': ('', 'logs/Client.txt in the folder of the game. Empty: the coach cannot see areas, deaths and levels'),
             'filters': ('', 'the folder where the game looks for item filters')},
    'display': {'mode': ('window', 'full (second monitor), window (small, stays behind the game), phone or none'),
                'port': (8763, 'the page is at http://127.0.0.1:<port>'),
                'phone': (False, 'true lets devices on your home network open the page. Only with the secret below'),
                'secret': ('', 'part of the link for the phone. Make a new one with setup'),
                'sound': (True, 'a soft sound when something needs you'),
                'hourly': (True, 'the prices over the whole screen for a minute, once an hour in maps. false: only when you click them')},
    'bag': {'key': ('', 'the key that shows what the bag is worth, for example Home. It works while the game is in front. Empty: off. Windows only')},
    'item': {'copy': (False, 'true: an item copied in the game shows on the page whether to wear it and what it sells for. Windows only')},
    'market': {'on': (False, 'the market hunt uses the trade site\'s own address, which GGG\'s rules for tools do not list. Only true switches it on'),
               'budget': (0, 'most you want to pay for one item, in Exalted Orbs. 0: follows your act')},
    'update': {'auto': ('', 'yes or no: may Wraeclastr update itself and its Python packages when a new version is out? Empty: ask once'),
               'repo': ('', 'owner/repo on GitHub for ZIP installs (detected from git remote automatically when cloned)')},
}
PROFILE_SHAPE = {
    'character': {'name': ('', 'exactly as in the game'), 'class': ('', ''), 'ascendancy': ('', 'empty until you ascend'), 'league': ('', '')},
    'build': {'summary': ('', 'one sentence about the build'),
              'style': ([], 'melee, ranged, spell, minion: what wins your fights, most important first'),
              'main_skills': ([], 'what you press most, first one first. Damage is measured on the first'),
              'weapon': ([], 'weapon types the build uses'),
              'offhand': ([], 'Shield, Buckler, Focus, Quiver, Sceptre, ...'),
              'defences': ([], 'the kind of armour it wears: armour, evasion, energy shield'),
              'damage': ([], 'damage types it deals: physical, fire, cold, lightning, chaos'),
              'ignore': ([], 'words: a passive or line that is only about one of these counts for nothing'),
              'openers': ([], 'skills the player starts a fight with: nothing is built up yet when they hit, no Combo and the like'),
              'rejected': ([], 'skills, supports and passives the player turned down: never suggested again')},
    'fight': {'switches': ([], "Path of Building's switches that are on in every fight of this build. A number goes behind it, max is full: multiplierRage=max. A minus in front keeps one off for good"),
              'full': ([], 'what the player has full by the time the other skills hit, for example "Combo". The openers never have it'),
              'damage_weight': (1.0, 'how much 1% damage counts against 1% survival'),
              'adapt': (True, 'false when the coach must not learn from your deaths how much safety still counts'),
              'stance': ('auto', 'damage or safety when you want that, whatever your deaths say. auto learns it')},
    'worth': {},
    'gear': {'keep': ([], 'slots the coach leaves alone, for example "belt"'),
             'attributes': (False, 'true when Attributes on gear are welcome for their own sake'),
             'protect': ([], 'words of a line that new gear must not take away, for example "Freeze Duration"')},
    'waystones': {'watch': ([], 'words in a waystone that this build cannot stand')},
    'filter': {'strictness': ('auto', 'auto follows your act, or a number from 0 (soft) to 6 (very strict)'),
               'show': ([], 'base types that always show, for example "Sapphire Ring". "Normal Utility Belt" shows only the white ones, "Rare Tablet" and "Unique Tablet" only the yellow or orange ones of a class. "Uniques" means every orange one, the cheap ones small, and without a sound when none of that base brings "least". "Perfect Essence" means every essence of that kind. "Stackable Currency" means every orb and shard, also what is worth nothing'),
               'hide': ([], 'item classes that never show unless unique, for example "Belts". "Runes" means every rune that brings less than "least", "Idols under 3 exalted" draws the line lower. Essences, Soul Cores, Lineage Supports, Liquids, Flux and Omens work the same way'),
               'craft': ([], 'bases you craft on yourself, for example "Gold Ring". White and blue ones show with a soft sound, blue ones with strong lines with the usual one'),
               'own_gear': (True, 'false when this character buys its gear: in maps the filter then lights up none for it'),
               'only_mine': (False, 'true hides gear for other classes: all of it in the acts, rare gear in maps unless it is valuable'),
               'least': ('', 'gear nobody pays that much for stays hidden in maps, for example "1 chaos". Empty shows it all. "coach.py resale" asks the market what that is'),
               'least_gear': ('', 'a higher bar for gear and uniques alone, for example "5 chaos". Then only what sells for that the way it drops shows, orbs go on by "least". Empty: the same as "least"'),
               'asked': ('', 'yes once the player was asked how the filter should be, no when they want none'),
               'name': ('', 'what the filter is called in the game. Empty: Wraeclastr and the character')},
}
ABOUT_SETTINGS = 'You and your PC. Written by setup, yours to change. It never leaves this PC.'
ABOUT_PROFILE = 'The build profile: what the coach has to know about this character. Drafted by setup from an import, yours to change.'
ABOUT_WORTH = "What one point of a line is worth to you in percent, when you disagree with the coach. Example:  'movement speed' = 1.0"


def toml_value(v):
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, (list, tuple)): return '[' + ', '.join(map(toml_value, v)) + ']'
    return json.dumps(str(v), ensure_ascii=False)


def toml_text(shape, values, about):
    """The file with every key and what it means, in the order of the shape. Keys nobody knows are kept."""
    out = [f'# {about}']
    for section in [*shape, *(s for s in values if s not in shape and isinstance(values[s], dict))]:
        out += ['', f'[{section}]']
        if section == 'worth': out.append(f'# {ABOUT_WORTH}')
        known, mine = shape.get(section, {}), values.get(section) or {}
        for k in [*known, *(k for k in mine if k not in known)]:
            v, what = mine.get(k, known.get(k, ('', ''))[0]), known.get(k, ('', ''))[1]
            key = k if re.fullmatch(r'[A-Za-z0-9_-]+', k) else json.dumps(k, ensure_ascii=False)
            out.append(f'{key} = {toml_value(v)}' + (f'  # {what}' if what else ''))
    return '\n'.join(out) + '\n'


class Broken(Exception):
    """A settings file that cannot be read, in words for the player."""


def load_toml(path, shape):
    path = os.fspath(path)
    try:
        with open(path, 'rb') as f: raw = f.read()
        mine = tomllib.loads(raw.decode('utf-8-sig'))
    except FileNotFoundError: mine = {}
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e: raise Broken(f'{shown(path)} cannot be read: {e}') from None
    out = {s: {k: list(v) if isinstance(v, list) else v for k, (v, _) in keys.items()} for s, keys in shape.items()}
    for s, keys in mine.items():
        if isinstance(keys, dict): out.setdefault(s, {}).update(keys)
    return out


_kept = {}
_kept_lock = threading.RLock()


def _cached(path, shape):
    path = os.fspath(path)
    try: at = os.stat(path).st_mtime_ns
    except OSError: at = None
    with _kept_lock:
        if path not in _kept or _kept[path][0] != at: _kept[path] = at, load_toml(path, shape)
        return _kept[path][1]


def settings(): return _cached(SETTINGS, SETTINGS_SHAPE)
def profile(): return _cached(PROFILE, PROFILE_SHAPE)


def save_settings(values):
    write_text(SETTINGS, toml_text(SETTINGS_SHAPE, values, ABOUT_SETTINGS))
    with _kept_lock: _kept.pop(SETTINGS, None)


def safe_name(name):
    """A character name as a file name. The game allows letters of many languages in it, and Windows refuses names like CON or COM1."""
    s = re.sub(r'[^\w-]', '_', unicodedata.normalize('NFC', name)).strip('_')[:80] or 'character'
    return s + '_' if re.fullmatch(r'con|prn|aux|nul|(com|lpt)[0-9\u00b9\u00b2\u00b3]', s, re.I) else s


def save_profile(values):
    write_text(PROFILE, toml_text(PROFILE_SHAPE, values, ABOUT_PROFILE))
    with _kept_lock: _kept.pop(os.fspath(PROFILE), None)


def ready(): return bool(os.path.exists(SETTINGS) and os.path.exists(PROFILE) and character())
def not_ready():
    """Why not, in words: setup has not run, or nobody is chosen."""
    import roster
    return roster.why_nobody() if os.path.exists(SETTINGS) else NOT_READY


def character(): return profile()['character']['name']
def name(): return settings()['you']['name'] or 'the player'
def market_on(): return bool(settings()['market']['on'])


# ---------- time ----------

def zone():
    want = settings()['you']['time_zone']
    if not want: return None  # this PC's own time
    import zoneinfo
    try: return zoneinfo.ZoneInfo(want)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError): return None


def local(ts): return datetime.datetime.fromtimestamp(ts, tz=zone())
def clock(ts): return local(ts).strftime('%H:%M')
def zone_name():
    """What a coach puts behind a time: "Paris time", or nothing when it is simply the time of this PC."""
    want = settings()['you']['time_zone']
    return want.rsplit('/', 1)[-1].replace('_', ' ') + ' time' if want and zone() else ''


def when(ts): return (clock(ts) + ' ' + zone_name()).strip()


# ---------- Path of Building and the game ----------

def pob_folder():
    """The folder with Launch.lua, or '' when setup has not found one."""
    f = os.environ.get('WRAECLASTR_POB') or settings()['pob']['folder']
    return os.path.normpath(os.path.expanduser(f)) if f else ''


def pob_file(*path): return os.path.join(pob_folder(), *path)


def pob_lua():
    """Path of Building's own Lua libraries: next to Launch.lua in a release, in runtime/lua in its source."""
    f = pob_folder()
    return next((p for p in (os.path.join(f, 'lua'), os.path.join(f, '..', 'runtime', 'lua')) if os.path.isdir(p)), os.path.join(f, 'lua'))


def pob_version():
    try:
        with open(next(p for p in (pob_file('manifest.xml'), pob_file('..', 'manifest.xml')) if os.path.exists(p)), encoding='utf-8') as f:
            return (re.search(r'<Version[^>]*\bnumber="([^"]+)"', f.read()) or [None, ''])[1]
    except (OSError, StopIteration): return ''


def tree_version():
    """The newest passive tree this Path of Building has. The ones from before 1.0 are Early Access, so they never count."""
    try: there = [tuple(map(int, x.split('_'))) for x in os.listdir(pob_file('TreeData')) if re.fullmatch(r'\d+(?:_\d+)+', x) and os.path.exists(pob_file('TreeData', x, 'tree.json'))]
    except OSError: there = []
    return '_'.join(map(str, max([t for t in there if t >= (1, 0)], default=(1, 0))))


def answers():
    """The file where Path of Building writes what GGG's server said: the list of characters, or one whole character."""
    return settings()['pob']['answers'] or (pob_file('poe_api_response.json') if pob_folder() else os.path.join(AUTO, 'no_path_of_building.json'))


def log_file():
    p = os.environ.get('POE2_LOG') or settings()['game']['log']
    return os.path.expanduser(p) if p else ''


def say(*text):
    """Print, whatever the console thinks of the letters in it."""
    if hasattr(sys.stdout, 'reconfigure') and (sys.stdout.encoding or '').lower().replace('-', '') != 'utf8': sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    print(*text, flush=True)


def utf8(): sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
