"""The passives of the Genesis Tree of Breach, all four wombs, with the shortest way to each of them.

  coach.py db genesis currency                 the notables of a womb (currency, amulet, ring, belt), the nearest first
  coach.py db genesis belt --grep minion       only those with that word
  coach.py db path "Complete Refinement"       the way there from the womb, point by point

They come from the wiki's own table in one request, together with the wiki copy (coach.py wiki --download or --update), and stay in data/wiki on this PC.
"""
import collections, html, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402

FILE = os.path.join(core.WIKI, 'genesis.json')
PREFIX, WOMBS = 'BrequelTree', dict(Currency='currency', Amulets='amulet', Rings='ring', Belts='belt')
GIFTS = dict(currency='Lavish', amulet='Ornate', ring='Signet', belt='Banded')
FIELDS = 'id,name,is_notable,is_multiple_choice_option,stat_text,connections'
_kept = {}


def clean(text):
    """One stat a line. A line that goes on in small letters, or after a small word, belongs to the one before it."""
    t = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', html.unescape(text or '')).replace("''", '')
    out = []
    for line in filter(None, (re.sub(r'\s+', ' ', x).strip() for x in re.split(r'(?i)<br\s*/?>', t))):
        if out and (line[0].islower() or re.search(r' (when|or|and|of|to|with)$', out[-1])): out[-1] += ' ' + line
        else: out.append(line)
    return out


def read(rows):
    """{id: dict(womb, name, stats, notable, links, choices)} of the rows of the wiki. Passives without a line to another one are left overs and not in the game."""
    nodes, options = {}, collections.defaultdict(list)
    for r in rows:
        m = re.match(PREFIX + r'([A-Za-z]+?)(Slot|\d+)([a-z]?)_*$', r['id'])
        if not m or m[1] not in WOMBS: continue
        name = html.unescape(r['name'] or '')
        if r['is notable'] != '1' and (r['is multiple choice option'] == '1' or m[3]): options[PREFIX + m[1] + m[2]].append(name.split(': ')[-1]); continue
        nodes[r['id'].rstrip('_')] = dict(womb=WOMBS[m[1]], name=name, stats=clean(r['stat text']), notable=r['is notable'] == '1', start=m[2] == 'Slot', links=[c.strip().rstrip('_') for c in (r['connections'] or '').split(',') if c.strip()])
    for i, n in nodes.items():
        n['choices'] = options.get(i, [])
        for c in n['links']:
            if c in nodes and i not in nodes[c]['links']: nodes[c]['links'].append(i)
    for n in nodes.values(): n['links'] = sorted({c for c in n['links'] if c in nodes})
    return {i: n for i, n in nodes.items() if n['links']}


def update(say=core.say):
    import wiki
    rows = []
    while True:
        got = [x['title'] for x in wiki.get(dict(action='cargoquery', tables='passive_skills', fields=FIELDS, where=f'id LIKE "{PREFIX}%"', order_by='id', limit='500', offset=str(len(rows)))).get('cargoquery') or []]
        rows += got
        if len(got) < 500: break
    nodes = read(rows)
    if {n['womb'] for n in nodes.values() if n['start']} != set(GIFTS): return say('The wiki has no complete Genesis Tree right now, the old one stays.')
    os.makedirs(core.WIKI, exist_ok=True)
    core.write_text(FILE, json.dumps(dict(at=int(time.time()), nodes=nodes), ensure_ascii=False))
    say(f'Genesis Tree: {sum(not n["start"] for n in nodes.values())} passives.')


def nodes():
    at = core.stamp(FILE)
    if not at: return {}
    if _kept.get('at') != at: _kept.update(at=at, nodes=core.read_json(FILE, {}).get('nodes') or {})
    return _kept['nodes']


def roads(womb):
    """{id: the passives to take, in order} from the womb."""
    all_, start = nodes(), next((i for i, n in nodes().items() if n['start'] and n['womb'] == womb), None)
    if not start: return {}
    out, line = {start: []}, collections.deque([start])
    while line:
        u = line.popleft()
        for v in all_[u]['links']:
            if v not in out: out[v] = [*out[u], v]; line.append(v)
    del out[start]
    return out


def tell(i):
    n = nodes()[i]
    stats = f"choose one: {', '.join(n['choices'])}" if n['choices'] else ''
    return f"{n['name']}{' [notable]' if n['notable'] else ''}: " + ' '.join(filter(None, ('; '.join(n['stats']), f'({stats})' if stats else '')))


def way(i):
    """'6 points: Additional Item Chance, then 4x Catalyst Chance, then Complete Refinement'"""
    names, road = [], roads(nodes()[i]['womb'])[i]
    for x in road:
        name = nodes()[x]['name']
        if names and names[-1][0] == name: names[-1][1] += 1
        else: names.append([name, 1])
    return f"{len(road)} point{'s' * (len(road) != 1)}: " + ', then '.join(f'{k}x {n}' if k > 1 else n for n, k in names)


def search(words):
    low = words.lower()
    return [i for i, n in nodes().items() if not n['start'] and low in ' '.join([n['name'], *n['stats'], *n['choices']]).lower()]


def show(womb, grep=None, most=99):
    if not nodes(): raise SystemExit(f'The Genesis Tree is not there yet. {core.CMD} wiki --update gets it.')
    womb = womb.lower().removesuffix('s')
    if womb not in GIFTS: raise SystemExit(f"Which womb? {', '.join(GIFTS)}.")
    print(f'The {womb} womb takes {GIFTS[womb]} Wombgifts. From the wiki: the game is right when it says something else.')
    for i, road in sorted(roads(womb).items(), key=lambda x: (len(x[1]), nodes()[x[0]]['name'])):
        if len(road) <= most and (nodes()[i]['notable'] if not grep else re.search(grep, tell(i), re.I)): print(f'{len(road)}  {tell(i)}')
