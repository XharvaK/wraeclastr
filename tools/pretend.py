"""Items that nobody owns, in the shape of an import, so that Path of Building can put them on the character: "what would an ordinary
good pair of gloves do for me?" and "what would my weapon be on a better base?". The tests make whole characters from them.
"""
import copy, itertools

_number = itertools.count(1)
FRAMES = {'Normal': 0, 'Magic': 1, 'Rare': 2, 'Unique': 3}


def prop(name, value): return dict(name=name, values=[[str(value), 0]], displayMode=0)


def item(base, slot, lines=(), rarity='Rare', name='Pretend', quality=0, level=1, implicit=(), x=0, sockets=0, runes=(), needs=None, more=()):
    """An item the way GGG's server would send it. needs: {'Str': 40}. more: extra lines for the head, [(name, value)]."""
    return dict(id=f'pretend-{next(_number)}', name=name if rarity in ('Rare', 'Unique') else '', typeLine=base, baseType=base, rarity=rarity, frameType=FRAMES[rarity], ilvl=max(level, 1), identified=True, inventoryId=slot, x=x, y=0,
                properties=([prop('Quality', f'+{quality}%')] if quality else []) + [prop(k, v) for k, v in more], requirements=[prop('Level', level)] + [prop(k, v) for k, v in (needs or {}).items() if v],
                implicitMods=[dict(description=t) for t in implicit], explicitMods=[dict(description=t) for t in lines], sockets=[dict(group=k, type='rune') for k in range(sockets)], socketedItems=[dict(typeLine=r, baseType=r, socket=k) for k, r in enumerate(runes)])


def edited(it, **change):
    """A real item with something changed. Path of Building believes the ids in "mods" more than the words, so those have to go, and it needs an id of its own."""
    out = dict(copy.deepcopy(it), **change, id=f'pretend-{next(_number)}')
    out.pop('mods', None)
    return out


def words(it):
    """What makes an item what it is, without its id: two of the same count as the same."""
    text = lambda m: m if isinstance(m, str) else m.get('description')
    return [it.get('baseType'), it.get('inventoryId'), it.get('x'), [[text(m) for m in it.get(k) or []] for k in ('implicitMods', 'explicitMods', 'runeMods')], [p.get('values') for p in it.get('properties') or [] if p.get('name') == 'Quality']]
