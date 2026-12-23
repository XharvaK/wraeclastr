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
import character, characters, core, draft, engine, hunt, imports, loot_filter, now, play, prices, share, totals, tree_scan, waystone, worth  # noqa: E402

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


def market(slot, base, better, worse):
    """The trade site in three listings: a good one, a useless one and a good one that costs more than anybody would pay."""
    calls = []
    make = lambda k, lines, amount: dict(id=f'id{k}', item=dict(characters.worn(base, slot, lines, name=f'Find {k}'), explicitMods=[dict(description=x, hash='stat.explicit.stat_1') for x in lines]), listing=dict(price=dict(amount=amount, currency='exalted')))
    stock = [make(1, better, 1), make(2, worse, 1), make(3, better, 900)]

    def call(method, path, body=None):
        calls.append([method, path, body])
        if method != 'POST': return dict(result=[x for x in stock if x['id'] in path])
        price = body['query']['filters']['trade_filters']['filters']['price']
        if 'min' in price: return dict(id='exact', result=['id1'], total=1)
        return dict(id='Q', result=[x['id'] for x in stock if x['listing']['price']['amount'] <= price.get('max', 1e9)], total=3)
    hunt.call = call
    return calls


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
with part('hunt'):
    core.write_json(prices.FILE, dict(at=9e12, league=prices.league(), divine=250, stack={}, uniques=[], missing=[]))
    good = ('+45 to maximum Life', '+28% to Fire Resistance', '+25% to Lightning Resistance', '+20% to Cold Resistance') if act < core.ENDGAME else ('+118 to maximum Life', '+42% to Fire Resistance', '+41% to Lightning Resistance', '+40% to Cold Resistance')
    calls = market('Ring', 'Iron Ring', good, ('+10 to maximum Mana',))
    f = hunt.hunt(dict(slot='ring')); out['hunt'] = dict(cards=f['cards'], note=f['note'], spec=f['spec'], calls=calls)
with part('waystone'): out['waystone'] = said(waystone, 'Monsters deal 25% of Damage as Extra Lightning', 'Players have 20% less Recovery Rate of Life and Energy Shield', 'Something nobody has ever read', '--mods', '6', '--revives', '1')
with part('tree'): out['tree'] = said(tree_scan, '--points', '4')
with part('share'): out['share'] = share.code(source, act)[0]
out['times'] = times
with open(dest, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, default=str)
print(kind, times)
