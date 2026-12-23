#!/usr/bin/env python3
"""Sets everything up, in plain questions. Safe to run again: it shows what is there, and Enter keeps it.

  python setup.py                     all of it
  python setup.py character           another character, or a new build
  python setup.py display market      only these parts

Parts: packages, you, pob, game, data, character, display, sync, market, filter, wiki, coach.

It asks before every download and says where it comes from and how big it is. The login happens inside Path of Building, and nothing here ever
sees it. For tests and for a coach that has asked the questions already:  --answers file.json  holds {"name of the question": "answer"}.
"""
import argparse, hashlib, json, os, re, secrets, shutil, subprocess, sys, time, urllib.request, zipfile

if sys.version_info < (3, 11): sys.exit(f'Wraeclastr needs Python 3.11 or newer, this is {sys.version.split()[0]}. Get one from https://www.python.org/downloads/ or from your Linux distribution.')
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display'), os.path.join(ROOT, 'db')]
import core, finder  # noqa: E402

PARTS = ('packages', 'you', 'pob', 'game', 'data', 'character', 'display', 'sync', 'market', 'filter', 'wiki', 'coach')
VENV = os.path.join(ROOT, '.venv')
COACHES = {'claude-code': 'Claude Code', 'codex': 'Codex', 'gemini': 'Gemini CLI', 'antigravity': 'Antigravity', 'other': 'another one'}
POB_SITE = 'https://api.github.com/repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest'
POB_PAGE = 'https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases'
AGENT = {'User-Agent': 'wraeclastr/1.0'}
say = core.say
answers = None  # {} when somebody answered beforehand


class Later(Exception):
    """This part cannot be finished now. The text says why and what to do. The other parts go on."""


# ---------- asking ----------

def title(text): say(f'\n--- {text} ' + '-' * max(3, 74 - len(text)))


def given(key, question, default):
    """What the file of --answers says. With "strict": true in it, a question that it does not know ends setup. null is the default."""
    if answers.get('strict') and key not in answers: sys.exit(f'The file with the answers says nothing about "{key}": {question}')
    return default if answers.get(key) is None else answers[key]


def ask(key, question, default='', valid=None):
    """A line of text. Enter takes the default."""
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
    if answers is not None: got = given(key, question, default) in (True, 'yes', 'y', 'true'); say(f"{question} {'yes' if got else 'no'}"); return got
    while True:
        got = ask(key, f"{question} ({'Y/n' if default else 'y/N'})").lower()
        if not got: return default
        if got[0] in 'yn': return got[0] == 'y'
        say('  Please type y or n.')


def choose(key, question, options, default=None):
    """options: {value: text}. The number or the value itself is an answer."""
    values = list(options)
    if answers is None: say(question); [say(f"  {n}. {options[v]}{'  (now)' if v == default else ''}") for n, v in enumerate(values, 1)]
    got = ask(key, 'Which number?' if answers is None else question, values.index(default) + 1 if default in values and answers is None else default if default in values else '',
              lambda x: '' if x in values or x.isdigit() and 1 <= int(x) <= len(values) else f'Please type a number from 1 to {len(values)}.')
    return got if got in values else values[int(got) - 1]


def size(n): return f'{n / 1e6:.0f} MB' if n >= 1e6 else f'{max(n // 1000, 1)} KB'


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
    title('You')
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


def fetch(url, dest, total, digest=''):
    """A big file, with progress. One that broke off goes on where it stopped. The checksum decides whether it is used."""
    part = dest + '.part'; have = os.path.getsize(part) if os.path.exists(part) else 0
    if have >= total > 0: os.remove(part); have = 0
    r = urllib.request.urlopen(urllib.request.Request(url, headers=dict(AGENT, **({'Range': f'bytes={have}-'} if have else {}))), timeout=60)
    if have and r.status != 206: have = 0
    shown = time.time()
    with r, open(part, 'ab' if have else 'wb') as f:
        while chunk := r.read(1 << 20):
            f.write(chunk); have += len(chunk)
            if time.time() - shown > 5: shown = time.time(); say(f'  {size(have)} of {size(total)}')
    h = hashlib.sha256()
    with open(part, 'rb') as f:
        while chunk := f.read(1 << 20): h.update(chunk)
    if digest and digest != 'sha256:' + h.hexdigest(): os.remove(part); raise Later('The download was damaged on the way, so I threw it away. Run setup again.')
    os.replace(part, dest)


def fetch_pob():
    """The official portable version, straight from the makers. Returns its folder."""
    try:
        with urllib.request.urlopen(urllib.request.Request(POB_SITE, headers=AGENT), timeout=30) as r: d = json.load(r)
        a = next(x for x in d['assets'] if 'portable' in x['name'].lower() and x['name'].endswith('.zip'))
    except (OSError, ValueError, KeyError, StopIteration) as e: raise Later(f'GitHub did not tell me where Path of Building is ({e}). You can get it yourself from {POB_PAGE} and run setup again.') from None
    free = shutil.disk_usage(ROOT).free
    if free < 4 * a['size']: raise Later(f"There is too little room here: {size(free)} free, about {size(4 * a['size'])} needed while unpacking.")
    if not yes('download_pob', f"Download Path of Building {d['tag_name']} from github.com/PathOfBuildingCommunity, {size(a['size'])}?", answers is None): raise Later(f'Then please install it yourself from {POB_PAGE} and run setup again.')
    os.makedirs(core.DATA, exist_ok=True); pack = os.path.join(core.DATA, a['name'])
    try: fetch(a['browser_download_url'], pack, a['size'], a.get('digest') or '')
    except OSError as e: raise Later(f'The download broke off ({e}). Run setup again, it goes on where it stopped.') from None
    say('Unpacking...')
    new = finder.MINE + '.new'; shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(pack) as z: z.extractall(new)
    top = next((base for base, _, files in os.walk(new) if 'Launch.lua' in files), None)
    if not top or finder.good_pob(top): raise Later('What I downloaded does not look like Path of Building for PoE 2. This version of Wraeclastr may need an update.')
    shutil.rmtree(finder.MINE, ignore_errors=True); shutil.move(top, finder.MINE); shutil.rmtree(new, ignore_errors=True); os.remove(pack)
    return finder.MINE


def pob(s):
    title('Path of Building')
    say('Path of Building does the calculating and brings your character here. It is a free program by its community.')
    have = s['pob']['folder']; found = [p for p in dict.fromkeys(([have] if have and not finder.good_pob(have) else []) + finder.pobs())]
    given = (answers or {}).get('pob_folder')
    if given: folder = given
    elif found:
        options = {**{p: f"{p}, version {version(p)}" for p in found}, 'other': 'another folder', **({'fetch': 'download a fresh one, only for Wraeclastr'} if core.WINDOWS and finder.MINE not in found else {})}
        folder = choose('pob', 'I found it here. Which one should I use?', options, found[0])
    elif core.WINDOWS: folder = choose('pob', 'I did not find it on this PC.', {'fetch': 'download it for me', 'other': 'I have it, I will tell you where'}, 'fetch')
    else:
        if not finder.pob_command(): raise Later(f'On Linux Path of Building runs with "rusty-path-of-building". Install it first, for example:\n    flatpak install flathub {finder.FLATPAK}\nor the package rusty-path-of-building of your distribution (only that one can import by itself). Open Path of Building for PoE 2 once, it fetches its own files, then run setup again.')
        folder = choose('pob', 'The program is here, but it has not fetched its files yet. Open Path of Building for PoE 2 once and close it, then run setup again. Or:', {'other': 'tell me the folder with Launch.lua'}, 'other')
    if folder == 'fetch': folder = fetch_pob()
    if folder == 'other': folder = ask('pob_folder', 'The folder that holds Launch.lua?', '', lambda x: finder.good_pob(x.strip('"')) and f"That does not work: {finder.good_pob(x.strip(chr(34)))}.")
    folder = os.path.abspath(os.path.expanduser(folder.strip('"')))
    if wrong := finder.good_pob(folder): raise Later(f'I cannot use {folder}: {wrong}.')
    s['pob'].update(folder=folder, answers=(answers or {}).get('pob_answers') or (s['pob']['answers'] if folder == have else '')); command = finder.pob_command(folder)
    if core.WINDOWS and not command: say('There are only files in that folder and no program. That is enough to calculate. To import, use your own Path of Building and tell me about its file in player/settings.toml, [pob] answers.')
    s['pob']['start'] = [] if core.WINDOWS else command
    say(f'Using {folder}, version {version(folder)}.')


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
    title('The game')
    say('The game writes a text file about areas, levels and deaths. The coach reads it to know where you are, which act you play and when something changed. It only reads: nothing here changes a file of the game, presses a key or looks into its memory.')
    s['game']['log'] = pick_path('log', "May I read the game's log? I found:", finder.logs(), s['game']['log'], os.path.isfile)
    if not s['game']['log']: say('Fine. Then the coach goes by your level and does not see areas and deaths.')
    s['game']['filters'] = pick_path('filters', 'The folder for item filters:', finder.filter_folders(), s['game']['filters'], os.path.isdir)


def data(s):
    title('Reference database')
    if not s['pob']['folder']: raise Later('That needs Path of Building first.')
    import build, tables
    say('Made on your PC from your own Path of Building: passives, gems, bases, modifiers. Some seconds.')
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


def who(s, start):
    """The name of the character to coach, picked by the player from what Path of Building got from the game's server. Never a guess.
    start() brings Path of Building up in the background and says '' or why it cannot."""
    import login
    path = core.answers(); kind, seen = in_file(path); now = core.character(); wish = (answers or {}).get('character'); again = f"Go on later with:  {core.CMD.replace('coach.py', 'setup.py')} character"
    if kind == 'one' and (wish == seen['name'] or not wish and yes('this_character', f"The last import in Path of Building is {about(seen)}. Is that the one?", seen['name'] == now or not now)): return seen['name']
    if kind != 'list':
        why = start() or login.characters(say, lambda: yes('login', 'Open it now?'))
        if why:
            before = core.read_json(path, None)

            def listed():
                k, x = in_file(path)
                return (k, x) if k == 'list' or k == 'one' and core.read_json(path, None) != before else None
            got = by_hand(why, LOG_IN, 'Waiting for the list of your characters...', listed)
            if not got: raise Later(f'There is no list of your characters yet. {again}')
            kind, seen = got
            if kind == 'one': return seen['name'] if yes('this_character', f'That was {about(seen)}. Is that the one?') else who(s, start)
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
                say('\nPath of Building asks the server of the game for your characters. It does that in the background, you will not see a window of it.')
                said.append(yes('fetch', 'Go ahead?'))
            if not said[0]: return 'you want it that way'
            why = service()
            if why != hidden.TAKEN or answers is not None: return why
            wait_for('Path of Building is open right now, and two of them would share one login. Please close it, then I go on.', 10, lambda: not hidden.others())
            return service()
        name = who(s, start)
        if not imports.why_not_usable(path, name): return name
        say(f'\nNow {name}, with everything it wears and has learned.')
        why = start() or sync.import_of(name)
    if why and not by_hand('Path of Building needs a login first' if why == 'login' else why, f'{LOG_IN}\n  3. Choose {name} from the list and click "Passive Tree and Jewels".', f'Waiting for {name}...', lambda: not imports.why_not_usable(path, name)) or imports.why_not_usable(path, name):
        raise Later(f"{name} was not imported yet: {imports.why_not_usable(path, name)}. Go on later with:  {core.CMD.replace('coach.py', 'setup.py')} character")
    return name


def character_part(s):
    title('Your character')
    if not s['pob']['folder'] or not os.path.exists(core.DB): raise Later('That needs Path of Building and the database first.')
    import acts, character, draft, gamelog, imports, now, roster
    name = bring(s); path = core.answers()
    c = character.load(path); say(f"\nThat is {name}, level {c['level']} {character.ascendancy_of(c) or character.class_of(c)}. I look at what it wears and does.")
    session = gamelog.session(); act = acts.current({}, c, session['stays'] if session else ()); was = core.character(); roster.take(name)
    old = core.profile() if core.character() else None
    if old and was != name: say('I know this character from before, with its notes and its build profile.')
    new, why = draft.draft(path, act)
    if old:
        if not yes('draft_again', 'There is a build profile already. Draft it again from what the character wears now? What you set by hand stays.', False): new = draft.refresh(old, path, act)
        else: new = draft.merge(old, new)
    b = new['build']; why = dict(why)
    say(f"\nThis is how I read your build:\n  It is        {b['summary']}\n  Act          {acts.act_name(act)}")
    while True:
        rows = {'style': ('Fights', b['style']), 'main_skills': ('Main skills', b['main_skills']), 'weapon': ('Weapon', b['weapon']), 'offhand': ('Offhand', b['offhand']), 'defences': ('Armour kinds', b['defences']), 'damage': ('Damage types', b['damage'])}
        for t, v in rows.values(): say(f"  {t + ' ' * (13 - len(t))}{', '.join(v) or 'none'}")
        if yes('profile_fits', 'Does that fit?'): break
        key = choose('change', 'What should change?', {k: t for k, (t, _) in rows.items()}); can = CAN.get(key)
        said = ask('new_value', f"{rows[key][0]}, separated by commas" + (f" (out of: {', '.join(can)})" if can else ', the first one matters most') + ':', ', '.join(b[key]),
                   lambda x: '' if not can or all(w.strip().lower() in can for w in x.split(',') if w.strip()) else 'I only know the words in the list.')
        b[key] = [w.strip().lower() if can else w.strip() for w in said.split(',') if w.strip()]
        if key == 'style' and b['style']: new['fight']['switches'] = draft.FIGHTS[b['style'][0]]
    if not old: b['summary'] = ask('summary', 'One sentence about the build, for the coach:', b['summary'])
    core.save_profile(new); roster.play(name, was); s['you']['playing'] = name; imports.save()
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
    if p: say(f"Measured: {p['life']} Life, {p['es']} Energy Shield. Resistances: " + ', '.join(f"{r['element']} {r['shown']}%" for r in state['resistances']) + '.')
    say(f"All of it is in {core.shown(core.PROFILE)}, a text file you may edit. The notes of the coach about {name} are in the same folder." + (f' You have {len(roster.everybody())} characters here now. Switch with:  {core.CMD} play "Name"' if len(roster.everybody()) > 1 else ''))


CAN = {'style': ['melee', 'ranged', 'spell', 'minion'], 'defences': ['armour', 'evasion', 'energy shield'], 'damage': ['physical', 'fire', 'cold', 'lightning', 'chaos']}


def display(s):
    title('The page')
    import pc
    screens = pc.monitors(); d = s['display']; two = len(screens) > 1
    say(f"The page shows your next step, what to fix and your defences while you play. {f'I see {len(screens)} screens.' if two else 'I see one screen.' if screens else ''}")
    if not two and screens: say('With one screen the page is a small window that stays behind the game. Set the game to "Windowed Fullscreen" to look at it with Alt+Tab, or use your phone.')
    options = {**({'full': 'full screen on the other screen'} if two else {}), 'window': 'a small window, always behind the game', 'phone': 'on my phone or tablet', 'none': 'not at all, the chat is enough'}
    d['mode'] = choose('display', 'Where do you want it?', options, d['mode'] if d['mode'] in options and os.path.exists(core.PROFILE) else next(iter(options)))
    if d['mode'] == 'phone' or answers and 'phone' in answers or d['phone']:
        say('For the phone the page has to answer in your home network, not only on this PC. The link holds a long secret, and without it nobody gets an answer. The link is not encrypted, so use it at home only.' + (' Windows will ask once whether Python may use the network: allow "Private networks" only.' if core.WINDOWS else ' If you use a firewall, it has to let that port in.'))
        d['phone'] = yes('phone', 'Open the page to your home network?', False)
        if d['phone'] and (not d['secret'] or yes('new_secret', 'Make a new secret? Old links stop working.', False)): d['secret'] = secrets.token_urlsafe(18)
        if not d['phone'] and d['mode'] == 'phone': d['mode'] = 'window' if screens else 'none'; say('Then it stays on this PC' + (', as a small window.' if screens else '.'))
    d['sound'] = yes('sound', 'A soft sound when something needs you?', d['sound'])


def sync_part(s):
    title('Imports')
    import hidden
    why = hidden.why_not()
    if why: s['pob']['sync'] = 'manual'; return say(f'Imports go by hand here: {why}.\nThat is one click in Path of Building ("Import/Export Build") whenever something changed, and the page follows within seconds.')
    say('While the page is open, Path of Building can fetch your character by itself: every five minutes, after a level, a death and in town. It runs in the background without a window, with the login you gave it, and ends with the page.' + ('' if core.WINDOWS else ' On Linux this is new and hardly tested. When it does not answer within two minutes, the page says so and imports go by hand.'))
    s['pob']['sync'] = 'auto' if yes('sync', 'Do that?', s['pob']['sync'] == 'auto') else 'manual'


def market(s):
    title('The market')
    say("The coach can search the trade site for an item when you click or ask. It uses the site's own address, which Grinding Gear Games does not offer to tools and their developer rules do not allow. It is slow on purpose, never runs by itself and never buys or writes to anybody. Whether you want that is up to you.")
    s['market']['on'] = yes('market', 'Switch the market hunt on?', s['market']['on'] if os.path.exists(core.SETTINGS) and core.character() else False)


def filter_part(s):
    title('Loot filter')
    import loot_filter
    if not core.ready(): raise Later('That needs a character first.')
    if not s['game']['filters']: return say('No folder for item filters, so there is nothing to do.')
    here = all(os.path.exists(os.path.join(loot_filter.STORE, loot_filter.file_of(k))) for k in range(len(loot_filter.VERSIONS)))
    if not here:
        if not yes('download_filter', "Your loot filter builds on NeverSink's (free, MIT licence). Download it from github.com/NeverSinkDev, about 2 MB?", answers is None): return say(f'Fine. Later:  {core.CMD} filter --get')
        try: loot_filter.get(say)
        except (OSError, ValueError) as e: raise Later(f'That did not work ({e}). Try again later:  {core.CMD} filter --get') from None
    if yes('install_filter', f'Write a filter for {core.character()} into the folder of the game? It is one new file, your own filters stay as they are.', answers is None):
        loot_filter.install(); say(f'In the game: Options, Game, Item Filter, then choose "{loot_filter.title()}".')


def wiki_part(s):
    title('Wiki')
    import wiki
    if wiki.complete(): return say(f'The copy is there. Only what changed:  {core.CMD} wiki --update')
    say(f'An offline copy of the PoE 2 wiki lets the coach look things up without guessing. www.poe2wiki.net, about {wiki.ABOUT_PAGES} pages, {wiki.ABOUT_MB} MB. It takes about {wiki.ABOUT_MINUTES} minutes, because I ask slowly, and it runs in the background.')
    if not yes('download_wiki', 'Get it now?', answers is None): return say(f'Fine. Later:  {core.CMD} wiki --download')
    os.makedirs(core.WIKI, exist_ok=True)
    with open(os.path.join(core.WIKI, 'download.log'), 'w', encoding='utf-8') as log:
        subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'wiki.py'), '--download'], stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUTF8='1'), **(dict(creationflags=core.HIDDEN | 0x200) if core.WINDOWS else dict(start_new_session=True)))
    say('It is on its way. If this PC goes to sleep, the same command goes on where it stopped.')


def coach_part(s):
    title('Ready')
    how = {'claude-code': 'start Claude Code in this folder (the desktop app, or "claude" in a terminal)', 'codex': 'start Codex in this folder', 'gemini': 'start "gemini" in this folder', 'antigravity': 'open this folder in Antigravity', 'other': 'open this folder with your assistant and tell it to read AGENTS.md first'}
    say(f"Start the game, then {how.get(s['you']['coach'], how['other'])} and say hi:\n    {ROOT}\n\nThe coach opens the page by itself when the game runs. By hand:  {core.CMD} display" + (f'\nThe link for your phone:  {core.CMD} display --link' if s['display']['phone'] else ''))
    say(f"Changed your mind about something?  {core.CMD} setup  asks everything again, or only a part:  {core.CMD} setup display")


STEPS = dict(you=you, pob=pob, game=game, data=data, character=character_part, display=display, sync=sync_part, market=market, filter=filter_part, wiki=wiki_part, coach=coach_part)


def main():
    global answers
    core.utf8()
    ap = argparse.ArgumentParser(prog='setup.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('parts', nargs='*', metavar='part'); ap.add_argument('--answers'); ap.add_argument('--go-on', action='store_true', help=argparse.SUPPRESS); a = ap.parse_args()
    if bad := [p for p in a.parts if p not in PARTS]: ap.error(f"I do not know the part {bad[0]}. The parts: {', '.join(PARTS)}")
    if a.answers:
        with open(a.answers, encoding='utf-8-sig') as f: answers = json.load(f)
    parts = a.parts or PARTS
    if not a.go_on:
        say('Wraeclastr, a coach for Path of Exile 2 that sits next to you while you play.\nSome questions, then you can start. Enter takes what stands in [brackets].')
        if os.path.exists(venv_python()) and not os.path.samefile(sys.prefix, VENV) or packages():
            return subprocess.call([venv_python(), os.path.abspath(__file__), *sys.argv[1:], '--go-on'])
        if a.parts == ['packages']: return 0
    if a.go_on and not packages_ok(): packages()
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
