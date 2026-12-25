"""Patch day. It notices that the game changed, holds the official notes against every character, brings this folder up to date and keeps
book, so that the player gets one brief for each patch and never two.

  coach.py patch                       where it stands, and the next step
  coach.py patch --notes notes.txt     the text of the official notes ("-" takes it from the pipe), then what it means for every character.
                                       --day 2026-12-23 is the day the patch came out, when the text does not say it
  coach.py patch --unread              the notes cannot be read right now, and the player knows it
  coach.py patch --compare             the comparison once more
  coach.py patch --update              a copy of player/, a new Path of Building when it may, database, wiki, and then the check
  coach.py patch --check               do imports, the loot filter and the market still work?
  coach.py patch --told "..." "..."    the player got the brief. These lines, seven at most, are the short version for the page
  coach.py patch --small               it was an update without notes, one line was enough

Two things tell of a patch: the build number in Steam's own file, and the line the game writes into its log when it wants a restart. Neither
says which patch it is, only the official notes do: https://pathofexile2.com/community/patch-notes. A script gets an empty page there, so
the coach reads it with a browser or a web tool. The text stays in data/ on this PC, it belongs to Grinding Gear Games.
"""
import argparse, functools, glob, json, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'display')]
import character, core, engine, fetch_pob, finder, gamelog, imports, loot_filter, mechanics, now, reference, roster, totals, update  # noqa: E402

URL = 'https://pathofexile2.com/community/patch-notes'
FILE, NOTES, BEFORE, TYPES = (os.path.join(core.DATA, x) for x in ('patch.json', 'patch_notes', 'patch_before', 'market_types.json'))
ASK_AGAIN = 3 * 3600   # seconds until GitHub is asked again for a newer Path of Building
SAME = 3 * 86400       # an update of the files within this time after the log announced one is that same patch
WIDE = 90              # letters on a line of the page
SHOWN = 16             # hits for one character, the rest is counted
ROMAN = re.compile(r'\s+(?:I|II|III|IV|V)$')


def book(): return core.read_json(FILE, {})
def keep(d): core.write_json(FILE, d, indent=1); return d
def today(): return core.local(time.time()).strftime('%Y-%m-%d')


# ---------- 1. notice it ----------

def steam():
    """(build number of the game, when Steam put it there), or ('', 0) without Steam."""
    found = [('', 0)]
    for lib in finder.steam_libraries():
        try:
            with open(os.path.join(lib, 'steamapps', f'appmanifest_{core.STEAM_ID}.acf'), encoding='utf-8', errors='replace') as f: said = dict(re.findall(r'"(buildid|LastUpdated)"\s+"(\d+)"', f.read()))
        except OSError: continue
        if said.get('buildid', '0') != '0': found.append((said['buildid'], int(said.get('LastUpdated') or 0)))
    return max(found, key=lambda x: x[1])


def notice():
    """Did the game change since the last look? Returns the book. "open" in it is a patch that waits for the coach."""
    (build, at), logged = steam(), gamelog.patched()
    with core.only_one('patch', 10):
        d = book(); was = json.dumps(d)
        if not d: return keep(dict(build=build, logged=logged or time.time(), told=[]))  # the first look: nothing to compare with
        old, d['build'] = d.get('build'), build or d.get('build', '')
        by_steam, by_log = bool(old and build and build != old), logged > d.get('logged', 0)
        d['logged'] = max(logged, d.get('logged', 0))
        waits, done = d.get('open'), d.get('done') or {}
        if waits:
            if by_steam and waits['by'] == 'steam' and waits.get('label'): waits['again'] = True
            if by_steam: waits['by'] = 'steam'
        elif by_steam and done.get('by') == 'log' and time.time() - done['at'] < SAME: done['by'] = 'steam'  # the files of the patch that the log had announced
        elif by_steam or by_log and logged > done.get('at', 0): d['open'] = dict(at=at if by_steam and at else logged or time.time(), by='steam' if by_steam else 'log', pob=core.pob_version())
        return keep(d) if json.dumps(d) != was else d


def ring(session, playing):
    """What wakes the coach, once for each patch. Nobody hears about it in the middle of a fight."""
    d = notice(); waits = d.get('open')
    if not waits or waits.get('rung'): return ''
    here = (session or {}).get('here')
    if playing and here and not here['town']: return ''
    waits['rung'] = True; keep(d)
    return standing(d)


# ---------- 2. the notes ----------

TITLE = re.compile(r'(?:#+\s*|\*\*)?(?:Content Update |Path of Exile 2:? |Patch |Version )?(\d+)\.(\d+)\.(\d+)([a-z]?)(?:\s*(Hotfix)(?:es)?\s*(\d*))?(?=\s|$|\*|:)', re.I)
AGO = re.compile(r'\b(?:(\d+|an?) (minute|hour|day|week|month)s? ago|(yesterday|last week|last month))\b', re.I)
DAYS = dict(minute=0, hour=1 / 24, day=1, week=7, month=30, yesterday=1)


def title(line):
    """(sort key, name) when a line is the headline of a patch: "1.0.1 Patch Notes", "1.0.0c Hotfix 5"."""
    line = line.strip(); m = TITLE.match(line)
    if not m or len(line) > 90 or line.endswith(('.', ',', ';')): return None
    rest = line[m.end():].strip(' *#')
    if rest and not re.match(r'(?:Patch Notes|[-:(\u2014\u2013|])', rest, re.I): return None
    a, b, c, letter, hot, n = m.groups(); fix = int(n or 1) if hot else 0
    return (int(a), int(b), int(c), letter.lower(), fix), f'{a}.{b}.{c}{letter.lower()}' + (f" Hotfix{f' {fix}' if fix > 1 else ''}" if fix else '')


def key(label): return (title(label) or [(0,)])[0]
def is_main(label): return key(label)[-1] == 0


def entries(text):
    """[dict(label, day, lines)] of every patch in the text, in its order. The official page says each headline twice."""
    out = []
    for raw in text.replace('\u2019', "'").replace('\u00a0', ' ').splitlines():
        line = raw.rstrip(); t = title(line)
        if t and (not out or out[-1]['label'] != t[1]): out.append(dict(label=t[1], day='', lines=[]))
        elif t or not line.strip() or re.fullmatch(r'\W*\d+ comments?\W*', line, re.I): continue
        elif out:
            ago = AGO.search(line) if re.match(r'\W*Posted\b', line, re.I) else None
            if ago:
                n, unit, word = ago.groups(); back = DAYS[(unit or word.replace('last ', '')).lower()] * (int(n) if n and n.isdigit() else 1)
                out[-1]['day'] = core.local(time.time() - back * 86400).strftime('%Y-%m-%d')
            else: out[-1]['lines'].append(line)
    return [e for e in out if e['lines']]


def take_notes(text, day=''):
    """Keep what is new in the official text. Returns the lines for the coach."""
    if day and not re.fullmatch(r'\d{4}-\d\d-\d\d', day): raise SystemExit('The day looks like 2026-12-23.')
    d = notice(); all_ = entries(text); waits = d.get('open')
    if not all_: raise SystemExit(f'There is no headline like "1.0.1 Patch Notes" with lines under it in that text, so nothing was saved. The official page is {URL}. A page that a script fetched is empty: use a browser or web tool, '
                                  f'or ask the player to paste the text. When nothing works, tell them so in one line, then:  {core.CMD} patch --unread')
    known = (d.get('game') or {}).get('known')
    newest = max((e for e in all_ if is_main(e['label'])), key=lambda e: key(e['label']), default=all_[0])
    new = [e for e in all_ if (key(e['label']) > key(known) if known else key(e['label']) >= key(newest['label']))]
    if not new:
        told = next((t for t in d['told'] if t['label'] == d['game']['label']), None)
        raise SystemExit(f"Nothing in there is newer than {d['game']['label']}" + (f", and the player got that brief on {core.local(told['at']).strftime('%d %b')}. No second one." if told else ', which is known already.')
                         + (f" The game did change, though: that was an update without notes. One line for the player, then:  {core.CMD} patch --small" if waits else ''))
    top = max(new, key=lambda e: key(e['label'])); main = max((e for e in new if is_main(e['label'])), key=lambda e: key(e['label']), default=None)
    day = day or (main or top)['day'] or (core.local(waits['at']).strftime('%Y-%m-%d') if waits else '')
    if not day: raise SystemExit(f"When did {(main or top)['label']} come out? The page says it next to the headline. Once more with  --day 2026-12-23  please.")
    path = os.path.join(NOTES, core.safe_name((main or top)['label'].replace('.', '-')) + '.txt')
    core.write_text(path, '\n\n'.join('\n'.join([e['label'], *e['lines']]) for e in new) + '\n')
    first = not known and not waits; said = dict(label=(main or top)['label'], known=top['label'], labels=[e['label'] for e in new], day=day, notes=path)
    if first: d['game'] = said
    else: d['open'] = {k: v for k, v in {**(waits or dict(at=time.time(), by='player', pob=core.pob_version())), **said}.items() if k not in ('again', 'unread')}
    if main and older(main['label'], day): d['behind'] = dict(label=main['label'], day=day, pob=core.pob_version())
    keep(d); out = [f"Kept: {', '.join(said['labels'])} ({day}), {sum(len(e['lines']) for e in new)} lines in {core.shown(path)}."]
    if d.get('behind'): remember(d); out.append(old_data(d))
    if first: out.append('This was the first look, so the player needs no brief. What the patch changed about the characters stands below, in case it comes up.')
    return out


# ---------- 3. what it means for every character ----------

@functools.lru_cache(maxsize=1)
def names():
    """Every name of the reference database, in small letters. A longer one around a hit means that the line is about something else."""
    out = {n for table in ('gems', 'uniques', 'bases') for n, in reference.rows(f'SELECT name FROM {table}')}
    for i, n in reference.nodes().items(): out |= {n['name'], *(o.get('name') for o in n['other'].values())}
    return {plain(n) for n in out if n}


@functools.lru_cache(maxsize=1)
def wearable(): return {x for x in (plain(n) for n, in reference.rows('SELECT name FROM uniques UNION SELECT name FROM bases')) if len(x) > 4 and re.search(r"[ ']", x)}
@functools.lru_cache(maxsize=1000)
def items_in(line): return {x for x in wearable() if x in plain(line) and re.search(rf'(?<!\w){re.escape(x)}(?!\w)', plain(line))}
@functools.lru_cache(maxsize=1)
def paths(): return {plain(n) for c in reference.classes().values() for n in c['ascendancies'].values()}


def plain(x): return re.sub(r'\s+', ' ', (x or '').replace('\u2019', "'")).strip().lower()


COMMON = set('''Act Acts Armour Attack Attacks Attribute Attributes Aura Body Boots Boss Bosses Bow Build Cap Chaos Charm Charms Cold Damage Defence Dexterity Elemental Endgame Energy Evasion Fire Flask Flasks
 Gem Gems Gloves Goal Helmet Intelligence Item Items Jewel Jewels Level Levels Life Lightning Link Mana Map Maps Notable Passive Passives Physical Quest Resistance Resistances Ring Rings Shield Skill Skills
 Socket Sockets Speed Spell Spells Spirit Staff Strength Support Supports Tier Trial Unique Wand Ward Waystone Waystones Weapon Weapons'''.split())


def things(c, plan):
    """[(kind, name)] of everything about a character that a patch can name."""
    cls, out = character.class_of(c), []
    for h, name, _ in character.passives(c, cls):
        n = reference.nodes().get(h) or {}
        if n.get('notable') or n.get('keystone') or n.get('ascendancy_id'): out.append(('ascendancy passive' if n.get('ascendancy_id') else 'passive', name))
    out += [('planned passive', str(p.get('target'))) for p in plan.get('next_passives') or [] if isinstance(p, dict) and p.get('target') and not str(p['target']).isdigit()]
    for s in character.skills(c): out += [('skill', s['name']), *(('support', ROMAN.sub('', x)) for x in s['sockets'] if x)]
    for it in (c.get('equipment') or []) + (c.get('jewels') or []):
        if it.get('rarity') == 'Unique': out.append(('unique', it.get('name')))
        out += [('base', it.get('baseType') or it.get('typeLine')), *(('rune', x.get('typeLine')) for x in it.get('socketedItems') or []), *(('skill', s) for s, _ in character.grants(it))]
    out += [('ascendancy', character.ascendancy_of(c))]
    card = plan.get('focus') if isinstance(plan.get('focus'), dict) else {}
    text = ' . '.join(map(str, [*(plan.get('goals') or []), card.get('title') or '', *(card.get('lines') or [])]))
    for m in re.finditer(r"\b[A-Z][\w'-]+(?:(?: (?:of|the|and|in))* [A-Z][\w'-]+)*", text):  # names of bosses and mechanics in the goals
        first = m.start() == 0 or text[:m.start()].rstrip().endswith(('.', ':', '!', '?'))  # "Beat the King in the Mists": the first word of a sentence says little
        for name in {m[0] if ' ' in m[0] or not first else '', re.sub(r'^\S+ ?(?:(?:of|the|and|in) )*', '', m[0]) if first else ''}:
            if len(name) > 3 and not set(name.split()) <= COMMON: out.append(('goal', name))
    return list(dict.fromkeys((kind, name.strip()) for kind, name in out if name and name.strip()))


def outline(lines):
    """For every line of the notes: (the part it stands in, the ascendancy it stands under, the line with a colon that opened its list)."""
    part = path = opener = ''; deep = 0; out = []
    for k, raw in enumerate(lines):
        line, depth = raw.strip(' #*-\u2022\t'), len(raw) - len(raw.lstrip(' \t*-\u2022'))
        low = plain(line)
        if title(raw): part, path, opener = title(raw)[1], '', ''
        elif low in paths(): path, opener = low, ''
        elif raw.startswith('#') or len(line) < 60 and re.search(r'(?:Changes|Improvements|Fixes|Balance|Items|Gems|Endgame|Miscellaneous)$', line) and not re.search(r'[.,;:]', line): part, path, opener = line, '', ''
        elif opener and depth < deep: opener = ''  # the text kept its indents, so the list is over
        out.append((part, path, opener))
        if line.endswith(':'): opener = line; deep = len(lines[k + 1]) - len(lines[k + 1].lstrip(' \t*-\u2022')) if k + 1 < len(lines) else 0
    return out


def finds(kind, name):
    """The pattern for a name. One word alone has to be written like a name, and a support of one word has to be called a support."""
    words = r'\s+'.join(map(re.escape, name.replace('\u2019', "'").split()))
    if kind == 'support' and ' ' not in name: return re.compile(rf"(?<![\w'-]){words}(?:\s+(?:I|II|III|IV|V))?(?=\s+Supports?\b)|(?<=Support: ){words}\b")
    return re.compile(rf"(?<![\w'-]){words}(?![\w-])", re.I if ' ' in name else 0)


def compare(lines, mine):
    """[dict(kind, name, line, part, under, not_yours)] for the things of one character. not_yours says why a hit probably means something else."""
    around, out = outline(lines), []
    worn = {plain(n) for k, n in mine if k in ('unique', 'base')}; asc = next((plain(n) for k, n in mine if k == 'ascendancy'), '')
    for kind, name in mine:
        rx, low = finds(kind, name), plain(name)
        longer = [x for x in names() if low in x and x != low and not ROMAN.sub('', x.upper()) == low.upper()]
        for k, line in enumerate(lines):
            if title(line) or plain(line.strip(' #*-\u2022\t')) in paths(): continue
            text = line.strip(' #*-\u2022\t'); part, path, opener = around[k]
            why, fresh = None, re.match(r'New [\w ]+: (.+?)\.?$', text)
            for m in rx.finditer(text):
                if name[0].isupper() and not (m[0][0].isupper() and m[0].split()[-1][0].isupper() or name.split()[-1][0].islower()): continue  # "increased life leech" is no Life Leech
                if fresh and plain(fresh[1]) not in (low, low + ' support'): why = f'{fresh[1]} is new'; continue
                over = next((w for x in longer for w in re.finditer(re.escape(x), text.lower()) if w.start() <= m.start() and w.end() >= m.end()), None)
                if over: why = why or f'that is "{text[over.start():over.end()]}", another thing'; continue
                if more := re.match(r" of (?:the )?[A-Z][\w'-]+", text[m.end():]): why = why or f'that is "{m[0]}{more[0]}", another thing'; continue
                why, theirs = '', items_in(opener)
                if theirs and not theirs & worn: why = f'it stands in the list "{opener}", and that item is not worn'
                elif kind in ('passive', 'ascendancy passive', 'planned passive'):
                    if 'atlas' in part.lower(): why = 'it stands in the part about the Atlas'
                    elif path and path != asc: why = f'it stands under {path.title()}, another ascendancy'
                break
            if why is None: continue
            out.append(dict(kind=kind, name=name, line=k, text=text, part=path.title() or part, under=opener if opener != text else '', not_yours=why))
            if text.endswith(':') and not why: out[-1]['list'] = [x.strip(' #*-\u2022\t') for x in lines[k + 1:k + 1 + next((n for n, a in enumerate(around[k + 1:]) if a[2] != text), len(lines))]][:12]
    if asc:  # everything under the headline of its own ascendancy counts, also what is not taken
        seen = {h['line'] for h in out}
        out += [dict(kind='ascendancy', name=line.strip(' #*-\u2022\t')[:40], line=k, text=line.strip(' #*-\u2022\t'), part=asc.title(), under=around[k][2], not_yours='') for k, line in enumerate(lines) if around[k][1] == asc and k not in seen and not around[k][2] and plain(line.strip(' #*-\u2022\t')) != asc]
    return out


def everyone():
    """[(name, import or None, plan)] of all characters. The one that is played comes first, and is the chosen one again afterwards."""
    mine, out = core._hero[:], []
    try:
        for name in sorted(roster.everybody(), key=lambda n: n != core.settings()['you']['playing']):
            roster.take(name); plan = core.read_json(core.PLAN, {}); source = imports.newest()
            out.append((name, source and character.load(source), plan if isinstance(plan, dict) else {}))
    finally: core._hero[:] = mine
    return out


def report(d):
    """The notes against every character, for the coach."""
    p = d['open'] if (d.get('open') or {}).get('notes') else (d.get('game') or {})
    if not p.get('notes') or not os.path.exists(p['notes']): raise SystemExit(f'There are no notes here yet. {standing(d) or f"They are at {URL}"}')
    with open(p['notes'], encoding='utf-8') as f: lines = [x for x in f.read().splitlines() if x.strip()]
    parts = {}
    for (part, _, _), _ in zip(outline(lines), lines): parts[part or 'without a headline'] = parts.get(part or 'without a headline', 0) + 1
    L = ['', f"{p['label']} IN GENERAL: read {core.shown(p['notes'])} yourself, all of it. Its parts: " + ', '.join(f'{k} ({n})' for k, n in parts.items()) + '.']
    for name, c, plan in everyone():
        if not c: L.append(f'\n{name}: there is no import of this one yet, so nothing was compared.'); continue
        hits = compare(lines, things(c, plan)); good, bad = [h for h in hits if not h['not_yours']], [h for h in hits if h['not_yours']]
        L.append(f"\n{name}, level {c.get('level')} {character.ascendancy_of(c) or character.class_of(c)}" + (': NOTHING in the notes names a passive, skill, support, unique, base or goal of this one.' if not good else f': {len(good)} lines to judge.'))
        by = {}
        for h in good: by.setdefault(h['line'], []).append(h)
        for k, hs in list(by.items())[:SHOWN]:
            what = ', '.join(dict.fromkeys(f"{h['kind']} {h['name']}" if h['kind'] != 'ascendancy' else f"its ascendancy, {h['part']}" for h in hs))
            L.append(f"  - {what}: {hs[0]['text'][:320]}" + (f"  [in the list \"{hs[0]['under'][:90]}\"]" if hs[0]['under'] else ''))
            for x in next((h['list'] for h in hs if h.get('list')), []): L.append(f'      {x[:160]}')
        if len(by) > SHOWN: L.append(f'  and {len(by) - SHOWN} more lines like these, see the file.')
        if bad: L.append('  Looks alike, probably not about this one: ' + '; '.join(dict.fromkeys(f"{h['name']} ({h['not_yours'][:150]})" for h in bad)) + '.')
    rules = mechanics.spoken_of('\n'.join(lines))
    if rules: L += ['', f"The notes speak of {', '.join(rules)}. The cards explain {'these' if len(rules) > 1 else 'this'} to the player by tools/mechanics.py: when a note changes how {'one of them' if len(rules) > 1 else 'it'} works, put the sentence there right."]
    return L + ['', 'You judge the hits: a line can matter without a name in it (a whole damage type, a kind of weapon), and a name can stand there for something else.']


# ---------- 4. bring everything up to date ----------

def release():
    """(version, day) of the Path of Building in use, from its own list of changes. The day is '' when the list does not say it."""
    version = core.pob_version()
    for p in (core.pob_file('changelog.txt'), core.pob_file('..', 'changelog.txt')):
        try:
            with open(p, encoding='utf-8', errors='replace') as f: m = re.search(r'VERSION\[([\d.]+)\]\[(\d{4})/(\d\d)/(\d\d)\]', f.read(400))
        except OSError: continue
        if m and (not version or fetch_pob.number(m[1]) == fetch_pob.number(version)): return m[1], f'{m[2]}-{m[3]}-{m[4]}'
    return version, ''


def news_of_pob():
    """What the newest version says about itself, the lines that speak of a patch or its data."""
    try:
        with open(core.pob_file('changelog.txt'), encoding='utf-8', errors='replace') as f: top = re.split(r'(?m)^VERSION\[', f.read(60000))[1:2]
    except OSError: return []
    return [x.strip(' *') for x in (top or [''])[0].splitlines() if re.search(r'\bpatch\b|\b\d+\.\d+\.\d+\b|passive tree|data export', x) and not x.startswith(tuple('0123456789'))][:6]


def older(label, day, than=''):
    """Is the Path of Building in use from before that patch? A release of the same day only counts when it names the patch."""
    version, out = release()
    if not out: return not than or fetch_pob.number(version) <= fetch_pob.number(than)
    return out < day or out == day and not any(label in x for x in news_of_pob())


def old_data(d):
    b = d.get('behind')
    if not b: return ''
    version, out = release()
    return (f"DATA IS OLDER THAN THE GAME: the game has {b['label']} ({b['day']}), Path of Building {version or '?'}{f' is from {out}' if out else ''}. Everything goes on working with the data from before the patch. "
            f"When something comes up that the patch changed, say so. What it changed for the characters:  {core.CMD} patch --compare")


def numbers(source, act=None, ahead=None):
    """What a patch can move about a character, by Path of Building and by adding up."""
    c = character.load(source)
    if act is None or ahead is None: act, ahead = now.where(c)
    s = engine.run(source, act, ahead=ahead)['stats']; n = totals.numbers(c, character.class_of(c), ahead)
    spare = {a: min(x['have'][a] - x['need'].get(a, 0) for x in n['attributes'] if x['have']) for a in totals.SHORT.values() if any(x['have'] for x in n['attributes'])}
    return dict(damage=s.get('damage') or 0, survival=s.get('survival') or 0, life=s.get('life') or 0, es=s.get('es') or 0, spirit=n['spirit']['spare'], attributes=spare, act=act, ahead=ahead)


def each(do):
    """do(name) for every character with an import, one after the other. What goes wrong with one does not stop the others."""
    mine, out = core._hero[:], {}
    try:
        for name in roster.everybody():
            roster.take(name)
            try: out[name] = do(name)
            except (Exception, SystemExit) as e: core.say(f'  {name}: no numbers ({str(e)[:160]})')
    finally: core._hero[:] = mine
    return {k: v for k, v in out.items() if v}


def remember(d):
    """The numbers of every character with the old data, once, and the import they belong to. After the update the same import is counted again."""
    if d['behind'].get('before') is not None: return
    core.say('Writing down the numbers of every character from before the patch, some seconds each.')

    def one(name):
        source = imports.newest()
        if not source: return None
        os.makedirs(BEFORE, exist_ok=True); copy = os.path.join(BEFORE, os.path.basename(core.hero()) + '.json'); shutil.copyfile(source, copy)
        return dict(numbers(copy), file=copy)
    d['behind']['before'] = each(one); keep(d)


def moved(a, b):
    """What is really different between two counts of the same import, in words. [] when the patch did not touch it."""
    out = []
    for k, what in (('damage', 'damage'), ('survival', 'the hits it survives'), ('life', 'Life'), ('es', 'Energy Shield')):
        x, y = a.get(k) or 0, b.get(k) or 0
        if max(x, y) and abs(y - x) >= .03 * max(x, 1): out.append(f'{what} {100 * (y - x) / x:+.0f}%' if x else f'{what} from nothing to {y:.0f}')
    if a.get('spirit') != b.get('spirit'): out.append(f"Spirit to spare {b.get('spirit')}, was {a.get('spirit')}")
    out += [f'{k} above its need {v}, was {a["attributes"][k]}' for k, v in (b.get('attributes') or {}).items() if (a.get('attributes') or {}).get(k, v) != v]
    return out


def caught_up(d):
    """Path of Building knows the patch now: count again and say who really moved. Returns the lines for the coach."""
    b = d['behind']; version, out = release()
    L = [f"Path of Building {version}{f' ({out})' if out else ''} is newer than {b['label']}, so the data fits the game again. " + (f"It says about itself: {'; '.join(news_of_pob())}." if news_of_pob() else 'Its list of changes does not name the patch: look one changed number up before you rely on it.')]
    before = b.get('before') or {}

    def one(name): return moved(before[name], numbers(before[name]['file'], before[name].get('act'), before[name].get('ahead'))) if name in before else None
    diff, failed = {}, 0
    mine = core._hero[:]
    try:
        for name in roster.everybody():
            if name not in before: continue
            roster.take(name)
            try:
                m = one(name)
                if m: diff[name] = m
            except (Exception, SystemExit) as e: failed += 1; core.say(f'  {name}: no numbers ({str(e)[:160]})')
    finally: core._hero[:] = mine
    if before and failed == len(before):
        L.append('Could not count any character again with the new Path of Building; keeping the old baseline for the next try.')
        return L
    del d['behind']; shutil.rmtree(BEFORE, ignore_errors=True)
    if diff: d['second'] = dict(label=b['label'], at=time.time(), moved=diff)
    elif before: L.append('Counted again: nothing about the characters moved, so there is no second brief.')
    keep(d)
    return L


def newer_pob(d, now_=False):
    """The newest release when it is newer than the one in use, None when it is not. GitHub is asked every three hours at most."""
    if not now_ and time.time() - d.get('asked', 0) < ASK_AGAIN: return None
    r = fetch_pob.newest(); d['asked'] = time.time(); keep(d)
    return r if fetch_pob.number(r['version']) > fetch_pob.number(core.pob_version()) else None


def new_pob(d, playing, asked=False):
    """Get the new Path of Building when there is one and it is ours to change. Returns one line for the coach, '' for nothing to say."""
    import hidden
    try: r = newer_pob(d, asked)
    except fetch_pob.Later as e: return f'{e}' if asked else ''
    if not r: return '' if not asked else f'Path of Building: {core.pob_version()} is the newest there is.'
    what = f"Path of Building {r['version']} is out ({r['day']}, {fetch_pob.size(r['size'])})"
    if not fetch_pob.is_ours(core.pob_folder()): return f'{what}. The player installed the one in use, so you never touch it: tell them in one line. It updates itself when they open it, and the next start notices that.'
    may = core.settings()['pob']['update']
    if not may: return f'{what}. Ask the player once whether you may fetch it, now and after later patches, and write  update = "yes"  or  "no"  under [pob] in player/settings.toml. With yes:  {core.CMD} patch --update'
    if may != 'yes': return f'{what}. The player does not want it fetched by itself (player/settings.toml, [pob] update).'
    if playing: return f'{what}. A download that big would slow the game down, so it waits until the player is done:  {core.CMD} patch --update'
    try:
        core.say(f'{what}, getting it.'); top = fetch_pob.download(r)
        with hidden.aside() as why:
            if why: return f'{what} and downloaded, but {why[0].lower() + why[1:]}. When it is closed:  {core.CMD} patch --update'
            fetch_pob.exchange(top)
    except fetch_pob.Later as e: return f'{what}. {e}'
    core.made_new()
    return f"Path of Building is {core.pob_version()} now."


def backup(label):
    """player/ as it is, into player/backups/. Without imports and what the tools make again. Once for each patch."""
    home = os.path.join(core.PLAYER, 'backups'); end = ' before ' + label
    old = [p for p in glob.glob(os.path.join(glob.escape(home), '*')) if p.endswith(end)]
    if old: return old[0]
    to = os.path.join(home, core.local(time.time()).strftime('%Y-%m-%d_%H%M') + end)
    shutil.copytree(core.PLAYER, to, ignore=lambda folder, there: [x for x in there if x in ('auto', 'imports', 'backups')])
    return to


def bring_up_to_date(playing=False, wiki=True):
    """Everything in its order. Each step says what it did, and one that fails does not stop the next."""
    d = notice(); label = (d.get('open') or d.get('behind') or d.get('game') or {}).get('label') or 'an update'
    core.say(f'1. A copy of your files: {core.shown(backup(label))}.')
    if d.get('behind'): remember(d)
    core.say(f"2. {new_pob(d, playing, True)}")
    core.say('3. Database, tables and pictures: ' + (', '.join(update.run(say=lambda *_: None)) + ' made again.' if update.stale() else 'they fit your Path of Building.'))
    import wiki as copy
    if not wiki or not copy.complete(): core.say('4. Wiki: ' + ('left out.' if copy.complete() else f'there is no whole copy here. {core.CMD} wiki --download'))
    else:
        core.say('4. Wiki: the pages that changed.')
        try: copy.update()
        except (Exception, SystemExit) as e: core.say(f'   That did not work: {e}')
    if d.get('behind') and not older(d['behind']['label'], d['behind']['day'], d['behind']['pob']): core.say('\n'.join('   ' + x for x in caught_up(d)))
    d = book()
    if d.get('open'): d['open']['updated'] = time.time(); keep(d)
    core.say('5. Does everything still work?'); core.say('\n'.join('   ' + x for x in checked()))
    if d.get('behind'): core.say(old_data(d))
    core.say(standing(d) or 'All of it is done.')


def checked(): return [f"{'good' if ok else 'LOOK' if ok is False else '-'}: {text}" for ok, text in check()]


def kinds():
    """{base types the market knows now}, and {those it knew at the last check}, empty at the first one."""
    import hunt
    old = set(core.read_json(TYPES, []))
    new = {e['type'] for g in hunt.call('GET', '/api/trade2/data/items')['result'] for e in g.get('entries') or [] if e.get('type')}
    core.write_json(TYPES, sorted(new))
    return new, old


def check():
    """[(True, False or None for "cannot say", what)] about the parts that a patch can break."""
    import hidden, hunt, sync
    out = []
    # a fresh import, and whether the engine still understands the character
    if not sync.automatic(): out.append((None, 'Imports go by hand here: ask the player for one, then run this again.'))
    else:
        if sync.status()['state'] not in ('off', 'manual'): why = '' if sync.import_now(30, 0) else sync.advice() or 'no fresh import came'
        else:
            with hidden.borrowed() as start: why = start() or sync.import_of(core.character())
        if why == 'login': why = sync.advice({**sync.status(), 'state': 'login'})
        out.append((not why, 'A fresh import came in.' if not why else f'No fresh import: {why}'))
    imports.save(); source = imports.newest(); c = character.load(source) if source else None
    if c:
        strange = [n for _, n, _ in character.passives(c, character.class_of(c)) if n and n.startswith('a passive the database')]
        if strange: out.append((False, f'{len(strange)} passives of {core.character()} are not in the database: it is older than the game.'))
        try: r = engine.run(source, now.where(c)[0]); out.append((not r['strange'], "Path of Building's engine reads the character." if not r['strange'] else f"The engine does not understand: {'; '.join(map(str, r['strange'][:5]))}."))
        except engine.Trouble as e: out.append((False, f'The engine: {e}'))
    # the market: its list of base types, and one search
    types = None
    if not core.market_on(): out.append((None, 'The market hunt is off, so its list of base types was not asked for.'))
    else:
        try:
            types, before = kinds(); worn = next((i.get('baseType') or i['typeLine'] for i in (c or {}).get('equipment') or [] if i.get('rarity') in ('Rare', 'Magic', 'Normal') and (i.get('baseType') or i.get('typeLine')) in types), None)
            if worn: n = hunt.search({'query': {'status': {'option': 'securable'}, 'type': worn}, 'sort': {'price': 'asc'}}).get('total', 0); out.append((n > 0, f'One market search, for {worn}: {n} for sale.'))
        except (hunt.Stop, KeyError, TypeError) as e: out.append((False, f'The market: {e}'))
    # the loot filter: the game refuses one with a name in it that is gone
    try: path = loot_filter.target()
    except SystemExit: path = ''
    if not os.path.exists(path): return out + [(None, 'No loot filter of this character is installed.')]
    if types is None: return out + [(None, 'The loot filter was not compared, that needs the list of the market.')]
    with open(path, encoding='utf-8-sig') as f: mine = loot_filter.based(f.read())
    bases = {n for n, in reference.rows('SELECT name FROM bases')}; gone = sorted(x for x in mine if x not in types and (x in before if before else x in bases))
    covers = lambda x: any(n in x for n in mine)
    new = sorted(x for x in (types - before if before else ()) if not covers(x))
    again = f' Making it again fixes that, but only after the player said yes:  {core.CMD} filter'
    out.append((not gone, 'The loot filter has no name in it that the market lost.' if not gone else f"In the loot filter, but not on the market{' any more' if before else ' (at a first check that can also be things nobody ever sells)'}: {', '.join(gone[:8])}{f' and {len(gone) - 8} more' if len(gone) > 8 else ''}.{again if before else ''}"))
    if new: out.append((False, f"New since the last check, and the loot filter does not know them: {', '.join(new[:8])}{f' and {len(new) - 8} more' if len(new) > 8 else ''}.{again}"))
    return out


# ---------- 5. the brief, once ----------

def tell(lines):
    """The player got it. Remembers that, and puts the short version on the page."""
    d = notice(); waits, second = d.get('open'), d.get('second')
    if not waits and not second:
        last = d['told'][-1] if d.get('told') else None
        raise SystemExit(f"There is nothing to tell. The brief for {last['label']} was given {core.when(last['at'])}." if last else 'There is no patch waiting.')
    if waits and not waits.get('label'): raise SystemExit(f'Nobody read the notes yet, so there is no brief to give. {standing(d)}')
    long = [x for x in lines if len(x) > WIDE]
    if not lines or len(lines) > 7 or long: raise SystemExit(f'The page takes one to seven lines of at most {WIDE} letters.' + (f' Too long: "{long[0]}"' if long else ''))
    label = waits['label'] if waits else second['label'] + ', counted again'
    d['told'] = [*d.get('told', []), dict(label=label, at=time.time())][-30:]
    d['card'] = dict(id=f'patch:{label}', title=f'Patch {label}', lines=lines, at=time.time())
    if waits: d['game'] = {k: waits[k] for k in ('label', 'known', 'labels', 'day', 'notes')}; d['done'] = dict(at=time.time(), by=waits['by'], build=d.get('build', '')); del d['open']
    else: del d['second']
    keep(d)
    return f'Remembered: {core.name()} knows about {label}. The page shows the short version.'


def small():
    d = notice(); waits = d.get('open')
    if not waits: raise SystemExit('There is no update waiting.')
    if waits.get('label'): raise SystemExit(f"The notes of {waits['label']} are here, so this one gets its brief:  {core.CMD} patch --told \"...\"")
    d['done'] = dict(at=time.time(), by=waits['by'], build=d.get('build', '')); del d['open']; keep(d)
    return 'Remembered as a small update.'


def standing(d=None):
    """What a coach has to do about patches now, '' for nothing."""
    d = book() if d is None else d; waits, second, L = d.get('open'), d.get('second'), []
    if waits:
        L.append(f"THE GAME {'WAS UPDATED' if waits['by'] != 'log' else 'HAS AN UPDATE and asks for a restart'} ({core.local(waits['at']).strftime('%d %b')}, {core.when(waits['at'])}). Follow \"Patch day\" in your rules. ")
        if not waits.get('label'):
            L[-1] += (f'The player knows that the notes could not be read. Try again, and say nothing until it works: {URL}' if waits.get('unread') else f'Next: read the official notes at {URL} with your browser or web tool, save the text, then  {core.CMD} patch --notes <file>')
        elif waits.get('again'): L[-1] += f"The game changed once more since you read about {waits['label']}. Look whether there is a newer entry at {URL}, then go on with it."
        elif not waits.get('updated'): L[-1] += f"The notes of {waits['label']} are here. Next:  {core.CMD} patch --update"
        else: L[-1] += f"{waits['label']} is read and everything is up to date. Next: the brief, then  {core.CMD} patch --told \"line for the page\" \"...\""
    if second: L.append(f"SECOND, SHORTER BRIEF for {second['label']}, because the numbers really moved: " + '. '.join(f"{n}: {', '.join(x)}" for n, x in second['moved'].items()) + f'. Then  {core.CMD} patch --told "..."')
    return '\n'.join(L)


def at_start(playing):
    """For the start of a chat: everything about patches that a coach has to know, '' for nothing. Gets a new Path of Building when it may."""
    d, L = notice(), []
    if d.get('open') and not d['open'].get('rung'): d['open']['rung'] = True; keep(d)  # this coach knows it now, so the watcher need not wake anybody
    if b := d.get('behind'):
        if older(b['label'], b['day'], b['pob']):
            L.append(new_pob(d, playing))
            if update.stale(): update.run(say=lambda *_: None)
        if not older(b['label'], b['day'], b['pob']): L += caught_up(d)
        else: L.append(old_data(d))
    if not d.get('game') and not d.get('open'):
        L.append(f'Nobody told me yet which patch the game has. In a quiet moment, without a word to the player: read the newest entry at {URL}, save its text, and  {core.CMD} patch --notes <file> . Then I know whether the data here is older than the game.')
    return '\n'.join(x for x in [standing(d), *L] if x)


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py patch', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--notes', metavar='FILE'); ap.add_argument('--day', default='', help=argparse.SUPPRESS); ap.add_argument('--told', nargs='+', metavar='LINE'); ap.add_argument('--no-wiki', action='store_true', help=argparse.SUPPRESS)
    for x in ('unread', 'compare', 'update', 'check', 'small'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    if a.notes:
        try: text = sys.stdin.buffer.read().decode('utf-8-sig', 'replace') if a.notes == '-' else open(a.notes, encoding='utf-8-sig', errors='replace').read()
        except OSError as e: raise SystemExit(f'That file cannot be read: {e}')
        return print(*take_notes(text, a.day), *report(book()), '', standing() or 'Nothing else to do.', sep='\n')
    if a.unread:
        d = notice()
        if not d.get('open') or d['open'].get('label'): raise SystemExit('There is no patch waiting for its notes.')
        d['open']['unread'] = True; keep(d)
        return print('Remembered. Every start of a chat asks you to try again, without a word to the player.')
    if a.compare: return print(*report(notice()), sep='\n')
    if a.update:
        import pc
        return bring_up_to_date(pc.game_open(), not a.no_wiki)
    if a.check: return print('\n'.join(checked()))
    if a.told: return print(tell(a.told))
    if a.small: return print(small())
    d = notice(); g = d.get('game') or {}
    print('\n'.join(x for x in (standing(d), old_data(d)) if x) or (f"Nothing new. The newest patch I know is {g['label']} ({g['day']}), and the player knows about it." if g else at_start(True)))


if __name__ == '__main__': main()
