"""Drafts the build profile from an import: what wins the fights, which weapons and armour the build uses, and which of Path of Building's
switches are on in its fights. It is a first guess from what the character wears and has socketed. The player confirms it.
"""
import collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character, core, engine, gear, reference  # noqa: E402

# What Path of Building assumes only when it is told, and how a passive or a line says the same thing
SWITCHES = {'conditionHitRecently': r"(?<!been )Hit(?: an Enemy)? Recently", 'conditionHitMeleeRecently': r'Melee Hit Recently|Hit .*with a Melee .*Recently', 'conditionHitProjectileRecently': r'Projectile Hit Recently|Hit .*with a Projectile .*Recently',
            'conditionHitSpellRecently': r'Hit .*with a Spell .*Recently', 'conditionAttackedRecently': r'Attacked Recently', 'conditionCastSpellRecently': r'Cast a Spell Recently', 'conditionUsedSkillRecently': r'used a Skill Recently',
            'conditionUsedMinionSkillRecently': r'used a Minion Skill Recently', 'minionsConditionCreatedRecently': r'Minions? .*created Recently|created .*Minion.* Recently', 'conditionBlockedRecently': r'Blocked Recently'}
FIGHTS = {'melee': ['conditionHitRecently', 'conditionHitMeleeRecently', 'conditionAttackedRecently', 'conditionUsedSkillRecently'], 'ranged': ['conditionHitRecently', 'conditionHitProjectileRecently', 'conditionAttackedRecently', 'conditionUsedSkillRecently'],
          'spell': ['conditionHitRecently', 'conditionHitSpellRecently', 'conditionCastSpellRecently', 'conditionUsedSkillRecently'], 'minion': ['conditionUsedMinionSkillRecently', 'minionsConditionCreatedRecently', 'conditionUsedSkillRecently']}
STARTS = {'Warrior': ['armour'], 'Ranger': ['evasion'], 'Huntress': ['evasion'], 'Witch': ['energy shield'], 'Sorceress': ['energy shield'], 'Mercenary': ['armour', 'evasion'], 'Duelist': ['armour', 'evasion'], 'Druid': ['armour', 'energy shield'], 'Monk': ['evasion', 'energy shield'], 'Shadow': ['evasion', 'energy shield']}
KINDS = ('armour', 'evasion', 'energy shield')
DAMAGE = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
WORDS = {'melee': 'fights up close', 'ranged': 'fights from a distance', 'spell': 'casts spells', 'minion': 'lets minions fight'}


# What a character has to make in the fight first, and what then counts as full: Path of Building knows no half. That is the best case.
RESOURCES = {'Power Charge': ('usePowerCharges', 'conditionGainedPowerChargeRecently'), 'Frenzy Charge': ('useFrenzyCharges', 'conditionGainedFrenzyChargeRecently'), 'Endurance Charge': ('useEnduranceCharges',),
             'Rage': ('multiplierRage=max',), 'Combo': ('multiplierCombo=max',)}
WRITES = {s for f in FIGHTS.values() for s in f}  # what only a draft puts there, by the way the build fights
DRAFTED = core.Mine('auto', 'draft.json')  # the switches of the last draft. Whatever else is in the profile came from the player
MAKES = r'\b(?<!cannot )(?:gain|grant|generat|regenerat|build|give|fuel)(?:s|e|es|ed|ing)?\b(?: you| your| up to| at least| a| an| one| additional| maximum| \d+(?:\.\d+)?%?)* '
OTHERS = re.compile(r'(?:Allies|Minions|Companions|Supports Skills which generate)\b|.*(?:would|when you|you.ve) gain', re.I)  # it is not the character who has it, or somebody else has to make it first


def gem(name):
    """(type, tags, weapons) of a skill gem, tags of every version of it together."""
    rows = reference.rows("SELECT gem_type, tags, weapon FROM gems WHERE name = ? AND kind = 'skill'", name)
    return (rows[0][0], {t.strip() for _, tags, _ in rows for t in (tags or '').split(',')}, rows[0][2] or '') if rows else ('', set(), '')


def style_of(name):
    kind, tags, _ = gem(name)
    if kind == 'Minion' or 'Minion' in tags: return 'minion'
    if kind == 'Spell': return 'spell'
    if kind == 'Attack': return 'melee' if 'Melee' in tags else 'ranged'
    return None


def strongest(source, c, act):
    """[(name, supports, damage)] of the skills that hurt, the one the build is made around first: the most supports, then the most damage."""
    mine = [g for g in c.get('skills') or [] if g.get('inventoryId') == 'SkillSlots' and style_of(g.get('typeLine'))]
    try: dps = {k: v[0] for k, v in engine.run(source, act, [[g['typeLine'], 'skill', g['typeLine']] for g in mine], skills=[])['gains'].items()} if mine else {}
    except engine.Trouble: dps = {}
    rows = [(g['typeLine'], len(g.get('socketedItems') or []), dps.get(g['typeLine'], 0)) for g in mine]
    hurt = [r for r in rows if r[2] > 0] or rows
    return sorted(hurt, key=lambda r: (-r[1], -r[2]))


def armour_kinds(c, cls):
    """What the armour is made of, by the bases that are worn. A new character has none that says anything: then what the class starts with."""
    seen, pieces = collections.Counter(), 0
    for it in c.get('equipment') or []:
        base = gear.base_of(it)
        if not base or it.get('inventoryId') not in ('BodyArmour', 'Helm', 'Gloves', 'Boots') or not base.get('subtype'): continue
        weight = 2 if it['inventoryId'] == 'BodyArmour' else 1; pieces += weight
        for k in base['subtype'].lower().split('/'): seen[k] += weight
    return [k for k in KINDS if seen[k] * 2 >= pieces] if pieces >= 2 and seen else STARTS.get(cls, ['armour'])


def makes(c):
    """{'Rage': 'Rage II', ...}: what the character makes in a fight, and the first gem, passive or item that says so."""
    says = []
    for g in c.get('skills') or []:
        for name in [g.get('typeLine')] + [s.get('typeLine') for s in g.get('socketedItems') or []]: says += [(name, d) for (d,) in reference.rows('SELECT description FROM gems WHERE name = ?', name)]
    cls = character.class_of(c)
    for i in character.allocated(c):
        if i in reference.nodes(): name, stats = reference.display(i, cls); says += [(name, character.clean(s)) for s in stats]
    for it in (c.get('equipment') or []) + (c.get('jewels') or []): says += [(it.get('name') or it.get('typeLine'), x) for x in character.lines_of(it)]
    out = {}
    for name, text in says:
        for part in re.split(r'(?<=\.) |\n', text or ''):
            part = re.sub(r'(Power|Frenzy|Endurance)(?=(?:,| or| and|, or) (?:Power|Frenzy|Endurance)\b.* Charge)', r'\1 Charge', part)
            if OTHERS.match(part): continue
            for what in RESOURCES:
                if what not in out and re.search(MAKES + (r'(?:(?:Power|Frenzy|Endurance) Charges?,? (?:or |and )?)*' if 'Charge' in what else '') + what + (r'|\bCombo has been built' if what == 'Combo' else ''), part, re.I): out[what] = name
    return out


def missing(c):
    """{'Rage': 'Rage II'} the character makes and the profile neither counts nor rules out."""
    said = {re.sub(r'^-|\s*=.*$', '', x) for x in core.profile()['fight']['switches']}
    return {what: name for what, name in makes(c).items() if not any(s.partition('=')[0] in said for s in RESOURCES[what])}


def draft(source, act):
    """(the profile, [(what, why)] to show the player). Keys the player has set for this character before are not looked at here."""
    c = character.load(source); cls = character.class_of(c); p = core.load_toml(os.devnull if core.WINDOWS else '/dev/null', core.PROFILE_SHAPE)
    worn = {x.get('inventoryId'): gear.base_of(x) for x in c.get('equipment') or []}
    main = strongest(source, c, act); styles = list(dict.fromkeys(s for n, *_ in main[:3] if (s := style_of(n))))[:2]
    weapon = list(dict.fromkeys(w for x in ('Weapon', 'Weapon2') if (w := gear.weapon_type(worn.get(x)))))
    if not weapon and main: weapon = [w.strip() for w in gem(main[0][0])[2].split(',') if w.strip() in gear.WEAPONS][:1]
    offhand = list(dict.fromkeys(gear.weapon_type(b) or b['type'] for x in ('Offhand', 'Offhand2') if (b := worn.get(x))))
    tags = gem(main[0][0])[1] if main else set(); damage = [d.lower() for d in DAMAGE if d in tags] or (['physical'] if styles[:1] in (['melee'], ['ranged']) else [])
    defences = armour_kinds(c, cls)
    p['character'].update({'name': c.get('name') or '', 'class': cls, 'ascendancy': character.ascendancy_of(c) or '', 'league': c.get('league') or ''})
    skills = [n for n, *_ in main[:3]]
    said = f"{character.ascendancy_of(c) or cls} that {WORDS[styles[0]]}" if styles else f'{character.ascendancy_of(c) or cls}, still finding its skills'
    p['build'].update(summary=said + (f" with {skills[0]}" if skills else ''), style=styles, main_skills=skills, weapon=weapon, offhand=offhand, defences=defences, damage=damage)
    made = makes(c); p['fight']['switches'] = list(dict.fromkeys([s for x in styles[:1] for s in FIGHTS[x]] + [s for what in made for s in RESOURCES[what]]))
    why = [('Character', f"{c.get('name')}, level {c.get('level')} {character.ascendancy_of(c) or cls}, {c.get('league')}"),
           ('Fights', ' and '.join(WORDS[s] for s in styles) or 'I cannot tell yet'),
           ('Main skills', ', '.join(f"{n} ({k} support{'s' * (k != 1)})" for n, k, _ in main[:3]) or 'none that deals damage'),
           ('Weapon', ', '.join(weapon + offhand) or 'none'), ('Armour', ' and '.join(defences)), ('Damage', ', '.join(damage) or 'I cannot tell yet')] + ([('Counted as full', ', '.join(f'{what} (from {name})' for what, name in made.items()))] if made else [])
    return p, why


def refresh(profile, source, act):
    """The same profile after the character changed: only what the import says for certain (level apart: class, ascendancy, league)."""
    c = character.load(source)
    profile['character'].update({'class': character.class_of(c), 'ascendancy': character.ascendancy_of(c) or '', 'league': c.get('league') or ''})
    return profile


def remember(switches): core.write_json(DRAFTED, dict(switches=list(switches)))


def by_hand(switches, drafted=None):
    """The switches the player set. Without a note of the last draft: all that a draft does not write by the way of fighting alone."""
    return [x for x in switches if (x not in drafted if drafted is not None else x not in WRITES)]


def merge(old, new, drafted=None):
    """A new draft over a profile that is in use: what the character shows is new, what the player set by hand stays."""
    out = {s: dict(v) for s, v in old.items()}
    out['character'] = dict(new['character'])
    out['build'].update({k: v for k, v in new['build'].items() if k not in ('ignore', 'rejected', 'openers') and not (k == 'summary' and old['build'].get('summary'))})
    name = lambda x: x.partition('=')[0].strip(); hand = {name(x): x for x in by_hand(old['fight']['switches'], drafted)}
    out['fight']['switches'] = [hand.pop(name(x), x) for x in new['fight']['switches'] if '-' + name(x) not in hand] + [x for x in hand.values() if x not in new['fight']['switches']]
    return out


def main(argv=None):
    """Draft the build profile again from the last import, for example after a respec.

      coach.py profile            show the draft next to what the profile says now
      coach.py profile --write    use it. What you set by hand (ignore, worth, gear, waystones, filter) stays, and what you turned down
    """
    import argparse, imports, now
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py profile', description=main.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--write', action='store_true'); a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    imports.save(); source = imports.newest()
    if not source: raise SystemExit(f'There is no import of {core.character()} yet.')
    old = core.profile(); new, why = draft(source, now.where(character.load(source))[0])
    for what, said in why: print(f'{what}: {said}')
    both = merge(old, new, core.read_json(DRAFTED, {}).get('switches')); changed = [(f'{s}.{k}', old[s][k], v) for s in ('character', 'build', 'fight') for k, v in both[s].items() if old[s].get(k) != v]
    print('\nThe profile says the same already.' if not changed else '\nDifferent from the profile now:')
    for k, was, is_ in changed: print(f'  {k}: {core.toml_value(was)} would become {core.toml_value(is_)}')
    idle = [what for what, s in RESOURCES.items() if what not in makes(character.load(source)) and any(x.partition('=')[0] == s[0].partition('=')[0] for x in both['fight']['switches'])]
    if idle: print(f"\nStill counted as full, though nothing you wear or use seems to make it: {', '.join(idle)}. Right? Then leave it. If not, take its switch out of [fight] in build.toml.")
    if a.write: remember(new['fight']['switches'])
    if a.write and changed: core.save_profile(both); print(f'Written to {os.path.relpath(core.PROFILE, core.ROOT)}.')


if __name__ == '__main__': main()
