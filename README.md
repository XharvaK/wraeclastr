# Wraeclastr

**A coach for Path of Exile 2 that sits next to you while you play.**

<img src="docs/page.svg" alt="The page next to the game: your next passive on the tree, what to do now, and your defences" width="100%">
<sub>Drawn by hand with made-up names. Your page shows the signs of the game, made on your PC from your own copy.</sub>

You talk to an AI assistant you already use. Wraeclastr shows it your character, measures every idea with Path of Building, and puts your next step on a page next to the game.
Any class, any build, from the first area of Act 1 to the last map.

## Start

Before you start, you need two things:

- **Path of Exile 2 on a PC**, Windows or Linux.
- **An AI assistant that works in a folder on your PC and may run commands there**: Claude Code, Codex, Gemini CLI, Antigravity or a similar one. The chat on a website or on a phone cannot do that.

### The short way: let your assistant do it

Give it the link to this page and write:

> Set this up for me. The README has a part for you.

It fetches the files and opens the setup. You answer a handful of questions, log in on the website of the game, and say hi in the new folder. That is all.

### By hand

1. **Download it.** The green **Code** button up there, then **Download ZIP**. Unpack it where you like.
2. **Double click `setup.bat`.** A handful of questions, about five minutes. When Path of Building or Python are missing, it says so and helps you get them. In Linux run `./setup.sh`, and [read this first](docs/LINUX.md).
3. **Play.** Start the game, open the folder with your assistant and say hi.

<details>
<summary><b>For the assistant that got this link</b></summary>

Somebody wants to play with this coach. You bring them to their first card. Do these in order, and say in a line what you are doing.

1. **Can you run commands on their PC?** When you are a chat on a website or a phone, you cannot. Say so, name Claude Code, Codex, Gemini CLI or Antigravity, and tell them to give the same link to that one. Stop here.
2. **Ask where it may go**, and offer a folder like `Documents/wraeclastr`. Then `git clone` this repository there, with the link they gave you. Without git, download and unpack the ZIP of the branch `main`. Is it there already? Use that one, and leave its folder `player/` alone.
3. **Read `AGENTS.md`** in the folder. From here on it says how you behave.
4. **Run `py -3 coach.py start`** in the folder (Linux: `python3 coach.py start`). It says what comes next and changes nothing. No Python? `setup.bat` helps them get it.
5. **Setup is theirs to answer.** Open it for them in a window of its own when you can (Windows: `py -3 -c "import os; os.startfile('setup.bat')"`, Linux: `./setup.sh` in a terminal), otherwise tell them to double click it. It asks before every download. Never answer for them, and never ask for a password: they log in on the website of the game, in their browser.
6. **It is done?** Tell them to open the new folder in you and say hi there. In a chat that started somewhere else, most assistants do not read the rules of this folder by themselves.

</details>

From then on there are two things: **the chat**, where you ask, and **the page**, which you glance at. It opens by itself and follows your game.
You need to know nothing about Path of Building, and setup asks before every download.

## What it sounds like

> **You:** should I wear these? *(a picture of the boots)*
>
> **Coach:** **Wear them.** 10% faster, and Cold goes from 12% to 38%, which is what the next act punishes. You lose 20 Life, that is fine for now. Put your old rune in before you go.

> **You:** next?
>
> **Coach:** **Quiet Thunder, three points up and to the right from Open Palm.** 14% more damage. It is on your page already.

Short, with the number that decided it, and never more than you can read between two fights.

## What it does for you

- **Knows your character.** It comes in by itself after a level, a death and in town. No typing, no links.
- **Thinks in acts.** Which resistance the next act punishes, the +30 Spirit you walked past, the weapon that has become too old.
- **Measures instead of guessing.** Passives, supports and items are tried on *your* character with Path of Building's own calculation. What it cannot tell, the coach says.
- **Reads your waystones** and says run it, careful, or change it.
- **Writes a loot filter** that follows your character, on top of NeverSink's.
- **Remembers** what you like and what you turned down.

## Good to know

- **It never plays for you.** No key presses, no reading of the game's memory, no changed game files.
- **Your login stays yours.** You log in on the website of the game, in your own browser. Nobody here sees it.
- **Your notes stay on your PC**, in the folder `player/`. Your assistant reads them, so what it reads goes to the company behind it. There is no telemetry.
- **The market hunt is off** until you switch it on. It uses the trade site in a way GGG has not opened to tools, so that is your choice. It only looks when you ask, and never buys anything.
- **It is young.** [What was tried for real, and what was not](docs/TESTED.md).

The whole story, with everything that leaves your PC: [docs/SAFETY.md](docs/SAFETY.md).

## Questions

**I have only one screen.** Then the page is a small window behind the game. Set the game to *Windowed Fullscreen* and look at it with Alt+Tab, or put it on your phone: `py -3 coach.py setup display`. (In Linux every command here starts with `python3`.)

**What does it cost?** Nothing. Your AI assistant has its own price. It is built so that a small, cheap model can do the job too.

**A second character?** `py -3 coach.py setup character`, then `py -3 coach.py play "Name"` switches. Or just tell your coach. Each one keeps its own notes.

**There was a patch.** Say hi as always. The coach reads the official notes, tells you once what they mean for your characters, and brings its data up to date.

**Something is wrong.** Tell your coach, it can look. Or see [the list of hiccups](HOWTO.md#10-when-something-is-wrong).

**I want to know more.** `py -3 coach.py` lists every command. [HOWTO.md](HOWTO.md) explains the tools, [docs/DESIGN.md](docs/DESIGN.md) how it is built, [AGENTS.md](AGENTS.md) how the coach behaves, on one page. Change them as you like.

## Thanks

- [Path of Building Community](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) (MIT). Every number here is theirs.
- [NeverSink's filter for PoE 2](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) (MIT), the base of the loot filter.
- [rusty-path-of-building](https://github.com/meehl/rusty-path-of-building) (MIT) by meehl, Path of Building in Linux.
- [The PoE 2 wiki](https://www.poe2wiki.net) and everybody who writes it. Its text is under CC BY-NC-SA 3.0.
- [DivView](https://divview.web.app) for the hourly prices of the orbs, [poe.ninja](https://poe.ninja) for all the other prices, [maxroll.gg](https://maxroll.gg) for the headlines of the day.

Path of Exile 2, its names and its art belong to Grinding Gear Games.

The code of this project is under the MIT licence, see `LICENSE`.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way.
