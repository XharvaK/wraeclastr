# Wraeclastr

A coach for Path of Exile 2 that sits next to you while you play.

You talk to an AI assistant you already use (Claude Code, Codex, Gemini CLI, Antigravity or another one that can run commands in a folder). Wraeclastr gives it your character, real numbers and
manners: it knows which act you are in, what you wear, what is broken and what would help most, and it answers in three lines instead of an essay. A page next to the game shows your next passive, what to do
now and how you stand against the act.

It works for any class and build, from the first area of Act 1 to the last map.

- **Your character, not a guide's.** It reads your import from Path of Building and measures every idea with Path of Building's own calculation: "+11% damage", "you lose 30 Spirit".
- **The campaign counts.** Which resistance the next act punishes, the +30 Spirit you walked past in Act 1, the weapon that has become too old, the empty socket.
- **In maps** it reads your waystones ("careful: it hits 40% harder with Lightning"), plans your tree and tells you what is worth picking up.
- **A loot filter** that follows your character: NeverSink's, with your bases, gems and flasks on top.
- **One click to a better item**, if you want that. See "What you should know" below.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way.

## Install in Windows

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer, if you do not have it.
2. Get this folder: `git clone` it, or download it as a ZIP and unpack it.
3. Double click `setup.bat` and answer its questions.

## Install in Linux

1. Python 3.11 or newer is usually there. On Debian, Ubuntu and Mint also: `sudo apt install python3-venv`
2. Path of Building runs with [rusty-path-of-building](https://github.com/meehl/rusty-path-of-building): from your distribution's packages, or `flatpak install flathub community.pathofbuilding.PathOfBuilding`. Open Path
   of Building for PoE 2 once, so that it fetches its files. With the packaged program and `xvfb` installed your character can come in by itself, with the Flatpak you import by hand.
   If Path of Building stops with "syntax error ... near '+'", your distribution's LuaJIT is too old for it: take the Flatpak, or build the program with `cargo install --locked --features vendored-lua --git https://github.com/meehl/rusty-path-of-building`.
3. Get this folder and run `./setup.sh` in it.

## What setup does

It takes five to ten minutes. It looks for the game, its log and Path of Building, shows what it found and lets you correct it. **It asks before every download** and says where it comes from and how big it is:

| Download | From | Size |
|---|---|---|
| Five Python packages, into a folder of their own | pypi.org | about 13 MB (Linux 18 MB) |
| Path of Building, if you do not have it (Windows) | its makers on GitHub | about 500 MB |
| NeverSink's loot filter | GitHub | about 2 MB |
| A copy of the PoE 2 wiki, optional | poe2wiki.net | about 20 MB, 15 minutes in the background |

Then you log in on the website of the game, in your own browser, pick your character from the list, and check how setup read your build. Path of Building works in the background for all of that: **you never see a window of it.** Run it again whenever you change your mind: `setup.bat`, or only a part, like `python setup.py display`. Another character comes in with `python setup.py character`, and `coach.py play "Name"` goes from one to the other. Each keeps its own notes, plan and imports.

## Play

Start the game, open this folder with your AI assistant, say hi. That is all. The coach opens the page by itself.

After a patch of the game the coach reads the official notes, tells you once what they mean for each of your characters, and brings its data up to date.

The page can be full screen on a second monitor, a small window that stays behind the game, or on your phone. With one monitor, set the game to windowed fullscreen, or use the phone.

## What you should know

- **It never plays for you.** No key presses, no clicks in the game, no reading of its memory, no changed game files. It reads the text log the game writes, which Grinding Gear Games allows when you know about it. Now you do.
- **Your login stays in Path of Building.** You log in on GGG's website, in your own browser, and Path of Building keeps what comes back. Nothing in this project opens the file where it does, and the address of the login goes into your browser and nowhere else.
- **Path of Building runs in the background, without a window.** It starts with the page and ends with it. Open your own whenever you like: the one in the background steps aside and comes back after.
- **The market hunt is outside GGG's rules for tools.** It searches with the trade site's own address, which GGG does not offer to tools. It is slow on purpose, runs only when you click or ask, and never buys or writes to anybody. It is off until you switch it on in setup, and whether you do is up to you.
- **What leaves your PC:** your AI assistant sees what the coach reads, so your character, your notes and your game's areas go to the company behind it, under your agreement with them. Path of Building talks to GGG's server for the import. If you switched the market
  hunt on, the trade site gets the searches. poe.ninja is asked for prices: when a loot filter is written for a trade league, for a hunt, and once a day in maps, together with the headlines of maxroll.gg. GitHub and the wiki get the downloads above. No request carries your name, account or character. Nothing is sent to the makers of this project, and there is no telemetry.
- **What stays:** everything about you is in `player/`, with a folder for each character, everything made on your PC in `data/`. Git ignores both. Delete the folder and all of it is gone, except the loot filter in the game's folder.
- The project ships no game art, no Path of Building files, no wiki text and no database. Setup makes them on your PC from your own copy.

## Tested, and not tested

| | State |
|---|---|
| The numbers, the page, waystones, filter, hunt, build profile | Tested by themselves with four made-up characters: a caster in Act 1, a minion build in Act 3, a bow in Act 5, a melee build in maps. In Windows and Ubuntu, with every change. The page is drawn at the size of a TV and of a phone and measured |
| The market hunt | Against a pretend market that judges a search like the real one, for casters, minions, bows and melee. And one real hunt on December 24, 2026: a body armour with Spirit for a made-up Witch, two finds with working links |
| Patch day | With made-up notes, updates and downloads, and with the real notes of 1.0.1 against a made-up character. Fetching a new Path of Building while the one in the background runs is tried on GitHub's Windows with the real 495 MB, in Linux only with a pretend one. **No version for a new patch has come out since**, so counting the characters again is tried with made-up numbers only |
| Setup | The same, from an empty folder to the finished notes. In Windows also with the real download of Path of Building |
| The way it works with one real player | A private forerunner coaches one Monk in Windows. This version shares its ideas and many of its parts, but **nobody has played with it yet** |
| The automatic import | On GitHub's computers, without a login: Path of Building starts without a window, says that it needs a login, prepares one up to the address for the browser, and closes again. In Windows and in Ubuntu, there with rusty-path-of-building 0.3.7 built with its own LuaJIT. **Nobody has logged in this way yet**, and a real import with this version has not happened. The forerunner imports in Windows every five minutes with the same timer |
| The Linux port with a real login, the folders under Steam and Proton, a window on a Linux desktop | **Not tested.** Written from documentation. Setup shows what it found and lets you correct it |
| The phone | Tested with a browser that pretends to be a phone, not with a real one |
| Other classes than the four, and rare mechanics | The numbers are Path of Building's, so they should hold. If an advice sounds wrong, it may be: ask the coach for the number behind it |

**If you are the first one in Linux**, these five things are worth a look, in this order: does setup find the game's log (it changes while you play), does the login in your browser work (`coach.py login`), does the import come by itself after that,
does an import by hand reach the page, and does the page open where you want it. `player/auto/display.log` and `player/auto/timer.log` say what happened. Neither holds your login.

## Commands

You rarely need them, the coach does. `py -3 coach.py` (Windows) or `python3 coach.py` (Linux) lists all of them. The most useful ones for you:

```
coach.py card now           what to do next, in ten lines
coach.py display --link     the address of the page, for the phone as a picture to scan
coach.py characters         who is there, and who is coached now
coach.py play "Name"        coach another one
coach.py numbers            Life, resistances and the biggest hits you survive
coach.py tree               which passives near your tree help most
coach.py filter             the loot filter for this character
coach.py share              a build code for a friend
coach.py login              log in for the imports again, it lasts for weeks
coach.py patch              after a patch of the game: where it stands
coach.py update             after an update of Path of Building
```

`HOWTO.md` explains the tools, `docs/DESIGN.md` how it is built, `AGENTS.md` how the coach behaves. Change them as you like.

## Thanks

- [Path of Building Community](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) (MIT). Every number here is theirs.
- [NeverSink's filter for PoE 2](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) (MIT), the base of the loot filter.
- [rusty-path-of-building](https://github.com/meehl/rusty-path-of-building) (MIT) by meehl, Path of Building in Linux.
- [The PoE 2 wiki](https://www.poe2wiki.net) and everybody who writes it. Its text is under CC BY-NC-SA 3.0.
- [poe.ninja](https://poe.ninja) for prices.

Path of Exile 2, its names and its art belong to Grinding Gear Games.

The code of this project is under the MIT licence, see `LICENSE`.
