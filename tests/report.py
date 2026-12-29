"""Runs every tool on one made-up character and writes what came out as JSON. One process for each character, because the tools keep the player's
folder from the moment they are loaded. The market is played by made-up listings: nothing here goes online.

    python tests/report.py witch <folder of the player> <file for the answer>
"""
import contextlib, io, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
kind, where, dest = sys.argv[1:4]
os.environ['WRAECLASTR_PLAYER'] = where
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'display')]
import socket  # noqa: E402


def no_network(*a, **k): raise AssertionError('a tool wanted to go online during the tests')


socket.create_connection = no_network
import character, characters, core, draft, engine, gear, hunt, imports, loot_filter, now, play, prices, scout, share, slots, stall, totals, tree_scan, waystone, weapons, worth  # noqa: E402

out, times = {}, {}


@contextlib.contextmanager
def part(name):
    t = time.time()
    yield
    times[name] = round(time.time() - t, 1)


def said(tool, *args):
    """What a tool prints."""
    f = io.StringIO()
    f.reconfigure = lambda **_: None
    try:
        with contextlib.redirect_stdout(f): tool.main(list(args))
    except SystemExit as e: f.write(str(e))  # how a tool says that it cannot do it
    return f.getvalue()


WISH = dict(  # a line for each kind of player, in the slot where they would look for it: (slot, wishes, what it has to have, category, slot in an import, the good lines, runes)
    sorceress=('weapon', ['spell damage', 'cast speed'], {}, 'weapon.wand', 'Weapon', (('45% more Spell Damage', 'explicit.stat_586295982'), '12% increased Cast Speed'), ()),
    witch=('body armour', ['spirit', 'life'], {'spirit': 30}, 'armour.chest', 'BodyArmour', ('+48 to Spirit', '+88 to maximum Life', '+20% to Fire Resistance', '+22% to Cold Resistance'), ()),
    ranger=('offhand', ['to accuracy rating'], {}, 'armour.quiver', 'Offhand', ('+250 to Accuracy Rating', 'Adds 12 to 20 Physical Damage to Attacks', '+60 to maximum Life'), ()),
    warrior=('boots', ['reduced slowing potency of debuffs on you'], {'reduced slowing potency of debuffs on you': 15}, 'armour.boots', 'Boots', ('22% reduced Slowing Potency of Debuffs on You', '35% increased Movement Speed', '+140 to maximum Life', '+40% to Lightning Resistance', '+40% to Fire Resistance'), ('+15% to Lightning Resistance',)))
NEW = '#% increased Moon Cheese'  # a line of a patch that Path of Building does not know yet


def ring_market():
    """Three rings: a good one, a useless one, and a good one that costs more than anybody would pay."""
    good = ('+45 to maximum Life', '+28% to Fire Resistance', '+25% to Lightning Resistance', '+20% to Cold Resistance') if act < core.ENDGAME else ('+118 to maximum Life', '+42% to Fire Resistance', '+41% to Lightning Resistance', '+40% to Cold Resistance')
    return stall.Stall(*[stall.listing(n, 'accessory.ring', 'Iron Ring', 'Ring', lines, price) for n, lines, price in ((1, good, 1), (2, ('+10 to maximum Mana',), 1), (3, good, 900))])


def wish_market():
    """A piece with the wish and a line nobody knows, the same without the wish, and the wish on something that is far too high a level."""
    _, _, _, category, slot, good, runes = WISH[kind]; stall.known()['explicit.stat_77'] = NEW
    worn = next(i for i in c['equipment'] if i['inventoryId'] == slot); base = worn['baseType']
    make = lambda n, lines, **more: stall.listing(n, category, base, slot, [*lines, ('9' + NEW[1:], 'explicit.stat_77')], runes=runes, sockets=len(worn['sockets']), **more)
    return stall.Stall(make(1, good), make(2, ('+9 to maximum Mana',)), make(3, good, price=2, requirements=[dict(name='Level', values=[['99', 0]], displayMode=0)]))


c = play.folder(kind, where); source = imports.newest(); act, ahead = now.where(c)
with part('engine'):
    s = engine.run(source, act, [], skills=characters.BUILD[kind]['main_skills']); n = totals.numbers(c, character.class_of(c), act)
    out['engine'] = {k: s['stats'][k] for k in ('fire_res', 'cold_res', 'lightning_res', 'chaos_res', 'spirit', 'str', 'dex', 'int', 'life', 'es', 'armour', 'evasion', 'damage', 'minions')}; out['first'] = s['first']
    out['totals'] = dict(res=[r['real'] for r in n['resistances']], spirit=n['spirit'], attributes=n['attributes'][0]['have'])
with part('count'): out['trouble'] = now.count_again(); state = now.refresh()
out['state'] = {k: v for k, v in state.items() if k != 'map'}; out['own'] = len(state['map']['own'])
with open(core.NOW_MD, encoding='utf-8') as f: out['now_md'] = f.read()
out['now'] = said(now, '--peek')
with part('worth'): out['worth'] = said(worth)
with part('draft'): p, why = draft.draft(source, act); out['draft'] = dict(profile=p, why=why)
with part('filter'):
    try: out['filter'] = loot_filter.compose()
    except SystemExit as e: out['filter'] = dict(missing=str(e))
with part('aim'):
    a = weapons.weigh(source, ahead, slots.worn_in(c, 'weapon'), 'Weapon', gear.category('weapon', c), c['level'])
    out['aim'] = a and dict({k: v for k, v in a.items() if k != 'need'}, ways=weapons.corners(a))
with part('hunt'):
    prices.FILE = os.path.join(where, 'prices.json')
    core.write_json(prices.FILE, dict(at=9e12, league=prices.league(), divine=250, stack={}, uniques=[], missing=[]))
    me = scout.Me()
    def told(stall_, *words):
        hunt.write_json(hunt.SEEN, {}); hunt.call = s = stall_; f = scout.search(me, scout.arguments([*words, '--max', '20 exalted'])); front = f['front']
        return dict(names=[x['r']['item']['name'] for x in front], text=[scout.tell(me, x) for x in front], numbers=[x['n'] for x in front], unsure=[x['j']['unsure'] for x in front], broke=f['broke'], total=f['total'], asked=scout.told(f['spec'], f['least']), calls=s.calls)
    out['hunt'] = told(ring_market(), 'ring', '--sort', 'dearest'); slot, want, must, *_ = WISH[kind]
    out['wish'] = told(wish_market(), slot, '--ask', *[f'{w}={must.get(w, 1)}' for w in dict.fromkeys([*want, *must])])
    out['brief'] = scout.brief(me, slot); out['doubts'] = scout.doubts(me)
    out['nothing'] = told(stall.Stall(), slot, '--ask', *want)
with part('waystone'): out['waystone'] = said(waystone, 'Monsters deal 25% of Damage as Extra Lightning', 'Players have 20% less Recovery Rate of Life and Energy Shield', 'Something nobody has ever read', '--mods', '6', '--revives', '1')
with part('tree'): out['tree'] = said(tree_scan, '--points', '4')
with part('lines'): out['lines'] = said(tree_scan, '--lines', *[n.strip() for n in __import__('re').findall(r'^- ([^,\n]+), \d point', out['tree'], 8)[:2]])
with part('share'): out['share'] = share.code(source, act)[0]
out['times'] = times
core.write_text(dest, json.dumps(out, ensure_ascii=False, default=str))
print(kind, times)
