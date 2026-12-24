"""Rules of the game that no number shows, and that somebody who remembers another version gets wrong. A card prints the ones its words touch,
so that a coach never has to guess how a thing works.

Each rule: its name, the words that call for it, what it says in our own words, and where that stands. Only the official patch notes and the data of
the game in Path of Building count as a source. The wiki alone does not: some of its pages kept the numbers from before 1.0. Add a rule when a coach got
something wrong that a card could have told. On patch day `coach.py patch` names the rules the notes speak of: read those again.
"""
import re

RULES = (
    ('Combo', r'\bCombo\b', 'Every skill counts its own Combo: using it up in one skill never takes it from another. 6 seconds without any new Combo, and it is gone', 'patch notes of 1.0.0, texts of the gems'),
    ('Rage', r'\bRage\b', 'Each Rage gives 1% more attack damage, up to 30 of it unless something raises that. It fades soon after the fighting stops', 'Path of Building 0.27.0'),
    ('Ancestral Boost', r'\bAncestral(?:ly)? Boost', 'A boosted slam deals 30% more damage in a 25% bigger area. A boosted strike calls two ancestors that hit as well, each for half the damage', 'patch notes of 1.0.0, Path of Building 0.27.0'),
    ('Armour Break', r'\bBroken Armour\b|\bBreaks? (?:\w+ )?Armour\b|\bArmour Break\b', 'An enemy with Fully Broken Armour takes 25% increased Physical damage. That lasts 15 seconds', 'patch notes of 1.0.0'),
    ('Exposure', r'\bExposure\b', 'Exposure takes 30% off the elemental resistances of an enemy, unless its own text says another number', 'patch notes of 1.0.0'),
    ('Critical Weakness', r'\bCritical Weakness\b', 'Each Critical Weakness adds 1% to the final critical hit chance, after everything that increases it. Up to 10, for 8 seconds', 'patch notes of 1.0.0'),
)


def about(*texts, most=2):
    """The rules those texts touch, in the order in which their words come up."""
    said = ' '.join(t for t in texts if t); hits = [(m.start(), rule) for _, word, rule, _ in RULES for m in [re.search(word, said, re.I)] if m]
    return [rule for _, rule in sorted(hits)][:most]


def spoken_of(text):
    """The names of the rules some patch notes speak of."""
    return [name for name, word, *_ in RULES if re.search(word, text, re.I)]
