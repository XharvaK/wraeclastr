"""Puts a made-up character into a player folder of its own, with settings, a build profile, an import and a game log. The tools run on it as they do on a real one.

    py tests/play.py witch C:/some/empty/folder     then set WRAECLASTR_PLAYER to that folder and use coach.py as usual
    py tests/play.py --answers witch C:/folder      the answers of somebody who runs setup, for setup.py --answers C:/folder/said.json
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'tools')]

AREAS = dict(sorceress=[('G1_town', 'Clearfell Encampment', 15), ('G1_4', 'Grelwood', 4), ('G1_7', 'Cemetery of the Eternals', 9), ('G1_town', 'Clearfell Encampment', 15)], witch=[('G2_town', 'The Ardura Caravan', 32), ('G3_3', 'Jungle Ruins', 34), ('G3_6_1', "Jiquani's Machinarium", 38), ('G3_town', 'Ziggurat Encampment', 44)],
             ranger=[('G4_10', 'Journey', 50), ('G5_2', 'Blighted Crypt', 59), ('G5_town', 'Encampment', 60)], warrior=[('MapBloodwood', 'Bloodwood', 74), ('MapHideoutFelled_Claimable', 'Felled Hideout', 65)])


def log_text(kind, name, start):
    """A game log with what the coach reads, and some lines it must ignore."""
    out, t = [], start
    at = lambda: time.strftime('%Y/%m/%d %H:%M:%S', time.localtime(t))
    out.append(f'{at()} ***** LOG FILE OPENING *****')
    for k, (code, title, level) in enumerate(AREAS[kind]):
        t += 5; out.append(f'{at()} 1000{k} 2caa [DEBUG Client 100] Generating level {level} area "{code}" with seed {40 + k}')
        t += 2; out.append(f'{at()} 1001{k} 775a [INFO Client 100] [SCENE] Set Source [{title}]')
        t += 200; out.append(f'{at()} 1002{k} 3ef2 [INFO Client 100] #Somebody: {name} has been slain. I say this in the chat')
        t += 400
    out.append(f'{at()} 10099 3ef2 [INFO Client 100] : Somebody (Witch) is now level 99')
    return '\n'.join(out) + '\n'


def folder(kind, where, **settings):
    """Fill the folder. The tools must be loaded with WRAECLASTR_PLAYER pointing to it already."""
    import characters, core, imports, roster
    assert os.path.normcase(core.PLAYER) == os.path.normcase(os.path.abspath(where)), 'set WRAECLASTR_PLAYER first'
    os.makedirs(core.AUTO, exist_ok=True)
    c = characters.made(kind)['character']
    s = core.load_toml(os.path.join(where, 'none.toml'), core.SETTINGS_SHAPE)
    s['you'].update(name='Sam', playing=c['name'], time_zone='Europe/Paris'); s['pob'].update(folder=core.pob_folder(), answers=os.path.join(where, 'answer.json'), sync='manual'); s['game'].update(log=os.path.join(where, 'Client.txt'), filters=os.path.join(where, 'filters')); s['market']['on'] = True; s['display']['mode'] = 'none'  # nobody who tries something wants a window over their game
    for section, new in settings.items(): s[section].update(new)
    core.save_settings(s)
    p = core.load_toml(os.path.join(where, 'none.toml'), core.PROFILE_SHAPE)
    p['character'].update(name=c['name'], ascendancy='', league=c['league'], **{'class': characters.character_class(c)}); p['build'].update(characters.BUILD[kind]); p['build']['summary'] = f'A made-up {characters.character_class(c)}'
    roster.take(c['name']); core.save_profile(p)
    with open(os.path.join(where, 'Client.txt'), 'w', encoding='utf-8') as f: f.write(log_text(kind, c['name'], time.time() - 610 * len(AREAS[kind])))
    with open(os.path.join(where, 'answer.json'), 'w', encoding='utf-8') as f: json.dump(characters.made(kind), f)
    path, reason = imports.save()
    assert path, reason
    return c


def answers(kind, base, **more):
    """What setup needs from somebody who has this character: the answer of the game's server, a log, a filter folder and what they say. Returns the file for --answers."""
    import characters, core
    base = os.path.abspath(base); at = lambda name: os.path.join(base, name); name = ''
    os.makedirs(at('filters'), exist_ok=True)
    if os.path.exists(core.DB):  # characters are made from the database, so on an empty PC the first parts of setup come before them
        c = characters.made(kind); name = c['character']['name']
        with open(at('answer.json'), 'w', encoding='utf-8') as f: json.dump(c, f)
    with open(at('Client.txt'), 'w', encoding='utf-8') as f: f.write(log_text(kind, name, 1.78e9))
    said = dict(strict=True, fetch=False, name='Sam', coach='codex', input='gamepad', clock_of_pc=False, time_zone='Europe/Paris', download_packages=True, pob_answers=at('answer.json'), log=at('Client.txt'),
                filters=at('filters'), character=name, profile_fits=True, draft_again=False, summary=None,
                display='window', phone=False, sound=True, sync=False, market=False, download_filter=True, install_filter=False, download_wiki=False, look=False); said.update(more)
    said.update(dict(pob_folder=os.environ['WRAECLASTR_POB']) if os.environ.get('WRAECLASTR_POB') else dict(pob=None, download_pob=True, pob_update=True))  # a PC that has nothing gets it from GitHub
    with open(at('said.json'), 'w', encoding='utf-8') as f: json.dump(said, f)
    return at('said.json')


if __name__ == '__main__' and sys.argv[1] == '--answers': print(answers(sys.argv[2], sys.argv[3]))
elif __name__ == '__main__':
    os.environ['WRAECLASTR_PLAYER'] = sys.argv[2]
    print(folder(sys.argv[1], sys.argv[2])['name'], 'is ready in', sys.argv[2])
