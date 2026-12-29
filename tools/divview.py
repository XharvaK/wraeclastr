"""The three orbs against each other, hour by hour, from DivView (https://divview.web.app). Its prices are public and it needs no key.

It keeps every finished day in one document a month and the last 48 hours next to the newest prices. So a look is one small question,
and only somebody who was away for longer than that asks for the week again. tools/prices.py says when, and what helps when it does not answer."""
import base64, gzip, json, re, time, urllib.error, urllib.request

BASE = 'https://firestore.googleapis.com/v1/projects/divview-poe2/databases/(default)/documents/'
HOUR, WEEK = 3600, 168  # seconds, hours
PAIRS = [('divEx', 'Metadata_Items_Currency_CurrencyModValues'), ('chaosEx', 'Metadata_Items_Currency_CurrencyRerollRare'), ('divC', 'Pair_DivineInChaos')]  # Divine in Exalted, Chaos in Exalted, Divine in Chaos


def ask(path):
    """One document, None when there is none."""
    try:
        with urllib.request.urlopen(urllib.request.Request(BASE + path, headers={'User-Agent': 'Mozilla/5.0 (compatible; wraeclastr)'}), timeout=20) as r: fields = json.load(r)['fields']
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise
    return json.loads(gzip.decompress(base64.b64decode(fields['payloadGz']['bytesValue'])))


def slug(league): return re.sub(r'[^a-z0-9]+', '-', league.lower()).strip('-')


def fetch(league, old=None):
    """The newest hour and the week before it, None for a league DivView does not follow. old: what was saved the last time, it saves the questions for the week."""
    d = ask('latest/' + slug(league))
    if not d: return None
    last, first = d['hourId'], d['hourId'] - WEEK * HOUR
    known = [dict() for _ in PAIRS]
    if old and old['until'] >= last - 46 * HOUR: known = [{old['start'] + i * HOUR: v for i, v in enumerate(s)} for s in old['series']]
    else:
        for month in sorted({time.strftime('%Y-%m', time.gmtime(t)) for t in (first, last)}):
            for hours, (_, name) in zip(known, PAIRS): hours.update({int(h): x[0] for h, x in ((ask(f'history/{slug(league)}_{name}_{month}') or {}).get('hours') or {}).items()})
    for hours, (key, _) in zip(known, PAIRS):
        spark = d['anchors'][key]['spk']; hours.update({last - (len(spark) - 1 - i) * HOUR: v for i, v in enumerate(spark)})
        if d['anchors'][key]['p']: hours[last] = d['anchors'][key]['p']
    series = [[hours.get(t) for t in range(first, last + HOUR, HOUR)] for hours in known]
    if not all(any(s) for s in series): raise ValueError('DivView has no prices for one of the orbs')
    week = [round(100 * (s[-1] / s[0] - 1), 1) if s[0] and s[-1] else None for s in series]
    begin = min(next(i for i, v in enumerate(s) if v) for s in series)  # a young league has no whole week yet
    return dict(league=league, source='DivView', until=last + HOUR, start=first + begin * HOUR, step=HOUR, series=[filled(s)[begin:] for s in series], day=[d['anchors'][key]['c24'] for key, _ in PAIRS], week=week)


def filled(prices):
    """An hour nobody traded in has the price of the hour before it, the first ones that of the first trade."""
    out, was = [], next(v for v in prices if v)
    for v in prices: was = v or was; out.append(was)
    return out
