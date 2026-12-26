"""Support cards for muted skills and always-on skills (measured facts kept apart from gem text)."""
import copy, json, os

import card, characters, core, engine, reference


def _hero(tmp_path, monkeypatch, kind, skills, plan=None, extra_amulet=()):
    base = tmp_path / 'player'
    c = copy.deepcopy(characters.made(kind))
    c['character']['skills'] = skills
    if extra_amulet:
        it = next(i for i in c['character']['equipment'] if i['inventoryId'] == 'Amulet')
        it['explicitMods'] = list(it.get('explicitMods') or []) + [dict(description=m) for m in extra_amulet]
    char_dir = base / 'characters' / c['character']['name']
    (char_dir / 'auto').mkdir(parents=True, exist_ok=True)
    src = char_dir / 'auto' / 'last_import.json'
    src.write_text(json.dumps(c), encoding='utf-8')
    profile = copy.deepcopy(core.load_toml(os.devnull, core.PROFILE_SHAPE))
    profile['character'].update(name=c['character']['name'], **{'class': characters.character_class(c['character'])}, league='Test League')
    profile['build'].update(characters.BUILD[kind])
    core.write_text(str(char_dir / 'build.toml'), core.toml_text(core.PROFILE_SHAPE, profile, 'test'))
    (base / 'settings.toml').write_text(f'[you]\nplaying = "{c["character"]["name"]}"\n', encoding='utf-8')
    for attr, rel in dict(PLAYER='', AUTO='auto', SETTINGS='settings.toml', LEARNED='LEARNED.md', CHARACTERS='characters').items():
        monkeypatch.setattr(core, attr, str(base / rel) if rel else str(base))
    monkeypatch.setattr(core, '_hero', [])
    monkeypatch.setattr(core, '_kept', {})
    monkeypatch.setattr(card, 'FILE', str(char_dir / 'auto' / 'cards.json'))
    return card.Hero(source=str(src), c=c['character'], cls=characters.character_class(c['character']), plan=plan or {}, act=7, ahead=7)


def test_muted_skill_says_supports_do_nothing_unless_gem_text_says_otherwise(data, tmp_path, monkeypatch):
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3), characters.gem('Wind Dancer', 1, 17, ('Vitality I',), 2, spirit=30)]
    h = _hero(tmp_path, monkeypatch, 'ranger', skills, plan=dict(muted=['Lightning Arrow', 'Wind Dancer']))

    def no_engine(*a, **k): raise AssertionError('muted skill check should not launch Path of Building')
    monkeypatch.setattr(engine, 'run', no_engine)

    # Regular muted active skill: supports do nothing.
    out = card.support(h, 'Lightning Arrow')
    assert 'VERDICT: You muted Lightning Arrow, so its supports do nothing.' in out, out
    assert 'plan unmute "Lightning Arrow"' in out

    # Specific non-passive support on muted skill: does nothing.
    out_one = card.support(h, 'Lightning Arrow', 'Lightning Attunement')
    assert 'VERDICT: You muted Lightning Arrow, so Lightning Attunement does nothing here.' in out_one, out_one
    assert 'GEM TEXT (not measured):' in out_one

    # Muted persistent buff with a support whose own text says it acts while active: calls out the exception.
    out_buff = card.support(h, 'Wind Dancer')
    assert 'Vitality I' in out_buff and 'works while the skill is active' in out_buff, out_buff
    assert 'GEM TEXT (not measured):' in out_buff
    assert 'Measured: skipped because this skill is muted' in out_buff


def test_always_on_skill_utility_supports_and_spirit_short(data, tmp_path, monkeypatch):
    # First with plenty of Spirit spare: utility supports fit, measured facts kept apart from gem text.
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3), characters.gem('Wind Dancer', 1, 17, (), 2, spirit=30)]
    h_rich = _hero(tmp_path / 'rich', monkeypatch, 'ranger', skills, extra_amulet=['+100 to Spirit', '+40 to Strength', '+40 to Intelligence'])
    out = card.support(h_rich, 'Wind Dancer')
    assert 'utility support' in out and 'fit Wind Dancer right now' in out or 'fits Wind Dancer right now' in out, out
    assert 'FACTS:' in out and 'GEM TEXT (not measured):' in out, out
    assert 'Spirit' in out and not any(bad in out for bad in ('\u2014', '\u2192', 'None', 'nan', 'inf ')), out

    # Check a specific utility support asked on an always-on skill.
    one = card.support(h_rich, 'Wind Dancer', 'Cannibalism I')
    assert 'GEM TEXT (not measured):' in one and 'Cannibalism I' in one and 'FACTS:' in one, one
    assert 'recover Life' in one or 'Life on kill' in one or 'life' in one.lower(), one

    # Now with 0 spare Spirit and a fake ranked() whose cheapest support costs 15 Spirit: exact shortage message.
    h_poor = _hero(tmp_path / 'poor', monkeypatch, 'ranger', [characters.gem('Lightning Arrow', 0, 11, (), 3), characters.gem('Wind Dancer', 1, 17, (), 2, spirit=100)])
    fake_row = dict(name='Vitality I', blank=False, side=True, grown=None, over=None, spirit=20, colour='Strength', open=[],
                    full=False, only=False, cooldown=False, lineage=False, tier=1, text='Supports Persistent Buff Skills, causing you to gain Life Regeneration while the Skill is active.',
                    gain=[0, 0, 0, 0], told=[], heavy=[], helps=True)
    monkeypatch.setattr(card, 'ranked', lambda *a, **k: dict(now=[], new=[fake_row], more=[], damage=0, assumed=[], free=True, orb=''))
    short_out = card.support(h_poor, 'Wind Dancer')
    assert 'VERDICT: Nothing fits yet, you are 20 Spirit short.' in short_out, short_out
    assert 'FACTS:' in short_out and 'Path of Building does not measure utility effects' in short_out, short_out
    assert 'GEM TEXT (not measured):' in short_out and 'Vitality I (20 Spirit, 5 Strength):' in short_out, short_out
    # Ask for that single support directly too.
    short_one = card.support(h_poor, 'Wind Dancer', 'Vitality I')
    assert '20 Spirit short' in short_one and 'GEM TEXT (not measured):' in short_one, short_one


def test_a_support_costs_its_spirit_even_when_little_is_left(data, tmp_path, monkeypatch):
    """Path of Building stops counting at what the character has, so with 4 Spirit left Clarity II seemed to cost 4 and not 20."""
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3), characters.gem('Wind Dancer', 1, 17, (), 2, spirit=30)]
    h = _hero(tmp_path, monkeypatch, 'ranger', skills, extra_amulet=['+40 to Strength', '+40 to Intelligence'])
    left = card.totals.spirit(h.c, h.cls)['spare'] - 4; h = _hero(tmp_path / 'full', monkeypatch, 'ranger', [skills[0], characters.gem('Wind Dancer', 1, 17, (), 2, spirit=30)], extra_amulet=['+40 to Strength', '+40 to Intelligence', f'-{left} to Spirit'])
    assert left > 0 and card.totals.spirit(h.c, h.cls)['spare'] == 4
    cost = {x['name']: x['spirit'] for x in card.ranked(h, 'Wind Dancer')['new']}
    assert cost['Clarity I'] == 10 and cost['Clarity II'] == 20, cost


def test_rule_files_match_and_list_new_commands():
    from conftest import ROOT
    texts = [open(os.path.join(ROOT, f), encoding='utf-8').read() for f in ('AGENTS.md', 'CLAUDE.md', 'GEMINI.md')]
    assert texts[0] == texts[1] == texts[2]
    assert 'coach.py card gem "Skill" 19' in texts[0]
    assert 'muted and always-on skills' in texts[0]
