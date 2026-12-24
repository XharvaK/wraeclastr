#!/usr/bin/env python3
"""Makes the sounds of the loot filter. Only needed to change them, the finished ones lie next to this file. Needs ffmpeg.

  jackpot  a gong and four bells going up     a Divine or more
  great    two bright bells                   much more than the line
  coin     one small tick of metal            over the line
  yours    three warm wooden notes            something for the character
  map      two soft knocks                    a waystone higher than the map
"""
import array, math, os, random, subprocess, sys, wave

RATE, HERE = 44100, os.path.dirname(os.path.abspath(__file__))
BELL = [(1, 1, 1), (2, .55, .75), (2.76, .35, .5), (4.07, .18, .32), (5.43, .1, .22)]   # (how many times the note, how loud, how long)
WOOD = [(1, 1, 1), (3.93, .3, .28), (9.2, .08, .1)]
TICK = [(1, 1, 1), (1.51, .7, .8), (2.31, .45, .55), (3.17, .3, .4)]
GONG = [(1, 1, 1), (1.48, .5, .8), (2.03, .45, .7), (2.74, .3, .5), (3.61, .2, .35)]
SOUNDS = {  # name: (seconds, peak, [(kind, start, note in Hz, seconds until it is nearly gone, loudness)])
    'jackpot': (3.0, .95, [(GONG, 0, 146.8, 2.8, .8), (BELL, .05, 587.3, 1.5, .5), (BELL, .17, 740.0, 1.5, .5), (BELL, .29, 880.0, 1.7, .55), (BELL, .43, 1174.7, 2.3, .65), (BELL, .55, 1760.0, 2.0, .22)]),
    'great': (1.5, .85, [(BELL, 0, 880.0, 1.1, .7), (BELL, .13, 1318.5, 1.3, .7)]),
    'coin': (.55, .7, [(TICK, 0, 2217.5, .22, .6), (TICK, .07, 2960.0, .42, .6)]),
    'yours': (1.25, .85, [(WOOD, 0, 440.0, .7, .7), (WOOD, .11, 554.4, .7, .7), (WOOD, .22, 659.3, 1.0, .8), (BELL, .22, 1318.5, .9, .12)]),
    'map': (.5, .7, [(WOOD, 0, 261.6, .3, .8), (WOOD, .12, 196.0, .36, .8)]),
}


def make(name):
    seconds, peak, notes = SOUNDS[name]; n = int(seconds * RATE); out = [0.0] * n; rnd = random.Random(7)
    for kind, start, note, last, loud in notes:
        for times, share, stay in kind:
            f, decay, first, turn = note * times, 5.5 / (last * stay), int(start * RATE), rnd.random() * .6
            for i in range(first, min(n, first + int(last * stay * 1.25 * RATE))):
                t = (i - first) / RATE
                out[i] += loud * share * min(t / .003, 1) * math.exp(-decay * t) * math.sin(2 * math.pi * f * t + turn)
    top = max(map(abs, out)); fade = int(.08 * RATE)
    raw = array.array('h', (int(32767 * peak * x / top * min((n - i) / fade, 1)) for i, x in enumerate(out)))
    path = os.path.join(HERE, name + '.wav')
    with wave.open(path, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(raw.tobytes())
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-codec:a', 'libmp3lame', '-b:a', '96k', '-map_metadata', '-1', os.path.join(HERE, name + '.mp3')], check=True, creationflags=0x08000000 if os.name == 'nt' else 0)
    os.remove(path)


if __name__ == '__main__':
    for x in sys.argv[1:] or SOUNDS: make(x); print(x, os.path.getsize(os.path.join(HERE, x + '.mp3')), 'bytes')
