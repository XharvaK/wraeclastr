#!/usr/bin/env python3
"""Wraeclastr: a coach for Path of Exile 2 that sits next to you while you play.

  coach.py setup              first run, and every change of mind later

  for the coach
  coach.py start              the start of a chat: opens the page when the game runs, then how the character stands
  coach.py card ...           one question, one answer with its numbers and its catch: now, passive "Name", support "Skill", item boots "line" "line", craft "Gold Ring"
  coach.py plan ...           what the page shows and what was decided: say, focus, next, goal, done, mute, reject
  coach.py now                fetch the character, then what changed, what is broken, what helps most
  coach.py now --watch        wait in the background and end when something is worth a message
  coach.py hunt boots         a market hunt: what the worn piece does and what other lines would do. --ask then searches, "look" measures, "show" puts it on the page
  coach.py spend --max "5 divine"                      where the next Divine goes: runes, anoint and gem levels, best for the price first
  coach.py diary              the maps: how long, how many deaths, what the loot was worth. --died swarm notes what killed them
  coach.py waystone "..."     can this build run that map?
  coach.py db ...             passives, gems, supports, bases and ways through the tree, 1.0 and later
  coach.py wiki "..."         the offline wiki copy
  coach.py tree               the passives that would help most, measured
  coach.py adapt              what keeps this player alive and how much safety still counts, learned from their deaths
  coach.py worth              what one point of every stat is worth for this build
  coach.py numbers            Life, resistances, damage and the biggest hits, from Path of Building's engine

  now and then
  coach.py characters         who is there, and who is played. Each character has a folder of its own
  coach.py play "Name"        coach another one from now on
  coach.py display            the page. --link shows the address, --stop closes it
  coach.py filter             the loot filter for this character
  coach.py resale             what gear sells for the way it drops, for the filter's least price
  coach.py share              a build code to paste into Path of Building or send to a friend
  coach.py sync               one import now
  coach.py login              log in for the imports, on the website of the game in the player's browser
  coach.py profile            draft the build profile again from the last import (after a respec)
  coach.py patch              patch day: what the official notes mean for every character, everything brought up to date, one brief
  coach.py update             after an update of Path of Building
  coach.py upgrade            update Wraeclastr itself and its Python packages (--check, --code, --deps, --auto on/off)
  coach.py bag                a key that shows what the bag is worth: --key Home, --pictures
  coach.py verdict items.txt  is it better than what is worn, and what does it sell for? --copy on shows it on the page when one is copied in the game
  coach.py sell items.txt     what items would sell for, from the text the game copies
  coach.py shop               what is for sale, since when, and whether similar ones got cheaper: add, ask, sold, out, check
  coach.py craft              which crafts pay today: fixed odds, prices of the day, and a count of what was rolled
  coach.py night              the goodnight card: maps, deaths, loot and the first thing for tomorrow
  coach.py trends             what to sell, keep and buy, from the log of every day's prices
  coach.py prices, farm, log  what orbs are worth, what is worth picking up, what the game's log says

Every command knows --help. It starts the tool with the Python that setup prepared, so nothing has to be activated first.
"""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = {'start': 'start', 'card': 'card', 'plan': 'plan', 'now': 'now', 'hunt': 'scout', 'spend': 'spend', 'diary': 'diary', 'verdict': 'verdict', 'shop': 'shop', 'craft': 'craft', 'night': 'night', 'waystone': 'waystone', 'db': 'reference', 'wiki': 'wiki', 'tree': 'tree_scan', 'worth': 'worth', 'adapt': 'adapt', 'numbers': 'engine', 'filter': 'loot_filter', 'resale': 'resale', 'share': 'share',
         'sync': 'imports', 'login': 'login', 'profile': 'draft', 'update': 'update', 'upgrade': 'self_update', 'patch': 'patch', 'art': 'tree_art', 'prices': 'prices', 'trends': 'trends', 'sell': 'appraise', 'bag': 'bag', 'farm': 'farm', 'log': 'gamelog', 'characters': 'roster', 'play': 'roster', 'display': '../display/server', 'overlay': '../display/overlay', 'setup': '../setup'}


def python():
    """The Python of setup's own folder when it is there, otherwise the one that runs this."""
    p = os.path.join(ROOT, '.venv', *(('Scripts', 'python.exe') if os.name == 'nt' else ('bin', 'python')))
    return p if os.path.exists(p) else sys.executable


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help', 'help'): print(__doc__.strip()); return 0
    what = sys.argv[1]
    if what not in TOOLS: print(f"There is no command '{what}'. The commands: {', '.join(TOOLS)}"); return 2
    if sys.version_info < (3, 11): print(f'Wraeclastr needs Python 3.11 or newer, this is {sys.version.split()[0]}.'); return 2
    more = ['--list', *sys.argv[2:]] if what == 'characters' else sys.argv[2:]  # that one only shows, "play" is the one that switches
    script = os.path.normpath(os.path.join(ROOT, 'tools', TOOLS[what] + '.py'))
    exe = sys.executable if what == 'setup' else python()
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    if os.name != 'nt': os.execve(exe, [exe, script, *more], env)  # one process, so whoever stops a watcher really stops it
    try: return subprocess.call([exe, script, *more], env=env)
    except KeyboardInterrupt: return 130


if __name__ == '__main__': sys.exit(main())
