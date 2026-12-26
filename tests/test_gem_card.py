"""Gem level cards and attribute_step() sharing the same worthiness measure (PoB2 Data/Skills/act_dex.lua, Data/Gems.lua, Modules/StatDescriber.lua)."""
import copy, json, os, time

import pytest

import card, character, characters, core, now, prices, tables, todo, totals


def _setup_hero(tmp_path, monkeypatch, kind, skills, level=None, book=None, extra_mods=()):
    base = tmp_path / 'player'
    c = copy.deepcopy(characters.made(kind))
    if level is not None: c['character']['level'] = level
    c['character']['skills'] = skills
    if extra_mods:
        it = next(i for i in c['character']['equipment'] if i['inventoryId'] == 'Amulet')
        it['explicitMods'] = list(it.get('explicitMods') or []) + [dict(description=m) for m in extra_mods]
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
    if book is None:
        book = dict(at=time.time() - 2 * 3600, league='Test League', divine=250,
                    stack={'Uncut Spirit Gem (Level 19)': [45.0, 50, 'UncutGems'], 'Uncut Skill Gem (Level 13)': [4.0, 50, 'UncutGems'], 'Uncut Skill Gem (Level 12)': [2.0, 50, 'UncutGems']},
                    uniques=[], missing=[])
    monkeypatch.setattr(prices, 'load', lambda: book)
    return card.Hero(source=str(src), c=c['character'], cls=characters.character_class(c['character']), plan={}, act=7, ahead=7)


def _skill_entry(c, name):
    return next(s for s in now.worn(c, {})[0] if s['name'] == name)


def test_wind_dancer_17_to_19_is_not_worth_buying_and_hidden_from_attribute_step(data, tmp_path, monkeypatch):
    t = tables.load()
    wd_base = t['gems']['Wind Dancer']
    need_19 = totals.attribute_need(t['levels'][18], wd_base['Dex'])
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3), characters.gem('Wind Dancer', 1, 17, (), 2, spirit=30)]
    h = _setup_hero(tmp_path, monkeypatch, 'ranger', skills, level=85)
    have_dex = now.attributes_short(h.c, h.n)['Dex']
    delta = (need_19 - 1) - have_dex
    if delta:
        h = _setup_hero(tmp_path / 'adj', monkeypatch, 'ranger', skills, level=85, extra_mods=[f'{delta:+d} to Dexterity'])
    assert now.attributes_short(h.c, h.n)['Dex'] == need_19 - 1

    out = card.gem(h, 'Wind Dancer', 19)
    verdict = next(line for line in out.splitlines() if line.startswith('VERDICT:'))
    assert 'not worth buying' in verdict.lower() and 'Uncut Spirit Gem' in verdict, out
    assert 'Gain a stage every 1.14 seconds instead of 1.18' in out, out
    assert '3 maximum stages' in out and '10% more Evasion Rating per stage' in out, out
    assert 'Uncut Spirit Gem (Level 19): 45 Exalted' in out and '2 h ago' in out, out
    assert 'Gale Force' in out and 'not the main buff' in out, out
    assert not any(bad in out for bad in ('\u2014', '\u2192', 'None', 'nan', 'inf ')), out

    # Same measure in todo.attribute_step() and now.lights(): Wind Dancer 17 -> 19 must not trigger "1 more Dexterity".
    wd = _skill_entry(h.c, 'Wind Dancer')
    assert wd['kind'] == 'buff'
    assert 'Wind Dancer' in t['spirit_gems'] and 'Wind Dancer' in t['buff_stats']
    assert todo.attribute_step([wd], 85, now.attributes_short(h.c, h.n)) == []
    lamps = {x['name']: x for x in now.lights(h.n, [wd], 85)}
    assert lamps['Dex']['light'] != 'up' or lamps['Dex']['more'] == 0


def test_worthwhile_skill_gem_upgrade_and_attribute_step(data, tmp_path, monkeypatch):
    t = tables.load()
    la_base = t['gems']['Lightning Arrow']
    need_12 = totals.attribute_need(t['levels'][11], la_base['Dex'])
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3)]
    h = _setup_hero(tmp_path, monkeypatch, 'ranger', skills, level=60)
    have_dex = now.attributes_short(h.c, h.n)['Dex']
    delta = (need_12 - 1) - have_dex
    if delta:
        h = _setup_hero(tmp_path / 'adj', monkeypatch, 'ranger', skills, level=60, extra_mods=[f'{delta:+d} to Dexterity'])

    out = card.gem(h, 'Lightning Arrow', 12)
    assert 'VERDICT: Not yet:' in out and '1 Dexterity short' in out and 'Worth upgrading' in out, out
    assert 'Uncut Skill Gem (Level 12): 2.0 Exalted' in out and '% damage' in out, out
    assert not any(bad in out for bad in ('\u2014', '\u2192')), out

    la = _skill_entry(h.c, 'Lightning Arrow')
    steps = todo.attribute_step([la], 60, now.attributes_short(h.c, h.n))
    assert steps and steps[0]['a'] == '1 more Dexterity' and 'Lightning Arrow' in steps[0]['b'] and 'gem 12' in steps[0]['b']


def test_gem_card_edge_cases(data, tmp_path, monkeypatch):
    skills = [characters.gem('Lightning Arrow', 0, 11, (), 3)]
    old_book = dict(at=time.time() - 3 * 86400, league='Test League', divine=250, stack={'Uncut Skill Gem (Level 13)': [4.0, 10, 'UncutGems']}, uniques=[], missing=[])
    h = _setup_hero(tmp_path, monkeypatch, 'ranger', skills, level=60, book=old_book)

    same = card.gem(h, 'Lightning Arrow', 11)
    assert 'Already at level 11.' in same

    high = card.gem(h, 'Lightning Arrow', 21)
    assert 'stop at level 20' in high

    old_price = card.gem(h, 'Lightning Arrow', 13)
    assert '3 days ago, old' in old_price

    monkeypatch.setattr(prices, 'load', lambda: dict(at=0, league='Test League', divine=0, stack={}, uniques=[], missing=[]))
    no_price = card.gem(h, 'Lightning Arrow', 13)
    assert 'no saved prices yet' in no_price

    with pytest.raises(card.Unknown, match='no such skill'):
        card.gem(h, 'Fireball', 12)
    assert todo.gem_worth(True, [('wind_dancer_stages_gained_every_x_ms', 1180, 1140)]) == (False, 'only trifles change')
    assert todo.gem_worth(True, [('wind_dancer_maximum_number_of_stages', 3, 4)])[0] is True
    assert todo.gem_worth(False, [('baseMultiplier', 0.66, 0.76)])[0] is True
