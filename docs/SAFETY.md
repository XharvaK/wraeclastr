# What it does with your PC, your login and your data

- **It never plays for you.** No key presses, no clicks in the game, no reading of its memory, no changed game files. It reads the text log the game writes, which Grinding Gear Games allows when you know about it. Now you do.
- **The overlay is a program next to the game, not in it.** `coach.py overlay`, a prototype that only runs when you start it, draws see-through windows on top. It looks at the screen once for each press by hand, as GGG's rules for tools ask, reads the words with Windows' own text recognition, and that picture stays on your PC. After such a look, until the list is closed, it also asks Windows which keys and gamepad buttons are down, only to notice the closing. It writes none of that down and sends it nowhere. With a piece of gear open it reads that one, and with the market hunt on its lines go to the trade site as a search, like those of an item you copy.
- **Your login stays in Path of Building.** You log in on GGG's website, in your own browser, and Path of Building keeps what comes back. Nothing in this project opens the file where it does, and the address of the login goes into your browser and nowhere else.
- **Path of Building runs in the background, without a window.** It starts with the page and ends with it. Open your own whenever you like: the one in the background steps aside and comes back after.
- **The market hunt is outside GGG's rules for tools.** It searches with the trade site's own address, which GGG does not offer to tools. It is slow on purpose, runs only when you click or ask, looks every ten minutes for half an hour whether what it found is still for sale, and never buys or writes to anybody. It is off until you switch it on in setup, and whether you do is up to you.
- **What leaves your PC:** your AI assistant sees what the coach reads, so your character, your notes and your game's areas go to the company behind it, under your agreement with them. Path of Building talks to GGG's server for the import. If you switched the market
  hunt on, the trade site gets the searches, those for the price of an item or a craft you ask about too. poe.ninja is asked for prices: when a loot filter is written for a trade league, for a hunt, once a day in maps, together with the headlines of maxroll.gg, and once an hour in maps while the page is open: about 20 small questions with nothing about you in them. The prices stay in `player/prices`, for the signals. The orbs at the top of the page come from DivView, a website by the maker of this project, kept at Google's Firebase: in maps, while the page is open, about once an hour, and the only thing in the question is the name of the league. GitHub and the wiki get the downloads below. **On patch day** the coach runs one update: a new Path of Building when you said yes to that, and the pages of the wiki that changed. With the market hunt on it also makes one search there and checks your loot filter names against the market's base list. **Opt-in auto-updater** (`coach.py upgrade`): when `[update] auto = "yes"` is set in `player/settings.toml`, Wraeclastr checks GitHub for updates to itself (via `git` or release archive) and refreshes Python packages in `.venv` from `pypi.org`; it never touches `player/` or `data/` and skips updates while the game is running. No request carries your name, account or character. Nothing about you is sent to the makers of this project, and there is no telemetry.
- **What stays:** everything about you is in `player/`, with a folder for each character, everything made on your PC in `data/`. Git ignores both. Delete the folder and all of it is gone, except the loot filter in the game's folder.
- The project ships no game art, no Path of Building files, no wiki text and no database. Setup makes them on your PC from your own copy.

## What setup downloads

It asks before each of them.

| Download | From | Size |
|---|---|---|
| Five Python packages, into a folder of their own | pypi.org | about 13 MB (Linux 18 MB) |
| Path of Building, if you do not have it (Windows) | its makers on GitHub | about 500 MB |
| NeverSink's loot filter, if you want one | GitHub | about 2 MB |
| A copy of the PoE 2 wiki, optional | poe2wiki.net | about 20 MB, 15 minutes in the background |
