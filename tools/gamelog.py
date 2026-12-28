#!/usr/bin/env python3
"""What the game itself writes down: every area with its level, every level up, every death, the moment it happens.

  coach.py log    print this session

It only reads the game's Client.txt, which Grinding Gear Games allows as long as the player knows what it is used for
(https://www.pathofexile.com/developer/docs). It never touches the game. It picks out the lines below and nothing else:
chat stands in the same file, and no chat line is ever kept, shown or saved. Standard library only.
"""
import collections, re, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acts, core, roster  # noqa: E402

BACK = 6_000_000  # bytes to read at the start: more than a day of play
PAUSE = 45 * 60   # a restart of the game within this time does not start a new session
TOWN_COUNTS = 5 * 60   # seconds of one stay in town that count as playing
MAP_COUNTS = 40 * 60   # and of one stay in a map, for the night somebody falls asleep in one
AT = rb'^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) '
INFO = AT + rb'\d+ \w+ \[INFO Client \d+\] '


def lines_for(name):
    """What to look for. Other players' levels and deaths stand in the log too, so those two need the character's name."""
    who = re.escape(name).encode()
    return [('open', re.compile(AT + rb'\*{5} LOG FILE OPENING', re.M)),
            ('area', re.compile(AT + rb'\d+ \w+ \[DEBUG Client \d+\] Generating level (\d+) area "([^"\r\n]+)" with seed (\d+)', re.M)),
            ('name', re.compile(INFO + rb'\[SCENE\] Set Source \[([^\]\r\n]+)\]', re.M)),
            ('level', re.compile(INFO + rb': ' + who + rb' \([^)\r\n]*\) is now level (\d+)', re.M)),
            ('death', re.compile(INFO + rb': ' + who + rb' has been slain\.', re.M)),
            ('afk', re.compile(INFO + rb': AFK mode is now (ON|OFF)', re.M)),
            ('patch', re.compile(INFO + rb'There has been a patch that you need to update to', re.M))]
NOWHERE = ('(null)', '(unknown)', 'Atlas')

# The highest Uncut Skill Gem that drops from an area level on. From the wiki page "Uncut gem", last edited before 1.0, so not certain.
GEM_DROPS = ((1, 1), (4, 2), (7, 3), (11, 4), (15, 5), (19, 6), (23, 7), (27, 8), (32, 9), (37, 10), (42, 11), (47, 12), (53, 13), (58, 14), (62, 15), (66, 16), (70, 17), (74, 18), (78, 19), (80, 20))

# The same page about Uncut Support Gems: from which area level on each tier drops.
SUPPORT_DROPS = {1: 4, 2: 16, 3: 33, 4: 45, 5: 55}

_state = dict(at=None, rest=b'', events=[], of=None, look=[], patched=0)
_lock = threading.RLock()


def is_town(code): return bool(re.search(r'town|hideout|campsite', code, re.I))
def is_map(code): return code.startswith('Map') and not is_town(code)
def is_boss(code): return 'Boss' in code
def is_fight(code): return not is_town(code)


def update():
    """Read what is new. Returns the new events, [(time, kind, ...)]."""
    with _lock:
        s, new, of = _state, [], (core.log_file(), core.character())
        first = s['at'] is None or s['of'] != of
        if s['of'] != of: s.update(at=None, rest=b'', events=[], of=of, look=lines_for(of[1]))  # another character or another log: start again
        if not of[0]: return []
        try:
            with open(of[0], 'rb') as f:
                end = f.seek(0, 2)  # the size Windows shows for a file the game has open can be hours old
                if s['at'] is None or end < s['at']: first = True; s.update(at=max(0, end - BACK), rest=b'', events=[])
                if end == s['at']: return []
                f.seek(s['at']); text = s['rest'] + f.read(end - s['at'])
        except OSError:
            return []
        cut = text.rfind(b'\n') + 1
        s.update(at=end, rest=text[cut:])
        for kind, rx in s['look']:
            for m in rx.finditer(text, 0, cut):
                new.append((time.mktime(time.strptime(m[1].decode(), '%Y/%m/%d %H:%M:%S')), m.start(), kind, *(g.decode('utf-8', 'replace') for g in m.groups()[1:])))
        s['patched'] = max([s['patched'], *(e[0] for e in new if e[2] == 'patch')])  # that is about the PC, whoever is played
        new = roster.mine([(e[0], *e[2:]) for e in sorted(new, key=lambda e: e[1]) if e[2] != 'patch'], first)
        s['events'] += new
        return new


def patched():
    """When the game last wrote that there is a patch and it has to restart, 0 for never. It only does that while it is open."""
    update()
    return _state['patched']


def visits(events):
    """One dict per stay in an area: code, name, level, seed, start, end (None for the last), away (seconds AFK), away_spans, deaths."""
    out, afk = [], None
    for e in events:
        last = out[-1] if out else None
        if e[1] in ('area', 'open') and last and last['end'] is None:
            if afk:
                d = max(e[0] - afk, 0)
                if d: last['away'] += d; last['away_spans'].append((afk, e[0]))
                afk = None
            last['end'] = e[0]
        if e[1] == 'area': out.append(dict(code=e[3], name=None, level=int(e[2]), seed=e[4], start=e[0], end=None, away=0, away_spans=[], deaths=0))
        elif e[1] == 'name' and last and last['end'] is None and e[2] not in NOWHERE: last['name'] = e[2]
        elif e[1] == 'death' and last: last['deaths'] += 1
        elif e[1] == 'afk' and last:
            if e[2] == 'ON': afk = afk or e[0]
            elif afk:
                d = max(e[0] - afk, 0)
                if d: last['away'] += d; last['away_spans'].append((afk, e[0]))
                afk = None
    if afk and out:
        now = time.time(); d = max(now - afk, 0)
        if d: out[-1]['away'] += d; out[-1]['away_spans'].append((afk, now))
    return out


def spaced(code):
    """A readable name for an area the game has not named yet."""
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', re.sub(r'^Map(?:Unique)?|_.*', '', code)) or code


def played(stays, a, b):
    """Seconds between two moments that were really played."""
    n = 0
    for v in stays:
        end = v['end'] or time.time()
        lo, hi = max(v['start'], a), min(end, b)
        if hi <= lo: continue
        away = sum(max(0, min(hi, y) - max(lo, x)) for x, y in v['away_spans']) if 'away_spans' in v else v['away']
        n += max(0, min(hi - lo - away, TOWN_COUNTS if is_town(v['code']) else MAP_COUNTS))
    return n


def run_times(stays, keyed=False):
    """One dict per map of these stays, all visits through its portals together: name, code, level, at, end (None while it goes on), seconds, deaths,
    over (the player has gone on to another map). keyed: as {code and seed: dict}, for the diary."""
    out = {}
    for v in stays:
        if not is_map(v['code']): continue
        r = out.setdefault((v['code'], v['seed']), dict(code=v['code'], level=v['level'], at=v['start'], seconds=0, deaths=0, over=False))
        r.update(end=v['end'], name=v['name'] or r.get('name') or spaced(v['code']), seconds=r['seconds'] + max(0, (v['end'] or time.time()) - v['start'] - v['away']), deaths=r['deaths'] + v['deaths'])
    rows = list(out.values())
    for r in rows[:-1]: r['over'] = True
    return {f'{code}:{seed}': r for (code, seed), r in out.items()} if keyed else rows


def session():
    """This session so far, or None when there is no log."""
    update()
    events = _state['events']
    if not events: return None
    first = 0
    for k, e in enumerate(events):
        if e[1] == 'open' and (not k or e[0] - events[k - 1][0] > PAUSE): first = k
    mine = events[first:]
    every, stays = visits(events), visits(mine)
    maps = {}
    for v in stays:
        if is_map(v['code']): maps.setdefault((v['code'], v['seed']), v)
    here = stays[-1] if stays else None
    before = [v for v in stays[:-1] if here and (v['code'], v['seed']) == (here['code'], here['seed']) and not is_town(v['code'])]  # left through a portal and came back
    runs = run_times(stays)
    done = [r['seconds'] for r in runs if (r['over'] or is_town(here['code'])) and r['seconds'] >= 120]  # shorter ones were only looked into
    usual = [v['level'] for v in {(v['code'], v['seed']): v for v in every if is_map(v['code']) and not is_boss(v['code'])}.values()][-5:]
    deaths, where, stay_iter = [], None, iter(stays)
    for e in mine:
        if e[1] == 'area': where = next(stay_iter, None)
        elif e[1] == 'death': deaths.append(dict(at=e[0], where=(where['name'] or spaced(where['code'])) if where else '', map=bool(where) and is_map(where['code'])))
    now = time.time()
    field = next((v for v in reversed(stays) if is_fight(v['code'])), None)  # the last area with monsters in it
    return dict(start=mine[0][0], last=events[-1][0], maps=len(maps), deaths=deaths, played=round(played(stays, 0, now)),
                here=dict(name=here['name'] or spaced(here['code']), level=here['level'], since=here['start'], code=here['code'], began=here['start'] - sum(v['end'] - v['start'] - v['away'] for v in before), deaths=here['deaths'] + sum(v['deaths'] for v in before), town=is_town(here['code']), map=is_map(here['code'])) if here else None,
                last_map=round(done[-1]) if done else None, usual=round(sum(done) / len(done)) if len(done) >= 3 else None,
                leveled=next((e[0] for e in reversed(mine) if e[1] == 'level'), None), area=max(usual) if usual else None, field=field['level'] if field else None, stamp=len(events), stays=every, mine=stays)


def forget():
    """For the tests: read the log again from the start."""
    with _lock: _state.update(at=None, rest=b'', events=[], of=None, patched=0)


def gem_cap(area):
    """The highest Uncut Skill Gem that drops there, or None when the area is not known."""
    return max((g for lv, g in GEM_DROPS if lv <= area), default=1) if area else None


def main(argv=None):
    core.utf8()
    t = time.perf_counter(); s = session()
    if not s: raise SystemExit(f"No game log{' at ' + core.log_file() if core.log_file() else ' in the settings'}. {core.CMD} setup looks for it.")
    act = acts.current(None, None, s['stays'])
    print(f"Session since {core.clock(s['start'])}, {s['played'] // 60} minutes played, {s['maps']} maps, {len(s['deaths'])} deaths. By the log this is {acts.act_name(act)}. " + (f"Last area level {s['field']}, gems up to {gem_cap(s['field'])} should drop." if s['field'] else ''))
    for v in s['mine']: print(f"  {core.clock(v['start'])} {v['name'] or spaced(v['code'])}, level {v['level']}" + (f", {v['deaths']} deaths" if v['deaths'] else ''))
    print(dict(collections.Counter(e[1] for e in _state['events'])), f'read in {time.perf_counter() - t:.2f} s')


if __name__ == '__main__': main()
