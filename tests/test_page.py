"""How the page looks to somebody who plays: is everything in the Defences panel there, and does nothing run out of it? A browser without a window
draws the views of two made-up characters at once and measures them. The size is that of a TV with 1920x1080 at a scale of 150%."""
import json, math, os, re, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import ROOT

MEASURE = '''<script>setTimeout(async function look(n){
  if(!S||!document.querySelector('#orbs h2'))return n>0&&setTimeout(look,200,n-1);
  const o=document.querySelector('#orbs'),end=o.getBoundingClientRect().bottom+1,seen=q=>{const e=document.querySelector(q);return!!e&&e.offsetHeight>0},wide=q=>[...document.querySelectorAll(q)].some(e=>e.scrollWidth>e.clientWidth+1);
  parent.postMessage({view:location.pathname.split('/')[1],page:document.querySelector('#page').className,attr:seen('#attr'),pool:seen('#pool p'),weak:seen('#weak'),orbs:document.querySelectorAll('.orb').length,say:seen('#say'),
    out:[...o.querySelectorAll('*')].filter(e=>e.offsetHeight&&e.getBoundingClientRect().bottom>end).map(e=>e.id||e.className||e.tagName),wide:wide('#attr')||wide('#pool p')||wide('#row'),
    lights:[...document.querySelectorAll('#attr p')].map(p=>[p.className,p.textContent,getComputedStyle(p.querySelector('b')).color]),high:o.offsetHeight,below:Math.round(Math.max(...[...document.querySelectorAll('#page>*')].map(e=>e.getBoundingClientRect().bottom))-innerHeight),
    line:document.querySelector('#say').textContent,cards:0,cutoff:[...document.querySelectorAll('.find')].filter(e=>e.scrollHeight>e.clientHeight+1||e.getBoundingClientRect().bottom>document.querySelector('#board').getBoundingClientRect().bottom+1).map(e=>e.textContent),
    watch:[...document.querySelectorAll('.find .watch')].map(e=>e.textContent),finds:document.querySelectorAll('.find').length,on_top:pairs('.find')||pairs('#page>*'),nested:document.querySelectorAll('button button,[role=button] button').length,fix:[...document.querySelectorAll('#todo .fix .slot')].map(e=>e.textContent),
    head:document.querySelector('#orbs h2').textContent,arrows:document.querySelectorAll('[data-act]').length,spirit:[...document.querySelectorAll('#orbs .bad')].filter(e=>e.offsetHeight).length===1,close:!!document.querySelector('.bar [data-post="/close"]'),puts:document.querySelectorAll('#todo .put').length,inert:document.querySelector('#page').inert,
    small:[...document.querySelectorAll('.act,#help,.bar button,#zoom:not([hidden])')].filter(e=>e.offsetHeight&&(e.offsetHeight<44||e.offsetWidth<44)).map(e=>e.textContent||e.id),bag:bag(),news:news_(),less:less(),road:road(),rates:rates_(),...look_at_tour(),...click(),card:await card()},'*')},1500,40);
  function pairs(q){const r=[...document.querySelectorAll(q)].map(e=>e.getBoundingClientRect()).filter(b=>b.height);return r.some((a,i)=>r.some((b,j)=>j>i&&a.left<b.right-2&&b.left<a.right-2&&a.top<b.bottom-2&&b.top<a.bottom-2))}
  /* a heads-up is put away and offers the way back, a click on the second suggestion shows it, and the button makes the tree bigger and small again */
  function click(){const x={},page=document.querySelector('#page'),no=document.querySelector('#say [data-post^="/away/"]'),pick=document.querySelectorAll('.pick[data-step]')[1],z=()=>document.querySelector('#zoom');
    if(no){no.click();fresh();x.back=document.querySelector('#say [data-undo]')?.textContent;document.querySelector('#say [data-undo]')?.click();fresh();x.again_=!!document.querySelector('#say [data-post^="/away/"]:not([data-undo])')}
    if(pick&&!page.className){pick.click();x.second=document.querySelectorAll('.pick')[1].className+' '+page.className;document.querySelectorAll('.pick')[1].click();document.querySelectorAll('.pick')[0].click();
      z().click();x.bigger=page.className+z().getAttribute('aria-expanded');z().click();x.smaller=page.className+z().getAttribute('aria-expanded')}
    return x}
  /* a click on a find opens it in the browser, and the card looks the same after it */
  async function card(){const c=document.querySelector('.find[data-post]');if(!c)return null;const was=c.innerHTML;c.click();for(let i=0;i<120&&c.disabled;i++)await new Promise(r=>setTimeout(r,50));return c.innerHTML===was&&!c.disabled}
  function look_at_tour(){const t=[...document.querySelectorAll('#tour section')],r=t.map(e=>e.getBoundingClientRect()),before=t.length;
    const i=document.querySelector('#tour .intro'),I={hands:[...document.querySelectorAll('#tour nav .on')].map(e=>e.textContent),tiles:document.querySelectorAll('.tile').length,on:document.querySelectorAll('.tile [data-post^="/on/"]').length,cut:[i,...document.querySelectorAll('.tile,.tile *,.top,.foot')].filter(e=>e&&!e.closest('svg')&&(e.scrollWidth>e.clientWidth+1&&e.clientWidth||e.scrollHeight>e.clientHeight+3&&e.clientHeight&&!e.matches('h2,b,kbd'))).map(e=>e.className||e.tagName)};
    if(i){document.querySelector('[data-leaf]').click();return{intro:I,...look_at_tour()}}
    const x={cards:before,cut:t.filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1).map(e=>e.textContent),aside:r.filter(b=>b.left<0||b.right>innerWidth+1).length,
      over:r.some((a,i)=>r.some((b,j)=>j>i&&a.left<b.right-2&&b.left<a.right-2&&a.top<b.bottom-2&&b.top<a.bottom-2))};
    if(before){document.querySelector('#tour [data-tour]').click();x.after=seen_('#tour section');document.querySelector('#help').click();x.again=document.querySelectorAll('.tile').length;document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));x.gone=!seen_('#tour section')}
    return x}
  /* the note about what is new lies on top of everything under it, with a ground of its own */
  function news_(){const e=document.querySelector('#news'),was=e.innerHTML,t=document.querySelector('#tour'),had=t.className;t.className='';e.style.transition='none';e.innerHTML='<h2>New on somebody</h2><p>Flicker Strike level 19 to 20</p><p>Killing Palm level 19 to 20</p>';e.classList.add('on');
    const b=e.getBoundingClientRect(),top=[.1,.3,.5,.7,.9].every(x=>[.2,.5,.8].every(y=>e.contains(document.elementFromPoint(b.left+b.width*x,b.top+b.height*y)))),own=getComputedStyle(e).zIndex!=='auto';e.classList.remove('on');e.innerHTML=was;e.style.transition='';t.className=had;return top&&own}
  /* the bag: nothing runs out of its tile, and the tiles stay on the panel */
  function bag(){const all=[...document.querySelectorAll('#haul :not(.time)')],h=document.querySelector('#haul'),p=h.getBoundingClientRect();
    return{whole:seen_('#haul')&&(innerWidth<innerHeight||p.width>.95*innerWidth&&p.height>.75*innerHeight),prizes:document.querySelectorAll('.prize').length,coins:document.querySelectorAll('.coin').length,foot:document.querySelector('.sum')?.innerText,text:[...document.querySelectorAll('.prize strong')].map(e=>e.textContent),
      out:all.filter(e=>{const b=e.getBoundingClientRect();return innerWidth>innerHeight&&b.bottom>p.bottom+1||b.right>p.right+1||e.matches('.prize,.prize p,.prize strong,#odd,#prizes,.sum')&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+3)}).map(e=>e.className||e.tagName),small:[...document.querySelectorAll('.prize .pic')].filter(e=>e.offsetHeight<3.5*parseFloat(getComputedStyle(document.documentElement).fontSize)).length}}
  /* a card comes over a page that is there already: the words of the list stay the same, its room does not */
  function less(){const b=S.board;if(b?.kind!=='bag')return null;S.board=null;draw();const before=document.querySelectorAll('#todo li').length;S.board={kind:'focus',id:'f',title:'A card',lines:['One']};draw();
    const t=document.querySelector('#todo'),end=t.getBoundingClientRect().bottom;return{before,after:document.querySelectorAll('#todo li').length,out:[...t.querySelectorAll('li')].filter(e=>e.getBoundingClientRect().bottom>end).length}}
  /* the orbs against each other: where they stand, and whether anything is cut */
  /* what runs out of the box with the next passives, and which of them are there */
  function road(){const e=document.querySelector('#next'),end=e.getBoundingClientRect().bottom+1;return{out:[...e.querySelectorAll('*')].filter(x=>x.offsetHeight&&x.getBoundingClientRect().bottom>end).map(x=>x.textContent),picks:[...e.querySelectorAll('.pick')].map(x=>x.innerText)}}
  function rates_(){const big=document.querySelector('#hourly'),x={band:seen_('#dv'),line:seen_('#rates img')||seen_('#rates b'),top:[...document.querySelectorAll('#rates b')].map(e=>e.textContent),big:big.offsetHeight>0,said:big.innerText,cut:[...document.querySelectorAll('#hourly section,.sign,#dv,#dv .top')].filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1).map(e=>[e.id||e.className||e.tagName,e.scrollWidth-e.clientWidth,e.scrollHeight-e.clientHeight].join()),lines:[...document.querySelectorAll('#dv svg')].filter(e=>e.innerHTML.includes('L')).length,until:document.querySelector('#dv .until')?.textContent,moves:[...document.querySelectorAll('#dv .st')].map(e=>e.innerText.replace(/\\s+/g,' '))};if(x.big)big.click();x.after=big.offsetHeight>0;const o=document.querySelector('[data-rates]');if(o){o.click();x.opened=big.offsetHeight>0;big.click();x.closed=!big.offsetHeight}
    const two=()=>big.querySelectorAll('[data-pair]')[1];
    if(o&&!x.closed)return x;if(o){o.click();if(two()){two().click();const c=big.querySelector('.stage'),box=big.getBoundingClientRect(),marks=[...big.querySelectorAll('.stage text,.shut,.stage .eq_>*,.stage .st')].map(e=>e.getBoundingClientRect()).filter(r=>r.height);
      x.week=c?.querySelector('svg').textContent;x.others=big.querySelectorAll('.rail section').length;x.candles=big.querySelectorAll('.stage rect').length;x.out=!c||marks.some(r=>r.left<box.left||r.right>box.right||r.top<box.top||r.bottom>box.bottom);
      x.over=marks.some((a,i)=>marks.some((b,k)=>k>i&&a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1));if(c)c.click();x.back=big.querySelectorAll('section').length;two().click();big.querySelector('.shut').click();x.shut=!big.offsetHeight;o.click();x.fresh=!big.querySelector('.stage');big.click();if(view_()==='ratestop')x.stays=stays(o,big)}}
    return x}
  function view_(){return location.pathname.split('/')[1]}
  /* opened by a click it stays, something new has the page for a minute, and closed is closed. The clock is turned by hand */
  function stays(o,big){const real=Date.now,on=()=>big.offsetHeight>0,x=[];let later=0;Date.now=()=>real()+later;const after=s=>{later+=s*1000;hourly();x.push(on())},say=n=>{listen({...S,sound:false,said:{at:n,text:'Hello'}},false);x.push(on())};
    o.click();after(600);say(1);after(50);say(2);after(50);after(11);big.click();after(1);say(3);after(61);Date.now=real;aside=0;return x}
  function seen_(q){const e=document.querySelector(q);return!!e&&e.offsetHeight>0}</script>'''


def views(warrior, witch):
    """{name: (state, width, height)}"""
    now = time.time(); base = {k: dict(w, game=True, rev='', said=None, heads=[], hunting=None, board=None, jobs=[j for j in w['jobs'] if j['key'] != 'points']) for k, w in dict(warrior=warrior, witch=witch).items()}
    here = lambda s, town: dict(here=dict(name='The Refuge' if town else 'Bloodwood', code='x', level=65, town=town, since=now - 90, began=now - 90, deaths=0), start=now - 5000, played=4200, maps=4, last_map=410, usual=380, deaths=[], from_xp=s['character']['xp'] or 0, rate=11, left=9000, leveled=0)
    calm, act = base['warrior'], base['witch']
    lights = [dict(name='Str', have=212, room=-13, more=13, light='up'), dict(name='Dex', have=101, room=3, more=0, light='ok'), dict(name='Int', have=88, room=57, more=0, light='well')]
    calm = dict(calm, session=here(calm, True), lights=lights); act = dict(act, session=here(act, True))
    says = dict(at=now, text='Two points wait for you, the next one is a big one. Then the belt.')
    spirit = lambda n: dict(total=100, reserved=100 - n, spare=n)
    before = {r['element']: [r['shown'], r['cap']] for r in calm['resistances']}; much = ['Lightning -36% to 2%', '+9% damage', '+34% bigger lightning hits survived', '+12% bigger fire hits survived']
    ring = lambda **more: dict(dict(name='Ember Coil', icon=None, rarity='Rare', price='1 Divine', cost=190, why='The strongest', facts=much, gain=['38% Lightning', '9% damage', '54 Life'], also=['2 of 3 wishes'], lose=['8% Cold', '21 Life'], warn=['2 Dexterity short'], state='open', corrupted=True, tried=True, link='',
                                    after={**before, 'Lightning': [2, 75]}), **more)
    shop = dict(calm, board=dict(kind='market', id='m', title='a ring', note='', before=before, wears=dict(name='Dull Loop', icon=None, rarity='Magic', has=['+8% to Cold Resistance', '+21 to maximum Life']), cards=[ring(), ring(name='Storm Band', price='5 Exalted', cost=0), ring(name='Plain Hoop')]))
    both = dict(calm, board=dict(shop['board'], title='gloves and boots together', note='Both together, for 420 Exalted with 12 of it for runes and sockets', wears=None, cards=[ring(why='Buy this one first', after=None, also=['No others like it if it is gone']), ring(name='Storm Band', why='Then this one', after=None)],
                pair=dict(price='1.1 Divine', facts=['+19% damage', '+12% bigger physical hits survived'], after={**before, 'Cold': [60, 75]}, warn=['counted with Greater Storm Rune in the gloves and the boots'])))
    copied = lambda **more: dict(calm, board=dict(dict(kind='item', quiet=True, id='i', at=now, name='Pandemonium Sanctuary', base='Grand Regalia of the Order', rarity='Rare', icon='ab12.webp', corrupted=True, word='Your choice', tone='keep', why='Better in sum, but the biggest physical hit survived goes from 8,829 to 6,810',
        price='12.5 Divine', more=True, note='7 for sale', coin='ab12.webp', facts=['Flicker Strike 329K to 365K', 'evade 42% to 51%', 'Life 1,592 to 1,685', 'physical hit 8,829 to 6,810', 'Energy Shield 7,176 to 5,208'], before=before, after={**before, 'Fire': [12, 75], 'Lightning': [2, 75]},
        watch=['Old Hold is a unique, worn for what it does', 'Hardly anybody plays Plant Skills and Quarterstaves together']), **more))
    orb = copied(name='12 x Divine Orb', base='', rarity='', corrupted=False, word='', why='', price='4,315 Exalted', more=False, note='360 Exalted each', facts=[], after=None, before=None, watch=[])
    step = dict(calm, spirit=spirit(-30), board=dict(kind='step', id='s', title='Two resistances', n=1, of=3, do='Buy a ring with Fire and Cold', how='The vendor in town, the third tab'))
    two = [dict(target=n, points=2, ids=[1, 2], goal=2, mark=None, gain='+9% damage', gains=['+9% damage'], where='up from here', landmark='', why='', level=1, suggested=True) for n in ('First Try', 'Second Try')]
    full = [dict(two[0], target=n, points=4, suggested=False, gain='+6% damage', gains=g, where=w) for n, g, w in (('Agile Succession', ['+6% damage', 'evade 42% to 45%'], 'down and to the left from Blinding Strike'), ('Subterfuge Mask', ['evade 42% to 51%'], 'straight right from Agile Succession'))]
    broken = [dict(key='broken:x', kind='fix', a='Spirit is 30 over the limit', b='', icon=None)]
    thing = lambda name, n=1, price='153 Exalted', worth=153, sure=True: dict(name=name, n=n, price=price, worth=worth, sure=sure, icon='ab12.webp', big=worth >= 13)
    rich = [thing('Perfect Orb of Transmutation', 5000, '333.3 Divine', 1e5), thing('Omen of Chaotic Effectiveness'), thing('Greater Essence of the Infinite', 11, sure=False), thing('Ancient Rune of Discovery'), thing('Chaos Orb', 1, '13 Exalted', 13)]
    poor = [thing('Verisium', 254, '5.1 Exalted', 5.1), thing('Greater Orb of Augmentation', 2, '0.9 Exalted', .9), thing('Regal Shard', 2, '0.9 Exalted', .9), thing('Exalted Orb', 1, '1.0 Exalted', 1)]
    bag = lambda things, other=0: dict(calm, said=says, board=dict(kind='bag', quiet=True, id='b', total='3.4 Divine', old=True, things=things, other=other, strange=['data:image/webp;base64,UklGRg=='] * min(8, other)))
    rate = lambda one, other, n: dict(one=one, other=other, icons=['ab12.webp', None], rate=n, line=[*(n * (.9 + .1 * math.sin(i / 9)) for i in range(168)), n], day=-12.4, week=.3)
    rates = lambda old: dict(at=now + 45 - old, source='DivView', until=1798300800, start=1798297200 - 168 * 3600, step=3600, lines=[rate('Divine', 'Exalted', 1354.6), rate('Chaos', 'Exalted', 14.92), rate('Divine', 'Chaos', 123.77)])  # 45: the browser needs a moment
    daily = lambda old: dict(rates(old), source='poe.ninja', step=86400, start=1797638400, lines=[dict(l, line=l['line'][::24]) for l in rates(0)['lines']])
    mine = lambda *names: [dict(name=n, n=11, week=-28, worth=157, price='2.5 Divine', icon='ab12.webp') for n in names]
    signs = dict(sell=mine('Orb of Chance', 'Greater Essence of the Infinite', 'Ancient Rune of Discovery'), keep=[], buy=mine('Perfect Orb of Transmutation'), right=dict(buy=[346, 498], sell=[3, 9]))
    goals = [dict(key=f'goal:{n}', kind='goal', a=n, b='A few words', icon=None) for n in ('Six Atlas points', 'Ten Ritual maps', 'After Doryani')]
    return dict(daily=(dict(calm, rates=daily(0)), 1280, 720), bandgoals=(dict(calm, routes=two, jobs=goals, rates=rates(600)), 1280, 720), bandsaid=(dict(calm, routes=two, jobs=goals, said=says, rates=rates(600)), 946, 503), baggoals=(dict(bag(rich[:4]), jobs=goals), 1280, 720), signs=(dict(calm, rates=rates(0), signals=signs), 1280, 720), signswindow=(dict(calm, rates=rates(0), signals=signs), 946, 503), bag=(bag(rich + poor, 14), 1280, 720), bagwindow=(bag(rich + poor, 14), 946, 503), bagphone=(bag(rich + poor, 14), 390, 844), bagtwo=(bag(rich[1:3] + poor[:1]), 1280, 720), bagpoor=(bag(poor, 1), 1280, 720),
                pair=(both, 1280, 720), pairwindow=(both, 946, 503), pairphone=(both, 390, 844), nohourly=(dict(calm, rates=rates(0), hourly=False), 1280, 720),
                item=(copied(), 1280, 720), itemwindow=(copied(), 946, 503), itemphone=(copied(), 390, 844), itemorb=(orb, 946, 503),
                market=(shop, 1280, 720), marketwindow=(shop, 946, 503), marketphone=(shop, 390, 844), step=(step, 1280, 720), stepwindow=(step, 946, 503), broken=(dict(calm, spirit=spirit(-30), jobs=broken + calm['jobs']), 1280, 720),
                headsup=(dict(calm, routes=two, heads=[dict(key='head:x', a='Act 6 takes 10% off every element', b='Then this', hunt=None)]), 1280, 720), picks=(dict(calm, routes=two), 1280, 720), road=(dict(calm, routes=full, rates=rates(600)), 1280, 720), roadwindow=(dict(calm, routes=full, rates=rates(600)), 946, 503), nolog=(dict(act, session=None, log=False), 1280, 720), closed=(dict(act, session=None, log=True, game=False), 1280, 720), coach=(dict(calm, said=says), 1280, 720), calm=(calm, 1280, 720), big=(dict(calm, jobs=[dict(key='points', kind='fix', a='2 points to spend', b='', icon=None, where='look'), *calm['jobs']]), 1280, 720),
                act=(act, 1280, 720), actcoach=(dict(act, said=says), 1280, 720), spirit=(dict(calm, said=says, spirit=dict(total=142, reserved=100, spare=42)), 1280, 720), unknown=(dict(calm, lights=[]), 1280, 720), phone=(calm, 390, 844),
                tour=(dict(act, tour=True, input='gamepad', keys=dict(bag='Home', copy=True, can=True)), 1280, 720), tourwindow=(dict(calm, tour=True, input='keyboard', keys=dict(bag='', copy=False, can=True)), 946, 503), tourphone=(dict(calm, tour=True, said=says, input='keyboard', keys=dict(bag='', copy=False, can=True)), 390, 844),
                rates=(dict(step, spirit=calm['spirit'], rates=rates(600)), 1280, 720), ratestop=(dict(calm, rates=rates(600)), 1280, 720), hourly=(dict(calm, rates=rates(0)), 1280, 720), hourlywindow=(dict(calm, rates=rates(0)), 946, 503),
                hourlyshop=(dict(shop, rates=rates(0)), 1280, 720), hourlyphone=(dict(calm, rates=rates(0)), 390, 844), twice=(dict(calm, heads=[dict(key='x', a=calm['jobs'][0]['a'], b='The same again')]), 1280, 720))


@pytest.fixture(scope='module')
def seen(reports, tmp_path_factory):
    import pc
    browser = pc.browser()
    if not browser: (pytest.fail if os.environ.get('CI') else pytest.skip)('no Edge, Chrome or Chromium here')

    def state(kind):
        copy_dir = tmp_path_factory.mktemp('page-' + kind) / 'player'
        shutil.copytree(reports[kind]['folder'], copy_dir)
        code = f"import sys, json; sys.path[:0] = [{os.path.join(ROOT, 'tools')!r}, {os.path.join(ROOT, 'db')!r}]; import now; print(json.dumps(now.refresh()))"
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, WRAECLASTR_PLAYER=str(copy_dir), PYTHONUTF8='1')); assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    all_ = views(state('warrior'), state('witch'))
    with open(os.path.join(ROOT, 'display', 'index.html'), encoding='utf-8') as f: page = f.read().replace('</body>', MEASURE + '</body>')
    assert MEASURE in page
    frames = ''.join(f'<iframe src="/{n}/" width="{w}" height="{h}" style="border:0;display:block"></iframe>' for n, (_, w, h) in all_.items())
    # the browser prints the page once everything is loaded, and the picture "wait" is loaded when every view has said what it measured
    top = f"<!DOCTYPE html><body><pre id=out></pre><img src=/wait><script>let n=0;addEventListener('message',e=>{{out.textContent+=JSON.stringify(e.data)+'\\n';if(++n==={len(all_)})fetch('/done')}})</script>{frames}</body>"
    done = threading.Event()

    class Pages(BaseHTTPRequestHandler):
        def do_GET(self):
            name, _, rest = self.path.partition('?')[0].strip('/').partition('/')
            if name == 'wait': done.wait(60)
            if name == 'done': done.set()
            body = top if not name else page if name in all_ and not rest else json.dumps(all_[name][0]) if name in all_ and rest == 'state.json' else None
            self.send_response(200 if body else 404); self.send_header('Content-Type', 'application/json' if rest else 'text/html; charset=utf-8'); self.end_headers()
            if body: self.wfile.write(body.encode('utf-8'))

        def log_message(self, *a): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Pages); threading.Thread(target=server.serve_forever, daemon=True).start()
    r = subprocess.run([browser, '--headless=new', '--disable-gpu', '--no-first-run', *([] if os.name == 'nt' else ['--no-sandbox']), f"--user-data-dir={tmp_path_factory.mktemp('browser')}", '--window-size=1280,720', '--force-device-scale-factor=1.5',
                        '--dump-dom', f'http://127.0.0.1:{server.server_port}/'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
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
    i = x['intro']; assert i['tiles'] == 3 and not i['cut'] and i['hands'] == (['Gamepad'] if view == 'tour' else ['Mouse and keyboard']) and i['on'] == (0 if view == 'tour' else 2), i
    assert x['cards'] == 4 and not x['cut'] and not x['aside'] and not x['over'], x
    assert not x['after'] and x['again'] == 3 and x['gone'], 'a click ends it, the "?" brings it back, Escape ends it too'


@pytest.mark.parametrize('view', ['road', 'roadwindow', 'picks', 'calm', 'ratestop'])
def test_the_next_passives_stay_in_their_box(seen, view):
    x = seen[view]['road']; assert not x['out'], x


def test_two_picks_with_long_words_are_both_whole(seen):
    assert [all(w in p for w in ('evade', 'from')) for p in seen['road']['road']['picks']] == [True, True], seen['road']['road']


def test_the_line_at_the_top_has_all_three_rates(seen): assert seen['rates']['rates']['top'] == ['1,355', '14.9', '124'], seen['rates']['rates']


def test_the_rates_have_one_place(seen):
    """The band over the page, and while a card of the coach needs the room a line at the top. Without prices neither."""
    x = seen['ratestop']['rates']; assert x['band'] and not x['line'] and not x['big'] and not x['cut'] and x['lines'] == 3, x
    x = seen['rates']['rates']; assert x['line'] and not x['band'] and not x['big'], x
    assert not any(seen['calm']['rates'][k] for k in ('band', 'line', 'big'))


@pytest.mark.parametrize('view', ['bandgoals', 'bandsaid', 'road', 'roadwindow', 'ratestop'])
def test_the_road_and_the_list_fit_under_the_band(seen, view):
    x = seen[view]; assert x['rates']['band'] and not x['rates']['cut'] and not x['on_top'] and x['below'] <= 0 and not x['out'] and not x['road']['out'] and x['road']['picks'], x
    if view == 'bandgoals': assert x['puts'] == 3 and len(x['road']['picks']) == 2, x


def test_the_band_says_the_last_hour_and_the_day(seen):
    assert seen['ratestop']['rates']['moves'] == ['1H ▲ 15% 24H ▼ 12%'] * 3, seen['ratestop']['rates']['moves']
    assert seen['daily']['rates']['moves'] == ['24H ▼ 12%'] * 3, 'poe.ninja knows no hours'


def test_prices_say_where_they_are_from(seen):
    assert 'Prices until' in seen['hourly']['rates']['until'] and 'DivView' not in seen['daily']['rates']['said'] and 'poe.ninja' in seen['daily']['rates']['said']
    assert seen['daily']['rates']['candles'] == 0 and seen['daily']['rates']['others'] == 2, 'eight days are no candles'


@pytest.mark.parametrize('view', ['hourly', 'hourlywindow'])
def test_new_rates_fill_the_screen_and_a_click_ends_it(seen, view):
    x = seen[view]['rates']; assert x['big'] and not x['cut'] and not x['after'], x
    assert all(n in x['said'] for n in ('1,355', '14.9', '124')), x


@pytest.mark.parametrize('view', ['signs', 'signswindow'])
def test_what_to_sell_and_to_buy_stands_under_the_rates(seen, view):
    x = seen[view]['rates']; assert x['big'] and not x['cut'] and not x['after'] and x['opened'] and x['closed'], x
    assert all(n in x['said'] for n in ('Orb of Chance', '28%', 'Nothing now', '2.5 Divine', 'right 69%')) and x['said'].count('right') == 2, 'nine times are too few for a percentage'


@pytest.mark.parametrize('view', ['rates', 'ratestop', 'hourly', 'hourlyshop'])
def test_a_click_on_the_rates_shows_them_big(seen, view): x = seen[view]['rates']; assert x['opened'] and x['closed'], x


def test_the_big_view_stays_until_something_is_new(seen):
    """Ten minutes later it is still there. Something new has the page for a minute, more of it starts the minute again, then the prices are back. Closed, they stay away."""
    assert seen['ratestop']['rates']['stays'] == [True, False, False, False, False, True, False, False, False]


@pytest.mark.parametrize('view', ['ratestop', 'hourly', 'hourlywindow', 'signs', 'signswindow'])
def test_a_click_on_a_pair_puts_it_on_the_stage(seen, view):
    """Four hours are a candle, nothing runs over the edge or over something else. A click goes back to all pairs, the cross closes it, and next time all pairs come first."""
    x = seen[view]['rates']; assert x['others'] == 2 and x['candles'] == 42 + 1 and not x['out'] and not x['over'], x
    assert 'Sat' in x['week'] and '14.9' in x['week'] and x['back'] == 3 and x['shut'] and x['fresh'], x


@pytest.mark.parametrize('view', ['hourlyshop', 'hourlyphone'])
def test_new_rates_never_cover_finds_or_a_phone(seen, view): assert not seen[view]['rates']['big'] if view == 'hourlyshop' else seen[view]['rates']['band'] and not seen[view]['rates']['big']


def test_a_list_is_cut_again_when_the_bag_takes_its_room(seen):
    x = seen['baggoals']['less']; assert x['before'] == 3 and 0 < x['after'] < 3 and not x['out'], x


def test_the_first_look_comes_only_once(seen): assert seen['calm']['cards'] == 0


@pytest.mark.parametrize('view', ['calm', 'phone', 'ratestop', 'bandsaid', 'bandgoals', 'roadwindow'])
def test_the_note_about_what_is_new_lies_on_top(seen, view): assert seen[view]['news'], 'on Dec 29, 2026 it was written behind the passive tree, and both could not be read'


@pytest.mark.parametrize('view', ['item', 'itemwindow', 'itemphone', 'itemorb'])
def test_a_copied_item_fits_with_everything_on_it(seen, view):
    x = seen[view]; assert x['finds'] == 1 and x['page'].startswith('shop') and not x['cutoff'] and not x['on_top'], x
    assert view == 'itemorb' or 'Plant Skills' in x['watch'][0], 'the catch stays, whatever has to go'


@pytest.mark.parametrize('view', ['market', 'marketwindow', 'marketphone'])
def test_a_find_is_never_cut_off(seen, view):
    """What a card says last is what keeps the player from buying the wrong thing."""
    x = seen[view]; assert x['finds'] == 3 and not x['cutoff'] and not x['on_top'], x
    assert len(x['watch']) == 3 and all('2 Dexterity short' in w for w in x['watch']), x


@pytest.mark.parametrize('view', ['pair', 'pairwindow', 'pairphone'])
def test_a_pair_says_first_what_both_do_together(seen, view):
    x = seen[view]; assert x['finds'] == 3 and not x['cutoff'] and not x['on_top'], x
    assert len(x['watch']) == 3 and 'Greater Storm Rune' in x['watch'][0], x


def test_the_hourly_prices_can_be_switched_off(seen): assert seen['hourly']['rates']['big'] and not seen['nohourly']['rates']['big']


@pytest.mark.parametrize('view', ['market', 'marketwindow'])
def test_a_find_stays_as_it_is_after_a_click(seen, view): assert seen[view]['card'] is True, 'its pictures and lines were replaced with bare text'


@pytest.mark.parametrize('view, prizes, coins', [('bag', 4, 5), ('bagwindow', 4, 5), ('bagphone', 4, 5), ('bagtwo', 2, 1), ('bagpoor', 3, 1)])
def test_the_bag_shows_the_best_large_and_whole(seen, view, prizes, coins):
    x = seen[view]; b = x['bag']; assert (b['prizes'], b['coins']) == (prizes, coins) and not b['out'] and not b['small'] and b['whole'], x
    if view == 'bag': assert b['text'][2] == '153+ Exalted' and '14 without a price' in b['foot'], b


@pytest.mark.parametrize('view', ['step', 'stepwindow', 'broken'])
def test_spirit_over_the_limit_is_seen_in_every_view(seen, view): assert seen[view]['spirit'] and not seen[view]['out'], seen[view]


def test_what_can_be_clicked(seen):
    assert {v: x['nested'] for v, x in seen.items() if x['nested']} == {}, 'a button in a button cannot be reached with the keyboard'
    assert seen['step']['close'] and seen['calm']['puts'] and seen['tour']['inert'] and not seen['calm']['inert']
    assert set(seen['broken']['fix']) == {'!'}, 'broken is more than another colour'
    x = seen['headsup']; assert x['back'] == 'Keep it' and x['again_'], x
    x = seen['picks']; assert x['second'].split() == ['pick', 'on', 'big'] and x['bigger'] == 'bigtrue' and x['smaller'] == 'false', x
    assert {v: x['small'] for v, x in seen.items() if 'phone' in v and x['small']} == {}, 'a thumb needs 44 pixels'


def test_the_arrows_are_for_somebody_without_a_log(seen):
    x = seen['nolog']; act = seen['act']['head'].partition(' in ')[2]; assert x['arrows'] == 2 and act and act.split(',')[0][:5] in x['head'], x
    assert not seen['closed']['arrows'] and not seen['calm']['arrows']


def test_a_heads_up_does_not_repeat_the_list(seen): assert 'The same again' not in seen['twice']['line']


def test_the_whole_page_fits_on_a_screen(seen): assert {v: x['below'] for v, x in seen.items() if 'phone' not in v and x['below'] > 0} == {}, 'nobody scrolls on a TV'
