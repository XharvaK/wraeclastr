#!/usr/bin/env python3
"""Two pieces that are good together, for example gloves and boots: one brings the damage, the other brings back what the first one takes away.

  coach.py pair gloves boots --max "10 divine"      out of what the last hunts for both have read. It reads nothing new, so hunt each of them first

Every listing is judged alone, about twenty of each kind go on, all of those are put together two at a time, and the engine measures the best of them.
A pair is only shown when it is clearly better for the price of both, and when it is also clearly better than the best single piece for the rest of the
price. So two small steps can add up, and no piece rides along. The money has to be there for both before the first one is bought.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adapt, character, core, engine, facts, gear, hunt, imports, mend, now, prices, slots, totals, worth  # noqa: E402

EACH, MEASURED = 10, 36   # by each of two orders that many of a kind, and that many pairs for the engine
FEW = 8                   # with fewer listings than that a pair would be luck
AS_GOOD = 1.25            # another listing for up to that many times the price can stand in when one is sold


def single(c, cls, ahead, before, spec, r, qid):
    """One listing judged alone, with what a pair needs to know. None when it can never be worn."""
    slot = gear.SLOTS[spec['slot']][0]; worn = slots.worn_in(c, spec['slot'])
    r = dict(r, item=dict(r['item'], inventoryId=slot, x=(worn or {}).get('x', 0), y=(worn or {}).get('y', 0)))
    j, cost = hunt.mended(c, cls, ahead, before, worn, r['item'], slot, spec), hunt.in_exalted((r.get('listing') or {}).get('price') or {})
    if isinstance(j, str) or not cost or j['lost']: return None
    fit, extra, _ = mend.with_sockets(r['item'], worn); a, b = worth.score(worn or {}, resist=False), worth.score(fit, resist=False)
    return dict(r=r, q=qid, j=j, slot=slot, price=cost, cost=cost + j['extra'], fit=fit, extra=extra, plain=worth.total(b[0] - a[0], b[1] - a[1]) + b[2] - a[2])


def candidates(rows, top):
    """The ones worth putting together: the best with their resistances and the best without, because the other piece may bring those."""
    out = {}
    for of in (lambda x: x['j']['score'], lambda x: x['plain']):
        for x in sorted(rows, key=lambda x: hunt.asks(x['cost'], top) - of(x))[:EACH]: out[x['r']['id']] = x
    return list(out.values())


def together(c, cls, ahead, before, a, b, spec):
    """Both put on, with the runes that close what is still open. None when that cannot be worn or paid."""
    if a['r']['id'] == b['r']['id'] or a['price'] + b['price'] + a['extra'] + b['extra'] > spec['max']: return None
    on = hunt.put_on(hunt.put_on(c, a['fit'], a['slot']), b['fit'], b['slot']); after = totals.numbers(on, cls, ahead); fit, cost, runes = [a['fit'], b['fit']], a['price'] + a['extra'] + b['price'] + b['extra'], None
    if after['spirit']['spare'] < min(0, before['spirit']['spare']): return None
    had = totals.shortages(before); short = {k: n for k, n in totals.shortages(after).items() if n > had.get(k, 0)}
    if sum(short.values()) > hunt.ONE_NODE: return None
    if mend.gaps(before, after):
        found = mend.close(on, a['slot'], before, after, hunt.spare_money(spec))
        if not found or cost + found['cost'] > spec['max']: return None
        after = totals.numbers(hunt.with_change(on, found['changed']), cls, ahead); cost += found['cost']; runes = mend.said(found)
        if mend.gaps(before, after): return None
        fit = [found['changed'].pop(x['slot'], x['fit']) for x in (a, b)] + list(found['changed'].values())
    warn = [f'{n} {k} short' for k, n in short.items()] + ([f'counted with {runes}'] if runes else [])
    return dict(a=a, b=b, fit=fit, cost=cost, after=hunt.shown(after), guess=a['plain'] + b['plain'] + hunt.resists(before, after, worth.load().get('per', {})),
                j=dict(gap=max(short.values(), default=0), lost=[], warn=warn, liked=a['j']['liked'] + b['j']['liked']))


def good(pairs, alone, top):
    """The measured pairs that are clearly better for their price, and clearly better than every single piece for what they cost more. The best first."""
    def pays(p): return all(hunt.total_of(p['j']) - hunt.total_of(s['j']) >= hunt.asks(p['cost'] - s['cost'], top) for s in alone if s['cost'] <= p['cost'])
    return sorted((p for p in pairs if hunt.real(p['j'], p['cost'], top) and pays(p)), key=lambda p: hunt.asks(p['cost'], top) - hunt.total_of(p['j']))


def backups(x, rows):
    """How many other listings could stand in for this one, by the estimate, when it is sold."""
    return sum(y is not x and y['plain'] >= x['plain'] - hunt.NEAR and y['j']['score'] >= x['j']['score'] - hunt.NEAR and y['price'] <= AS_GOOD * x['price'] for y in rows)


def order(p, rows):
    """[(piece, how many could stand in)], the one to buy first in front: the one that is harder to replace, so that nobody is left with half a purchase."""
    return sorted(((x, backups(x, rows[x['slot']])) for x in (p['a'], p['b'])), key=lambda x: (x[1], not hunt.whole(x[0]['j'])))


def look(first, second, most=None):
    """dict(note, cards, pair, single, rows). Four calls to the market at most, to see whether both are still there."""
    hunt.allowed(); imports.save(); source = imports.newest()
    if not source: raise hunt.Stop('There is no import of this character yet.')
    c = character.load(source); act, ahead = now.where(c); cls = character.class_of(c)
    adapt.refresh(); worth.measure(source, act, ahead); before = totals.numbers(c, cls, ahead)
    specs = [hunt.read_spec({k: v for k, v in dict(slot=s, max=most).items() if v}, c, act) for s in (first, second)]; top = specs[0]['max']; rows = {}
    if specs[0]['slot'] == specs[1]['slot'] or 'jewel' in (specs[0]['slot'], specs[1]['slot']): raise hunt.Stop('A pair needs two different slots, and no jewels.')
    for s in specs:
        found = [x for x in (single(c, cls, ahead, before, s, r, q) for r, q in hunt.recalled(s, c, {}, set())) if x]
        if len(found) < FEW: raise hunt.Stop(f"Only {len(found)} {hunt.gear.called(s['category'])} from the last two hours can be worn, too few to put pairs together. First: {core.CMD} hunt {s['slot']} --max \"{s['top']}\"")
        rows[gear.SLOTS[s['slot']][0]] = found
    few = [candidates(x, top) for x in rows.values()]
    pairs = [p for a in few[0] for b in few[1] if (p := together(c, cls, ahead, before, a, b, specs[0]))]
    pairs = sorted(pairs, key=lambda p: hunt.asks(p['cost'], top) - p['guess'])[:MEASURED]
    alone = list({x['r']['id']: x for p in pairs for x in (p['a'], p['b'])}.values())
    for x, m in zip([*pairs, *alone], engine.try_on(source, ahead, [*(p['fit'] for p in pairs), *(x['j']['fit'] for x in alone)], True)):
        x['j'].update(tried=m and {k: m[k] for k in engine.TRIED}, facts=facts.told((m['damage'],), m['seen']) + m['more'] + facts.heavy(m['seen']) if m else [])
    pairs = [p for p in pairs if p['j']['tried']]; alone = [x for x in alone if x['j']['tried'] and hunt.whole(x['j'])]
    words, out = f"{specs[0]['slot']} and {specs[1]['slot']}", dict(rows=rows, tried=len(pairs), pairs=pairs, cards=[], pair=None, before=before, single=max(alone, key=lambda x: hunt.total_of(x['j']) - hunt.asks(x['cost'], top), default=None))
    out['title'] = f'{words.capitalize()} together'
    for p in good(pairs, alone, top)[:3]:
        if hunt.wait_for(2) > 60: break
        cards = []
        for n, (x, more) in enumerate(order(p, rows)):
            link, matched = hunt.exact_link(x['r'])
            if matched == 0: hunt.forget(x['r']['id'])
            if matched != 1 or not link: break
            x['j']['warn'] = list(x['j']['warn']) + ([] if hunt.whole(x['j']) else ['not good alone, so it stays in the stash until both are there'])
            cards.append(dict(hunt.card(x['r'], x['j'], link, x['q']), after=None, also=[f"{more or 'No'} other{'s' if more != 1 else ''} like it if it is gone"], why='Buy this one first' if not n else 'Then this one', instead=None, backups=more, slot=x['slot']))
        if len(cards) == 2: out.update(cards=cards, pair=p); break
    if out['pair']:
        p = out['pair']; extra = p['cost'] - p['a']['price'] - p['b']['price']
        out['note'] = f"Both together, for {p['cost']:.0f} Exalted" + (f' with {extra:.0f} of it for runes and sockets' if extra >= .5 else '') + f": {', '.join(p['j']['facts'][:3])}"
    else:
        best = out['single']; alone_ = best and hunt.real(best['j'], best['cost'], top)
        out['note'] = f"No {words} up to {specs[0]['top']} are clearly better together" + (f". {best['r']['item'].get('name')} alone is the better buy" if alone_ else '. Keep yours') + '.'
    return out


def money(n):
    divine = prices.load()['divine']; return f'{n / divine:.1f} Divine' if divine and n >= divine else f'{n:.0f} Exalted'


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py pair', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('first'); ap.add_argument('second'); ap.add_argument('--max'); a = ap.parse_args(argv)
    try: f = look(a.first, a.second, a.max)
    except hunt.Stop as e: raise SystemExit(str(e))
    print(f"{' and '.join(str(len(x)) for x in f['rows'].values())} listings from the last hunts, {f['tried']} pairs measured.")
    if adapt.now()['why']: print(f"How safety counts: {adapt.now()['why']}.")
    print(f['note'])
    if not f['cards']:
        for p in sorted(f['pairs'], key=lambda p: -hunt.total_of(p['j']))[:3]: print(f"  closest: {p['a']['r']['item'].get('name')} and {p['b']['r']['item'].get('name')}, {p['cost']:.0f} Exalted, {', '.join(p['j']['facts']) or 'nothing that can be measured'}")
        return
    core.write_json(now.MARKET, {'id': f'market:{time.time():.0f}', 'at': time.time(), 'title': f['title'], 'note': f['note'], 'worn': None, 'wears': hunt.wears(None), 'before': hunt.shown(f['before']), 'cards': f['cards'],
                                'pair': dict(price=money(f['pair']['cost']), facts=f['pair']['j']['facts'], after=f['pair']['after'], warn=f['pair']['j']['warn'])}, indent=1)
    if f['pair']['j']['warn']: print('Watch out: ' + ', '.join(f['pair']['j']['warn']))
    for n, k in enumerate(f['cards'], 1):
        print(f"\n{n}. {k['why']}: {k['name']}, {k['base']}, {k['price']}{', CORRUPTED' if k['corrupted'] else ''}. {k['backups']} other listings could stand in for it\n   alone: {', '.join(k['facts']) or 'nothing that can be measured'}"
              + (f"; watch out: {', '.join(k['warn'])}" if k['warn'] else '') + f"\n   {'; '.join(k['mods'])}\n   {k['link']}")
    print(f'\nBoth are on the page. {core.name()} needs the money for both before buying the first. Is the first one gone? Then do not buy the second, and search again. Only the player clicks and buys.')


if __name__ == '__main__': main()
