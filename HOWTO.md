# HOWTO.md: how the tools work

Read the part you need, when you need it. The rules for a coach are in `AGENTS.md`, the long version is `docs/COACHING.md`. Every command is `py -3 coach.py ...` in Windows and
`python3 coach.py ...` in Linux, and every one knows `--help`.

`player/` holds the player, `player/characters/<name>/` one character. Where a file is named without a folder (`plan.json`, `build.toml`), the one of the character that is played now is meant.

## 1. What is allowed

Grinding Gear Games lets tools read the game's log when the player knows about it, and forbids anything that changes the game's files, reads its memory or
acts in it (https://www.pathofexile.com/developer/docs). So:

- Nothing here presses a key, clicks in the game or looks into its memory. The log is read, never written.
- The character comes from Path of Building, with the player's own login there. No script here opens the file with that login.
- **The market hunt is the exception.** It uses the trade site's own address, which is not among the ones GGG offers to tools, and their rules do not allow that. Setup says so and
  the player decides. `[market] on = false` in `player/settings.toml` switches it off everywhere.

## 2. The page

- `coach.py start` opens it when the game runs, `coach.py display` by hand, `coach.py display --stop` closes it. The address is http://127.0.0.1:8763 or one of the next seven ports.
- **Where it shows** is `[display] mode`: `full` (full screen on a monitor that is not the main one), `window` (960 by 540, at the lower right, put behind all other windows), `phone`, `none`. It never goes full
  screen on the main monitor and gives the focus back when opening took it.
- **On a phone:** `[display] phone = true` and a `secret`, both from `coach.py setup display`. `coach.py display --link` prints the link and a picture to scan. Only then the server listens in the home network. Without the
  secret in the link nobody gets an answer. The link is not encrypted, so it is for home only. A phone can put lines away, search the market, update the loot filter and open trade links, but it cannot start or stop programs.
- **The first look:** a new player sees an introduction on the page itself: gamepad or mouse and keyboard, what Home, Ctrl+Alt+C and the bell are for (what is off can be switched on right there), then what is where. It goes with "Got it", with Escape or after four minutes, and the "?" next to the clock brings it back. For everybody again: delete `player/auto/welcome.json`.
- **A click on a line** in the lists puts it away for 12 hours, a second click keeps it. A heads-up that was put away can be kept for some seconds. A click on the second suggestion shows that one on the tree, the button in the corner makes the tree bigger.
- **Exchange:** in maps of a trade league DivView (https://divview.web.app) has the top of the page: what a Divine and a Chaos Orb are worth, the change over the last hour and over 24 hours, and the week as a line. The big view has 24 hours and seven days. The next passives, the tree and the to-do list share the panel below it.
  When there is a point to spend, a card or a find, that needs the room, and the prices are one line at the top. A click opens the big view with all three pairs, and a click on a pair there puts it on the stage with a candle for every four hours. One more click goes back, the cross or Escape ends it.
  Opened by a click it stays. Something new (a card, a find, a line from the coach, a death) has the page for a minute, then the prices come back by themselves.
  New prices open the big view by themselves for a minute, once an hour, never over market finds or the bag. "Prices until 05:00" says how fresh they are. A league DivView does not follow, or no answer for hours: then it says Exchange, with the daily prices of poe.ninja.
  Under the pairs stand up to three things each to sell, to keep and to buy, with how often such a signal was right in the log ("The log of prices" in section 8).
- Everything on it can be reached with Tab and Enter. The arrows next to the act are only there when the game's log cannot be read.
- After a change in the code run `coach.py display` again: the new server takes over the port, the open window stays and loads itself again.
- It ends four minutes after nobody looks at it any more. With `phone` or `none` it stays as long as the game runs.
- What it shows comes from `plan.json` and `auto/` in the folder of the character. A typo in `plan.json` keeps the last good version and says so.
- Trouble: `player/auto/display.log`.

### plan.json

`coach.py plan` changes it by command and checks names and lengths: `plan say "..."`, `plan next "Notable" "short reason"`, `plan goal "..."`, `plan done "a part of its words"`,
`plan focus "Title" "line" "line"`, `plan steps "Title" "do | how"`, `plan mute "Skill"`. `coach.py plan` alone prints what stands there. The file behind it:

```json
{
  "say": "One line for the player",
  "focus": null,
  "next_passives": [{"target": "Notable name", "why": "short reason"}],
  "goals": ["Cap Fire: 12% more, a ring can do it"],
  "muted": ["Skill or line the player does not care about"]
}
```

`focus` is `{"title": "...", "lines": [...]}` or `{"title": "...", "steps": [{"do": "...", "how": "..."}]}`. `act` (1 to 7) only when the log gets it wrong.

`coach.py plan reject "Name"` is for good: a skill, support or passive the player turned down goes into `rejected` in `build.toml`, and no tool suggests it again. `unreject` takes it back.

`coach.py plan opener "Skill"` goes into `openers` there: the player starts fights with that skill, so a support that lives on Combo and the like is counted with nothing built up. `unopener` takes it back. `plan full "Combo"` says that the opener fills it at once: the skills after it are counted with all of it.

## 3. How the character gets here

Path of Building writes every answer of the game's server into one file, `poe_api_response.json` in its folder. `imports.py` watches it and keeps an import only when it is a full one of the character
that is played. Anything else is named and left alone.

- **By itself** (`[pob] sync = "auto"`): while the page is open, Path of Building runs in the background without a window, with a timer added (`display/pob_auto.lua`): every five minutes, and some seconds after a town, a level or a death.
  No file of Path of Building is changed. It costs one or two percent of a processor core and about 650 MB of memory (measured in Windows). 
- **One service, one place.** Only `display/hidden.py` starts, watches and ends Path of Building, and never with a window. The page keeps one running. Setup and `coach.py login` borrow that one, or start one for the minute they need it. Never two for the same folder,
  because they would share one login: when the player opens it by hand, or another tool runs it from there, ours steps aside and comes back after. It ends with the page, also when the page crashes.
- **By hand**, where that does not work or is not wanted: the player opens Path of Building, `Import/Export Build`, choose the character, `Passive Tree and Jewels` or `Items and Skills`. One click is enough, both fetch everything. The page follows within seconds.
- The game's server runs behind the game: a level can take three to ten minutes to arrive. The log is faster, so the page shows a new level at once and the rest later.
- **Login:** it lasts for weeks. When it ran out, the page has a button "Log in for the import", and `coach.py login` does the same. The browser of the player opens the website of the game, Path of Building waits up to five minutes for its answer and keeps the login in
  its own settings. The address passes through `player/auto/login.txt` for a moment and is never logged. Run `coach.py login` only when the player is ready for a browser window. If it fails: open Path of Building, `Authorize with Path of Exile`, close it.

### In Linux

Path of Building runs there with [rusty-path-of-building](https://github.com/meehl/rusty-path-of-building). For the automatic import the page makes a folder of links to it in `data/timer`, puts the timer in front, and starts it in a
virtual screen (`xvfb-run`). That needs rusty-path-of-building as an ordinary program (not the Flatpak) and the package `xvfb` (Debian, Ubuntu) or `xorg-server-xvfb` (Arch). When it does not answer twice, the page switches to imports by
hand for a day and says why. `player/auto/timer.log` and `player/auto/status.txt` have what the program said. The usual reason for "syntax error ... near '+'" is an old LuaJIT:
[docs/LINUX.md](docs/LINUX.md) says what to do, then delete `player/auto/by_hand.json` or wait a day.

### More than one character

- `coach.py characters` lists them, `coach.py play "Name"` switches (any case, or the start of the name), `coach.py setup character` brings a new one in.
- Which folder belongs to whom is written in its `build.toml`, not in the name of the folder: some letters cannot stand in a file name, and Windows refuses names like CON.
- `[you] playing` in `player/settings.toml` says who is played. A running page starts itself again for the new one, on the same port. A watcher ends and says so.
- The game's log does not say who is playing. `auto/played.json` of each character remembers from when to when it was coached, and only the areas of that time count for it. Delete the file and the whole log counts again.
- A `player/` folder from before December 24, 2026 is put in order by the first command that runs. Nothing is written over: when two files want the same place, the later one goes to `backups/` next to it.

## 4. The numbers

### Cards: one question, one answer

| Ask | It says |
|---|---|
| `coach.py card now` | what is broken or helps most, what comes after that, the next passive, the weakest side |
| `coach.py card passive "Name"` | what the whole way there brings, which lines on it do nothing, and what is better for the same points |
| `coach.py card support "Skill"` | the best supports for that skill, by the tier of gem they need, what one more socket would bring, and those that only work under a condition. For muted skills it says supports do nothing unless gem text says otherwise; for always-on skills it lists fitting utility supports separately from measured facts |
| `coach.py card support "Skill" "Support"` | that one: what it brings, in the place of which, and what is in the way |
| `coach.py card gem "Skill" 19` | whether that gem level is worth it: line-by-line changes, measured damage and defence, requirements, uncut gem and price age |
| `coach.py card item boots "line" "line" --base "Name"` | wear, stash or sell, against what is worn in that slot. Text copied from the game (Ctrl+Alt+C) can go in as it is. `--sockets 2`: it has two empty ones, count them with the runes that are worn now |
| `coach.py card craft "Gold Ring"` | does that craft pay with the prices of today, when to stop, when to add the second orb. Without a name: every craft it knows |

- The first card about something takes some seconds, the same question again none. `--again` measures anew.
- **Crafts:** the odds are in `db/crafts.json` and stay until a patch changes them, the card warns when the game is at another patch. They are measured by players, the game does not publish them.
  The prices are asked on the day and kept for 6 hours. A craft is worth it when its chances times half of what the cheap ones ask are at least twice the cost of a try.
  Asked again after an hour or more, the card also says how many of the cheapest were gone. `coach.py craft "Gold Ring" --rolled 30 --hits 4` notes a batch, and the odds follow that count. A hit is any line the card names.
- COUNTED AS TRUE is what the numbers took for granted. When it is not so for this player, say it in `[fight] switches`: `"-conditionEnemyShocked"` keeps one off for good.
- **Skills of items:** when something of the character blinds, a belt that strikes back for example, the enemy counts as blinded, and only for as long as that item is on. It is worked out again for every item that is tried. Every other skill an item brings is taken out once: the card and the hunt say what it is worth, or "NOT counted" when no number has it, with the damage it deals alone where Path of Building knows that. Most of them are of that kind: it has the damage of many, but no number for what they do besides. Then judge it yourself. `"-conditionEnemyBlinded"` keeps the blind out.
- Type the lines of an item as they are printed. Without `--base` the base of the worn piece counts, and the card says so. The value on the market is not known to it.
- A switch can have a number: `multiplierRage=20`, `max` for full. `coach.py now` names a switch that Path of Building does not know.

- `tools/engine.py` runs Path of Building's own code inside the LuaJIT of the Python package `lupa`, without a window. It cannot write files and cannot open the login.
- **Damage** is the full damage of the first skill in `main_skills` that deals any, minions included. `[fight] switches` are the conditions that are true in the player's fights. `coach.py profile` drafts them from the way the build fights. Percentages hold as a comparison, the totals do not.
- **Survival** is the biggest hit survived (physical 40%, elements 40%, chaos 20%) times how rarely a hit lands (Evasion, Block, Deflect). Life, Armour, Energy Shield and resistances are inside it. This one number only sorts: 10% more of it can be five attacks in a hundred that miss, while no hit survived gets bigger. What the tools and the page tell are facts from `tools/facts.py`, each measured by itself: "evade 30% to 35%", "Cold 62% to 75% (4% wasted)".

### Before you suggest a passive

`coach.py tree --lines "Name" "Name"` takes every stat line on the way to these notables by itself and gives one of four answers:

| It prints | It means |
|---|---|
| facts, such as "+6.2% damage" | the line works for this character |
| DOES NOTHING | Path of Building reads the line, nothing it could change moves, for no skill, and no condition is left open. The words in brackets say what the line is for |
| only for (a skill) | a skill that is not in `main_skills` has something from it |
| cannot tell | the line needs something that is switched off ("Surrounded", "per Power Charge"), Path of Building has no number for it, or cannot read it. That is never the same as worthless: judge it yourself and say that you did |

- Say the dead lines and what goes over a cap first, before the player finds them. If much of the way is dead, take another one.
- Tell facts, not a percent of survival, and say whether it helps the weakest side. `coach.py tree` names that side and has a list for it.
- Explain what can be misread: "from Equipped Body Armour" is the chest piece, Armour is a stat.
- When the player objects, measure again before you change the advice.
- For the road in `plan.json` this happens by itself: `coach.py now` and `NOW.md` say what does nothing on it and what is wasted, and the page shows it under the next passive.

- `coach.py worth` shows what an ordinary roll of every stat brings for each slot. What the engine cannot see (Movement Speed, Mana, slows) comes from a short list in `tools/worth.py`. `[worth]` in `build.toml` overrules both: `"movement speed" = 1.0` means 1% Movement Speed is worth 1%.
- `coach.py numbers --again` counts from scratch.

## 5. Acts

`tools/acts.py` holds the campaign: levels, the penalty on resistances, a comfortable resistance for every act, budgets, and the lasting rewards with their places. The act comes from the area codes in the log, without a log from the level.
Areas far above the character's level belong to another character and do not count. Where a point of the numbers is a judgement and not a fact, the file says so.

## 6. The market hunt

The tool measures, the coach decides: what to look for, what counts for this player, and whether anything is good enough to be shown. Four steps:

1. `coach.py hunt gloves` asks the market nothing. It shows the character in numbers, what every line of the worn piece does (each is taken off once), what is missing without it, what one more line of each kind would bring, what the player said before, and how many calls are free.
2. `coach.py hunt gloves --ask "energy shield=150" --some "2: life=60, chaos=15, attack speed=8" --from "1 divine" --max "10 divine"` searches, and measures all it reads on the whole character.
3. `coach.py hunt look a3f1` tells all about one find and which cheaper ones come close. Two of them for different places are measured with both on. `--runes "Greater Storm Rune"` puts those in.
4. `coach.py hunt show a3f1 --why "Bigger hits survived"` puts it on the page, with a link to that one listing. Nothing else does, and without a reason it does not either.

- Slots: weapon, offhand, helmet, body armour, gloves, boots, amulet, ring, second ring, belt, jewel. `coach.py hunt --help` has every option.
- Words: life, mana, fire, cold, lightning, chaos, elemental, movement, rarity, energy shield, evasion, armour, runic ward, block, spirit, dps, physical dps, elemental dps, strength, dexterity,
  intelligence, attributes, sockets. And any other line as the game writes it, without its number: `"increased Mana Regeneration Rate=30"`. A part of an ordinary modifier will do ("cast speed").
- `--ask` is what it has to have, `"word=least"`. `--some "2: a=1, b=2, c=3"` is any two of those.
- A word the market does not know stops the hunt and names the closest lines. So does one that kind of item cannot have, like block on a ring.
- **Where to read:** the cheapest hundred are what nobody wanted. `--from "2 divine"` starts higher, `--sort dearest` or `--sort life` turns the order around, `--read 40` reads more, `--skip 20` goes on after those.
- **What is left out:** what cannot be worn (`--short` says how many Attribute points may be missing), what Path of Building cannot read, and a find that another one beats in every number for the same money or less. A line that no number has keeps a find in. Nothing is left out because the tool thinks it matters less.
- **Before and after**, never a mark: damage a second of each main skill, the biggest hit survived of each kind, Energy Shield, Life, evade, block, deflect, Mana and what else changes. A resistance that a find takes away is told, and runes that bring it back are counted in with their price (`tools/mend.py`).
- **A find is measured as it would be worn**: with the quality of the old piece, a socket when the worn piece has one and an Artificer's Orb can add it, and its runes. All of that is in the price.
- The quick sums and Path of Building are held against each other every time. CAREFUL in the output means that they disagree: find out why before you believe either.
- `coach.py plan protect "Freeze Duration"` keeps what the player wants kept in front of the coach, `unprotect` takes it back.
- "Find one" on the page searches nothing. It wakes the coach's watcher, and the coach does the four steps.
- **How much safety counts is learned.** `coach.py adapt` keeps the survival of every version of the character next to the hours fought and the deaths in the game's log. Who dies less often than before gets damage weighed higher, and a find may then cost a bit of survival; who dies more often gets safety. Only fights near the highest area level count and no arena of a boss, one death alone turns nothing around, and without history it is 1 to 1. The log never says what killed somebody, so what may never go is said with `plan protect`. `coach.py adapt --history` measures the saved imports once, `adapt = false` under `[fight]` in `build.toml` switches it off. The player knows better? `coach.py plan stance damage` or `safety` goes over it, `auto` learns again.
- **Where the next Divine goes:** `coach.py spend --max "5 divine"` puts runes, the anoint and gem levels into one list, the best for its price first, with the numbers of the character before and after. It tries every rune in every socket
  and the notables that can be anointed for the money. A step that takes away what somebody would miss is left out. Culling Strike counts as it does against a rare enemy (10%), not as against a normal one (35%), which is dead anyway. About a minute, no question to the market.
- Listings stay in `market_seen.json` for two hours. `coach.py hunt gloves --known` measures all of them again without asking the market.
- When nothing at all is for sale, the hunt says what it asked for. Read that before you believe that nobody sells it, and ask for less.
- A jewel goes into a Jewel Socket that is still empty, otherwise in the place of the one that does least, or of the one named with `--over`. The hunt and `coach.py card item jewel "line" "line"` both say which.
- An amulet for sale has no anoint. When the worn one has, the hunt puts the same notable on each it tries, and counts what the three Liquid Emotions for it cost today as part of the price. A corrupted amulet takes none, and one with its own keeps that.
- A unique only needs its name: `coach.py hunt jewel --unique "Prism of Belief" --ask "level of all flicker strike skills"`. `--unique` without a name lists the uniques for that slot with their prices.
- Without `--max` it looks as far as the act allows: from 1 Exalted Orb in Act 1 to 10 in maps. In maps, always say it.
- What Path of Building cannot read on a find is not in its numbers. The hunt names those lines, after a patch there can be more of them. The coach judges them.
- It keeps count of its own searches in `player/auto` and waits by itself before the site would complain. When it says how long, wait that long.

**Where a stat sits.** For whoever works on the tools. The market keeps the same stat in different places, and a search in the wrong one finds nothing, without an error. `tools/market.py` is the only place that decides:

1. A total the market adds up itself (`pseudo`): Life, Mana, resistances, Movement Speed, Attributes. On every item.
2. A number printed on the item (`equipment_filters`): Evasion, Energy Shield, Armour and Runic Ward on armour, Block on a shield, damage on what hits, Spirit on a sceptre, rune sockets. A ring has none of them. The bases in Path of Building say which kind of item has which.
3. A line: "+48 to Spirit" on a body armour. Every origin of a line has its own id. `explicit` finds fractured and desecrated ones too, implicit, crafted, enchant and rune do not. So the search asks for "one of these origins has that much" (a `count` group). Adding
   them up (a `weight` group) is refused without a login: "Query is too complex". So is a search with too many lines: 19 were fine, 21 were not (Dec 28, 2026).

- "15% reduced" of something is "-15% increased" there: a most, on a number below zero.
- Some lines have a twin with the same words on other items ("increased Attack Speed" of a weapon and of gloves). Sorting only works by the one that is really there. Path of Building's modifiers say which one rolls where.
- The search only asks for what the character can wear: level and Attributes (`req_filters`), one travel passive included. Rings, amulets, belts, quivers and jewels ask for no Attributes, and a search with a limit on them hides every item like that. So those go without it, and so does the starter gear of a low character.
- What a jewel can have comes from Path of Building's `ModJewel.lua`. No jewel has flat Life, Mana or Energy Shield: the hunt says so, or takes the line that jewels do have ("increased maximum Energy Shield").
- A weapon that hits should not be searched by damage a second alone, that finds bases that cannot crit and nothing with skill levels. The first step weighs what a level, a percent of Critical Hit Chance, and physical and elemental damage bring on the worn weapon (`tools/weapons.py`) and says which weapons are as good as it. Search for one of those, with `--crit 10` for the base.
- What is found is put on the whole character: passives, supports, charges, all other gear. Every main skill has its own number. Mana that holds in a fight has to go on holding (`facts.whole`): what loses there loses damage. That part is an estimate, it takes three quarters of a fight as time spent attacking.
- When a piece holds up several Attributes at once, ask for some of them: `--some "2: strength=15, dexterity=20, intelligence=20"`. Otherwise most of what is read cannot be worn.
- The list of lines comes from Path of Building. Only when a word is not in there the market is asked for its own, once a day at most.
- `lines()` in `tools/character.py` is the only place that reads the lines of an item, whatever the game calls their kind.
- `tests/stall.py` is a pretend market that judges a search the same way.

## 7. The loot filter

`coach.py filter` writes `Wraeclastr <character>.filter` into the game's folder: NeverSink's filter with a layer on top for this character. In the acts it starts from the softest version, in maps it gets stricter with the level. `[filter]` in
`build.toml` changes it: `strictness`, `show`, `hide` (classes or names), `own_gear`, `only_mine` (no gear for other classes, in the acts too), `name` (what it is called in the game), `least`, `least_gear`. The game loads it after Options, Game, Item Filter, reload. The page offers an update when the character has outgrown it, and writes it only after a click.
**The answers of the player** go in with `coach.py filter --set own_gear no`, `--set strictness 4`, `--set least_gear "5 chaos"`, `--set hide "Belts"`, and `--unset hide "Belts"` takes one back. `--set hide Runes` hides every rune that brings less than `least`, and one that gets dear shows again. `--set hide Essences` does the same for those with the next filter. As long as nobody has asked them, the coach is told to, once in half a day. `--set asked no` is for who wants none.

**The look** (`tools/looks.py`): the colour says what a thing is, the brightness what it is worth. Step 4 is a Divine or more, 3 is five times `least`, 2 is `least`, 1 and 0 are less. Orbs go from blood red to pink on the way down, with a pink beam: a red beam is only for a jackpot. Green is what this character needs, quests,
and what the filter does not know. Every step from 2 up has a beam and a sound. The sounds are in `assets/sounds`: Bach's Toccata in D minor for a jackpot (13 seconds) and shorter pieces around it, the less worth the deeper the choir. `make.py` there makes them from nothing, no recording is in them (it needs numpy, scipy and ffmpeg). They are copied next to the filter, and the game's own sound plays when one is missing.

**`least = "1 chaos"`** hides gear in maps that nobody pays that much for:

- Uniques by poe.ninja. On the ground a unique only shows its base, so the base counts, by what one of them brings on average.
- Everything that stacks by poe.ninja as well. It never disappears for being cheap, it only gets quiet. A stack counts as a whole.
- Rare, magic and plain gear by a bar for each group: how strong the modifiers are ("tier"), whether it is one of the best bases, sockets, quality. `coach.py resale` asks the market where the bar is. It counts how many of a kind are for sale for
  less, and ten or more mean no. When there are fewer it also counts those for that price or more: most have to ask that much, and ten have to be for sale altogether, otherwise nobody trades it. About 100 questions, one every 20 seconds: twelve at once earned a pause of 10 minutes. The answers hold for two weeks. What nobody asked yet shows from tier 4 on.

**`least_gear = "5 chaos"`** is a higher bar for gear and uniques alone, for a player who does not want to stop for less. Orbs and everything else that stacks go on by `least`. It is stricter in other ways too, so that what shows sells the way it drops:

- A unique shows when four out of five of its base bring that much. A gamble shows too, where one of them is worth a Divine Orb or more and the average is at least a tenth of that. It is only bright when the average is a Divine Orb itself.
  What one name brings by its rolls no price list tells: on Jan 1, 2027 a Wraeclast Besieged asked 2 Exalted, and 17 Chaos with its best lines. `--set show "Unique Tablet"` shows such ones all the same, for a class or for one base. "Rare Tablet" does it for the yellow ones and gives them yellow letters.
  `--set show Uniques` shows every orange one. Those that bring less than `least_gear` come small, with a small mark on the map. A soft sound says that one
  of that base can still bring `least`, so look at its price. Without a sound it is small change: a vendor gives a Chance Shard for each, and ten of them are an Orb of Chance. `--set show "Perfect Essence"` shows every one of those, also with `hide Essences`.
- `--set craft "Gold Ring"` is for a base the player crafts on. White and blue ones show with a soft sound, blue ones of tier 4 and 5 with the usual one, because the tier takes the weak lines away.
  White gear with an extra socket or a quality above 26 shows by itself on the bases NeverSink's filter rates highest, from item level 78 on, and louder from 82.
- `--set hide "Idols under 3 exalted"` takes away the small change of one kind and keeps the rest. A stack that brings `least` shows all the same. It knows Idols, Soul Cores, Lineage Supports, Liquids, Flux, Omens, Runes and Essences.
- Not identified gear needs the item level the market was asked about, and an extra socket or quality only counts on plain bases.
- Twice as many have to be for sale for that price or more as for less.
- Drops of a special kind and charms have to sell as well. About 60 more questions for `coach.py resale`, which keeps the answers for every bar.

## 7b. What is in the bag

`coach.py bag --pictures` gets the pictures of the items once (about 640, 3 MB, from poe.ninja), `coach.py bag --key Home` names the key. Then, with the page open: open the bag in the game, press the key, and the whole page shows what stacks and has a price: all of it together, large what is worth a Chaos Orb or more, then the small change. Orange fell for a week and wants to be sold, green rose and can wait. It goes after a minute, the line at the bottom runs out with it.

- One press, one look at the screen. GGG's rules allow that and no more, so it never looks by itself. The key belongs to it only while the game is in front. The picture stays on this PC (`player/characters/<name>/auto/bag.png`, only the corner with the bag, and only the last one).
- Gear, waystones and uniques are not priced: their modifiers only show with the pointer on them. The last line says how many things like that there are, and a helmet is one thing, whatever a corner of it looks like. Uncut gems of all levels share one picture, so they count as the cheapest one, with a plus: 12+ Exalted.
- The bag is looked for by its lines: first where the layout for a gamepad has it, then where it was the last time, then anywhere in the right half of the screen. So the layout for mouse and keyboard and other sizes work too, tested with pictures that were put together, not yet in the game. What the pointer shows covers the bag, so keep it off the items. Windows only.

## 7c. Inside the game (a prototype)

`coach.py overlay` puts the page's best parts over the game, on Windows, when the game runs in a window without a border. It has to be started by hand and `coach.py overlay --stop` ends it. One key does two things, `End` or the one after `--key`:

- **A tap** looks at the screen once and puts a price next to each choice of a list and each square of the bag that has one. The best is gold. Gray with a question mark: hardly anybody trades it (less than a Divine a day), so the price may be anything, and it is never the best. What has no price gets none. They go when the list does: with the button, key or click that closes it, and when you walk on or scroll with a held stick. A single step to the next choice leaves them. The wheel of a mouse is not noticed, so tap twice after scrolling with it. With a gamepad that Windows does not show as an Xbox one they go after 30 seconds. Another tap takes them away too.
- **The same tap in a Ritual** puts a price on each Favour it knows: omens, orbs and the like, and uniques by their picture, once `coach.py bag --pictures` got those (about 510, 10 MB, from web.poecdn.com). A unique gets the usual price of its kind, whatever its modifiers rolled. No tag means a rare item, or something it is not sure of: open that one and tap. With a Favour open you get its card and the prices of the others. They stay while you step from one to the next, and go when you take one, reroll or close the window. Checked at 2560 x 1440 with a gamepad and with mouse and keyboard, other sizes only with that picture made larger and smaller.
- **A tap with a piece of gear open** reads that piece off the screen, without a pointer and without copying, so it works with a gamepad: wear, stash, sell or vendor, the price, and what would change. The same card as in 8 for a copied item, on the other side of the screen, after about ten seconds. Next to the worn piece the new one counts.
  It reads the text three times at different sizes. A line counts only when the game has such a line, and a number only when two readings agree. What stays unclear is named on the card ("Not read: ..."), and such an item is never called worthless. With the ranges shown (Alt) a long number in front can get lost, so tap without them.
- **Holding it** shows the rates top left and what is next bottom left, until it is let go.
- By itself it shows an item that was copied, a map the coach looked at, a new level, a line from the coach, and what was sold in the shop book.

`--pad` lets both sticks of a gamepad, pressed together, do the same. The game gets that press too. `--demo` shows everything once for 20 seconds. No click and no key ever goes to these pictures, so the game plays on under them.

## 8. Lookups

- `coach.py db` is the reference database, made by `coach.py update` from Path of Building: passives with the names of every class, gems, supports, bases, uniques, areas. The Genesis Tree of Breach is in there too, `coach.py db genesis currency` and `coach.py db path "Complete Refinement"`: it comes from the wiki together with the wiki copy.
- `coach.py wiki` searches the offline copy of the PoE 2 wiki. `--update` fetches what changed. Look at the mark on every result: `unverified_pre_1_0` may be out of date.
- `coach.py prices` gets the whole price list of poe.ninja. With the page open in maps that happens once an hour, and the bag uses that list.
- **Both answers at once:** `coach.py verdict items.txt` says whether an item is better than what is worn, in the numbers of the character, and what it sells for. `coach.py verdict --copy on` does that by itself: with the page open, copy an item in the game
  (Ctrl+Alt+C with the pointer on it) and the page shows a card for a minute: one word (wear, stash, sell, vendor, forge), the price with its orb, and what would change, now and with it on. It looks at the clipboard only when it changed while the game was in front, and drops what is no item. It presses nothing. Windows only.
- **The diary:** `coach.py diary` (or `--days 7`) says how long the maps took, how often the player died and what the loot was worth in an hour, for each kind of map. Loot is what is new between two looks into the bag (7b), when there were three maps at most in between. Gear does not count.
  After a death the page asks what it was: frozen, one hit, swarm or ground. The coach can note it too: `coach.py diary --died swarm`. What killed them twice in the last ten weighs more on a waystone, and a death on bad ground does not count for how much safety gear needs.
- **The shop book:** `coach.py shop add item.txt "2 divine"` writes down what the player listed, with the text of the item, `shop ask "Name" "40 chaos"` another price, `shop sold "Name"` that it is gone. With the page open and the game running, one thing is held against the market
  every half hour, each at most every eight hours. In town the page then says when similar ones ask a fifth less, a third more, or when nobody came for a day. It lists and sells nothing.
- **Three looks at what is worth a Divine or more:** what sellers ask is a hope, what buyers pay shows only with time. So `shop add` looks at the market at once and says when the price is far too low, and the page looks again after two and after eight hours, with the same question.
  A listing of the ten cheapest that is no longer there counts as sold (now and then its seller only took it down), and what nobody took in that time is too dear. One oddly cheap listing is passed over, two are a price. Until the third look the price stays high on purpose, in the middle of the ten cheapest as good as it, at most three times the cheapest (where thirty and more are for sale the price is known, and it starts at the third cheapest): too high costs time, too low is gone in minutes. Then the page and the coach say one word: keep it, go down to this much, or it could bring more.
  What was sold within an hour was too cheap. The next one of that kind then starts a quarter higher, after two in a row a half. Tell the coach when something sold, that is how it learns.
- **The goodnight card:** `coach.py night` shows the maps of today, the deaths, the loot, what was sold and the one thing for tomorrow (`--first "..."` when that was talked about). The first chat of the next day hears of it again. Today began when nothing had happened in the log for three hours.
- **What an item sells for:** `coach.py sell items.txt` reads what the game copies with Ctrl+Alt+C, one item or many, or takes it from the input. What stacks and cheap uniques come from the price list, that costs no question. A cheap unique with a line at the very top of its range is asked about all the same.
  For gear it asks who sells one with all of the good lines, at most a tenth weaker: totals of Life, Mana, resistances and Attributes, lines of tier 4 or better, damage and defences in the head. The answer is the third cheapest of them.
  From a quarter of a Divine on it asks once more, for those that are at least as good in everything, and names their price when it is higher.
  A special base, like the Grasping Ring out of the Genesis Tree, is held against its own kind as well, and that price counts when it is higher. An item that is listed already is no rival of its own.
  Lines that no single character uses together, Plant Skills and Quarterstaves on one jewel, are priced for each of the two buyers alone, and what sellers of the same odd mix ask is only named as a hope. With fewer than ten for sale it says so.
  When fewer than four are for sale it asks again with one good line less, and says "or more". A clean item is only held against clean ones, a corrupted unique may have lost the line that makes it dear.
  Two to six questions for each item, 14 in five minutes together with the hunts. All of it is what sellers ask, not what buyers paid.
- **The log of prices:** each list also goes into `player/prices/<league>/<day>.json`, in Divine Orbs, stacks and uniques, one file a day. Days nobody played are filled from poe.ninja's line of the last week.
  `coach.py trends` says what to sell or keep of the stash and what is worth buying, `coach.py trends "Omen of Whittling"` shows every day of one thing, and `coach.py trends --have "9 Divine Orb" "0 Vaal Orb"` writes down
  what lies in the stash. Sell: 15% or more down in a week and near its lowest. Buy or keep: 15% or more up, near its highest and 5% up in 3 days. Below 50 Divine traded a day there is no signal, and a buy costs at most a third of
  the Divine Orbs in the stash. On the first 17 days of Conquerors of Wraeclast a buy was up 3 days later 69% of the time, a sell was down 56%. That is one league and a small edge, the page counts it again on your own log.
- `coach.py farm` says what is worth picking up at the player's level, from `db/farm.json`.
  That file comes with Wraeclastr, so nobody edits it. What a coach finds goes in `player/farm.json`, in the same shape. The same `id` takes the place of a tip, `{"id": "...", "off": true}` takes it out.

## 9. After a patch

The steps for the coach are under "Patch day" in the rules, and `coach.py patch` always says the next one. This is how `coach.py patch` works.

- **It notices a patch** at the start of a chat, and when the watcher reads the game's log anyway. Steam: the build number in `steamapps/appmanifest_2694490.acf`,
  the same file in Windows and Linux. Without Steam: the line "There has been a patch that you need to update to" in the log, which only comes while the game is open.
  When both tell of it, it is one patch. A build number does not say which patch it is, only the official notes do.
- **`data/patch.json` remembers it** for this PC: the last build, the newest patch that was read, whether the brief was given. The notes are in `data/patch_notes/`.
- **`--notes`** takes a file with the text of the whole page. It keeps what is newer than the last time, hotfixes too. The day comes from "Posted ... 2 hours ago", or from `--day`.
  Then it looks for the names of every character's passives, plans, skills, supports, uniques, bases, runes, ascendancy and goals. One word alone counts only when it is written like a
  name. "Looks alike" lists what most likely means something else, with the reason, so that you can check it.
- **`--update`** goes on where something fails and says so. It fetches Path of Building only when the copy is setup's own (`data/PathOfBuilding`) and `[pob] update` in
  `player/settings.toml` says yes. The hidden one steps aside for that, and login and saved builds move along unopened. The download is about 500 MB, so it waits
  while the game runs.
- **`--check`**: one fresh import, the engine, the market's list of base types against the names in the loot filter (NeverSink's newest one is fetched for that), one market search. With the market hunt switched off
  the last two are left out. The first check has no older list to compare with, so it only names what looks odd.
- **"Data is older than the game"**: the installed Path of Building came out before the patch. `start` looks for a new one every three hours at most. When it is there, every
  character is counted again with the same import as before. More than 3% in damage, survival, Life or Energy Shield, or any change in Spirit or an Attribute, is worth a second brief.
- When a tool says that Path of Building changed its files, this project needs an update: `coach.py upgrade`, `git pull`, or ask whoever gave it to you.

### Auto-updater (`coach.py upgrade`)

- `coach.py upgrade --check` checks Wraeclastr's git branch (or GitHub archive for ZIP installs, configured via `[update] repo` in `player/settings.toml` when there is no git remote) and outdated Python packages listed in `requirements.txt`.
- `coach.py upgrade --code` runs `git pull --ff-only` (refusing cleanly when there are local edits) or extracts a verified GitHub archive while skipping `player/`, `data/`, `.venv/`, `.git/`, and `review/` and backing up overwritten files to `player/backups/`.
- `coach.py upgrade --deps` upgrades packages from `requirements.txt` inside `.venv`.
- `coach.py upgrade --auto on|off` sets `[update] auto` in `player/settings.toml`. When empty, `coach.py start` checks quietly at most once every 6 hours and asks once if an update is available. When `yes`, it applies clean updates automatically at start. One that is found while the game runs waits and goes in at the first start without the game.

## 10. When something is wrong

| What | Do |
|---|---|
| "Setup has not run here yet" | `coach.py setup` |
| The page says "Start the sync" | Click it. When nothing happens within a minute: `player/auto/display.log` |
| "Path of Building is open, sync waits" | One runs from the same folder, with a window or without. When it is closed, the sync comes back by itself |
| The act is wrong | It follows the game's log. Wrong log: `coach.py setup game`. Otherwise `coach.py plan act 3` |
| Levels and deaths do not show up | They are read from English log lines. With the game in another language only areas are seen |
| "the last import was X, not Y" | Import the right character in Path of Building, or `coach.py setup character` |
| A setting cannot be read | The message names file and line. A text in quotes is missing one most of the time |
| A question was never asked, because setup went the quick way | `coach.py setup` asks everything, `coach.py setup display` only that part. Imports: `sync`, the market hunt: `market`, the loot filter: `filter`, the wiki: `wiki` |
| Everything looks odd after moving the folder | Delete `.venv` and run setup again |

## 11. Running tests

Run all test files side by side (up to 4 at a time, at low priority):

```
python tests/run.py
```

Add `--cold` to rebuild cached character reports first, or `--jobs 2` to use fewer workers. Shared caches in `.pytest_cache/wraeclastr` use locks and unique temporary file names, so parallel runs reuse what is already built without clobbering each other.
