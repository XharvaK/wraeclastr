#!/usr/bin/env python3
"""What the page shows, and what the player decided. Every change is one command, so nobody has to edit a file and break it.

  coach.py plan                                 what stands there now
  coach.py plan say "..."                       your one line on the page, under 90 characters. Without words it goes
  coach.py plan focus "Title" "line" "line"     a card with up to 7 short lines. Without words it goes
  coach.py plan steps "Title" "do | how" ...    a card with one step at a time and a Done button
  coach.py plan next "Passive" ["why"]          a passive the player is on the way to, after those that are there already
  coach.py plan next --first "Passive" ["why"]  the same, before the others.   --only: in the place of all of them
  coach.py plan goal "..."                      something to finish in this session
  coach.py plan done "..."                      a goal or a passive of the plan is done or dropped: a part of its words is enough
  coach.py plan mute "Skill"                    the player does not care about it: no more lines and warnings.   unmute brings it back
  coach.py plan protect "Freeze Duration"       a line on gear that a hunt must not take away: "I die when I am frozen".   unprotect
  coach.py plan reject "Name"                   a skill, support or passive the player turned down: never suggested again.   unreject
  coach.py plan opener "Skill"                  the player starts fights with it, so nothing is built up when it hits.   unopener
  coach.py plan full "Combo"                    the opener fills that at once, so the skills after it have all of it.   unfull
  coach.py plan act 4                           the act, when the game's log does not know it (7 is maps).   plan act auto
  coach.py plan budget 10                       Exalted Orbs for a market hunt, or "2 Divine".   plan budget auto
  coach.py plan stance damage                   the player wants damage, or safety, whatever the deaths in the log say.   plan stance auto

Names are checked before they are written. Decisions about the build with their reason belong in HANDOFF.md as well.
"""
import argparse, json, math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character, core, imports, reference  # noqa: E402

SAY, LINE, LINES = 90, 50, 7


def fit(words, most, what):
    if len(words) > most: raise SystemExit(f'Too long: {what} has {len(words)} characters, {most} fit on the page. Say it shorter: "{words}"')
    return words


def passive(name):
    """The passive as the player's class calls it."""
    import card
    source = imports.newest(); c = character.load(source) if source else None; cls = character.class_of(c) if c else core.profile()['character']['class']; ids = reference.find(name, cls)
    if not ids: raise SystemExit(f'There is no passive called "{name}" for a {cls}.' + card.close(name, {reference.display(i, cls)[0] for i, n in reference.nodes().items() if n['notable'] or n['keystone']}))
    if c and any(i in character.allocated(c) for i in ids): raise SystemExit(f'{reference.display(ids[0], cls)[0]} is taken already.')
    return reference.display(ids[0], cls)[0]


def called(name):
    """A skill, support or passive as the game writes it."""
    import card
    gems = {n.lower(): n for n, in reference.rows('SELECT name FROM gems')}
    if name.lower() in gems: return gems[name.lower()]
    cls = core.profile()['character']['class']; ids = reference.find(name, cls)
    if not ids: raise SystemExit(f'No skill, support or passive is called "{name}".' + card.close(name, [*gems.values(), *(reference.display(i, cls)[0] for i, n in reference.nodes().items() if n['notable'] or n['keystone'])]))
    return reference.display(ids[0], cls)[0]


def take_out(rows, words, name=lambda x: str(x)):
    """(the rows without those that have the words in them, those)"""
    hit = [x for x in rows if words.lower() in name(x).lower()]
    return [x for x in rows if x not in hit], hit


def show(plan):
    f, rows = plan.get('focus') or {}, []
    rows += [f'say: {plan["say"]}'] if plan.get('say') else []
    if f.get('title'): rows += [f"focus: {f['title']}: " + ' / '.join(x if isinstance(x, str) else f"{x.get('do')} ({x.get('how')})" if x.get('how') else str(x.get('do')) for x in f.get('steps') or f.get('lines') or [])]
    rows += [f"next: {w['target']}" + (f" ({w['why']})" if w.get('why') else '') for w in plan.get('next_passives') or [] if isinstance(w, dict) and w.get('target')] + [f'goal: {g}' for g in plan.get('goals') or []]
    rows += [f"{k}: {', '.join(map(str, plan[k]))}" for k in ('muted', 'later') if plan.get(k)] + [f'{k}: {plan[k]}' for k in ('act', 'budget', 'budget_max') if plan.get(k)]
    no = core.profile()['build']['rejected']; rows += [f"turned down by the player: {', '.join(no)}"] if no else []
    first = core.profile()['build']['openers']; rows += [f"starts the fights: {', '.join(first)}"] if first else []
    ready = core.profile()['fight']['full']; rows += [f"full after that: {', '.join(ready)}"] if ready else []
    return '\n'.join(rows) or 'The plan is empty.'


def change(plan, what, words, first=False, only=False):
    """The plan with one thing changed, and what to tell the coach."""
    p, text = dict(plan), ' '.join(words).strip(); need = lambda: text or sys.exit(f'What? {core.CMD} plan --help shows how.')
    if what == 'say': p['say'] = fit(text, SAY, 'that line'); return p, 'It is on the page.' if text else 'Your line is gone.'
    if what in ('focus', 'steps'):
        if not words: p['focus'] = None; return p, 'The card is gone.'
        title, rows = words[0], words[1:]
        if not rows: raise SystemExit('A card needs a title and at least one line, each in its own quotes.')
        if what == 'focus':
            if len(rows) > LINES: raise SystemExit(f'{len(rows)} lines are too many, {LINES} fit. Use  plan steps  for something longer.')
            p['focus'] = dict(title=fit(title, 40, 'the title'), lines=[fit(x, LINE, f'line {n}') for n, x in enumerate(rows, 1)])
        else:
            steps = []
            for n, x in enumerate(rows, 1):
                a, _, b = x.partition('|')
                if not a.strip(): raise SystemExit(f'Step {n} has no action before "|".')
                steps.append(dict(do=fit(a.strip(), LINE, f'step {n}'), **({'how': b.strip()} if b.strip() else {})))
            p['focus'] = dict(title=fit(title, 40, 'the title'), steps=steps)
        return p, 'The card is on the page.'
    if what == 'next':
        need(); target = passive(words[0]); mine = dict(target=target, **({'why': fit(' '.join(words[1:]), 40, 'the reason')} if words[1:] else {})); rows = [w for w in p.get('next_passives') or [] if isinstance(w, dict) and str(w.get('target')).lower() != target.lower()]
        p['next_passives'] = [mine] if only else [mine] + rows if first else rows + [mine]; return p, f'{target} is on the page. The road now: ' + ', then '.join(w['target'] for w in p['next_passives']) + '.'
    if what == 'goal': need(); p['goals'] = [g for g in p.get('goals') or [] if g != text] + [text]; return p, 'The goal is on the page.' + (' Three at once are many, one or two get done.' if len(p['goals']) > 2 else '')
    if what == 'done':
        p['goals'], a = take_out(p.get('goals') or [], need()); p['next_passives'], b = take_out(p.get('next_passives') or [], text, lambda w: str(w.get('target')) if isinstance(w, dict) else str(w))
        if not a and not b: raise SystemExit(f'Nothing in the plan has "{text}" in it.\n{show(plan)}')
        return p, 'Gone from the plan: ' + ', '.join([str(x) for x in a] + [w['target'] if isinstance(w, dict) else str(w) for w in b]) + '.'
    if what == 'mute': need(); p['muted'] = [x for x in p.get('muted') or [] if str(x).lower() != text.lower()] + [text]; return p, f'{text} is muted.'
    if what == 'unmute':
        p['muted'], hit = take_out(p.get('muted') or [], need())
        if not hit: raise SystemExit(f"That was not muted. Muted are: {', '.join(map(str, plan.get('muted') or [])) or 'none'}.")
        return p, f"Back again: {', '.join(map(str, hit))}."
    auto = need().lower() == 'auto'  # act and budget
    if auto: p.pop(what, None); return p, f'The {what} is found by itself again.'
    if what == 'budget' and (m := re.fullmatch(r'([\d.]+) *(divines?|chaos|ex|exalts?|exalted)(?: *orbs?)?', text.strip().lower())):
        import prices
        rate = prices.load(); one = 1 if m[2].startswith('ex') else rate['divine'] if m[2].startswith('div') else (rate['stack'].get('Chaos Orb') or [0])[0]
        if not one: raise SystemExit(f'Nobody knows today what a {m[2]} is worth. Say it in Exalted.')
        text = str(round(float(m[1]) * one, 1))
    try: n = float(text)
    except ValueError: raise SystemExit(f'"{text}" is no number.') from None
    if not math.isfinite(n) or what == 'act' and n not in range(1, core.ENDGAME + 1) or n <= 0: raise SystemExit(f'The act is 1 to {core.ENDGAME}, {core.ENDGAME} means maps.' if what == 'act' else 'A budget is more than nothing.')
    p[what] = int(n) if n == int(n) else n; return p, f'The {what} is {p[what]} now.'


def reject(name, back=False):
    """Into the build profile, because it holds for longer than an evening."""
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); no = p['build']['rejected']; name = name if back else called(name)
    left = [x for x in no if x.lower() != name.lower()]
    if back and len(left) == len(no): raise SystemExit(f"That was not turned down. Turned down are: {', '.join(no) or 'none'}.")
    p['build']['rejected'] = left + ([] if back else [name]); core.save_profile(p)
    return f'{name} may be suggested again.' if back else f'{name} is not suggested any more.'


def protect(words, back=False):
    """Into the build profile: what kills this player, said as the line on gear that helps against it. A hunt keeps it from then on."""
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); have = p['gear']['protect']; left = [x for x in have if x.lower() != words.lower()]
    if back and len(left) == len(have): raise SystemExit(f"That is not protected. Protected are: {', '.join(have) or 'none'}.")
    if not back:
        import market
        if not market.lines_with(words): raise SystemExit(f'No line on gear says "{words}". Use words the game prints, for example "Freeze Duration" or "Stun Threshold".')
    p['gear']['protect'] = left + ([] if back else [words]); core.save_profile(p)
    return f'A hunt may give {words} away again.' if back else f'No hunt takes {words} away any more.'


def stance(word):
    """Into the build profile: the player's own word about damage and safety goes over what was learned (adapt.py)."""
    import adapt
    if word not in adapt.STANCES: raise SystemExit(f"The stance is one of: {', '.join(adapt.STANCES)}.")
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); p['fight']['stance'] = word; core.save_profile(p)
    return 'What counts more is learned from the deaths in the log again.' if word == 'auto' else f'{word.capitalize()} counts more now, until you say:  {core.CMD} plan stance auto'


def opener(name, back=False):
    """Into the build profile too: how the player fights is nothing Path of Building could know."""
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); have = p['build']['openers']; name = name if back else called(name)
    left = [x for x in have if x.lower() != name.lower()]
    if back and len(left) == len(have): raise SystemExit(f"That starts no fight. Those that do: {', '.join(have) or 'none'}.")
    p['build']['openers'] = left + ([] if back else [name]); core.save_profile(p)
    return f'{name} does not start the fights any more.' if back else f'{name} starts the fights: its supports are counted with nothing built up.'


def full(what, back=False):
    """What stands ready after the opener. The supports are measured with it at every step anyway, this says which step is true."""
    p = core.load_toml(core.PROFILE, core.PROFILE_SHAPE); have = p['fight']['full']; left = [x for x in have if x.lower() != what.lower()]
    if back and len(left) == len(have): raise SystemExit(f"That is not counted as full. What is: {', '.join(have) or 'nothing'}.")
    p['fight']['full'] = left + ([] if back else [what[:1].upper() + what[1:]]); core.save_profile(p)
    return f'{what} is not counted as full any more.' if back else f'{what} counts as full in every skill that does not start the fight.'


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py plan', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', nargs='?', choices=('say', 'focus', 'steps', 'next', 'goal', 'done', 'mute', 'unmute', 'reject', 'unreject', 'protect', 'unprotect', 'opener', 'unopener', 'full', 'unfull', 'act', 'budget', 'stance')); ap.add_argument('words', nargs='*'); ap.add_argument('--first', action='store_true'); ap.add_argument('--only', action='store_true')
    a = ap.parse_args(argv)
    if not core.ready(): raise SystemExit(core.not_ready())
    if a.what == 'stance': return print(stance(' '.join(a.words).strip().lower()))
    if a.what in ('protect', 'unprotect'):
        if not a.words: raise SystemExit('Say the words of the line, for example "Freeze Duration".')
        return print(protect(' '.join(a.words).strip(), a.what == 'unprotect'))
    if a.what in ('reject', 'unreject'):
        if not a.words: raise SystemExit(f'What? {core.CMD} plan --help shows how.')
        return print(reject(' '.join(a.words).strip(), a.what == 'unreject'))
    if a.what in ('opener', 'unopener'):
        if not a.words: raise SystemExit(f'Which skill? {core.CMD} plan --help shows how.')
        return print(opener(' '.join(a.words).strip(), a.what == 'unopener'))
    if a.what in ('full', 'unfull'):
        if not a.words: raise SystemExit(f'What? {core.CMD} plan --help shows how.')
        return print(full(' '.join(a.words).strip(), a.what == 'unfull'))
    with core.only_one('plan', wait=15, folder=os.path.dirname(os.fspath(core.PLAN)) or None):
        try:
            with open(core.PLAN, encoding='utf-8-sig') as f: plan = json.load(f)
            if not isinstance(plan, dict): raise ValueError('it must be one { } object')
        except FileNotFoundError: plan = {}
        except ValueError as e: raise SystemExit(f'{core.shown(core.PLAN)} cannot be read, and I do not write over it: {e}')
        if not a.what: return print(show(plan))
        new, said = change(plan, a.what, a.words, a.first, a.only)
        if a.what in ('focus', 'steps') and a.words:
            import contextlib, now
            with contextlib.suppress(OSError): os.remove(now.STEPS)
            closed = [k for k in core.read_json(now.CLOSED, []) if not str(k).startswith(('steps:', 'focus:'))]
            core.write_json(now.CLOSED, closed)
        core.write_json(core.PLAN, new, indent=1); print(said)


if __name__ == '__main__': main()
