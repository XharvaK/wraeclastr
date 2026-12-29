#!/usr/bin/env python3
"""An item, both answers at once: is it better than what is worn, and what would it sell for? For the page while playing, and for the coach.

  coach.py verdict items.txt     the text the game copies (Ctrl+Alt+C), one item or many
  coach.py verdict --copy on     from now on every item copied in the game shows its verdict on the page by itself. --copy off ends that

With --copy on the page waits for the player to copy an item, with the game's own keys. It looks at the clipboard only when it changed while the game was
in front, keeps nothing that is not an item, and presses nothing. Whether it is worth wearing takes some seconds, the price two to six questions to the
market, 14 in five minutes together with the hunts. Windows only so far. Prices are what sellers ask, not what buyers paid.
"""
import argparse, os, re, sys, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import appraise, card, core, engine, gear, hunt, imports, now, prices, scout, spend, trends  # noqa: E402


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
    out = dict(verdict=row('VERDICT'), facts=row('FACTS'), numbers=[], catch=row('CATCH'))
    if not kept.get('m'): return out
    m, mine = kept['m'], engine.fresh(h.source, h.act); me = types.SimpleNamespace(stats=dict(first=mine.get('first'), now=m['now'], damage=mine.get('damage') or 0))
    return dict(out, numbers=spend.numbers(mine, m), table=scout.card_facts(me, scout.slim(m)), unread=m['unread'], before=hunt.shown(h.n), after=hunt.shown(kept['after']))


PICTURES = core.Mine('auto', 'pictures.json')  # {base: the address of its picture}, of everything the market showed so far
WORDS = {'WEAR IT': ('Wear it', 'up'), 'STASH IT': ('Stash it', 'keep'), 'A REAL CHOICE': ('Your choice', 'keep')}


def picture(x, h=None):
    """The address of its picture: a unique from the price list, any other from what is worn or was read on the market with the same base. None when nobody showed it yet."""
    if x['rarity'] == 'Unique': return (prices.load().get('pictures') or {}).get(f"{x['name']}, {x['base']}")
    base = x['it']['baseType']; name = (gear.base_of(x['it']) or {}).get('name') or base; c = h.c if h else {}
    near = [i for k in ('equipment', 'jewels') for i in c.get(k) or []] + [v['r']['item'] for v in hunt.remembered().values()]
    if appraise.PICTURES: core.write_json(PICTURES, {**core.read_json(PICTURES, {}), **appraise.PICTURES}); appraise.PICTURES.clear()
    kept = core.read_json(PICTURES, {}); return kept.get(name) or kept.get(base) or next((i.get('icon') for i in near if i.get('baseType') in (name, base) and i.get('rarity') != 'Unique'), None)


def summed(x, w, price, icon=None):
    """The card for the page: one word, the price, and what changes for the character. price: the card of appraise.judge, None while it is asked."""
    v = (w or {}).get('verdict', ''); key = next((k for k in WORDS if v.startswith(k)), None); p = price[1].partition(': ')[2] if price and len(price) > 1 else ''
    ask = re.match(r'(?:ASK|SELL ON THE EXCHANGE,) (.+?)(?: OR MORE.*)?$', p); start = re.search(r'the likes of it start at (.+?)\. A vendor', p); catches = [re.sub(r'^\w+: ', '', l) for l in (price or [])[2:] if l.startswith('CATCH')]
    forge = next((m[1] for l in catches if (m := re.match(r'runeforged ones ask (.+?), ', l))), None); of = re.search(r'\bFACTS: (more than \d+|\d+) (?:for sale|of that level)', '\n'.join(price or []))
    if key: word, tone = WORDS[key]
    elif price is None: word, tone = 'One moment', 'wait'
    elif ask: word, tone = 'Sell it', 'sell'
    elif forge: word, tone = 'Forge it?', 'keep'
    elif p.startswith('NOT WORTH'): word, tone = 'Vendor it', 'junk'
    elif p.startswith('IDENTIFY'): word, tone = 'Identify it', 'keep'
    else: word, tone = 'No price', 'junk'
    why = ''
    if key == 'WEAR IT' and 'after one travel passive' in v: why = 'After one travel passive: ' + v.partition('Attribute: ')[2].partition('.')[0]
    elif key and len(v) > len(key) + 2: why = v[len(key):].replace(' Say both sides and ask.', '').replace('better than what is worn, but not yet: ', '').lstrip(':. ').rstrip('.')
    elif v.startswith('SELL IT') and 'does nothing' not in v: why = 'Yours is better'
    elif v.startswith('KEEP'): why = 'About the same as yours'
    money = ask[1] if ask else forge if forge and not key else start[1] if start else ''
    note = 'Asking the market' if price is None else 'what runeforged ones ask' if forge and not key else (f'{of[1]} for sale' if of else '') if money else (p.partition('. ')[2] or p.partition(', ')[2]) if not p.startswith(('IDENTIFY', 'NOT WORTH')) else ''
    watch = ([w['catch']] if key and w['catch'] and not re.match(r'\w+ drops to \d+%', w['catch']) else []) + [l for l in catches if not l.startswith('runeforged')]  # the table has the resistances
    if x.get('rarity') == 'Unique' and (w or {}).get('unread'): watch.append('Not counted: ' + w['unread'][0])
    up = lambda t: t[:1].upper() + t[1:].rstrip('.')
    return dict(name=x['name'], base=x.get('base') if x.get('base') != x['name'] else '', rarity=x.get('rarity'), icon=icon, corrupted=bool(x.get('corrupted')), word=word, tone=tone, why=up(why), price=money, more=bool(ask and 'OR MORE' in p), note=note,
                coin=coin(money), facts=(w or {}).get('table') or [], before=(w or {}).get('before'), after=(w or {}).get('after'), watch=[up(short(l)) for l in watch][:2])


def short(text):
    """A catch in the words of the page: its first sentence, and no more of the explanation than fits a glance."""
    text = re.sub(r', \d+% is what .+? asks for', '', text.partition('. ')[0]); text = re.sub(r', (?:so that is what|that is a hope).*$', '', text); return re.sub(r', so (?:go down slowly|less than that).*$', '', text)


def coin(price):
    """The file of the orb a price is in."""
    word = price.split()[-1] if price else ''; return core.read_json(os.path.join(core.DATA, 'icons', 'index.json'), {}).get(f'{word} Orb')


def orb(x):
    """The card for what stacks and has a price: what all of it is worth, each, and which way it goes. None for anything else."""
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
    money = said(n * ex); up = lines and lines[-1].startswith(('Up', 'Down')); way = lines.pop() if up else ''
    return dict(name=f"{f'{n} x ' if n > 1 else ''}{x['name']}", base='', rarity='', icon=core.read_json(os.path.join(core.DATA, 'icons', 'index.json'), {}).get(x['name']), word='', tone='sell', why=way, price=money, more=False, note=', '.join(lines) or 'On the currency exchange', coin=coin(money), facts=[], watch=[])


def show(card_, first=None):
    """On the page, a card of summed() or orb(), or two plain words. first: the id of the card this one brings up to date, so that a card the player closed stays closed."""
    i = first or f'item:{time.time():.2f}'; core.write_json(now.COPIED, dict(card_, id=i, at=time.time())); return i


def look(text, put=show):
    """A copied item, onto the page: first whether to wear it, then with the price."""
    found = appraise.read(text)
    if not found: return
    x = found[0]; w = None
    if known := orb(x): put(known); return
    h, slot = None, slot_of(x); i = put(dict(summed(x, None, None, picture(x)), note='Is it better than yours?' if slot else 'Asking the market'))
    try: h = card.Hero(); w = wear(h, x)
    except (card.Unknown, engine.Trouble): pass  # the price is still worth something
    put(summed(x, w, None, picture(x, h)), i)
    try:
        if time.time() - prices.load()['at'] > 86400: prices.fetch()
        said = appraise.judge(x); put(summed(x, w, said, picture(x, h)), i)
    except (hunt.Stop, SystemExit, OSError) as e:
        c = summed(x, w, None, picture(x, h)); wait = re.search(r'possible in (\d+ minutes?)', str(e))
        put(dict(c, word='No price yet' if c['tone'] == 'wait' else c['word'], tone='junk' if c['tone'] == 'wait' else c['tone'], note=f'The market needs a pause, copy it again in {wait[1]}' if wait else 'The market does not answer'), i)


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
