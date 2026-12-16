"""Synthesize the short sound played before each opening line (one per profile). Run once."""
import wave

import numpy as np

R = 44100


def pluck(freq, dur, bright=0.996):
    # Karplus-Strong string: sounds like a plucked bass/guitar
    n = int(R / freq)
    buf = np.random.uniform(-1, 1, n)
    out = np.empty(int(R * dur))
    for i in range(len(out)):
        out[i] = buf[i % n]
        buf[i % n] = bright * 0.5 * (buf[i % n] + buf[(i + 1) % n])
    return out


def tone(freq, dur, decay=4.0, vibrato=0.0):
    t = np.arange(int(R * dur)) / R
    f = freq * (1 + vibrato * np.sin(2 * np.pi * 7 * t))
    return np.sin(2 * np.pi * np.cumsum(f) / R) * np.exp(-decay * t)


def seq(*parts, gap=0.0):
    pad = np.zeros(int(R * gap))
    return np.concatenate([np.concatenate([p, pad]) for p in parts])


def save(name, x):
    x = (x / np.abs(x).max() * 0.8 * 32767).astype("<i2")
    with wave.open(f"sounds/stings/{name}.wav", "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(R), w.writeframes(x.tobytes())


np.random.seed(1)
B = [41.2, 55.0, 61.7, 73.4, 82.4, 98.0]  # low bass notes E1..G2
save("seinfeld", seq(*[pluck(f, d, 0.999) for f, d in [(B[1], .12), (B[3], .1), (B[4], .1), (B[3], .12), (B[5], .1), (B[4], .35)]]))
save("savta", seq(tone(784, .35, 5), tone(659, .6, 4)))
save("sports", seq(tone(2900, .18, 1, .03), tone(2900, .45, 2, .04), gap=.06))
save("butler", seq(tone(1319, .5, 5) + .5 * tone(2638, .5, 8), tone(1047, .9, 4) + .5 * tone(2094, .9, 6)))
save("coach", seq(tone(2700, .12, 1, .04), tone(2700, .12, 1, .04), tone(2700, .4, 2, .04), gap=.05))
save("startup", seq(*[tone(f, .14, 6) for f in (523, 659, 784)], tone(1047, .5, 4)))
save("reality", seq(pluck(B[0], .5, .9995) + pluck(B[0] * 2, .5), pluck(38.9, 1.0, .9995) + pluck(77.8, 1.0), gap=.1))
save("clerk", seq(tone(988, .25, 6), tone(988, .5, 5), gap=.08))
