"""Once per patch, after Path of Building was updated: the reference database, the tables and the pictures are made again from it.

  coach.py update           what is out of date
  coach.py update --all     everything, even when nothing changed
  coach.py update --wiki    the wiki copy too: only the pages that changed since the last time (asks nothing, about 3 seconds per 50 pages)
"""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'db')]
import build, core, tables, tree_art  # noqa: E402


def stale():
    """What does not fit the Path of Building that is installed now, in words."""
    if not os.path.exists(core.pob_file('Launch.lua')): return []
    return [what for what, good in (('database', build.current()), ('tables', core.read_json(core.TABLES, {}).get('pob') == core.pob_version()), ('pictures', tree_art.current())) if not good]


def run(everything=False, say=core.say):
    old = ['database', 'tables', 'pictures'] if everything else stale()
    if 'database' in old: build.build(say)
    if 'tables' in old: tables.make(say)
    if 'pictures' in old: tree_art.make(say)
    if not old: say('Database, tables and pictures fit your Path of Building.')
    return old


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py update', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--all', action='store_true'); ap.add_argument('--wiki', action='store_true'); a = ap.parse_args(argv)
    run(a.all); core.say(f'Path of Building {core.pob_version()}, tree of patch {core.tree_version().replace("_", ".")}.')
    if a.wiki:
        import wiki
        wiki.update()


if __name__ == '__main__': main()
