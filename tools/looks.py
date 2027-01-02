"""How the loot filter looks and sounds. One rule: the colour says what it is, the brightness says what it is worth.

  step 4  a Divine or more       white label, red beam, the opening of Bach's Toccata
  step 3  far over the line      full colour, beam, a run on the organ
  step 2  over the line          deep label with a frame, beam, one blow of a choir
  step 1  worth picking up       dark label, a small icon, no beam, no sound
  step 0  almost nothing         small letters

Orbs run from blood red to pink on the way down. Their beam is pink, because a red beam only ever means a jackpot. Green is never about money: it is
what this character needs (a star on the map, and a sound of its own), quests, and what the filter does not know.
"""
import os, re

SOUNDS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'sounds')
# family: (colour of beam and icon, shape of the icon, letters, deep label, dark label, letters on white)
FAMILIES = {
    'rare': ('Yellow', 'Diamond', (255, 214, 74), (92, 62, 0), (26, 19, 4), (140, 86, 0)),            # gear that is worth something
    'plain': ('White', 'Diamond', (226, 234, 242), (52, 60, 72), (17, 19, 23), (52, 64, 82)),         # plain and magic bases for crafting
    'unique': ('Orange', 'Pentagon', (255, 142, 56), (112, 38, 0), (32, 13, 3), (196, 62, 0)),
    'orb': ('Pink', 'Circle', (255, 146, 160), (116, 0, 18), (38, 5, 12), (138, 3, 3)),               # what you use up: orbs, essences, catalysts, omens
    'socket': ('Blue', 'Hexagon', (134, 188, 255), (18, 48, 122), (7, 14, 36), (22, 70, 190)),        # what goes into something: gems, runes, soul cores
    'map': ('Purple', 'Square', (212, 156, 255), (70, 24, 116), (22, 10, 38), (108, 30, 180)),        # what opens something: waystones, tablets, keys
    'new': ('Green', 'Cross', (126, 240, 130), (14, 84, 26), (6, 28, 10), (0, 112, 28)),
}
FAMILIES['yours'] = ('Green', 'Star', *FAMILIES['new'][2:])                                           # what this character needs
SHADE = {('orb', 4): (190, 0, 16), ('orb', 3): (240, 56, 62), ('orb', 1): (255, 166, 196), ('orb', 0): (255, 188, 212)}         # where the letters are not the colour of the family
INK, WHITE = (14, 10, 6), (255, 255, 255)
GAME = {'jackpot': 6, 'great': 1, 'coin': 2, 'yours': 8, 'map': 4}  # the game's own sound, when the file is not there
VOLUME = {'jackpot': 300, 'great': 260, 'coin': 190, 'yours': 260, 'map': 150}
STEP = {4: 'jackpot', 3: 'great', 2: 'coin'}
SOFT = 90  # the choir from far away: small, but look at its price before it goes to a vendor


def file_of(sound): return f'wraeclastr_{sound}.mp3'
def rgb(c, a=255): return ' '.join(map(str, (*c, a)))
def dim(c, k): return tuple(round(x * k) for x in c)
def noise(sound, volume=None): return [f'PlayAlertSound {GAME[sound]} {volume or VOLUME[sound]}', f'CustomAlertSoundOptional "{file_of(sound)}" {volume or VOLUME[sound]}'] if sound else []


def look(family, step, sound=None, icon=True, frame=True, volume=None):
    """The lines of one look. sound: a name of SOUNDS, '' for none, None for the one of its step. volume: None for the usual one of that sound."""
    hue, shape, letters, deep, dark, strong = FAMILIES[family]; letters = SHADE.get((family, step), letters)
    text, back, edge, size, beam, mark = {4: (strong, WHITE, letters, 45, 'Red', f'0 Red {shape}'), 3: (INK, letters, WHITE, 45, hue, f'0 {hue} {shape}'), 2: (letters, deep, letters, 42, hue, f'1 {hue} {shape}'),
                                          1: (letters, dark, dim(letters, .45), 37, None, f'2 {hue} {shape}'), 0: (dim(letters, .72), dark, dark, 32, None, None)}[step]
    if family == 'yours' and step == 4: beam, mark = hue, f'0 {hue} {shape}'
    out = [f'SetFontSize {size}', f'SetTextColor {rgb(text)}', f'SetBackgroundColor {rgb(back, 255 if step > 1 else 225 if step else 190)}']
    if frame: out.append(f'SetBorderColor {rgb(edge, 255 if step else 190)}')
    if sound is None: sound = STEP.get(step) if family != 'yours' else 'yours' if step > 1 else ''
    return out + noise(sound, volume) + ([f'PlayEffect {beam}'] if beam else []) + ([f'MinimapIcon {mark}'] if mark and icon else [])


# ---------- NeverSink's blocks in these colours ----------

STYLES = [(r'apex_stier', 4), (r'(currency|uniques|fragments|xeno)_a|splinter[12]|exotics_artifacthigh', 3), (r'(currency|uniques|fragments|xeno)_[bx]|uniques_exceptional|xeno_c|splinter3|exotics_[ab]tier|exotics_identifiedmod|gems1|specialb', 2),
          (r'currency_e|currency_supply|gems3|minimize|pilesmall', 0)]  # the rest is step 1
DRESS = re.compile(r'\s*(SetFontSize|SetTextColor|SetBorderColor|SetBackgroundColor|PlayAlertSound(?:Positional)?|CustomAlertSound(?:Optional)?|PlayEffect|MinimapIcon)\b')


def family_of(section, style, rarity, head=''):
    if 'quest' in style or 'unknown' in style: return 'new'
    if rarity == {'Unique'}: return 'unique'
    if section in ('1900', '2200') or style.startswith('typebased_gems'): return 'socket'
    if style.startswith(('fragments', 'maps')): return 'map'
    if style.startswith(('currency', 'xeno', 'apex')): return 'orb'
    return 'rare' if rarity == {'Rare'} else 'plain'


def dress(p, section, less=0):
    """One block of NeverSink's filter in our colours. Decorators and hidden blocks stay as they are, a block for rare and plain ones becomes two.
    less: steps to take off, because where prices are known, bright has to mean money, and these blocks are only a guess."""
    lines = p.split('\n'); end = next((k for k, x in enumerate(lines) if k and (not x.strip() or x.lstrip().startswith('#'))), len(lines))
    own, rest = lines[:end], lines[end:]
    if not own[0].startswith('Show') or any(x.strip() == 'Continue' for x in own) or not any(DRESS.match(x) for x in own): return p
    style = (re.search(r'!(\S+)', own[0]) or ['', ''])[1]
    if style.startswith('gold') or 'minimize' in style: return p
    has = next((x for x in own if re.match(r'\s*Rarity ', x)), None); rarity = set(has.split()[1:]) if has else set()
    step = 3 if 'unknown' in style else next((s for rule, s in STYLES if re.search(rule, style)), 1)
    if less and step > 1 and 'unknown' not in style: step -= less
    keep = [x for x in own if not DRESS.match(x)]
    made = lambda k, fam: '\n'.join([*k, *('\t' + x for x in look(fam, step, sound='map' if section == '2400' and step > 1 else None))])
    fam = family_of(section, style, rarity)
    if fam in ('rare', 'plain', 'unique') and 'Rare' in rarity and len(rarity) > 1:
        only = lambda r: [x if x != has else f'\tRarity {r}' for x in keep]
        parts = [made(only('Rare'), 'rare'), '']
        if 'Unique' in rarity: parts += [made(only('Unique'), 'unique'), '']
        low = [r for r in ('Normal', 'Magic') if r in rarity]
        if low: parts += [made(only(' '.join(low)), 'plain'), '']
        return '\n'.join([*parts[:-1], *rest])
    return '\n'.join([made(keep, fam), *rest])
