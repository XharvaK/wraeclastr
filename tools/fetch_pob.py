"""Path of Building straight from its makers: the newest release, and their portable version for players in Windows who have none.

Setup gets the first copy, patch day a newer one. Only the copy in data/PathOfBuilding is ever touched, never one that the player installed.
What the player has in it (the login, saved builds) moves along unopened. Standard library only: setup needs this before anything is installed.
"""
import hashlib, json, os, re, shutil, stat, sys, time, urllib.error, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, finder  # noqa: E402

SITE = 'https://api.github.com/repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest'
PAGE = 'https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases'
AGENT = {'User-Agent': 'wraeclastr/1.0'}
OWN = ('Settings.xml', 'Builds')  # the player's, also when a new version brings one


class Later(Exception):
    """This cannot be finished now. The text says why and what to do."""


def size(n): return f'{n / 1e6:.0f} MB' if n >= 1e6 else f'{max(n // 1000, 1)} KB'
def number(version): return tuple(int(x) for x in re.findall(r'\d+', version or ''))
def is_ours(folder): return bool(folder) and os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(finder.MINE))


def newest():
    """dict(version, day, name, url, size, digest) of the newest release."""
    try:
        with urllib.request.urlopen(urllib.request.Request(SITE, headers=AGENT), timeout=30) as r: d = json.load(r)
        a = next(x for x in d['assets'] if 'portable' in x['name'].lower() and x['name'].endswith('.zip'))
        return dict(version=d['tag_name'].lstrip('v'), day=(d.get('published_at') or '')[:10], name=a['name'], url=a['browser_download_url'], size=a['size'], digest=a.get('digest') or '')
    except (OSError, ValueError, KeyError, StopIteration) as e: raise Later(f'GitHub did not tell me where Path of Building is ({e}). You can get it yourself from {PAGE}') from None


def fetch(url, dest, total, digest='', say=core.say):
    """A big file, with progress. One that broke off goes on where it stopped. The checksum decides whether it is used."""
    part = dest + '.part'; have = os.path.getsize(part) if os.path.exists(part) else 0
    if have >= total > 0: os.remove(part); have = 0
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=dict(AGENT, **({'Range': f'bytes={have}-'} if have else {}))), timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416 and have:
            os.remove(part); have = 0
            r = urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60)
        else: raise
    if have and r.status != 206: have = 0
    shown = time.time()
    with r, open(part, 'ab' if have else 'wb') as f:
        while chunk := r.read(1 << 20):
            f.write(chunk); have += len(chunk)
            if time.time() - shown > 5: shown = time.time(); say(f'  {size(have)} of {size(total)}')
    if total > 0 and not digest and have != total: os.remove(part); raise Later('The download size did not match, so I threw it away. Try again.')
    h = hashlib.sha256()
    with open(part, 'rb') as f:
        while chunk := f.read(1 << 20): h.update(chunk)
    if digest and digest != 'sha256:' + h.hexdigest(): os.remove(part); raise Later('The download was damaged on the way, so I threw it away. Try again.')
    os.replace(part, dest)


def _safe_members(z):
    for info in z.infolist():
        norm = info.filename.replace('\\', '/')
        parts = [p for p in norm.split('/') if p and p != '.']
        if norm.startswith('/') or ':' in norm or any(p == '..' for p in parts) or stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError(f'unsafe path in archive: {info.filename}')


def download(d, say=core.say):
    """That release, unpacked next to the copy in use and looked at. Returns the folder with Launch.lua."""
    free = shutil.disk_usage(core.ROOT).free
    if free < 4 * d['size']: raise Later(f"There is too little room here: {size(free)} free, about {size(4 * d['size'])} needed while unpacking.")
    os.makedirs(core.DATA, exist_ok=True); pack = os.path.join(core.DATA, d['name'])
    try: fetch(d['url'], pack, d['size'], d['digest'], say)
    except OSError as e: raise Later(f'The download broke off ({e}). Try again, it goes on where it stopped.') from None
    say('Unpacking...')
    new = finder.MINE + '.new'; shutil.rmtree(new, ignore_errors=True)
    try:
        with zipfile.ZipFile(pack) as z:
            _safe_members(z)
            z.extractall(new)
    except (zipfile.BadZipFile, OSError, ValueError) as e:
        shutil.rmtree(new, ignore_errors=True)
        if os.path.exists(pack): os.remove(pack)
        raise Later(f'The downloaded archive could not be unpacked ({e}). Try again.') from None
    os.remove(pack)
    top = next((base for base, _, files in os.walk(new) if 'Launch.lua' in files), None)
    if not top or finder.good_pob(top): raise Later('What I downloaded does not look like Path of Building for PoE 2. This version of Wraeclastr may need an update.')
    return top


def _patient(do, *paths):
    """Windows: a virus scanner or an engine that is just reading holds a folder for a moment."""
    for left in range(90, -1, -1):
        try: return do(*paths)
        except PermissionError:
            if not left: raise Later('Something still uses the folder of Path of Building. Close it and try again, nothing is lost.') from None
            time.sleep(.5)


def mend():
    """Put right what a stop in the middle of exchange() left behind."""
    old = finder.MINE + '.old'
    if not os.path.isdir(old): return
    if not os.path.isdir(finder.MINE): return _patient(os.rename, old, finder.MINE)
    there = set(os.listdir(finder.MINE))
    for name in os.listdir(old):
        if name not in (*OWN, 'poe_api_response.json'): continue
        dst = os.path.join(finder.MINE, name)
        if name in there: (shutil.rmtree if os.path.isdir(dst) else os.remove)(dst)
        _patient(shutil.move, os.path.join(old, name), dst)
    shutil.rmtree(old, ignore_errors=True)


def exchange(top):
    """The new version takes the place of the old one. Nobody may run it meanwhile: hidden.aside() sees to that."""
    mend()
    if os.path.isdir(finder.MINE): _patient(os.rename, finder.MINE, finder.MINE + '.old')
    try: _patient(shutil.move, top, finder.MINE)
    finally: mend(); shutil.rmtree(finder.MINE + '.new', ignore_errors=True)
    return finder.MINE
