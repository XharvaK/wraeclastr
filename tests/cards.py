"""Asks for cards about one made-up character and writes the answers as JSON. A process of its own for each character, see report.py.

    python tests/cards.py witch <folder of the player> <file for the answers>
"""
import contextlib, io, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
kind, where, dest = sys.argv[1:4]
os.environ['WRAECLASTR_PLAYER'] = where
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import card, character, engine, plan, play, reference  # noqa: E402

out, times = {}, {}


def ask(key, *words, tool=card):
    f, t = io.StringIO(), time.time(); f.reconfigure = lambda **_: None
    try:
        with contextlib.redirect_stdout(f): tool.main(list(words))
    except SystemExit as e: f.write(str(e))
    out[key], times[key] = f.getvalue(), round(time.time() - t, 1)


c = play.folder(kind, where); cls = character.class_of(c); mine = character.allocated(c)
taken = next(reference.display(i, cls)[0] for i in sorted(mine) if reference.nodes()[i]['notable'])
if kind == 'ranger':
    ask('taken', 'passive', taken); ask('typo', 'passive', 'Prolonged Asault')
    ask('best', 'support', 'Lightning Arrow'); ask('condition', 'support', 'Lightning Arrow', 'Hit and Run'); ask('minions', 'support', 'Lightning Arrow', 'Feeding Frenzy II'); ask('worse', 'support', 'Lightning Arrow', 'Brutality II')
    ask('no such gem', 'support', 'Lightning Arrow', 'Lightning Atunement'); ask('no such skill', 'support', 'Fireball')
    run = engine.run
    def never(*a, **k): raise AssertionError('that was measured a moment ago')
    engine.run = never; ask('kept', 'support', 'lightning arrow', 'Lightning Attunement'); engine.run = run
    ask('turned down', 'reject', 'Lightning Attunement', tool=plan); ask('best then', 'support', 'Lightning Arrow'); ask('that one then', 'support', 'Lightning Arrow', 'Lightning Attunement')
    bow = ('Adds 40 to 90 Lightning Damage', '18% increased Attack Speed')
    ask('good bow', 'item', 'bow', *bow); ask('later bow', 'item', 'weapon', *bow, '--level', '70'); ask('bad bow', 'item', 'weapon', '+12 to maximum Mana'); ask('no base', 'item', 'weapon', *bow, '--base', 'Iron Rign'); ask('wrong base', 'item', 'weapon', *bow, '--base', 'Iron Ring')
if kind == 'warrior':
    ask('plants', 'passive', 'Boundless Growth'); ask('good', 'passive', 'Overwhelm'); ask('keystone', 'passive', 'Resolute Technique'); ask('now', 'now')
    ask('boots', 'item', 'boots', '+40 to maximum Life', '30% increased Movement Speed', '+30% to Lightning Resistance'); ask('minus', 'item', 'ring', '-10% to Cold Resistance', '+30 to maximum Life', '--base', 'Iron Ring')
    ask('heavy', 'support', 'Earthquake', 'Concentrated Area'); ask('slam', 'support', 'Earthquake'); ask('little', 'passive', 'Beef')
    ask('boost', 'support', 'Earthquake', 'Fist of War II'); ask('builds up', 'support', 'Earthquake', 'Culmination II'); ask('opener', 'opener', 'earthquake', tool=plan); ask('as opener', 'support', 'Earthquake', 'Culmination II')
    ask('no opener', 'unopener', 'Earthquake', tool=plan); ask('full', 'full', 'combo', tool=plan); ask('when full', 'support', 'Earthquake', 'Culmination II'); ask('not full', 'unfull', 'Combo', tool=plan)
    ask('nothing said', 'item', 'boots'); ask('no such slot', 'item', 'cloak', '+30 to maximum Life')
if kind == 'witch': ask('early', 'support', 'Skeletal Sniper'); ask('too early', 'support', 'Skeletal Sniper', 'Feeding Frenzy II'); ask('boots', 'item', 'boots', '+30 to maximum Life', '+25% to Cold Resistance', '15% increased Movement Speed', '--base', 'Laced Boots')
if kind == 'sorceress': ask('ring', 'item', 'ring', '+20 to maximum Life', '+12% to Cold Resistance', '--base', 'Iron Ring')
out['times'] = times
with open(dest, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False)
print(kind, times)
