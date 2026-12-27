# Wraeclastr: design

An AI coach that sits next to you while you play Path of Exile 2. It reads your character through Path of Building, follows
the game's own log, shows what matters on a page next to the game, and gives any AI assistant the numbers and the manners to coach you.

It started as one player's private system for one Monk. This version holds nothing about a player, a class, a build or a PC.
Everything of that kind is in two small files that setup writes and you can read.

## The rules it is built on

1. **It never acts in the game.** No key presses, no changed game files, no reading of the game's memory. It reads the log, which
   Grinding Gear Games allows when the player knows about it, and it writes a loot filter when you ask for one.
2. **It never sees your login.** You log in on the website of the game, in your own browser, and Path of Building keeps the login. No script
   opens the file where it does, and the address of the login goes into that browser and nowhere else.
3. **Path of Building is a service in the background.** Nothing here opens a window of it, not even setup. One file starts it
   (`display/hidden.py`), one runs at a time for a folder, and it ends with whoever started it. A window in front of a game costs a life.
4. **It ships nothing that belongs to others.** No game art, no Path of Building files, no wiki text, no database. Setup makes them
   on your PC, from your own copy.
5. **Numbers come from Path of Building's engine**, not from a table somebody typed for one build.
6. **The campaign counts as much as the endgame.** Every tool asks "which act?" first.
7. **1.0 and later, never Early Access.** The old data is wrong in too many places, also when it would fill a gap after a patch.

8. **The engine decides, the model talks.** The rules for the coach are one page (`AGENTS.md`), the long version is for looking things up (`docs/COACHING.md`). Any assistant has to coach well, also a small and quick one. Whenever a coach has to add up, compare,
   remember a trap or judge whether two things go together, a piece of Wraeclastr is missing, and that piece is what gets built. What a tool prints says the
   verdict, the numbers behind it, the catch, and what it took for granted.

## Folders

| Folder | What | In git |
|---|---|---|
| `coach.py` | The one command: `coach.py now`, `coach.py hunt`, ... It starts the right tool with the right Python | yes |
| `setup.py`, `setup.bat`, `setup.sh` | First run and every later change of mind | yes |
| `page.bat`, `page.sh` | Open the page by hand | yes |
| `tools/` | The tools. `core.py` holds paths, settings, the build profile and the time | yes |
| `display/` | The page next to the game, its server, and the timer for Path of Building | yes |
| `db/` | The builder of the reference database, and the farming tips by level | yes |
| `templates/` | Empty `HANDOFF.md` and `LEARNED.md` | yes |
| `tests/` | Made-up characters and the tests | yes |
| `player/` | **Yours**: settings, what the coach learned about you, and one folder for each character | no |
| `data/` | **Made on your PC**: database, pictures, tables, prices, wiki copy, Path of Building when setup fetched it | no |

`git pull` never touches the last two, and nothing in them can end up in a commit.

## The two files about you

`player/settings.toml`: you and your PC. Your name, the AI coach, time zone, gamepad or keyboard, where Path of Building and the
game are, which display, and whether the market hunt is on.

`player/characters/<name>/build.toml`: the **build profile** of one character. Setup drafts it from the import, you confirm it.

```
player/
  settings.toml            you and this PC, and who is played now ([you] playing)
  LEARNED.md               how you work with the coach
  stash.json               what is in your stash, when the coach wrote it down
  prices/                  what everything sold for, one file a day for each league
  auto/                    the page and the import on this PC: window, port, what Path of Building says, searches counted, tips seen
  characters/
    <name>/
      build.toml           the build profile. The name in it says whose folder this is
      HANDOFF.md           decisions and open questions
      plan.json            what the page shows
      hunt.json            what the next market hunt looks for
      NOW.md               live facts, written by `now.py`
      imports/             every import that changed something, <name>_<date>_<time>.json
      auto/                last import, deaths, XP, measured numbers, cards, since when it was played (played.json)
      backups/             older versions of the notes
```

A program stays with the character it started with. When the player switches, the page starts itself again and the watcher ends, so nothing of one lands in the folder of another.

```toml
[character]
name = "..."                 # exactly as in the game
class = "Witch"
ascendancy = "Infernalist"   # empty until you ascend
league = "..."

[build]
summary = "One sentence about the build"
style = ["minion", "spell"]  # melee, ranged, spell, minion: what decides fights
main_skills = ["...", "..."] # what you press most, first one first. Damage is measured on the first
weapon = ["Sceptre"]         # the weapon types it uses
offhand = ["Shield"]
defences = ["energy shield"] # armour, evasion, energy shield: the kind of armour it wears
ignore = ["Block"]           # words. A passive or line that is only about these counts for nothing
rejected = []                # skills, supports and passives the player turned down. `coach.py plan reject "Name"` writes it
openers = []                 # skills the player starts a fight with. `coach.py plan opener "Skill"` writes it

[fight]
switches = ["conditionHitSpellRecently"]  # Path of Building's own switches that are on in every fight. A number goes behind it, a minus in front keeps one off
damage_weight = 1.0          # how much 1% damage counts against 1% survival

[worth]                      # percent for one point, for what the engine cannot measure. Yours win over the general ones
"movement speed" = 0.8

[gear]
keep = []                    # slots the coach leaves alone

[waystones]
watch = []                   # words that matter for this build, on top of the general list

[filter]
strictness = "auto"          # auto follows the act, or 0 to 6 as NeverSink numbers them
least = ""                   # for example "1 chaos": in maps, hide the gear nobody pays that much for
name = ""                    # what the filter is called in the game
```

Every field has a sensible default, so a profile with only the character's name still works.

## How a number is made

```
the game's log ──────────────┐
Path of Building ── import ──┼─► now.py ─► NOW.md (for the coach), state.json (for the page)
your profile ────────────────┤      │
reference database ──────────┘      └─► engine.py: Path of Building's own calculation, no window
```

**The engine** (`tools/engine.py`) loads Path of Building's Lua code into the LuaJIT that comes with the Python package `lupa`.
That is the same on Windows and Linux and needs no DLL. File writing is switched off inside it and the settings file cannot be opened.

**Survival** is one number for every kind of defence: the biggest hits you survive (physical 40%, elements 40%, chaos 20%),
divided by how often a hit lands at all (Evasion, Block, Dodge) and how much Deflect takes off. Armour, Life, Energy Shield and
resistances are inside the biggest hits already. So a Life and Armour Warrior and an Evasion Monk are measured the same way.
It sorts gear and gems, and nobody gets to see it. What people read are the facts behind it (`tools/facts.py`): the chance to evade, every
resistance from and to with what goes over its cap, the hit survived of each kind.

**A stat line by itself** is a test of its own (`stat` in `tools/engine.lua`). A line is only called dead when Path of Building reads all of it,
nothing out of some sixty numbers moves for the first skill, no other skill has anything from it, and every condition that fails is one the build
decides (the weapon in hand, the kind of skill). A condition that a fight can switch on is named instead. In doubt the answer is "cannot tell".

**Damage** is the full damage of the first main skill, with the minions' damage added when it has minions. For skills that Path of Building shows
as one average hit it is that hit times how often it lands in a second, damage over time included, or nothing that makes them faster would count.

**What is true in a fight** decides half of the lines in this game. In this order: what the player says in `switches`, also with a minus in front. Then what
the numbers show: Energy Shield when there is a good deal of it, and Shock, Chill, Ignite, Bleeding or Poison when the main skills keep them up at least
half of the time. Charges, Rage and the like count as full when something in the build makes them, that is what the draft of the profile writes. Everything
that counts as true without the player's word is named: COUNTED AS TRUE on a card.

**Cards** (`tools/card.py`) answer one question each: what now, this passive, this support, this item. A card is plain text of some 150 words: verdict, facts, costs, catch, what was
counted as true, what nobody can tell, the next step. They are measured when somebody asks and kept until the character, the act, the profile or Path of
Building changes. A support that only works under a condition is never called the best one: the card names the condition, because Path of Building counts it as if it was always so.
Neither is one that halves the area of a slam while another does as much damage without a price, nor one that does not drop yet: that one stands under "For later". What builds up in a
fight (Combo and the like) is told with none, two fifths and all of it, and judged by two fifths, by none when the skill starts the fight, or by all when the player says the opener fills it. A support that is there for area or leech, or that Path of Building
does not count, is not taken out for lack of damage. When a socket is missing, its worth is measured as well. A verdict names both sides when something is lost, because
a small model may read nothing else. What is for the coach alone (the age of the import, the watcher, what is not counted) stands apart under NOTES FOR YOU.

**Rules of the game** that no number shows stand in `tools/mechanics.py`, one sentence each, with the official notes or the data of the game as the source. A card prints the one its words touch, and the notes of a patch
are searched for them, so that a coach never has to guess whether two skills share their Combo.

**What a stat is worth** is measured too: the engine gets one line more ("+30 to maximum Life") and looks at damage and
survival. Only what it cannot measure (movement speed, slows, mana comfort) comes from a short general list, which the profile can overrule.

## The campaign

`tools/acts.py` knows six acts and the endgame: the levels, the resistance penalty, the quest rewards that stay with the character.
The act comes from the log (the area codes say it), from the character's level when there is no log, and the coach can set it by hand.

| | In the acts | In the endgame |
|---|---|---|
| Resistances | goal for this act, warning before the next one takes 10% more | 75% in all three, Chaos as a bonus |
| Quest rewards | "You walked past +30 Spirit in Freythorn" | the same, for anything left behind |
| Weapon | a new base every few levels, for the types in the profile | the hunt decides |
| Level against area | too low, or far enough to move on | XP an hour, the penalty for a death |
| Gems | which gem level the character can use now, sockets, quality last | quality and sockets too |
| Hunt | small budgets, only what can be worn now or within 2 levels | resistances as they count in maps |
| Loot filter | soft: bases for the class, sockets, first currencies | strict: by price |
| Ascending | the trials of act 2 and 3, then the next one | the third and fourth |
| Maps, waystones, farming | hidden | shown |

## The page

A newcomer meets three things: the README, setup and the page. Each says first what to do now, and the rest is one step away.

- **Setup** has four steps. The quick way asks only what nobody can guess and says in a line what it chose. What is outside GGG's rules (the market hunt) or opens a door (the phone) is never on by itself.
- **The page** explains itself once, with each text on the panel it is about. Everything on it works with a mouse, a thumb and the keyboard, and nothing is said by a colour alone: broken has a "!", every kind of line has a sign of its own.
- **Nothing ends in an error of the system.** `page.bat` before setup starts setup, `setup.bat` without Python says where to get it.

One page, served to this PC only. Where it shows is a choice in setup:

- **full**: full screen on a second monitor
- **window**: a small window on the only monitor. It stays behind the game and never takes the focus
- **phone**: any browser on the home network. Only after a clear yes, because the server then listens on the network. The link holds
  a secret, without it the server answers nothing
- **none**: the coach works in the chat only

## What each system does

| | Windows | Linux |
|---|---|---|
| Engine, coach, hunt, filter, waystones, tables | same code | same code |
| Path of Building | official, data from 1.0 on | `rusty-path-of-building` (MIT) or the Flatpak runs it. The engine only needs its files |
| Sync by itself, list of characters, login | Path of Building on a desktop of its own that no screen shows, with a timer. A job object ends it with its owner | the same timer in a virtual screen when one is there, with a small keeper that ends it with its owner. Otherwise import by hand |
| Game's log and filter folder | registry, Steam libraries, usual folders | Steam libraries (native and Flatpak), the Proton folder of app 2694490 |
| Page | Edge or Chrome in app mode, or the default browser | Chromium, Chrome or the default browser |

When a system cannot do something, the page and the coach say so and the manual way still works: import in Path of Building, and
everything follows within seconds.

## Patch day

A patch changes the game some days before Path of Building knows it. So the coach does three things in this order: it reads the official notes, says once what they
mean for each character, and keeps working with the old data while saying that it is old.

- **Noticing costs nothing.** Steam's own file has a build number, the game's log has a line. Both are read when something is read anyway.
- **A program matches the names, the coach judges the hits.** Names stand in the notes for other things too: 1.0.1 has dozens of ascendancy passives in a list about a
  single unique. The program marks what looks alike and says why, and never hides it.
- **Only the official notes.** GGG's page is empty for a script, so the coach reads it with its browser. Without the notes there is no brief.
- **One brief for each patch**, remembered on the PC and not in a chat, because the next coach may be another one.
- **Numbers before and after.** Every character is counted when the notes come in and again when Path of Building knows the patch, with the same import. Only what really moved gets a second brief.
- **Path of Building is only changed where setup put it**, after one question that `settings.toml` remembers.

## The market

The hunt uses the trade site's own address, which is not in GGG's official list for tools. Setup says so in one sentence and lets
you switch it off. It only searches after a click or a question, keeps far below the limits, and never buys or writes to anybody.

## Tests

The tests need no game and no login. Characters of several classes and acts are made up in `tests/characters.py`, among them a
caster and a minion build. GitHub runs them on Windows and Ubuntu, with Path of Building's source fetched for the run. A second workflow
builds the Linux port of Path of Building and checks on both systems that the real program answers without a window, and that a login gets as far
as the address for the browser. In the other tests a small program stands in for it (`tests/fake_pob.py`).

No test may open a window, because somebody may be playing on that PC. `tests/guard/` stops every program that would, in each Python a test
starts, and the test fails.

`tests/gate.py` is for whoever publishes a copy that grew out of a private one: it looks for private words in every file, every old version
and every commit message. The list of words stays outside the repository.
