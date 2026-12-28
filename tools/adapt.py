#!/usr/bin/env python3
"""What keeps this player alive, and how much safety still counts, learned from the deaths in the game's own log. No questions, nothing typed in.

  coach.py adapt              what it has learned, and why
  coach.py adapt --history    measure the saved imports too, once, so that it knows what was before (a few seconds for each)

Every change of the character is kept with its survival (engine.lua). The log says how long was fought with it and how often it died. It never says what
killed somebody. Deaths the player put down to the ground (coach.py diary) do not count, no gear helps there. Two things are learned:

safety   how much 1% survival counts against 1% damage. Who dies less often than usual has enough of it for now, and every death raises it again.
room     how many percent of survival a find may cost when it brings damage: a third of the way back to where the player died much more often.
         It is counted from the best of this time, so many small losses do not add up.

Only fights near the highest area level count, and none in the arena of a boss: seven tries at one boss in ten minutes say nothing about the maps.
Without enough deaths both stay as they were before anything was learned: 1 and 0. "adapt = false" under [fight] in build.toml switches it off,
and damage_weight there still counts on top.
"""
import argparse, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import core, diary, gamelog  # noqa: E402

STATES, FILE = core.Mine('auto', 'toughness.json'), core.Mine('auto', 'adapt.json')
NOTHING = dict(safety=1, room=0, why='')
MOVED = .02            # a smaller change of the character is not a new state
PAST = 20              # hours of fighting that count: what was long ago was another character in easier maps
NEAR_TOP = 4           # area levels below the highest one of that time. Few deaths in easy areas say nothing
SAME = .1              # states that near in toughness are one time
LEAST, MOST = .25, 2   # for safety
WIDEST = 20            # percent, for room
STANCES = ('auto', 'damage', 'safety')
SAID = dict(damage=dict(safety=2 / 3, room=5), safety=dict(safety=1.5, room=0))  # what the word of the player means at least. A guess: one and a half times as much
_kept = {}


def now():
    """dict(safety, room, why), as it was learned last. The word of the player goes over it."""
    fight = core.profile()['fight']; r = learned() if fight['adapt'] else NOTHING; said = SAID.get(fight['stance'])
    if not said: return r
    if fight['stance'] == 'damage': return dict(safety=min(said['safety'], r['safety']), room=max(said['room'], r['room']), why='the player asked for damage')
    return dict(safety=max(said['safety'], r['safety']), room=0, why='the player asked for safety')


def learned():
    path = os.fspath(FILE)
    try: at = os.stat(path).st_mtime_ns
    except OSError: return NOTHING
    if _kept.get('at') != (path, at): _kept.update(at=(path, at), is_={**NOTHING, **core.read_json(FILE, {})})
    return _kept['is_']


def note(stats, at):
    """A state of the character that was just counted. True when it is a new one."""
    if not stats.get('survival'): return False
    new, old = dict(at=at, survival=round(stats['survival'])), core.read_json(STATES, [])
    before = max((s for s in old if s['at'] <= at), key=lambda s: s['at'], default=None)
    if before and abs(new['survival'] / before['survival'] - 1) < MOVED: return False
    core.write_json(STATES, sorted([s for s in old if s['at'] != at] + [new], key=lambda s: s['at'])[-200:]); return True


def times(states, stays):
    """The states with the hours fought and the deaths in each, only from areas near the highest one. What the log does not reach any more stays as it was counted."""
    fights = [v for v in stays if gamelog.is_fight(v['code']) and not gamelog.is_boss(v['code'])]
    recent, left = [], PAST * 3600
    for v in reversed(fights):
        left -= gamelog.played([v], v['start'], v['end'] or time.time()); recent.append(v['level'])
        if left < 0: break
    top, begins, out = max(recent, default=0), stays[0]['start'] if stays else math.inf, []
    for n, s in enumerate(states):
        end = states[n + 1]['at'] if n + 1 < len(states) else math.inf
        mine = [v for v in fights if s['at'] <= v['start'] < end and v['level'] >= top - NEAR_TOP]
        if end > begins or 'hours' not in s:
            hours = round(sum(gamelog.played([v], v['start'], v['end'] or time.time()) for v in mine) / 3600, 3)
            if s['at'] >= begins or hours >= s.get('hours', 0): s = dict(s, hours=hours, deaths=sum(max(v['deaths'] - diary.by_ground(v['start'], v['end'] or time.time()), 0) for v in mine))
        out.append(s)
    return out


def learn(rows):
    """From states with hours and deaths, the oldest first: what now() says. The same rows, the same answer."""
    left, mine = PAST, []
    for r in reversed(rows):
        if left <= 0: break
        left -= r['hours']; mine.insert(0, r)
    rows = [r for r in mine if r['hours'] or r['deaths']] or mine[-1:]
    if not rows: return NOTHING
    died, hours = sum(r['deaths'] for r in rows), sum(r['hours'] for r in rows)
    tough, this = lambda r: r['survival'], []
    for r in reversed(rows):
        if abs(tough(r) / tough(rows[-1]) - 1) > SAME: break
        this.insert(0, r)
    d, h = sum(r['deaths'] for r in this), sum(r['hours'] for r in this)
    usual = (died + 1) / (hours + 1)  # one death in one hour is where everybody starts
    safety = min(max((d + 1) / (h + 1 / usual) / usual, LEAST), MOST)  # with one usual death added, so that few hours say little
    if this == rows or (safety < 1 and h < 1) or (safety > 1 and d < 2): safety = 1  # nothing to compare with, too short, or one death alone
    best, room = max(map(tough, this)), 0
    worse = [r for r in rows if tough(r) < best * (1 - SAME)]; wd, wh = sum(r['deaths'] for r in worse), sum(r['hours'] for r in worse)
    if safety < 1 and wh >= 1 and wd >= 3:
        there = math.exp(sum(r['hours'] * math.log(tough(r)) for r in worse) / wh)
        room = min(max(100 * (1 - best ** (2 / 3) * there ** (1 / 3) / tough(rows[-1])), 0), WIDEST) * min(3 * (1 - safety), 1)  # all of it once a third of the deaths are gone, so that one more death takes a bit and not everything
    why = ''
    if safety <= .8 or safety >= 1.25:
        od, oh = died - d, hours - h
        why = f"{d} deaths in {h:.1f} hours of fighting with this gear, {od} in {oh:.1f} hours before it. So {'damage' if safety < 1 else 'safety'} counts more now: 1% survival is worth {safety:.2g}% damage"
        if room: why += f', and a find may cost up to {room:.0f}% of it'
    return dict(safety=round(safety, 2), room=round(room, 1), why=why)


def refresh():
    """Learn again from the log as it is now. Never in the way: without a log nothing changes."""
    states = core.read_json(STATES, [])
    if not states: return now()
    gamelog.update(); stays = gamelog.visits(gamelog._state['events']); rows = times(states, stays)
    if rows != states: core.write_json(STATES, rows)
    new = learn(rows)
    if new != core.read_json(FILE, None): core.write_json(FILE, new)
    return now()


def history(say=print):
    """The saved imports, measured once. Only as far back as the log reaches."""
    import character, engine, imports
    from concurrent.futures import ThreadPoolExecutor
    gamelog.update(); stays = gamelog.visits(gamelog._state['events'])
    if not stays: return say("The game's log is not there, so there are no deaths to learn from.")
    todo, last = [], None
    for p in [*imports.snapshots(), imports.newest()]:
        if not p: continue
        c = character.load(p); looks = str([sorted(str((i.get('id'), [x.get('typeLine') for x in i.get('socketedItems') or []])) for i in c['equipment'] if i.get('inventoryId') != 'Flask'), sorted(map(str, character.allocated(c)))])
        if looks != last and os.path.getmtime(p) >= stays[0]['start']: todo.append(p)
        last = looks
    say(f'{len(todo)} states of the character, about {len(todo) * 3} seconds.')
    def one(p):
        try: return os.path.getmtime(p), engine.run(p, core.ENDGAME, skills=[])['stats']
        except engine.Trouble: return None
    with ThreadPoolExecutor(2) as pool:  # in the order of time, and written as it goes: what was measured stays when this is stopped
        for x in pool.map(one, todo):
            if x: note(x[1], x[0])


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py adapt', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--history', action='store_true'); a = ap.parse_args(argv)
    if a.history: history()
    r = refresh()
    for s in core.read_json(STATES, [])[-12:]:
        if s.get('hours') or s.get('deaths'): print(f"  since {core.when(s['at'])}: survival {s['survival']}, {s['hours']:.1f} hours of fighting, {s['deaths']} deaths")
    print(r['why'] or 'Nothing learned yet that would change how gear is weighed. It takes some hours of fighting and some deaths.')


if __name__ == '__main__': main()
