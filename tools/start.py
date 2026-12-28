"""The start of every chat, for any coach on any service. One command, plain text out.

  coach.py start          game running: open the page if it is not open yet and wait for a fresh import. Then what is known about the player,
                          what changed, and the card for "what now?"
  coach.py start --open   the same, also when the game is not up yet (the player says it is starting)
  coach.py start --all    with all of NOW.md and the farming news as well, for an assistant that likes to read

Without the game it leaves the page alone, so a chat about the project itself opens nothing. It is safe to run twice.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'display')]
import core  # noqa: E402

PATIENCE = 75  # seconds: Path of Building needs about 10 to start, and the first login renewal of a day can fail once
OPEN = 'py -3 -c "import os; os.startfile(\'setup.bat\')"'  # the same in every shell. Git Bash makes a path out of cmd /c
WELCOME = f'''SETUP HAS NOT RUN HERE YET, so there is no character to coach.

What you do now, as the coach:
1. Say hello in one or two lines: this is a coach for Path of Exile 2, and it needs a few minutes to get to know the player and the PC.
2. Setup asks the player, so it needs a window of its own, and you do not answer for them. Offer to open it:   {OPEN if core.WINDOWS else './setup.sh in a terminal'}
   You cannot? Then they double click setup.bat in this folder, or run {core.CMD.rsplit(' ', 1)[0]} setup.py in a terminal (./setup.sh in Linux).
3. While it runs, stay around for questions. It asks before every download. The login happens on the website of the game in their browser, and nobody here sees it.
4. When the player says it is done, run  {core.CMD} start  again.
5. Did this chat start in another folder? Then ask them to open this one with you and say hi there, so that you read its rules by yourself from now on.'''


def wait_for_sync(sync):
    """Ask until Path of Building delivers. False when it needs the player, when imports go by hand, or when time is up."""
    end = time.time() + PATIENCE
    while time.time() < end:
        if sync.import_now(): return True
        if sync.status()['state'] in ('login', 'signing') or not sync.automatic(): return False
        time.sleep(2)
    return False


def notes_of(path, most=60):
    """HANDOFF.md, so that nobody has to open a file first. A long one only by its name."""
    try:
        with open(path, encoding='utf-8-sig') as f: text = f.read().strip()
    except OSError: return ''
    rows = text.split('\n')
    return text if len(rows) <= most else '\n'.join(rows[:most]) + f'\n(... {len(rows) - most} more lines in {core.shown(path)}, read them too)'


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py start', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--open', action='store_true'); ap.add_argument('--all', action='store_true')
    ap.add_argument('--plays', choices=('gamepad', 'keyboard'), help='what the player holds in their hands, once they said so'); a = ap.parse_args(argv)
    try: ready = core.ready()
    except core.Broken as e: raise SystemExit(f'{e}\nFix that line, or run setup again.')
    if a.plays:
        s = core.settings(); core.save_settings({**s, 'you': {**s['you'], 'input': a.plays}})
        return print(f"Noted: {'a gamepad' if a.plays == 'gamepad' else 'mouse and keyboard'}. Word every step for that. The page does it too.")
    import roster
    if not ready: return print(core.not_ready() if roster.everybody() else WELCOME)
    import farm, now, patch, pc, self_update, server, sync, update
    if up_note := self_update.at_start(pc.game_open()): print(up_note)
    old = update.stale()
    if old:
        print(f"Path of Building or the character changed, so I make again: {', '.join(old)}.")
        update.run(say=lambda *_: None)
    runs, s = pc.game_open(), core.settings()
    if runs or a.open:
        up = server.running_port(); port = up or server.start_in_background()
        page = 'was open already' if up else f"started at {server.address(port)}" if port else f'did NOT start, see {server.LOG}'
        if s['display']['mode'] in ('phone', 'none') and port: page += f" (setup chose {s['display']['mode']}, so no window opened)"
        fresh = wait_for_sync(sync)
        print(f"GAME: {'running' if runs else 'not up yet'}. PAGE: {page}. IMPORT: {'fresh' if fresh else 'by hand, see the note below' if not sync.automatic() else 'FAILED, see the note below'}.")
    else: print(f'GAME: not running, so the page was left alone. Is {core.name()} about to play? Run this again with --open.')
    print(f"PLAYER: {core.name()}, plays with {dict(gamepad='a gamepad', keyboard='mouse and keyboard').get(s['you']['input'], 'nobody asked yet what: a gamepad, or mouse and keyboard?')}. Times are {core.zone_name() or 'the time of this PC'}: it is {core.clock(time.time())}. Market hunt: {'on' if core.market_on() else 'switched off by the player, never offer one'}.")
    others = [n for n in roster.everybody() if n != core.character()]
    print(f"CHARACTER: {core.character()}. Folder: {core.shown(core.hero())}/ with HANDOFF.md, plan.json, hunt.json, build.toml and NOW.md." + (f" Also there: {', '.join(others)}. {core.CMD} play \"Name\"  switches, only when the player says so." if others else ''))
    try: news = patch.at_start(runs)
    except (Exception, SystemExit) as e: news = f'The look for a new patch failed: {type(e).__name__}: {e}'
    if news: print('\n' + news)
    try:
        with open(core.LEARNED, encoding='utf-8-sig') as f: print('\n' + f.read())
    except OSError: pass
    now.main(['--show', 'all'] if a.all else ['--card'])
    notes = notes_of(core.HANDOFF)
    if notes: print('\n' + notes)
    if not a.all: return print(f'''
WHAT YOU DO NOW, as the coach:
1. {'The notes above say what was decided. ' if notes else ''}Correct what the page shows when it is old:  {core.CMD} plan  prints it, {core.CMD} plan --help says how to change it.
2. Start your watcher, when the notes for you say it is not running.
3. Say hi in two or three lines: what is new, and the verdict of the card. Nothing else, no list.
Before every answer about the character:  {core.CMD} card now, or the card of what was asked. It has the numbers, so never work one out yourself.
Not printed, to keep this short: {core.CMD} now --show all  (everything about the character)''' + (f', {core.CMD} farm --look  (what sells today)' if (runs or a.open) and now.build()['act'] >= core.ENDGAME else '') + '.')
    if (runs or a.open) and now.build()['act'] >= core.ENDGAME:  # prices and farming news say nothing to somebody in the campaign
        try: print('\n' + farm.look())
        except Exception as e: print(f'The daily look failed: {type(e).__name__}: {e}')


if __name__ == '__main__': main()
