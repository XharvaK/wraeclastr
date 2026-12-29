"""An offline copy of the PoE 2 wiki (www.poe2wiki.net) to look things up in, with a mark on every page that says whether it fits 1.0 and later.

  coach.py wiki "ferocious roar empower"     search. Early Access pages stay hidden unless --all
  coach.py wiki --page "Ferocious Roar"      one page
  coach.py wiki --download                   get the copy, or go on where it stopped
  coach.py wiki --update                     only what changed since

The copy is made by you, for you: one request at a time, 50 pages each, three seconds of rest in between. It stays in data/wiki on this PC.
The text of the wiki is under CC BY-NC-SA 3.0. Passives and modifiers are left out, because the reference database has them from the game's own data.

Marks: verified_1_0 (a gem that is in Path of Building's data), mentions_1_0 (or a later patch), updated_after_1_0, not_in_1_0 (a gem page without a gem in that data),
unverified_pre_1_0 (last edited before 1.0: say so when you use it), early_access (0.x only, never use it). updated_after_1_0 only says that somebody edited the page since: it does not prove that a number on it is new.
"""
import argparse, gzip, json, os, re, sqlite3, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, genesis, reference  # noqa: E402

API = 'https://www.poe2wiki.net/api.php'
FILE = os.path.join(core.WIKI, 'wiki.sqlite')
AGENT = 'wraeclastr/1.0 (offline copy for one player, one slow request at a time)'
REST = 3.0  # seconds between two requests
SPACES = {0: 'articles', 10012: 'areas', 10014: 'guides'}
ABOUT_PAGES, ABOUT_MB, ABOUT_MINUTES = 9000, 20, 15  # what setup tells the player before it asks
RELEASE = '2026-12-11'  # the day 1.0 came out, the line between Early Access and the game
WHAT = {'prop': 'revisions|categories|info', 'rvprop': 'content|timestamp|ids', 'rvslots': 'main', 'cllimit': 'max'}


def connect(new=False):
    if not new and not os.path.exists(FILE): raise SystemExit(f'There is no copy of the wiki yet. {core.CMD} wiki --download gets it, about {ABOUT_MB} MB in about {ABOUT_MINUTES} minutes.')
    os.makedirs(core.WIKI, exist_ok=True)
    db = sqlite3.connect(FILE, timeout=15)
    db.execute('PRAGMA busy_timeout=15000')
    if new: db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''CREATE TABLE IF NOT EXISTS pages(pageid INTEGER PRIMARY KEY, ns INT, title TEXT, revid INT, timestamp TEXT, categories TEXT, redirect INT, mark TEXT, wikitext TEXT, text TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS found USING fts5(title, text, categories, content='pages', content_rowid='pageid');
        CREATE TABLE IF NOT EXISTS progress(ns INTEGER PRIMARY KEY, go_on TEXT, done INT);''')
    return db


def get(params, tries=6):
    url, wait = API + '?' + urllib.parse.urlencode({'action': 'query', **params, 'format': 'json', 'formatversion': '2'}), 10
    for left in range(tries - 1, -1, -1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENT, 'Accept-Encoding': 'gzip'}), timeout=90) as r: raw = r.read(); packed = r.headers.get('Content-Encoding') == 'gzip'
            time.sleep(REST)
            return json.loads(gzip.decompress(raw) if packed else raw)
        except (OSError, ValueError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404): raise SystemExit(f'The wiki does not answer programs right now (HTTP {e.code}). Try again another day.')
            if not left: raise SystemExit(f'The wiki could not be reached: {e}. What is there is kept, run it again to go on.')
            ask = getattr(e, 'headers', None) and e.headers.get('Retry-After') or ''
            time.sleep(min(int(ask), 300) if ask.isdigit() else wait); wait = min(wait * 2, 300)


def keep(db, pages):
    """A long answer comes in parts, and only one of them carries the text of a page: so nothing that is there is written over with nothing."""
    for p in pages:
        rev, cats = (p.get('revisions') or [None])[0], [c['title'].split(':', 1)[-1] for c in p.get('categories') or []]
        if rev:
            db.execute('INSERT INTO pages(pageid, ns, title, revid, timestamp, categories, redirect, wikitext) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(pageid) DO UPDATE SET title=excluded.title, revid=excluded.revid, timestamp=excluded.timestamp, categories=excluded.categories, redirect=excluded.redirect, wikitext=excluded.wikitext, mark=NULL',
                       (p['pageid'], p['ns'], p['title'], rev.get('revid'), rev.get('timestamp'), json.dumps(cats, ensure_ascii=False), int('redirect' in p), ((rev.get('slots') or {}).get('main') or {}).get('content', '')))
        elif cats and (old := db.execute('SELECT categories FROM pages WHERE pageid = ?', (p['pageid'],)).fetchone()):
            db.execute('UPDATE pages SET categories = ?, mark = NULL WHERE pageid = ?', (json.dumps(sorted({*json.loads(old[0] or '[]'), *cats}), ensure_ascii=False), p['pageid']))


def download(say=core.say):
    db, began, count = connect(new=True), time.time(), 0
    try:
        for ns, what in SPACES.items():
            row = db.execute('SELECT go_on, done FROM progress WHERE ns = ?', (ns,)).fetchone()
            if row and row[1]: continue
            go_on = json.loads(row[0]) if row else {}
            while True:
                d = get({'generator': 'allpages', 'gapnamespace': ns, 'gaplimit': '50', **WHAT, **go_on})
                keep(db, (d.get('query') or {}).get('pages') or []); go_on = d.get('continue'); count += 1
                db.execute('INSERT OR REPLACE INTO progress VALUES (?, ?, ?)', (ns, json.dumps(go_on or {}), int(not go_on))); db.commit()
                if count % 20 == 0 or not go_on: say(f"  {db.execute('SELECT count(*) FROM pages').fetchone()[0]} pages, {round((time.time() - began) / 60)} minutes ({what})")
                if not go_on: break
        index(db, say)
    finally: db.close()
    genesis.update(say)


def complete():
    if not os.path.exists(FILE): return False
    db = connect()
    try: return {ns for ns, in db.execute('SELECT ns FROM progress WHERE done')} >= set(SPACES)
    finally: db.close()


def update(say=core.say):
    if not complete(): return download(say)
    db = connect(); changed = False
    try:
        since, = db.execute('SELECT max(timestamp) FROM pages').fetchone()
        if not since: return download(say)
        titles, go_on = {}, {}
        while go_on is not None:
            d = get({'list': 'recentchanges', 'rcstart': 'now', 'rcend': since, 'rclimit': '500', 'rcnamespace': '|'.join(map(str, SPACES)), 'rcprop': 'title|ids', 'rctype': 'edit|new|log', **go_on})
            titles.update({x['title']: x.get('pageid') for x in (d.get('query') or {}).get('recentchanges') or []}); go_on = d.get('continue')
        names = sorted(titles)
        for i in range(0, len(names), 50):
            go_on = {}
            while go_on is not None:
                d = get({'titles': '|'.join(names[i:i + 50]), **WHAT, **go_on}); pages = (d.get('query') or {}).get('pages') or []
                missing = [(p['title'],) for p in pages if p.get('missing')]
                present = [p for p in pages if p.get('ns') in SPACES and p.get('pageid')]
                if missing or present: changed = True
                db.executemany('DELETE FROM pages WHERE title = ?', missing)
                keep(db, present); go_on = d.get('continue')
            db.commit()
        say(f'{len(names)} pages changed since {since[:10]}.')
    finally:
        if changed: index(db, say)
        db.close()
    genesis.update(say)


# ---------- reading it ----------

# What a reader has to know about a page before believing a number on it
DOUBT = dict(unverified_pre_1_0='last edited before 1.0, it may be out of date', updated_after_1_0='edited after 1.0 came out, which alone does not prove that every number on it is new', not_in_1_0='this gem is not in the game any more', early_access='from before 1.0, not true any more')


def norm(s): return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def plain(text):
    """The words of a page without its markup. Of a template the values stay, because names and stat lines are in there."""
    def values(m): return ' '.join(v.split('=', 1)[1] if '=' in v else v for v in m[1].split('|')[1:] if not re.match(r'\s*(id|icon|\w+_id|domain|generation_type)\s*=', v))
    t = re.sub(r'\[\[(?:File|Image):[^\]]*\]\]', ' ', re.sub(r'<!--.*?-->', ' ', text, flags=re.S), flags=re.I)
    for _ in range(6):
        new = re.sub(r'\{\{([^{}]*)\}\}', values, t)
        if new == t: break
        t = new
    t = re.sub(r'<[^>]+>', ' ', re.sub(r'<br\s*/?>', '\n', re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', t)))
    return re.sub(r'\n\s*\n+', '\n\n', re.sub(r'[ \t]+', ' ', t.replace("'''", '').replace("''", ''))).strip()


def mark(title, text, categories, timestamp, gems):
    cats = ' '.join(categories).lower()
    if re.match(r'(Version )?0\.\d', title) or 'historical game content' in cats or 'removed' in cats: return 'early_access'
    if gems and re.search(r'\|\s*metadata_id\s*=\s*Metadata/Items/Gems/', text): return 'verified_1_0' if norm(re.sub(r' \(.*\)$', '', title)) in gems else 'not_in_1_0'
    if re.search(r'\b1\.0(\.\d+)?\b|\b[1-9]\.\d+\.\d+\b', text) or '1.0' in cats: return 'mentions_1_0'
    return 'updated_after_1_0' if (timestamp or '')[:10] >= RELEASE else 'unverified_pre_1_0'


def index(db, say=core.say):
    gems = {norm(n) for n, in reference.rows('SELECT name FROM gems')} if os.path.exists(core.DB) else set()
    for i, title, cats, at, text in db.execute('SELECT pageid, title, categories, timestamp, wikitext FROM pages WHERE mark IS NULL').fetchall():
        db.execute('UPDATE pages SET mark = ?, text = ? WHERE pageid = ?', (mark(title, text or '', json.loads(cats or '[]'), at, gems), plain(text or ''), i))
    db.execute("INSERT INTO found(found) VALUES ('rebuild')"); db.commit()
    say('Wiki copy: ' + ', '.join(f'{n} {m}' for m, n in db.execute('SELECT mark, count(*) FROM pages GROUP BY mark ORDER BY 2 DESC')) + '.')


def search(words, limit=8, everything=False):
    db = connect()
    sql = "SELECT p.title, p.mark, p.timestamp, snippet(found, 1, '[', ']', ' ... ', 28) FROM found JOIN pages p ON p.pageid = found.rowid WHERE found MATCH ? AND NOT p.redirect" + ('' if everything else " AND p.mark != 'early_access'") + ' ORDER BY bm25(found, 8.0, 1.0, 1.0) LIMIT ?'
    tokens = [w.replace('"', '').strip() for w in words.split()]
    tokens = [t for t in tokens if t]
    if not tokens: return []
    quoted = ' '.join(f'"{t}"' for t in tokens)
    try: return db.execute(sql, (quoted, limit)).fetchall() or db.execute(sql, (quoted.replace('" "', '" OR "'), limit)).fetchall()
    finally: db.close()


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py wiki', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('words', nargs='*'); ap.add_argument('--page'); ap.add_argument('--limit', type=int, default=8)
    for x in ('all', 'download', 'update'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args(argv)
    if a.download: return download()
    if a.update: return update()
    if a.page:
        db = connect(); row = db.execute('SELECT title, mark, timestamp, text, wikitext FROM pages WHERE title = ? COLLATE NOCASE', (a.page,)).fetchone()
        if row and (to := re.match(r'\s*#redirect\s*:?\s*\[\[([^\]|#]+)', row[4], re.I)): row = db.execute('SELECT title, mark, timestamp, text, wikitext FROM pages WHERE title = ? COLLATE NOCASE', (to[1].strip(),)).fetchone() or row
        if not row: raise SystemExit(f'No page is called "{a.page}".')
        return print(f'== {row[0]} [{row[1]}, last edit {(row[2] or "")[:10]}]' + (f' ({DOUBT[row[1]]})' if row[1] in DOUBT else '') + f'\n{row[3]}')
    if not a.words: raise SystemExit('What are you looking for?')
    hits = search(' '.join(a.words), a.limit, a.all)
    if not hits: return print('No matching pages found.' + ('' if complete() else ' (The wiki download is still incomplete.)'))
    if any(m in DOUBT for _, m, *_ in hits): print('Say so when you use one of these: ' + '; '.join(f'[{m}] {DOUBT[m]}' for m in dict.fromkeys(h[1] for h in hits) if m in DOUBT) + '.')
    for title, m, at, bit in hits: print(f"- {title} [{m}, last edit {(at or '')[:10]}]\n    {re.sub(chr(10), ' ', bit)}")


if __name__ == '__main__': main()
