#!/usr/bin/env python3
"""Makes the sounds of the loot filter and the bell of the page. Only needed to change them, the finished ones lie next to this file. Needs numpy, scipy and ffmpeg.

The theme is the opening of Johann Sebastian Bach's Toccata in D minor (BWV 565, about 1705, free for everybody), played here on an organ made of
sine waves. No recording is in it. The others are short melodies of our own out of its two ideas: the turn (A G A) and the run (G F E D C# D).
The less a drop is worth, the deeper the choir that sings with it.

  jackpot  Bach's first two calls, with the long silences between them; sopranos        a Divine or more
  great    the run turned upside down, up to a turn on top and a full chord; tenors     much more than the line
  coin     no melody: one hard blow of organ and men's choir, held                      over the line
  yours    the end of the second call (E F C# D), sung in the deep; bass baritones      something for the character
  map      no melody: everything is sucked in, then a deep blow opens a portal; basses   a waystone higher than the map

  page     not for loot, the page next to the game rings it: air is drawn in, a great bell, two small ones answer

    make.py [names] [--to folder]
"""
import argparse, itertools, math, os, subprocess
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy import signal

RATE, HERE = 44100, os.path.dirname(os.path.abspath(__file__))
LOUDER = 1.25  # all of them together, so that they are heard over a fight
KEYS = {n: k for k, n in enumerate(('C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B'))}
def hz(note): return 440 * 2 ** ((KEYS[note[:-1]] + 12 * (int(note[-1]) + 1) - 69) / 12)
def time(s): return np.arange(int(s * RATE)) / RATE
def cut(x, f, how, order=2): return signal.sosfilt(signal.butter(order, f, how, fs=RATE, output='sos'), x)

# how the mouth stands: (centre in Hz, width, loudness) of what it lets through, for each kind of voice
MOUTH = {'soprano': {'ah': ((800, 130, 1), (1150, 140, .55), (2900, 260, .16), (3900, 300, .1)), 'oh': ((450, 100, 1), (820, 120, .4), (2830, 240, .09), (3800, 300, .06))},
         'tenor': {'ah': ((650, 115, 1), (1080, 130, .55), (2650, 220, .34), (2950, 260, .3)), 'oh': ((420, 95, 1), (820, 115, .45), (2600, 220, .2), (2850, 250, .18))},
         'baritone': {'ah': ((620, 110, 1), (1050, 130, .5), (2420, 220, .3), (2700, 260, .26)), 'oh': ((410, 90, 1), (780, 110, .42), (2420, 220, .16), (2700, 260, .14))},
         'bass': {'ah': ((600, 110, 1), (1040, 130, .46), (2250, 220, .28), (2500, 260, .26)), 'oh': ((400, 85, 1), (750, 105, .36), (2400, 220, .12), (2650, 260, .1)), 'oo': ((340, 75, 1), (620, 90, .22), (2400, 220, .04))}}
SHAKE = {'soprano': (5.7, .0075), 'tenor': (5.3, .006), 'baritone': (5., .0045), 'bass': (4.6, .0038)}
# metal: (times the note, loudness, how long it stays). A church bell has a minor third in it, that is why it sounds sad
BELL = ((.5, .85, 1), (1, .7, .85), (1.19, .8, .7), (1.5, .3, .5), (2, 1, .55), (2.4, .3, .35), (3.01, .4, .3), (4.1, .32, .2), (5.43, .22, .13), (6.8, .14, .09))


class Hall:
    """A big dark church with two ears."""
    def __init__(self, seconds, seed):
        self.n, self.rnd, self.hits = int(seconds * RATE), np.random.default_rng(seed), []
        self.tones, self.blows, self.wet = (np.zeros((2, self.n)) for _ in range(3))

    def put(self, x, at=0., loud=1., pan=0., room=.6, blow=False):
        """blow: it hits. Everything that sings makes room for it for a moment, so that the blow is felt in the middle of a choir."""
        k = int(at * RATE)
        if k < 0: x = x[-k:]; k = 0
        x = x[:max(0, self.n - k)] * loud; a = (pan + 1) * math.pi / 4; to = self.blows if blow else self.tones
        for c, g in enumerate((math.cos(a), math.sin(a))): to[c, k:k + len(x)] += g * x; self.wet[c, k:k + len(x)] += g * x * room * .7
        if blow and loud >= .5: self.hits.append(at)

    def noise(self, t): return self.rnd.normal(0, 1, len(t))

    def sing(self, who, notes, at, last, vowel='oh', loud=1., swell=.05, voices=4, room=.85, let=4.5, fall=1.):
        """A choir on the left, in the middle and on the right. Everybody has a pitch, a start and a trembling of their own. let: how fast they let go. fall: how much of their voice is left after the first breath."""
        for note in notes:
            f = hz(note); t = time(last + (.9 if last > .5 else .3)); pace, shake = SHAKE[who]
            mouth = [(max(c, f * 1.02) if n == 0 else c, w * (1.4 if f > 500 and n < 2 else 1), l) for n, (c, w, l) in enumerate(MOUTH[who][vowel])]  # high voices open the mouth until it fits the note
            for pan in (-.7, 0, .7):
                out = np.zeros(len(t))
                for _ in range(voices):
                    late, wave = self.rnd.random() * .035, pace - .4 + self.rnd.random() * .8; own = np.zeros(len(t))
                    turn = 2 * np.pi * np.cumsum(f * 2 ** (self.rnd.normal(0, 10) / 1200) * (1 + shake * np.sin(2 * np.pi * wave * t + self.rnd.random() * 6) * np.minimum(t * 2, 1) - .012 * np.exp(-t * 28))) / RATE
                    for k in range(1, min(46, int(6000 / f)) + 1): own += (sum(l / (1 + ((k * f - c) / w) ** 2) for c, w, l in mouth) + .012) / k ** .3 * np.sin(k * turn + self.rnd.random() * 6.3)
                    out += own * np.clip((t - late) / swell, 0, 1) ** 1.3
                out = level(out, last) + cut(self.noise(t), (700, 4200), 'band') * .012
                self.put(out * (1 if fall == 1 else fall + (1 - fall) * np.exp(-t * 1.7)) * np.where(t < last, 1, np.exp(-(t - last) * (let if last > .5 else 16))), at, loud / math.sqrt(3 * len(notes)), pan, room)

    def organ(self, note, at, last, loud=1., full=1., pan=0.):
        """One key with every stop pulled: principals from 16 feet up, a mixture that glitters on top, trumpets, and the breath before a pipe speaks."""
        t = time(last + .22); f = hz(note); left, right = np.zeros(len(t)), np.zeros(len(t))
        rows = [(.5, .55), (1, 1), (2, .8), (3, .34 * full), (4, .55 * full), (6, .26 * full), (8, .34 * full)] + [(m, .2 * full) for m in (12, 16, 24, 32) if f * m < 6500]
        for m, l in rows:
            l *= min(1, f * m / 80) ** 1.5  # what is too low to hear only takes room away
            for pipe in (0, 1):  # two of each, one on either side of the church
                g = f * m * 2 ** (self.rnd.normal(0, 2.2) / 1200); x = np.zeros(len(t)); speak = np.clip((t - self.rnd.random() * .006) / (.012 + 2.2 / g), 0, 1)
                for k, h in ((1, 1), (2, .38), (3, .24), (4, .11), (5, .07)):
                    if g * k < 10000: x += h * np.sin(2 * np.pi * g * k * t + self.rnd.random() * 6.3)
                (left, right)[pipe][:] += l * x * speak
        for m, l in ((.5, .3), (1, .5)):  # the trumpets
            for pipe in (0, 1):
                g = f * m * 2 ** (self.rnd.normal(0, 2) / 1200); x = sum(np.exp(-((k * g - 900) / 1900) ** 2) / k ** .35 * np.sin(2 * np.pi * g * k * t + k * .9) for k in range(1, min(50, int(6500 / g)) + 1)); (left, right)[pipe][:] += l * full * x * np.clip(t / .02, 0, 1)
        end = np.where(t < last, 1, np.exp(-(t - last) * 32)); breath = cut(self.noise(t), (1200, 5000), 'band') * np.exp(-t * 70) * .1
        for x, p in ((left, -.65), (right, .65)): self.put((level(x, last) + breath) * end, at, loud * .7, max(-1, min(1, p + pan)), .8)

    def play(self, line, at, loud=1., hands=(0, -1), touch=.94, full=1.):
        """A line of (note, seconds), each hand an octave apart. Gives back when it is over."""
        for note, last in line:
            if note:
                for hand in hands: self.organ(f'{note[:-1]}{int(note[-1]) + hand}', at, last * touch, loud / math.sqrt(len(hands)), full)
            at += last
        return at

    def chord(self, notes, at, last, loud=1., full=.8):
        for k, x in enumerate(notes): self.organ(x, at, last, loud / math.sqrt(len(notes)), full, (k % 3 - 1) * .3)

    def thunder(self, at, last, loud=1.):
        """Far away, behind the windows."""
        t = time(last); roll = sum(np.exp(-np.maximum(t - w, 0) * d) * (t >= w) * l for w, d, l in ((0, 5, 1), (.16, 3, .8), (.5, 2.4, .6), (1.05, 2, .4))); self.put(cut(self.noise(t), (45, 260), 'band') * roll * 1.6 + cut(self.noise(t), (260, 1100), 'band') * roll ** 2 * .3, at, loud, -.2, .5)

    def bell(self, note, at, last, loud=1., pan=0., hit=.35, room=.7):
        """Every part of the metal rings twice, a little apart, so that it wavers."""
        t = time(last); f = hz(note); out = np.zeros(len(t))
        for times, l, stay in BELL:
            l *= min(1, f * times / 75) ** 2  # what is too low to hear only takes room away
            for apart in (1, 1 + (.6 + self.rnd.random()) / (f * times)): out += l * .5 * np.exp(-t * 5 / (last * stay)) * np.sin(2 * np.pi * f * times * apart * t + self.rnd.random() * 6.3)
        clang = cut(self.noise(t), (1500, 6500), 'band') * np.exp(-t * 90) + .6 * sum(np.sin(2 * np.pi * f * x * t) * np.exp(-t * 34) for x in (8.2, 10.7, 13.9) if f * x < 12000)
        x = (out + hit * clang) * np.minimum(t / .0015, 1); self.put(x, at, loud, pan, room); return x

    def breath_in(self, x, at, last, loud):
        """A sound played backwards, so that it is sucked into the moment it ends at."""
        x = x[:int(last * RATE)][::-1]; x = x * np.linspace(0, 1, len(x)) ** 2; self.put(x, at - last, loud, 0, .5)

    def slam(self, at, loud=1., f=52, last=1.3, crack=.6):
        """A gate falls shut: the drop, the wood, the crack."""
        t = time(last); low = np.sin(2 * np.pi * np.cumsum(f * (1 + 1.4 * np.exp(-t * 26))) / RATE) * np.exp(-t * 4.4 / last); wood = cut(self.noise(t), (110, 460), 'band') * np.exp(-t * 17) * 1.5
        self.put(np.tanh((low + wood + cut(self.noise(t), (600, 3800), 'band') * np.exp(-t * 60) * crack) * 1.8) * .85, at, loud, 0, .55, True)

    def deep(self, at, last, loud=1., low=36.7):
        """The floor. Driven a little, so that a small speaker has something to play too."""
        t = time(last); self.put(np.tanh(np.sin(2 * np.pi * np.cumsum(low + 45 * np.exp(-t * 8)) / RATE) * np.exp(-t * 3.2 / last) * 2.4) * .7 * np.minimum(t / .005, 1), at, loud, 0, .2, True)

    def shout(self, who, notes, at, last, loud=1.):
        """A whole choir on one hard breath: the H first, then the note, which they hold until it runs out."""
        t = time(.09); self.put(cut(self.noise(t), (500, 3200), 'band') * np.exp(-((t - .03) / .022) ** 2) * .5, at, loud, 0, .8); self.sing(who, notes, at + .02, last, 'ah', loud, .014, 6, .95, 2.6, .45)

    def master(self, loud, size=4., bright=4., tail=1., wet=1.):
        """loud: its loudest moment in LUFS. size: seconds until the church is silent. bright: decibels on top of everything from 1800 Hz up."""
        n = int(size * RATE); t, now, duck, out = np.arange(n) / RATE, np.arange(self.n) / RATE, np.ones(self.n), []
        for at in self.hits: duck *= 1 - .5 * np.where(now >= at, np.exp(-np.maximum(now - at, 0) / .1), np.exp(np.minimum(now - at, 0) / .004))
        for c in range(2):
            x = self.rnd.normal(0, 1, n); ir = cut(x, 5200, 'low', 1) * np.exp(-t * 8.5 / size) * .8 + cut(x, 900, 'low', 1) * np.exp(-t * 5 / size) * 1.3; ir[:int(.018 * RATE)] = 0
            for _ in range(8): ir[int((.018 + self.rnd.random() * .08) * RATE)] += self.rnd.choice((-1, 1)) * 9
            ir /= np.sqrt((ir ** 2).sum()); x = cut(self.tones[c] * duck + self.blows[c] + signal.fftconvolve(self.wet[c], ir)[:self.n] * wet * (.45 + .55 * duck), 32, 'high'); out.append(x + (10 ** (bright / 20) - 1) * cut(x, 1800, 'high', 1))
        x = np.array(out); fade = int(tail * RATE); x[:, -fade:] *= np.linspace(1, 0, fade) ** 1.5
        for _ in range(8):  # louder until it is where it should be. Only what stands out gets rounded off
            x = x * 10 ** ((loud - loudness(x)) / 20); over = np.abs(x) > .7; x = np.where(over, np.sign(x) * (.7 + .25 * np.tanh((np.abs(x) - .7) / .25)), x)
        return x


def level(x, last):
    """The same loudness for everything that holds a note, so that the numbers of a mix mean something."""
    held = x[int(min(.05, last / 4) * RATE):int(last * RATE)]; return x * .25 / np.sqrt((held ** 2).mean())


def loudness(x):
    """The loudest 400 milliseconds in LUFS, close to how EBU R128 counts."""
    k = np.array([cut(c, 38, 'high') + .585 * cut(c, 1650, 'high') for c in x]); p = signal.fftconvolve((k ** 2).sum(0), np.ones(n := int(.4 * RATE)) / n)[:len(x[0])]; return -.691 + 10 * np.log10(p.max())


def jackpot():
    h = Hall(13.4, 51); call = 2.6
    h.slam(0, .6, 60, .7, .8)
    h.play((('A5', .13), ('G5', .12), ('A5', 1.47)), 0, call); h.sing('soprano', ('A4', 'A5'), .25, 1.42, 'ah', 1.25, .16, 6, .9, 14)                 # and 0.7 seconds of nothing
    h.play((('G5', .15), ('F5', .12), ('E5', .09), ('D5', .09), ('C#5', .43), ('D5', .78)), 2.41, call, touch=.97); h.sing('soprano', ('C#5',), 2.88, .4, 'ah', .8, .06, 6, 1.); h.sing('soprano', ('D5', 'D4'), 3.29, .74, 'ah', 1.25, .06, 6, .9, 14)
    h.slam(6.06, .6, 56, .8, .7)                                                                                                                    # two seconds of nothing before this
    h.play((('A4', .15), ('G4', .12), ('A4', 1.65)), 6.06, call, touch=.97); h.sing('soprano', ('A4', 'E5', 'A5'), 6.33, 1.6, 'ah', 1.2, .2, 6, .9, 14)     # half a second
    h.play((('E4', .32), ('F4', .24), ('C#4', .26)), 8.44, call); end = 9.26
    for x, y, at, last in (('E5', 'E4', 8.44, .29), ('F5', 'F4', 8.76, .21), ('C#5', 'C#4', 9., .23)): h.sing('soprano', (x, y), at, last, 'ah', 1., .04, 6, 1.)
    bell = h.bell('D2', end, 4.4, 1.5, 0, .6); h.bell('D3', end, 3.6, .5, .2, .4); h.breath_in(bell, end, .25, .4); h.slam(end, 1., 52, 1.4, 1.); h.deep(end, 2.2, .22); h.thunder(end + .05, 3., .45)
    h.play((('D4', 1.7),), end, 2.5, (0, -1, -2), .98); h.sing('soprano', ('D5', 'F5', 'A5', 'D4'), end, 1.8, 'ah', 1.9, .08, 6, 1., 2.6)
    return h.master(-10, 3.7, 3.5, 1.6, .68)


def great():
    h = Hall(4.5, 42); h.slam(0, .7, 62, .5, .9)
    end = h.play((('D4', .075), ('E4', .075), ('F4', .075), ('G4', .075), ('A4', .075), ('Bb4', .075), ('C#5', .085), ('D5', .1), ('C#5', .1)), 0, 2.2)
    x = h.bell('D3', end, 3.2, 1., 0, .6); h.breath_in(x, end, .2, .4); h.slam(end, 1., 54, 1.1, 1.1); h.deep(end, 1.5, .18)
    h.play((('D5', 1.15),), end, 1.5, (0, -1), 1.); h.chord(('D2', 'A2', 'D3', 'F3', 'A3', 'F4', 'A4'), end, 1.15, 1.4); h.sing('tenor', ('D4', 'F4', 'A4', 'A3'), end, 1.35, 'ah', 1.05, .05, 5, .9, 3.4)
    return h.master(-10.6, 3.6, 3.5, 1.1, .75)


def yours():
    h = Hall(4., 54); at = 0
    for k, (x, last) in enumerate((('E', .22), ('F', .2), ('C#', .26), ('D', 1.35))):
        long = k == 3; h.sing('bass', (x + '3', x + '2') + (('A2', 'F3') if long else ()), at, last - (0 if long else .03), 'ah' if long else 'oh', 1.8, .03, 6, .85, 3.4); h.organ(x + '3', at, last * .97, 1., .4); h.organ(x + '2', at, last * .97, 1.5, .45)
        if k in (0, 3): h.slam(at, (.6, 0, 0, .95)[k], (64, 0, 0, 54)[k], .9, .7)
        at += last
    end = at - 1.35; h.bell('D3', end, 2.8, 1., -.2, .5); h.bell('A3', end + .42, 2.2, .45, .35, .3); h.bell('D2', end, 3, .7, 0, .3); h.deep(end, 1.4, .16)
    return h.master(-12, 3.6, 3., 1.1, .8)


def coin():
    h = Hall(4.2, 63); h.shout('baritone', ('D3', 'A3', 'F3'), 0, 2.3, 1.6); h.shout('bass', ('D2', 'A2'), 0, 2.3, 1.4)
    h.chord(('D2', 'D3', 'A3', 'F3'), .015, .2, 1.1, .5); h.organ('D2', .015, 2.2, .5, .3); h.slam(.01, 1., 60, .6, .9); h.bell('D2', .01, 3., .5, 0, .2, .7)
    return h.master(-14.3, 3., 4., .9, .9)


def portal():
    h = Hall(3.3, 64); hit = .52; t = time(.6); pre = h.bell('D2', hit, 3, .8, 0, .4, .7)
    h.breath_in(pre, hit, .5, 1.3); chord = Hall(1.2, 65); chord.sing('bass', ('D2', 'A2', 'Eb3'), 0, 1., 'oh', 1.); h.breath_in(chord.tones.sum(0), hit, .52, 1.6); h.put(cut(h.noise(t), (200, 1800), 'band') * (t / .6) ** 2.5 * (t < hit), 0, .5, 0, .5)
    h.slam(0, .45, 74, .4, .5); h.slam(hit, 1.1, 58, 1.3, .9); h.deep(hit, 2., .2); h.sing('bass', ('D2', 'A2', 'D3'), hit, 1.1, 'oh', 1.3, .05, 5, 1., 2.6); w = time(1.8); h.put(cut(h.noise(w), (150, 900), 'band') * np.exp(-w * 2.2), hit, .55, .2, .7)
    return h.master(-13., 3.4, 6., 1.1, .85)


def page():
    h = Hall(4.2, 9); at = .42; x = h.bell('D3', at, 3.7, 1.3, 0, .55); h.bell('D2', at, 3.7, .8, 0, .2); h.breath_in(x, at, .42, .75); h.slam(at, .6, 55, 1., .3)
    h.sing('bass', ('D3', 'A2'), at + .03, 1.9, 'oh', .75, .35, 5, 1., 2.2); h.bell('A4', at + .62, 2.6, .42, .35, .25); h.bell('D5', at + .9, 2.4, .36, -.3, .25)
    return h.master(-13.7, 4., 2.5, 1.2, .85)


SOUNDS = {'jackpot': jackpot, 'great': great, 'coin': coin, 'yours': yours, 'map': portal, 'page': page}


def save(name, folder):
    path = os.path.join(folder, name + '.mp3'); x = SOUNDS[name]() * LOUDER; top = np.abs(x).max()
    if top > 1: raise SystemExit(f'{name} would be cut off at the top ({top:.2f}): make LOUDER smaller')
    raw = (x.T * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', '-', '-codec:a', 'libmp3lame', '-b:a', '160k', '-map_metadata', '-1', path], input=raw, check=True, creationflags=0x08000000 if os.name == 'nt' else 0)
    return f'{name} {os.path.getsize(path)} bytes'


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('names', nargs='*'); ap.add_argument('--to', default=HERE); a = ap.parse_args(); os.makedirs(a.to, exist_ok=True)
    bad = [x for x in a.names if x not in SOUNDS]
    if bad: raise SystemExit(f"Unknown sound(s): {', '.join(bad)}. Choose from: {', '.join(SOUNDS)}.")
    with ProcessPoolExecutor(3) as pool: print(*pool.map(save, a.names or SOUNDS, itertools.repeat(a.to)), sep='\n')
