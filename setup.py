#!/usr/bin/env python3
"""Sets everything up, in plain questions. Safe to run again: it shows what is there, and Enter keeps it.

  python setup.py                     all of it
  python setup.py character           another character, or a new build
  python setup.py display market      only these parts

Parts: packages, you, pob, game, data, character, display, sync, market, filter, wiki, coach.

The first time it offers a quick way, with only the questions that nobody else can answer. It asks before every download and says where it comes from and how big it is. The login happens inside Path of Building, and nothing here ever
sees it. For tests and for a coach that has asked the questions already:  --answers file.json  holds {"name of the question": "answer"}.
"""
import argparse, functools, json, os, re, secrets, shutil, subprocess, sys, time

if sys.version_info < (3, 11): sys.exit(f'Wraeclastr needs Python 3.11 or newer, this is {sys.version.split()[0]}. Get one from https://www.python.org/downloads/ or from your Linux distribution.')
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display'), os.path.join(ROOT, 'db')]
import core, fetch_pob, finder  # noqa: E402
from fetch_pob import Later, size  # noqa: E402

PARTS = ('packages', 'you', 'pob', 'game', 'data', 'character', 'display', 'sync', 'market', 'filter', 'wiki', 'coach')
VENV = os.path.join(ROOT, '.venv')
COACHES = {'claude-code': 'Claude Code', 'codex': 'Codex', 'gemini': 'Gemini CLI', 'antigravity': 'Antigravity', 'other': 'another one'}
say = core.say
answers = None  # {} when somebody answered beforehand
first = False   # nothing was ever set up here
quick = False   # only what nobody can guess, the rest as most people have it
NEEDED = {'name', 'coach', 'input', 'pob_folder', 'log_path', 'this_character', 'character', 'fetch', 'draft_again', 'profile_fits', 'change', 'new_value', 'loot_filter', 'wiki', 'phone', 'look'}  # asked in the quick way too
STAGES = (('You', ('packages', 'you')), ('Path of Building and the game', ('pob', 'game', 'data')), ('Your character', ('character',)), ('The page and the extras', ('display', 'sync', 'market', 'filter', 'wiki')))
stage = 0


def colour(text, code):
    """Gold for a heading, where the terminal can do that. A file or an old console gets the plain words."""
    return f'\x1b[{code}m{text}\x1b[0m' if colours() else text


@functools.lru_cache(None)
def colours():
    if not sys.stdout.isatty() or os.environ.get('NO_COLOR'): return False
    if not core.WINDOWS: return True
    import ctypes
    k, mode = ctypes.windll.kernel32, ctypes.c_ulong(); h = k.GetStdHandle(-11)
    return bool(k.GetConsoleMode(h, ctypes.byref(mode)) and k.SetConsoleMode(h, mode.value | 4))


# ---------- asking ----------

def title(text, part=None):
    """The heading of a part. A new one of the four steps says where setup is, and in the quick way that is all."""
    global stage
    at = next((n for n, (_, parts) in enumerate(STAGES, 1) if part in parts), 0)
    if at > stage: stage = at; say('\n\n' + colour(f'Step {at} of {len(STAGES)}: {STAGES[at - 1][0]}', '1;33') + '\n')
    if not quick and not (at and STAGES[at - 1][0] == text): say(f'\n--- {text} ' + '-' * max(3, 74 - len(text)))


def taken(key, default):
    """In the quick way: is this one of the questions that are answered already?"""
    return quick and key not in NEEDED and default is not None


def given(key, question, default):
    """What the file of --answers says. With "strict": true in it, a question that it does not know ends setup. null is the default."""
    if answers.get('strict') and key not in answers: sys.exit(f'The file with the answers says nothing about "{key}": {question}')
    return default if answers.get(key) is None else answers[key]


def ask(key, question, default='', valid=None):
    """A line of text. Enter takes the default."""
    if taken(key, default): return str(default)
    while True:
        if answers is not None: got = str(given(key, question, default)); say(f'{question} {got}')
        else:
            try: got = input(f'{question}' + (f' [{default}] ' if default not in ('', None) else ' ')).strip() or str(default or '')
            except EOFError: sys.exit('\nSetup needs somebody who answers its questions. Run it in a terminal.')
        wrong = valid(got) if valid else ''
        if not wrong: return got
        if answers is not None: sys.exit(f'The answer "{got}" to "{key}" does not work: {wrong}')
        say(f'  {wrong}')


def yes(key, question, default=True):
    if taken(key, default): return default
    if answers is not None: got = given(key, question, default) in (True, 'yes', 'y', 'true'); say(f"{question} {'yes' if got else 'no'}"); return got
    while True:
        got = ask(key, f"{question} ({'Y/n' if default else 'y/N'})").lower()
        if not got: return default
        if got[0] in 'yn': return got[0] == 'y'
        say('  Please type y or n.')


def choose(key, question, options, default=None, must=False):
    """options: {value: text}. The number or the value itself is an answer. must: ask in the quick way too."""
    values = list(options)
    if not must and taken(key, default): return default
    if answers is None: say(question); [say(f"  {n}. {options[v]}{'  (now)' if v == default and os.path.exists(core.SETTINGS) else ''}") for n, v in enumerate(values, 1)]
    got = ask(key, 'Which number?' if answers is None else question, values.index(default) + 1 if default in values and answers is None else default if default in values else '',
              lambda x: '' if x in values or x.isdigit() and 1 <= int(x) <= len(values) else f'Please type a number from 1 to {len(values)}.')
    return got if got in values else values[int(got) - 1]


# ---------- the parts ----------

def venv_python(): return os.path.join(VENV, *(('Scripts', 'python.exe') if core.WINDOWS else ('bin', 'python')))


def packages_ok():
    code = 'import lupa.luajit21, zstandard, PIL, segno' + ('; import tzdata' if core.WINDOWS else '')
    return subprocess.run([sys.executable, '-c', code], capture_output=True).returncode == 0


def packages():
    """Runs with the Python that started setup. True when setup has to go on with the one in .venv."""
    if packages_ok(): return False
    title('Python packages')
    say(f'Five small packages are missing: lupa, zstandard, Pillow, segno{" and tzdata" if core.WINDOWS else ""}. They go into the folder .venv right here, nothing else on this PC changes.')
    if not yes('download_packages', f'Download them from pypi.org, about {13 if core.WINDOWS else 18} MB?', answers is None): sys.exit("Without them Path of Building's calculation cannot run, so setup stops here. Nothing was changed.")
    if not os.path.exists(venv_python()):
        r = subprocess.run([sys.executable, '-m', 'venv', VENV], capture_output=True, text=True)
        if r.returncode or not os.path.exists(venv_python()):
            shutil.rmtree(VENV, ignore_errors=True)
            sys.exit('Python could not make the folder .venv.' + (' On Debian, Ubuntu and Mint the part for it is a package of its own:  sudo apt install python3-venv' if not core.WINDOWS else f' It says: {(r.stderr or r.stdout).strip()[-300:]}'))
    if subprocess.run([venv_python(), '-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '-r', os.path.join(ROOT, 'requirements.txt')]).returncode:
        sys.exit('The packages could not be installed, the reason stands above. Setup can simply run again.')
    say('Installed.')
    return True


def you(s):
    title('You', 'you')
    s['you']['name'] = ask('name', 'What should the coach call you?', s['you']['name'], lambda x: '' if x.strip() else 'A name or a nickname, please.')
    s['you']['coach'] = choose('coach', 'Which AI assistant do you use?', COACHES, s['you']['coach'])
    s['you']['input'] = choose('input', 'How do you play?', {'keyboard': 'mouse and keyboard', 'gamepad': 'gamepad'}, s['you']['input'])
    zone = s['you']['time_zone']
    if yes('clock_of_pc', f"This PC says it is {time.strftime('%H:%M')}. Should the coach go by that?", not zone): s['you']['time_zone'] = ''
    else:
        def real(x):
            import zoneinfo
            try: zoneinfo.ZoneInfo(x); return ''
            except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError): return 'That is not a name of a time zone. Examples: Europe/Paris, America/New_York, Asia/Tokyo.'
        s['you']['time_zone'] = ask('time_zone', 'Your time zone, like Europe/Paris?', zone or finder.time_zone(), real)


FROM = 'free, about 500 MB from its makers, github.com/PathOfBuildingCommunity'


def get_pob():
    """The official portable version. Returns its folder."""
    d = fetch_pob.newest(); say(f"Path of Building {d['version']}, {size(d['size'])}.")
    return fetch_pob.exchange(fetch_pob.download(d, say))


def pob(s):
    title('Path of Building', 'pob')
    say('Path of Building does the calculating and brings your character here. It is a free program by its community.')
    have = s['pob']['folder']; found = [p for p in dict.fromkeys(([have] if have and not finder.good_pob(have) else []) + finder.pobs())]
    given = (answers or {}).get('pob_folder')
    if given: folder = given
    elif found:
        options = {**{p: f"{p}, version {version(p)}" for p in found}, 'other': 'another folder', **({'fetch': f'download a fresh one, only for Wraeclastr ({FROM})'} if core.WINDOWS and finder.MINE not in found else {})}
        folder = choose('pob', 'I found it here. Which one should I use?', options, found[0])
    elif core.WINDOWS: folder = choose('pob', 'I did not find it on this PC.', {'fetch': f'download it for me ({FROM})', 'other': 'I have it, or I get it myself: I will tell you where'}, 'fetch', True)
    else:
        if not finder.pob_command(): raise Later(f'On Linux Path of Building runs with "rusty-path-of-building". Install it first, for example:\n    flatpak install flathub {finder.FLATPAK}\nor the package rusty-path-of-building of your distribution (only that one can import by itself). Open Path of Building for PoE 2 once, it fetches its own files, then run setup again.')
        folder = choose('pob', 'The program is here, but it has not fetched its files yet. Open Path of Building for PoE 2 once and close it, then run setup again. Or:', {'other': 'tell me the folder with Launch.lua'}, 'other', True)
    if folder == 'fetch': folder = get_pob()
    if folder == 'other': folder = ask('pob_folder', 'The folder that holds Launch.lua?', '', lambda x: finder.good_pob(x.strip('"')) and f"That does not work: {finder.good_pob(x.strip(chr(34)))}.")
    folder = os.path.abspath(os.path.expanduser(folder.strip('"')))
    if wrong := finder.good_pob(folder): raise Later(f'I cannot use {folder}: {wrong}.')
    s['pob'].update(folder=folder, answers=(answers or {}).get('pob_answers') or (s['pob']['answers'] if folder == have else '')); command = finder.pob_command(folder)
    if core.WINDOWS and not command: say('There are only files in that folder and no program. That is enough to calculate. To import, use your own Path of Building and tell me about its file in player/settings.toml, [pob] answers.')
    s['pob']['start'] = [] if core.WINDOWS else command
    say(f'Using {folder}, version {version(folder)}.')
    if fetch_pob.is_ours(folder) and not s['pob']['update'] and not quick:  # asked once, player/settings.toml remembers it. In the quick way the coach asks on the first patch day
        s['pob']['update'] = 'yes' if yes('pob_update', 'That copy belongs to Wraeclastr. When the game gets a patch, may the coach fetch the new version by itself (about 500 MB)?', True) else 'no'


def version(folder):
    for p in (os.path.join(folder, 'manifest.xml'), os.path.join(folder, '..', 'manifest.xml')):
        try:
            with open(p, encoding='utf-8') as f: return (re.search(r'<Version[^>]*\bnumber="([^"]+)"', f.read()) or [0, '?'])[1]
        except OSError: pass
    return '?'


def pick_path(key, what, found, now, check):
    """One of the paths that were found, one typed by hand, or none."""
    options = {p: p for p in dict.fromkeys(([now] if now and os.path.exists(os.path.expanduser(now)) else []) + found)}
    if answers is not None and key in answers: got = answers[key]
    else: got = choose(key, what, {**options, 'other': 'another place, I will type it', 'none': 'do without'}, next(iter(options), 'none'))
    if got == 'other': got = ask(key + '_path', 'Where?', '', lambda x: '' if check(os.path.expanduser(x.strip('"'))) else 'I cannot find that.').strip('"')
    return '' if got == 'none' else os.path.expanduser(got)


def game(s):
    title('The game', 'game')
    say('The game writes a text file about areas, levels and deaths. The coach reads it to know where you are, which act you play and when something changed. It only reads: nothing here changes a file of the game, presses a key or looks into its memory.')
    s['game']['log'] = pick_path('log', "May I read the game's log? I found:", finder.logs(), s['game']['log'], os.path.isfile)
    if quick: say(f"The log is at {s['game']['log']}." if s['game']['log'] else f'I did not find it. Without it the coach goes by your level. Later:  {core.CMD} setup game')
    elif not s['game']['log']: say('Fine. Then the coach goes by your level and does not see areas and deaths.')
    s['game']['filters'] = pick_path('filters', 'The folder for loot filters:', finder.filter_folders(), s['game']['filters'], os.path.isdir)


def data(s):
    title('Reference database', 'data')
    if not s['pob']['folder']: raise Later('That needs Path of Building first.')
    import build, tables
    say('I read the passives, gems and items out of Path of Building. Some seconds.' if quick else 'Made on your PC from your own Path of Building: passives, gems, bases, modifiers. Some seconds.')
    if not build.current(): build.build(say)
    if not tables.current(): tables.make(say)
    say('Ready.')


def wait_for(what, minutes, done):
    """done() until it says something. Ctrl+C leaves."""
    say(f'{what} (I am watching. Ctrl+C to stop)'); end = time.time() + minutes * 60
    try:
        while time.time() < end:
            if got := done(): return got
            time.sleep(1)
    except KeyboardInterrupt: say('')
    return None


def in_file(path):
    """What Path of Building saved last: ('list', characters), ('one', character) or ('', None)."""
    import character, imports
    if names := imports.characters(path): return 'list', names
    d = core.read_json(path, {}); c = d.get('character') if isinstance(d, dict) else None
    return ('one', dict(name=c['name'], cls=character.class_of(c), level=c.get('level') or 0, league=c.get('league') or '')) if isinstance(c, dict) and c.get('name') and not imports.why_not_usable(path, c['name']) else ('', None)


def about(c): return f"{c['name']}, level {c['level']} {re.sub(r'[0-9]+[a-z]?$', '', c['cls'])}, {c['league']}"


def by_hand(why, steps, what, done):
    """Where Path of Building cannot work in the background, the player opens it. Setup never does. What done() found, or None."""
    say(f"\nThis goes by hand, because {why}. Please open Path of Building yourself:\n{steps}\nClose it when setup says it has what it needs.")
    return wait_for(what, 15, done) if answers is None else None


LOG_IN = '  1. Click "New", then "Import/Export Build" at the top left.\n  2. The first time: click "Authorize with Path of Exile" and allow it in your browser. That is the website of the game, and nobody here sees it.'


def who(s, start, skip_one=False):
    """The name of the character to coach, picked by the player from what Path of Building got from the game's server. Never a guess.
    start() brings Path of Building up in the background and says '' or why it cannot."""
    import login
    path = core.answers(); kind, seen = in_file(path); now = core.character(); wish = (answers or {}).get('character'); again = f'Go on later with:  {core.CMD} setup character'
    if not skip_one and kind == 'one' and (wish == seen['name'] or not wish and yes('this_character', f"The last import in Path of Building is {about(seen)}. Is that the one?", seen['name'] == now or not now)): return seen['name']
    if kind != 'list':
        why = start() or login.characters(say, lambda: True)  # "Go ahead?" was about that too
        if why:
            before = core.read_json(path, None)

            def listed():
                k, x = in_file(path)
                return (k, x) if k == 'list' or k == 'one' and core.read_json(path, None) != before else None
            got = by_hand(why, LOG_IN, 'Waiting for the list of your characters...', listed)
            if not got: raise Later(f'There is no list of your characters yet. {again}')
            kind, seen = got
            if kind == 'one': return seen['name'] if yes('this_character', f'That was {about(seen)}. Is that the one?') else who(s, start, skip_one=True)
        else: kind, seen = in_file(path)
        if kind != 'list': raise Later(f'The account you logged in with has no character in Path of Exile 2. {again}')
    order = sorted(seen, key=lambda c: (c['name'] != now, -c['level']))
    return wish if wish in [c['name'] for c in order] else choose('character', 'Which character do you want to be coached?', {c['name']: about(c) for c in order}, now if now in [c['name'] for c in order] else None)


def bring(s):
    """The character that is coached from now on, and a full import of it in core.answers()."""
    import hidden, imports, sync
    path = core.answers()
    with hidden.borrowed() as service:
        said = []

        def start():
            if not said:
                say('\nPath of Building asks the server of the game for your characters. It does that in the background, you will not see a window of it. The first time the website of the game opens in your browser: you log in there, and nobody here sees it.')
                said.append(yes('fetch', 'Go ahead?'))
            if not said[0]: return 'you want it that way'
            why = service()
            if why != hidden.TAKEN or answers is not None: return why
            wait_for('Path of Building is open right now, and two of them would share one login. Please close it, then I go on.', 10, lambda: not hidden.others())
            return service()
        name = who(s, start)
        if not imports.why_not_usable(path, name): return name
        say(f'\nNow {name}, with gear, skills and passives.')
        why = start() or sync.import_of(name)
    if why and not by_hand('Path of Building needs a login first' if why == 'login' else why, f'{LOG_IN}\n  3. Choose {name} from the list and click "Passive Tree and Jewels".', f'Waiting for {name}...', lambda: not imports.why_not_usable(path, name)) or imports.why_not_usable(path, name):
        raise Later(f"{name} was not imported yet: {imports.why_not_usable(path, name)}. Go on later with:  {core.CMD} setup character")
    return name


def character_part(s):
    title('Your character', 'character')
    if not s['pob']['folder'] or not os.path.exists(core.DB): raise Later('That needs Path of Building and the database first.')
    import acts, character, draft, gamelog, imports, now, roster, totals
    name = bring(s); path = core.answers()
    c = character.load(path); say(f"\nThat is {name}, level {c['level']} {character.ascendancy_of(c) or character.class_of(c)}. One look at the gear and the skills...")
    session = gamelog.session(); act = acts.current({}, c, session['stays'] if session else ()); was = core.character(); roster.take(name)
    old = core.profile() if core.character() else None
    if old and was != name: say('I know this character from before, with its notes and its build profile.')
    new, why = draft.draft(path, act); mine = new['fight']['switches']
    if old:
        if not yes('draft_again', 'There is a build profile already. Draft it again from the gear and skills of now? What you set by hand stays.', False): new, mine = draft.refresh(old, path, act), None
        else: new = draft.merge(old, new, core.read_json(draft.DRAFTED, {}).get('switches'))
    b = new['build']; why = dict(why)
    say(f"\nThis is how I read your build:\n  Build        {b['summary']}\n  Act          {acts.act_name(act)}")
    while True:
        rows = {'style': ('Fights', b['style']), 'main_skills': ('Main skills', b['main_skills']), 'weapon': ('Weapon', b['weapon']), 'offhand': ('Offhand', b['offhand']), 'defences': ('Armour kinds', b['defences']), 'damage': ('Damage types', b['damage'])}
        for t, v in rows.values(): say(f"  {t + ' ' * (13 - len(t))}{', '.join(v) or 'none'}")
        if yes('profile_fits', 'Does that fit?'): break
        key = choose('change', 'What should change?', {k: t for k, (t, _) in rows.items()}); can = CAN.get(key)
        said = ask('new_value', f"{rows[key][0]}, separated by commas" + (f" (out of: {', '.join(can)})" if can else ', the first one matters most') + ':', ', '.join(b[key]),
                   lambda x: '' if not can or all(w.strip().lower() in can for w in x.split(',') if w.strip()) else 'I only know the words in the list.')
        b[key] = [w.strip().lower() if can else w.strip() for w in said.split(',') if w.strip()]
        if key == 'style' and b['style']:
            other = lambda xs: draft.FIGHTS[b['style'][0]] + [x for x in xs if x not in draft.WRITES]
            new['fight']['switches'], mine = other(new['fight']['switches']), mine and other(mine)
    if not old: b['summary'] = ask('summary', 'One sentence about the build, for the coach:', b['summary'])
    core.save_profile(new); draft.remember(mine) if mine is not None else None; roster.play(name, was); s['you']['playing'] = name; imports.save()
    for to in (core.HANDOFF, core.LEARNED):
        if os.path.exists(to): continue
        with open(os.path.join(ROOT, 'templates', os.path.basename(to)), encoding='utf-8') as t: core.write_text(to, t.read().replace('{player}', core.name()).replace('{character}', name).replace('{summary}', b['summary']))
    if not os.path.exists(core.PLAN): core.write_json(core.PLAN, dict(say='', focus=None, next_passives=[], goals=[], muted=[]), indent=1)
    import tree_art
    say('Making the pictures of the tree and measuring the build. About half a minute.')
    if not tree_art.current(): tree_art.make(lambda *_: None)
    trouble = now.count_again(); state = now.refresh()
    if trouble: say(f'Something could not be measured: {trouble}')
    p = state['pool']
    if p: say(f"Measured: {p['life']} Life, {p['es']} Energy Shield. Resistances: " + ', '.join(totals.said(r, 'shown') for r in state['resistances']) + '.')
    if not quick or len(roster.everybody()) > 1: say(f"All of it is in {core.shown(core.PROFILE)}, a text file you may edit. The notes of the coach about {name} are in the same folder." + (f' You have {len(roster.everybody())} characters here now. Switch with:  {core.CMD} play "Name"' if len(roster.everybody()) > 1 else ''))


CAN = {'style': ['melee', 'ranged', 'spell', 'minion'], 'defences': ['armour', 'evasion', 'energy shield'], 'damage': ['physical', 'fire', 'cold', 'lightning', 'chaos']}


def display(s):
    title('The page', 'display')
    import pc
    screens = pc.monitors(); d = s['display']; two = len(screens) > 1
    say(f"The page shows your next step, what to fix and your defences while you play. {f'I see {len(screens)} screens.' if two else 'I see one screen.' if screens else ''}")
    if not two and screens and not quick: say('With one screen the page is a small window that stays behind the game. Set the game to "Windowed Fullscreen" to look at it with Alt+Tab, or use your phone.')
    options = {**({'full': 'full screen on the other screen'} if two else {}), 'window': 'a small window, always behind the game', 'phone': 'on my phone or tablet', 'none': 'not at all, the chat is enough'}
    d['mode'] = choose('display', 'Where do you want it?', options, d['mode'] if d['mode'] in options and not first else next(iter(options)), two)
    if d['mode'] == 'phone' or answers and 'phone' in answers or d['phone']:
        say('For the phone the page has to answer in your home network, not only on this PC. The link holds a long secret, and without it nobody gets an answer. The link is not encrypted, so use it at home only.' + (' Windows will ask once whether Python may use the network: allow "Private networks" only.' if core.WINDOWS else ' If you use a firewall, it has to let that port in.'))
        d['phone'] = yes('phone', 'Open the page to your home network?', False)
        if d['phone'] and (not d['secret'] or yes('new_secret', 'Make a new secret? Old links stop working.', False)): d['secret'] = secrets.token_urlsafe(18)
        if not d['phone'] and d['mode'] == 'phone': d['mode'] = 'window' if screens else 'none'; say('Then it stays on this PC' + (', as a small window.' if screens else '.'))
    if quick and not two: say(f"{'It is a small window that stays behind the game' if d['mode'] == 'window' else 'It stays closed'}. Somewhere else, or on your phone:  {core.CMD} setup display")
    d['sound'] = yes('sound', 'A soft sound when something needs you?', d['sound'])


def sync_part(s):
    title('Imports', 'sync')
    import hidden
    why = hidden.why_not()
    if why: s['pob']['sync'] = 'manual'; return say(f'Imports go by hand here: {why}.\nThat is one click in Path of Building ("Import/Export Build") whenever something changed, and the page follows within seconds.')
    if quick: say(f'While the page is open your character comes in by itself: after a level, a death and in town, in the background. By hand instead:  {core.CMD} setup sync')
    else: say('While the page is open, Path of Building can fetch your character by itself: every five minutes, after a level, a death and in town. It runs in the background without a window, with the login you gave it, and ends with the page.' + ('' if core.WINDOWS else ' On Linux this is new and hardly tested. When it does not answer within two minutes, the page says so and imports go by hand.'))
    s['pob']['sync'] = 'auto' if yes('sync', 'Do that?', s['pob']['sync'] == 'auto') else 'manual'


def market(s):
    title('The market', 'market')
    if quick: return  # outside GGG's rules for tools: nobody gets that without having read about it
    say("The coach can search the trade site for an item when you click or ask. It uses the site's own address, which Grinding Gear Games does not offer to tools and their developer rules do not allow. It is slow on purpose, never runs by itself and never buys or writes to anybody. Whether you want that is up to you.")
    s['market']['on'] = yes('market', 'Switch the market hunt on?', s['market']['on'] if os.path.exists(core.SETTINGS) and core.character() else False)


def filter_part(s):
    title('Loot filter', 'filter')
    import loot_filter
    if not core.ready(): raise Later('That needs a character first.')
    if not s['game']['filters']: return say('No folder for loot filters, so there is nothing to do.')
    here = all(os.path.exists(os.path.join(loot_filter.STORE, loot_filter.file_of(k))) for k in range(len(loot_filter.VERSIONS)))
    if quick and not yes('loot_filter', f"\nA loot filter that follows {core.character()}? It builds on NeverSink's (free, github.com/NeverSinkDev, 2 MB) and is one new file in the game's folder, yours stay as they are."): return say(f'Fine. Later:  {core.CMD} setup filter')
    if not here:
        if not yes('download_filter', "Your loot filter builds on NeverSink's (free, MIT licence). Download it from github.com/NeverSinkDev, about 2 MB?", answers is None): return say(f'Fine. Later:  {core.CMD} filter --get')
        try: loot_filter.get(say)
        except (OSError, ValueError) as e: raise Later(f'That did not work ({e}). Try again later:  {core.CMD} filter --get') from None
    if yes('install_filter', f'Write a filter for {core.character()} into the folder of the game? It is one new file, your own filters stay as they are.', answers is None):
        loot_filter.install(); say(f'In the game: Options, Game, Item Filter, then choose "{loot_filter.title()}".')


def wiki_part(s):
    title('Wiki', 'wiki')
    import wiki
    if quick and not wiki.complete() and not yes('wiki', f'\nAn offline copy of the wiki, so that the coach looks things up instead of guessing? {wiki.ABOUT_MB} MB from poe2wiki.net, about {wiki.ABOUT_MINUTES} minutes in the background while you play.'): return say(f'Fine. Later:  {core.CMD} setup wiki')
    if wiki.complete(): return None if quick else say(f'The copy is there. Only what changed:  {core.CMD} wiki --update')
    if not quick: say(f'An offline copy of the PoE 2 wiki lets the coach look things up without guessing. www.poe2wiki.net, about {wiki.ABOUT_PAGES} pages, {wiki.ABOUT_MB} MB. It takes about {wiki.ABOUT_MINUTES} minutes, because I ask slowly, and it runs in the background.')
    if not yes('download_wiki', 'Get it now?', answers is None): return say(f'Fine. Later:  {core.CMD} wiki --download')
    os.makedirs(core.WIKI, exist_ok=True)
    with open(os.path.join(core.WIKI, 'download.log'), 'w', encoding='utf-8') as log:
        subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'wiki.py'), '--download'], stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUTF8='1'), **(dict(creationflags=core.HIDDEN | 0x200) if core.WINDOWS else dict(start_new_session=True)))
    say('The wiki is on its way. If this PC goes to sleep, the same command goes on where it stopped.' if not quick else 'The wiki is on its way, in the background.')


def coach_part(s):
    title('Ready', 'coach')
    if not core.ready(): return say(f'Your settings are saved. The coach still needs a character:  {core.CMD} setup character')
    how = {'claude-code': 'Open this folder in Claude Code (the desktop app, or "claude" in a terminal)', 'codex': 'Open this folder in Codex (the app, or "codex" in a terminal)', 'gemini': 'Open a terminal in this folder, type "gemini"', 'antigravity': 'Open this folder in Antigravity', 'other': 'Open this folder with your assistant, tell it to read AGENTS.md'}  # on every one of them "and say hi" follows
    say('\n\n' + colour(f'All set, {core.name()}. Now you play:', '1;33') + f"""

  1. Start Path of Exile 2.
  2. {how.get(s['you']['coach'], how['other'])} and say hi:
     {ROOT}

Ask it things like:  what now?   should I wear this? (with a picture of the item)   which passive is next?
The page opens by itself when you play. By hand: double click {'page.bat' if core.WINDOWS else 'page.sh'}.""" + (f'\nThe link for your phone:  {core.CMD} display --link' if s['display']['phone'] else '') + f'\nChanged your mind about something?  {core.CMD} setup')
    if s['display']['mode'] in ('full', 'window') and yes('look', '\nDo you want to see the page now?', True):
        import server
        say('It is open. The first time it explains itself.' if server.start_in_background() else f'It did not come up. What went wrong stands in {core.shown(server.LOG)}')


HELLO = """
A coach for Path of Exile 2 that sits next to you while you play.

In about five minutes:
  1. You: what to call you, and which AI assistant you use
  2. Path of Building and the game: I look for both on this PC
  3. Your character: you log in on the website of the game, and it comes in by itself
  4. The page that shows your next step while you play

Every download asks first. Nothing here plays for you, and nobody here sees your login.
In a question, Enter takes what stands in [brackets]."""
STEPS = dict(you=you, pob=pob, game=game, data=data, character=character_part, display=display, sync=sync_part, market=market, filter=filter_part, wiki=wiki_part, coach=coach_part)


def main():
    global answers, quick, first
    core.utf8()
    ap = argparse.ArgumentParser(prog='setup.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('parts', nargs='*', metavar='part'); ap.add_argument('--answers'); ap.add_argument('--go-on', action='store_true', help=argparse.SUPPRESS); a = ap.parse_args()
    if bad := [p for p in a.parts if p not in PARTS]: ap.error(f"I do not know the part {bad[0]}. The parts: {', '.join(PARTS)}")
    if a.answers:
        with open(a.answers, encoding='utf-8-sig') as f: answers = json.load(f)
    parts = a.parts or PARTS
    if not a.go_on:
        say('\n' + colour('WRAECLASTR', '1;33') + (HELLO if not a.parts and not os.path.exists(core.SETTINGS) else '\nEnter keeps what stands in [brackets].'))
        if os.path.exists(venv_python()) and not os.path.samefile(sys.prefix, VENV) or packages():
            return subprocess.call([venv_python(), os.path.abspath(__file__), *sys.argv[1:], '--go-on'])
        if a.parts == ['packages']: return 0
    if a.go_on and not packages_ok(): packages()
    first = not os.path.exists(core.SETTINGS)
    if answers is not None: quick = bool(answers.get('quick'))
    elif not a.parts and not core.ready(): quick = choose('quick', '\nHow do you want to do this?', {'quick': 'The quick way: a handful of questions, and I pick what suits most players. You can change all of it later.', 'all': 'Every question.'}, 'quick') == 'quick'
    try: core.hero(); s, open_ = {k: dict(v) for k, v in core.settings().items()}, []  # hero first: a player folder from before is put in order there, and the settings with it
    except core.Broken as e: sys.exit(str(e))
    for p in parts:
        if p not in STEPS: continue
        try: STEPS[p](s)
        except Later as e: say(str(e)); open_.append(p)
        except core.Broken as e: sys.exit(str(e))
        if p != 'coach': core.save_settings(s)
    if open_: say(f"\nStill open: {', '.join(open_)}. Everything else is saved. Go on with:  {core.CMD} setup {' '.join(open_)}")
    return 1 if open_ else 0


if __name__ == '__main__':
    try: sys.exit(main())
    except KeyboardInterrupt: sys.exit('\nStopped. What was answered is saved, run it again to go on.')
