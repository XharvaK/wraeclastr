"""Stands in for Path of Building with the timer: same two text files, same words, no window, no internet. The tests start it through display/hidden.py.

    python tests/fake_pob.py <folder for its notes> <file for the answers> [silent | deaf]

In the folder: "login" is there when the player is logged in. characters.json and <name>.json are what the server of the game would say.
silent never writes a word, deaf never closes when it is asked to.
"""
import os, shutil, sys, time

notes, answer, mode = sys.argv[1], sys.argv[2], (sys.argv[3:] or [''])[0]
AUTO = os.environ['WRAECLASTR_AUTO']; at = lambda *p: os.path.join(notes, *p); started = int(time.time())
LOGIN = 'https://www.pathofexile.com/oauth/authorize?client_id=pob&response_type=code&scope=account:characters&state=0&code_challenge=made-up&redirect_uri=http://localhost:49082'
heard, status, state, note, signing = dict.fromkeys(('request', 'characters', 'login'), started - 1), {}, 'starting', '', False
with open(at('pid'), 'w') as f: f.write(str(os.getpid()))
with open(at('starts'), 'a') as f: f.write('x')


def want():
    try:
        with open(os.path.join(AUTO, 'want.txt'), encoding='utf-8') as f: return dict(x.rstrip('\n').partition('=')[::2] for x in f)
    except OSError: return {}


def tell(new=None, why=''):
    global state, note
    if new: state, note = new, why
    try:
        with open(os.path.join(AUTO, 'status.txt'), 'w', encoding='utf-8') as f:
            f.write(''.join(f'{k}={v}\n' for k, v in dict(beat=int(time.time()), state=state, note=note, busy=0, **status).items()))
    except OSError: pass  # a virus scanner has it for a moment. The real one does not mind either, and writes again


def fetch(name, what):
    status[f'last_{what}'] = int(time.time())
    if not os.path.exists(at('login')): return tell('login', 'Path of Building needs you to log in once')
    if not os.path.exists(at(name + '.json')): return tell('error', 'Response code: 404')
    shutil.copyfile(at(name + '.json'), answer); status['last_ok' if what == 'try' else 'last_list_ok'] = int(time.time()); tell('ok')


while mode == 'silent': time.sleep(.1)
while True:
    w = want(); new = [k for k in heard if w.get(k, '').isdigit() and int(w[k]) > heard[k]]
    if w.get('quit', '').isdigit() and int(w['quit']) >= started and mode != 'deaf': tell('off', 'closed'); break
    if signing:
        if os.path.exists(at('login')): signing = False; status['last_sign_ok'] = int(time.time()); tell('ok')
        elif os.path.exists(at('refused')): signing = False; tell('login', 'the login did not work: access_denied')
    elif 'login' in new:
        heard['login'] = int(w['login']); status['last_sign'] = int(time.time()); signing = True; tell('signing')
        with open(os.path.join(AUTO, 'login.txt'), 'w') as f: f.write(LOGIN + '\n')
    elif 'characters' in new: heard['characters'] = int(w['characters']); fetch('characters', 'list')
    elif 'request' in new: heard['request'] = int(w['request']); fetch(w.get('character', ''), 'try')
    else: tell()
    time.sleep(.1)
