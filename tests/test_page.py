"""How the page looks to somebody who plays: is everything in the Defences panel there, and does nothing run out of it? A browser without a window
draws the views of two made-up characters at once and measures them. The size is that of a TV with 1920x1080 at a scale of 150%."""
import json, os, re, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import ROOT

MEASURE = '''<script>setTimeout(function look(n){
  if(!S||!document.querySelector('#orbs h2'))return n>0&&setTimeout(look,200,n-1);
  const o=document.querySelector('#orbs'),end=o.getBoundingClientRect().bottom+1,seen=q=>{const e=document.querySelector(q);return!!e&&e.offsetHeight>0},wide=q=>[...document.querySelectorAll(q)].some(e=>e.scrollWidth>e.clientWidth+1);
  parent.postMessage({view:location.pathname.split('/')[1],page:document.querySelector('#page').className,attr:seen('#attr'),pool:seen('#pool p'),weak:seen('#weak'),orbs:document.querySelectorAll('.orb').length,say:seen('#say'),
    out:[...o.querySelectorAll('*')].filter(e=>e.offsetHeight&&e.getBoundingClientRect().bottom>end).map(e=>e.id||e.className||e.tagName),wide:wide('#attr')||wide('#pool p')||wide('#row'),
    lights:[...document.querySelectorAll('#attr p')].map(p=>[p.className,p.textContent,getComputedStyle(p.querySelector('b')).color]),high:o.offsetHeight,below:Math.round(Math.max(...[...document.querySelectorAll('#page>*')].map(e=>e.getBoundingClientRect().bottom))-innerHeight),
    line:document.querySelector('#say').textContent,...look_at_tour()},'*')},1500,40);
  function look_at_tour(){const t=[...document.querySelectorAll('#tour section')],r=t.map(e=>e.getBoundingClientRect()),before=t.length;
    const x={cards:before,cut:t.filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1).map(e=>e.textContent),aside:r.filter(b=>b.left<0||b.right>innerWidth+1).length,
      over:r.some((a,i)=>r.some((b,j)=>j>i&&a.left<b.right-2&&b.left<a.right-2&&a.top<b.bottom-2&&b.top<a.bottom-2))};
    if(before){document.querySelector('#tour [data-tour]').click();x.after=seen_('#tour section');document.querySelector('#help').click();x.again=document.querySelectorAll('#tour section').length;document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));x.gone=!seen_('#tour section')}
    return x}
  function seen_(q){const e=document.querySelector(q);return!!e&&e.offsetHeight>0}</script>'''


def views(warrior, witch):
    """{name: (state, width, height)}"""
    now = time.time(); base = {k: dict(w, game=True, rev='', said=None, heads=[], hunting=None, board=None, jobs=[j for j in w['jobs'] if j['key'] != 'points']) for k, w in dict(warrior=warrior, witch=witch).items()}
    here = lambda s, town: dict(here=dict(name='The Refuge' if town else 'Bloodwood', code='x', level=65, town=town, since=now - 90, began=now - 90, deaths=0), start=now - 5000, played=4200, maps=4, last_map=410, usual=380, deaths=[], from_xp=s['character']['xp'] or 0, rate=11, left=9000, leveled=0)
    calm, act = base['warrior'], base['witch']
    lights = [dict(name='Str', have=212, room=-13, more=13, light='up'), dict(name='Dex', have=101, room=3, more=0, light='ok'), dict(name='Int', have=88, room=57, more=0, light='well')]
    calm = dict(calm, session=here(calm, True), lights=lights); act = dict(act, session=here(act, True))
    says = dict(at=now, text='Two points wait for you, the next one is a big one. Then the belt.')
    return dict(coach=(dict(calm, said=says), 1280, 720), calm=(calm, 1280, 720), big=(dict(calm, jobs=[dict(key='points', kind='fix', a='2 points to spend', b='', icon=None, where='look'), *calm['jobs']]), 1280, 720),
                act=(act, 1280, 720), actcoach=(dict(act, said=says), 1280, 720), spirit=(dict(calm, said=says, spirit=dict(total=142, reserved=100, spare=42)), 1280, 720), unknown=(dict(calm, lights=[]), 1280, 720), phone=(calm, 390, 844),
                tour=(dict(act, tour=True), 1280, 720), tourwindow=(dict(calm, tour=True), 946, 503), tourphone=(dict(calm, tour=True, said=says), 390, 844),
                twice=(dict(calm, heads=[dict(key='x', a=calm['jobs'][0]['a'], b='The same again')]), 1280, 720))


@pytest.fixture(scope='module')
def seen(reports, tmp_path_factory):
    import pc
    browser = pc.browser()
    if not browser: (pytest.fail if os.environ.get('CI') else pytest.skip)('no Edge, Chrome or Chromium here')

    def state(kind):
        code = f"import sys, json; sys.path[:0] = [{os.path.join(ROOT, 'tools')!r}, {os.path.join(ROOT, 'db')!r}]; import now; print(json.dumps(now.refresh()))"
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=reports[kind]['folder'], PYTHONUTF8='1')); assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    all_ = views(state('warrior'), state('witch'))
    with open(os.path.join(ROOT, 'display', 'index.html'), encoding='utf-8') as f: page = f.read().replace('</body>', MEASURE + '</body>')
    assert MEASURE in page
    frames = ''.join(f'<iframe src="/{n}/" width="{w}" height="{h}" style="border:0;display:block"></iframe>' for n, (_, w, h) in all_.items())
    top = f"<!DOCTYPE html><body><pre id=out></pre><script>addEventListener('message',e=>{{out.textContent+=JSON.stringify(e.data)+'\\n'}})</script>{frames}</body>"

    class Pages(BaseHTTPRequestHandler):
        def do_GET(self):
            name, _, rest = self.path.partition('?')[0].strip('/').partition('/')
            body = top if not name else page if name in all_ and not rest else json.dumps(all_[name][0]) if name in all_ and rest == 'state.json' else None
            self.send_response(200 if body else 404); self.send_header('Content-Type', 'application/json' if rest else 'text/html; charset=utf-8'); self.end_headers()
            if body: self.wfile.write(body.encode('utf-8'))

        def log_message(self, *a): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Pages); threading.Thread(target=server.serve_forever, daemon=True).start()
    r = subprocess.run([browser, '--headless=new', '--disable-gpu', '--no-first-run', *([] if os.name == 'nt' else ['--no-sandbox']), f"--user-data-dir={tmp_path_factory.mktemp('browser')}", '--window-size=1280,720', '--force-device-scale-factor=1.5',
                        '--virtual-time-budget=15000', '--dump-dom', f'http://127.0.0.1:{server.server_port}/'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    server.shutdown()
    import html
    out = {x['view']: x for x in map(json.loads, html.unescape((re.search(r'<pre id="out">(.*?)</pre>', r.stdout, re.S) or ['', ''])[1]).splitlines())}
    assert set(out) == set(all_), f'not drawn: {set(all_) - set(out)} {r.stderr[-500:]}'
    return out


@pytest.mark.parametrize('view, pool', [('coach', True), ('calm', True), ('big', False), ('act', True), ('actcoach', True), ('spirit', True), ('phone', True)])
def test_attributes_life_and_the_weak_spot_are_there(seen, view, pool):
    x = seen[view]
    assert x['attr'] and x['weak'] and x['orbs'] == 4 and x['pool'] == pool and not x['out'] and not x['wide'], x
    assert x['say'] == (view in ('coach', 'actcoach', 'spirit')) and (x['page'] == 'big') == (view == 'big'), x


def test_without_known_attributes_the_row_is_not_there(seen): assert not seen['unknown']['attr'] and seen['unknown']['pool'] and not seen['unknown']['out']


def test_the_colours_say_what_the_numbers_mean(seen):
    red, yellow, green = seen['calm']['lights']
    assert red[:2] == ['up', 'Str212\u221213'] and yellow[:2] == ['ok', 'Dex101+3'] and green[:2] == ['well', 'Int88+57'] and len({red[2], yellow[2], green[2]}) == 3

@pytest.mark.parametrize('view', ['tour', 'tourwindow', 'tourphone'])
def test_the_first_look_explains_the_page_and_goes_away(seen, view):
    x = seen[view]
    assert x['cards'] == 4 and not x['cut'] and not x['aside'] and not x['over'], x
    assert not x['after'] and x['again'] == 4 and x['gone'], 'a click ends it, the "?" brings it back, Escape ends it too'


def test_the_first_look_comes_only_once(seen): assert seen['calm']['cards'] == 0


def test_a_heads_up_does_not_repeat_the_list(seen): assert 'The same again' not in seen['twice']['line']


def test_the_whole_page_fits_on_a_screen(seen): assert {v: x['below'] for v, x in seen.items() if 'phone' not in v and x['below'] > 0} == {}, 'nobody scrolls on a TV'
