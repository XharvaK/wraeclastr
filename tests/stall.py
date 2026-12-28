"""A pretend market. It judges a search the way the trade site does (tried on the real one on Dec 24, 2026), so a search in the wrong place finds
nothing here too, without an error. It knows nothing of market.py: what it goes by is the site's own list of lines, as Path of Building has it.
Every seller and item is invented.
"""
import copy, re

import characters

TOTAL = {'pseudo_total_life': r'\+(\d+) to maximum Life', 'pseudo_total_mana': r'\+(\d+) to maximum Mana', 'pseudo_increased_movement_speed': r'(\d+)% increased Movement Speed'}
PRINTED = dict(ar='Armour', ev='Evasion Rating', es='Energy Shield', ward='Runic Ward', block='Block chance', spirit='Spirit')
_known = {}


def known():
    """{id: words} of everything the site has a number for."""
    if not _known:
        import build
        lua = build.Lua()
        _known.update({e['id']: e['text'] for g in lua.python(lua.file('TradeSiteStats.lua')) for e in g['entries']})
    return _known


def plain(line): return re.sub(r'[+-]?\d+(?:\.\d+)?', '#', line).replace('+#', '#')


def id_of(line, kind='explicit'):
    """The first id the site has for those words. "15% reduced" is filed under "increased"."""
    for text in (plain(line), plain(line).replace(' reduced ', ' increased ')):
        for i, t in known().items():
            if i.startswith(kind + '.') and t.replace(' (Local)', '').replace('+#', '#') == text: return i
    raise AssertionError(f'the site has no {kind} line like "{line}"')


def listing(n, category, base, slot, lines=(), price=1, currency='exalted', runes=(), implicit=(), **more):
    """One item for sale. lines: words, or (words, id) where the site has several ids for them."""
    said = lambda xs, kind: [dict(description=x if isinstance(x, str) else x[0], hash='stat.' + (id_of(x, kind) if isinstance(x, str) else x[1])) for x in xs]
    it = characters.worn(base, slot, (), name=f'Find {n}', sockets=more.pop('sockets', 0))
    it.update(explicitMods=said(lines, 'explicit'), implicitMods=said(implicit, 'implicit'), runeMods=[dict(description=x, hash='stat.' + id_of(x, 'rune')) for x in runes], **more)
    for name, k in (('Evasion Rating', r'\+(\d+) to Evasion Rating'), ('Energy Shield', r'\+(\d+) to maximum Energy Shield'), ('Armour', r'\+(\d+) to Armour')):  # printed is what the item has with its own lines
        head = next((p for p in it['properties'] if p['name'] == name), None)
        if head: head['values'][0][0] = str(int(head['values'][0][0]) + sum(int(m[1]) for m in (re.fullmatch(k, m['description']) for m in it['explicitMods']) if m))
    return dict(id=f'id{n}', category=category, item=it, listing=dict(price=dict(amount=price, currency=currency)))


def words(it): return [m['description'] for k in ('implicitMods', 'explicitMods', 'runeMods', 'enchantMods') for m in it.get(k) or []]


def number(it, i):
    """What the site has for one id on one item, None when the item does not have it."""
    kind, name = i.split('.', 1)
    if kind == 'pseudo':
        if name in TOTAL: found = [int(m[1]) for m in (re.fullmatch(TOTAL[name], x) for x in words(it)) if m]
        else:
            what = name.replace('pseudo_total_', '').replace('_resistance', ''); every = dict(attributes=('strength', 'dexterity', 'intelligence'), elemental=('fire', 'cold', 'lightning')).get(what, (what,))
            found = [int(m[1]) * sum(w in m[2].lower() or 'all attributes' in m[2].lower() and w in ('strength', 'dexterity', 'intelligence') for w in every) for m in (re.fullmatch(r'\+(\d+)%? to (.+)', x) for x in words(it)) if m]
        return sum(found) or None
    found = []
    for k in ('implicitMods', 'explicitMods', 'runeMods', 'enchantMods'):
        for m in it.get(k) or []:
            has = m['hash'][5:]
            if has != i and not (kind == 'explicit' and has in (f'fractured.{name}', f'desecrated.{name}')): continue  # "explicit" finds those two as well
            n = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', m['description'])]
            found.append((sum(n) / len(n) if n else 1) * (-1 if ' reduced ' in m['description'] and ' increased ' in known()[i] else 1))
    return sum(found) if found else None


def printed(it, f):
    p = {x['name']: str(x['values'][0][0]) for x in it['properties']}
    if f == 'crit': return float(p.get('Critical Hit Chance', '0').rstrip('%'))
    if f == 'rune_sockets': return sum(s['type'] == 'rune' for s in it['sockets'])
    if f.endswith('dps'):
        hits = {k: sum(map(int, v.split('-'))) / 2 for k, v in p.items() if k.endswith(' Damage') and '-' in v}
        return float(p.get('Attacks per Second', 0)) * sum(v for k, v in hits.items() if f == 'dps' or (k == 'Physical Damage') == (f == 'pdps')) or None
    v = p.get(PRINTED[f]); return int(re.sub(r'\D', '', v)) if v else None


def within(n, value): return n is not None and value.get('min', n) <= n <= value.get('max', n)


class Stall:
    """Takes the place of hunt.call. calls: every (method, path, body) it was asked. lines: what the site says when it is asked for its list."""
    def __init__(self, *stock, lines=()): self.stock, self.calls, self.lines, self.links = stock, [], lines, 0

    def fits(self, x, q):
        it, f, price = x['item'], {k: v['filters'] for k, v in q['filters'].items()}, x['listing']['price']
        if any(k not in ('type_filters', 'trade_filters', 'req_filters', 'equipment_filters', 'misc_filters') for k in f): raise AssertionError(f'the site has no such filters: {list(f)}')
        kind = f.get('type_filters', {})
        if 'category' in kind and kind['category']['option'] != x['category'] or 'type' in q and q['type'] != it['baseType'] or 'name' in q and q['name'] != it['name']: return False
        if 'option' in f['trade_filters']['price'] and f['trade_filters']['price']['option'] != price['currency'] or not within(price['amount'], {k: v for k, v in f['trade_filters']['price'].items() if k != 'option'}): return False
        if not all(within(printed(it, k), v) for k, v in f.get('equipment_filters', {}).items()): return False
        if 'corrupted' in f.get('misc_filters', {}) and bool(it.get('corrupted')) != (f['misc_filters']['corrupted']['option'] == 'true'): return False
        asks = {r['name'].lower().replace('level', 'lvl'): int(r['values'][0][0]) for r in it['requirements']}
        limits = f.get('req_filters', {})
        if {'str', 'dex', 'int'} & set(limits) and not {'str', 'dex', 'int'} & set(asks): return False  # what asks for no Attribute at all is hidden by such a limit: every ring
        if not all(within(asks.get(k, 0), v) for k, v in limits.items()): return False  # what asks for one of them counts as asking for 0 of the others
        for g in q['stats']:
            hits = [within(number(it, s['id']), s.get('value', {})) for s in g['filters']]
            if g['type'] not in ('and', 'count'): raise AssertionError('the site refuses that without a login: Query is too complex')
            if not (all(hits) if g['type'] == 'and' else sum(hits) >= g['value']['min']): return False
        return True

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, copy.deepcopy(body)))
        if path.endswith('/data/stats'): return dict(result=list(self.lines))
        if method == 'GET': return dict(result=[dict(id=x['id'], item=x['item'], listing=x['listing']) for x in self.stock if x['id'] in re.split(r'[/,?]', path)])
        q, (by, way) = body['query'], next(iter(body['sort'].items()))
        assert q['status']['option'] == 'securable', 'instant buyout only'
        assert sum(len(g['filters']) for g in q['stats']) <= 20, 'Query is too complex'  # 19 passed and 21 did not, on Dec 28, 2026
        for g in q['stats']:
            for s in g['filters']: assert s['id'] in known(), f"the site does not know {s['id']}"
        found = [x for x in self.stock if self.fits(x, q)]
        at = lambda x: x['listing']['price']['amount'] if by == 'price' else number(x['item'], by[5:]) if by.startswith('stat.') else printed(x['item'], by)
        found.sort(key=lambda x: (at(x) is None, (at(x) or 0) * (1 if way == 'asc' else -1)))
        self.links += 1
        return dict(id=f'S{self.links}', result=[x['id'] for x in found], total=len(found))

    def searches(self): return [b for m, _, b in self.calls if m == 'POST']
