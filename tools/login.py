"""The login for the imports. The player signs in on the website of the game, in their own browser. Path of Building asks for it in the background
and keeps the login itself, no script here ever sees it.

  coach.py login          log in, or say that it is not needed
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'display')]
import core, pc, sync  # noqa: E402

WHAT = 'Your browser opens the website of the game. Log in there and allow Path of Building to see your characters. Path of Building keeps that login, nobody here sees it.'


def characters(say, may):
    """Fetch the list of characters, with a login first when there is none. may() asks the player before the browser opens. '' when it worked."""
    why = sync.characters()
    if why != 'login' and 'could not renew the login' not in why: return why
    say(WHAT)
    if not may(): return 'you did not want to log in now'
    say('Waiting for you to log in, up to five minutes...')
    return sync.sign_in(pc.open_link) or sync.characters()


def main(argv=None):
    import hidden
    core.utf8()
    if argv or sys.argv[1:]: return print(__doc__.strip())
    if not core.pob_folder(): raise SystemExit(core.not_ready())
    with hidden.borrowed() as start: why = start() or characters(print, lambda: True)
    if why: raise SystemExit(f'That did not work: {why}. By hand: {sync.BY_HAND}')
    print('The login works.')


if __name__ == '__main__': main()
