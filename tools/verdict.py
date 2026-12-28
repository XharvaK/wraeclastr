#!/usr/bin/env python3
"""An item, both answers at once: is it better than what is worn, and what would it sell for? For the page while playing, and for the coach.

  coach.py verdict items.txt     the text the game copies (Ctrl+Alt+C), one item or many
  coach.py verdict --copy on     from now on every item copied in the game shows its verdict on the page by itself. --copy off ends that

With --copy on the page waits for the player to copy an item, with the game's own keys. It looks at the clipboard only when it changed while the game was
in front, keeps nothing that is not an item, and presses nothing. Whether it is worth wearing takes some seconds, the price two to four questions to the
market, 14 in five minutes together with the hunts. Windows only so far. Prices are what sellers ask, not what buyers paid.
"""
import argparse, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import appraise, card, core, engine, gear, hunt, imports, now, prices, spend, trends  # noqa: E402


def slot_of(x):
    """The word for the slot it would go into, None for what nobody wears."""
    b = gear.base_of(x['it'])
    if not b or x['rarity'] not in ('Rare', 'Magic', 'Unique', 'Normal'): return None
    if b['type'] in gear.OFFHANDS: return 'offhand'
    return next((w for w, v in gear.SLOTS.items() if v[1] == b['type']), None) or ('weapon' if gear.weapon_type(b) else None)


def wear(h, x):
    """dict(verdict, facts, numbers, catch) for this character, None when it is nothing to wear."""
    slot = slot_of(x)
    if not slot or x['hidden']: return None
    b, text = gear.base_of(x['it']), x['text']; mine = core.profile()['build']
    if slot == 'weapon' and mine['weapon'] and gear.weapon_type(b) not in mine['weapon']: return dict(verdict='', facts='', numbers=[], catch='')  # another kind of weapon is another build
    q, lv = re.search(r'^Quality: \+(\d+)%', text, re.M), re.search(r'^Requires: Level (\d+)', text, re.M); kept = {}
    said = card.item(h, slot, [l['text'] for l in x['lines']], b['name'], int(q[1]) if q else 0, int(lv[1]) if lv else None, x['name'], x['rarity'] == 'Unique', x['sockets'], kept)
    row = lambda name: next((l.partition(': ')[2] for l in said.split('\n') if l.startswith(name + ':')), '') or next((said.split('\n')[n + 1][4:] for n, l in enumerate(said.split('\n')) if l == name + ':'), '')
    return dict(verdict=row('VERDICT'), facts=row('FACTS'), numbers=spend.numbers(engine.fresh(h.source, h.act), kept['m']) if kept.get('m') else [], catch=row('CATCH'))


def summed(x, w, price):
    """(the title, the lines) for the page. price: the card of appraise.judge, None while it is asked."""
    name = x['name']; v = (w or {}).get('verdict', ''); word = v.partition(':')[0].partition('.')[0]; p = price[1].partition(': ')[2] if price and len(price) > 1 else ''
    ask = re.match(r'(?:ASK|SELL ON THE EXCHANGE,) (.+?)(?: OR MORE.*)?$', p)
    keep = word.startswith(('WEAR IT', 'STASH IT', 'A REAL CHOICE'))
    if keep: title = f"{name}: {'wear it' if word.startswith('WEAR') else 'stash it' if word.startswith('STASH') else 'your choice'}"
    elif price is None: title = f'{name}: one moment'
    elif ask: title = f"{name}: sell it, {ask[1]}{' or more' if 'OR MORE' in p else ''}"
    elif p.startswith('NOT WORTH'): title = f'{name}: junk' + (' as it is' if any('runeforged ones ask' in l for l in price) else '')
    elif p.startswith('IDENTIFY'): title = f'{name}: identify it first'
    else: title = f'{name}: no price'
    lines = []
    if keep: lines += [v[len(word):].replace(' Say both sides and ask.', '').lstrip(':. ')] if len(v) > len(word) + 2 else []
    if keep or word.startswith('KEEP'): lines += [', '.join(w['numbers'][:2])] if w['numbers'] else [w['facts'].partition('. ')[0]] if w['facts'] else []
    if keep and w['catch']: lines.append(w['catch'])
    if not keep and v: lines.append('Yours is better' if word.startswith('SELL IT') else 'About the same as yours')
    if price is None: lines.append('Asking the market for the price')
    elif keep: lines.append(f'It would sell for {ask[1]}' if ask else 'The market has no price for it')
    elif p.startswith('NOT WORTH'): lines.append('A vendor or a Salvage Bench')
    elif not ask and not p.startswith('IDENTIFY'): lines.append(p.partition('. ')[2] or p.partition(', ')[2] or 'Nobody sells anything like it')
    elif ask and price[2:]: lines.append(re.sub(r'^FACTS: ', '', price[2]).partition('. ')[0])
    if price: lines += [re.sub(r'^\w+: ', '', l) for l in price[2:] if l.startswith('CATCH')]
    return title, [l[0].upper() + l[1:].rstrip('.') for l in lines if l][:5]


def orb(x):
    """(the title, the lines) for what stacks and has a price: what all of it is worth, each, and which way it goes. None for anything else."""
    p = prices.load(); one = p['stack'].get(x['name'])
    if not one or x['rarity'] in ('Rare', 'Magic', 'Unique'): return None
    chaos = (p['stack'].get('Chaos Orb') or [0])[0]; num = lambda v: f'{v:,.1f}'.replace('.0', '') if v < 100 else f'{v:,.0f}'
    def said(ex):  # never in itself: a Divine is so many Exalted, an Exalted so much of a Chaos
        if p['divine'] and ex >= p['divine'] and x['name'] != 'Divine Orb': return num(ex / p['divine']) + ' Divine'
        return num(ex / chaos) + ' Chaos' if x['name'] == 'Exalted Orb' and chaos and ex >= chaos else num(ex) + ' Exalted' if ex >= .1 else 'less than 0.1 Exalted'
    n, ex, vol = x['stack'], one[0], one[1]; week = [v for v in trends.week_of(x['name'])]; lines = [f'{said(ex)} each'] if n > 1 and x['name'] != 'Exalted Orb' else []
    if all(week) and x['name'] != 'Divine Orb':
        change = round(100 * (week[-1] / week[0] - 1)); way = trends.signal(week)
        lines.append((f"{'Up' if change > 0 else 'Down'} {abs(change)}% against the Divine in a week" if change else 'The same against the Divine as a week ago') + {'sell': ', so sell it now', 'buy': ', so keep it for now'}.get(way, ''))
    if vol < 20: lines.append('Hardly anybody buys it, so it may take a while')
    return f"{f'{n} x ' if n > 1 else ''}{x['name']}: {said(n * ex)}", lines or ['On the currency exchange']


def show(title, lines, first=None):
    """On the page. first: the id of the card this one brings up to date, so that a card the player closed stays closed."""
    i = first or f'item:{time.time():.2f}'; core.write_json(now.COPIED, dict(id=i, at=time.time(), title=title, lines=lines or [title])); return i


def look(text, put=show):
    """A copied item, onto the page: first whether to wear it, then with the price."""
    found = appraise.read(text)
    if not found: return
    x = found[0]; w = None
    if known := orb(x): put(*known); return
    i = put(f"{x['name']}: one moment", ['Is it better than yours?' if slot_of(x) else 'Looking for its price'])
    try: w = wear(card.Hero(), x)
    except (card.Unknown, engine.Trouble): pass  # the price is still worth something
    put(*summed(x, w, None), i)
    try:
        if time.time() - prices.load()['at'] > 86400: prices.fetch()
        put(*summed(x, w, appraise.judge(x)), i)
    except (hunt.Stop, SystemExit, OSError) as e:
        title, lines = summed(x, w, None); put(title.replace(': one moment', ': no price yet'), [l for l in lines if not l.startswith('Asking')] + [f'The market does not answer: {e}'[:110]], i)


def main(argv=None):
    core.utf8(); ap = argparse.ArgumentParser(prog='coach.py verdict', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file', nargs='?'); ap.add_argument('--copy', choices=('on', 'off')); a = ap.parse_args(argv)
    if a.copy:
        if a.copy == 'on' and not core.WINDOWS: raise SystemExit('Watching for a copied item only works in Windows so far.')
        s = core.settings(); core.save_settings({**s, 'item': {**s['item'], 'copy': a.copy == 'on'}})
        return print('An item copied in the game (Ctrl+Alt+C on it) shows its verdict on the page now, while the page is open.' if a.copy == 'on' else 'Copied items are left alone.')
    if not core.ready(): raise SystemExit(core.not_ready())
    try: text = open(a.file, encoding='utf-8-sig').read() if a.file else sys.stdin.buffer.read().decode('utf-8-sig')
    except OSError as e: raise SystemExit(f'That file cannot be read: {e}')
    items = appraise.read(text)
    if not items: raise SystemExit('No item in there. The game copies one with Ctrl+Alt+C, it starts with "Item Class:".')
    imports.save(); h = card.Hero()
    if time.time() - prices.load()['at'] > 86400: prices.fetch()
    for n, x in enumerate(items):
        try: w = wear(h, x)
        except (card.Unknown, engine.Trouble) as e: w = dict(verdict=f'NOT MEASURED: {e}', facts='', numbers=[], catch='')
        print(f"{x['name']}, {x['base']}")
        if w and w['verdict']: print(f"  FOR THIS CHARACTER: {w['verdict']}\n  {'; '.join(w['numbers']) or w['facts']}" + (f"\n  CATCH: {w['catch']}" if w['catch'] else ''))
        try: print('\n'.join('  ' + l.replace('VERDICT', 'PRICE') for l in appraise.judge(x)[1:]) + '\n', flush=True)
        except hunt.Stop as e: return print(f'  PRICE: {e} {len(items) - n} of {len(items)} are still open.')


if __name__ == '__main__': main()
