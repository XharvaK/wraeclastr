# Wraeclastr in Linux

1. Python 3.11 or newer is usually there. On Debian, Ubuntu and Mint also: `sudo apt install python3-venv`
2. Path of Building runs with [rusty-path-of-building](https://github.com/meehl/rusty-path-of-building): from your distribution's packages, or `flatpak install flathub community.pathofbuilding.PathOfBuilding`. Open Path
   of Building for PoE 2 once, so that it fetches its files. With the packaged program and `xvfb` installed your character can come in by itself, with the Flatpak you import by hand.
   If Path of Building stops with "syntax error ... near '+'", your distribution's LuaJIT is too old for it: take the Flatpak, or build the program with `cargo install --locked --features vendored-lua --git https://github.com/meehl/rusty-path-of-building`.
3. Get this folder and run `./setup.sh` in it.

## The first ones in Linux

This part is written from documentation and tried on GitHub's computers, not yet on a real PC with the game.

If you are the first one, these five things are worth a look, in this order: does setup find the game's log (it changes while you play), does the login in your browser work (`coach.py login`), does the import come by itself after that,
does an import by hand reach the page, and does the page open where you want it.
In Windows the page gives the focus back to the game when it opens. In Linux nobody has tried that, so open the page before the game (`./page.sh`), or use it on your phone. `player/auto/display.log` and `player/auto/timer.log` say what happened. Neither holds your login.
