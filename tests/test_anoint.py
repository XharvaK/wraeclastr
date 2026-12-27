"""An amulet for sale has no anoint, the worn one does: the hunt puts it on again and counts what that costs."""
import core, hunt, prices

WORN = dict(name='Old Gorget', typeLine='Azure Amulet', enchantMods=['Allocates [duelist52|Greatsword]'])
NEW = dict(name='New Gorget', typeLine='Azure Amulet', explicitMods=['+40 to maximum Life'])


def test_the_notable_is_read_in_both_shapes():
    assert hunt.anoint_of(WORN) == hunt.anoint_of(dict(enchantMods=[dict(description='Allocates Greatsword')])) == 'Greatsword'
    assert hunt.anoint_of(NEW) is hunt.anoint_of(None) is hunt.anoint_of(dict(enchantMods=['10% increased Mana'])) is None


def test_only_an_amulet_that_takes_it_gets_it():
    fit = hunt.anointed(NEW, WORN); assert hunt.anoint_of(fit) == 'Greatsword' and 'enchantMods' not in NEW, 'the listing itself stays as it is, its link is made from it'
    for it in (dict(NEW, corrupted=True), dict(NEW, duplicated=True), dict(NEW, enchantMods=['Allocates Afterimage'])): assert hunt.anointed(it, WORN) is it
    assert hunt.anointed(NEW, dict(WORN, enchantMods=None)) is NEW and hunt.anointed(NEW, None) is NEW


def test_it_costs_its_three_emotions(monkeypatch):
    monkeypatch.setattr(core, 'pob_file', lambda *a: 'x'); monkeypatch.setattr(core, 'tree_version', lambda: 'x')
    monkeypatch.setattr(core, 'read_json', lambda *a: dict(nodes={'1': dict(name='Plain'), '2': dict(name='Greatsword', recipe=['Guilt', 'Envy', 'Envy']), '3': dict(name='Dear', recipe=['Fear', 'Envy', 'Envy'])}))
    monkeypatch.setattr(prices, 'load', lambda: dict(stack={'Ancient Diluted Liquid Guilt': [90, 1, ''], 'Diluted Liquid Guilt': [1, 1, ''], 'Liquid Envy': [5, 1, '']}))
    assert hunt.anoint_cost('Greatsword') == 11 and hunt.anoint_cost('Dear') is None and hunt.anoint_cost('Plain') is None
