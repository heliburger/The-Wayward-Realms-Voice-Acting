"""Gives each race its own sound, on top of the voice itself."""
import numpy as np


def eq(x, sr, points):
    """points: [(Hz, decibels), ...] joined up smoothly."""
    n = len(x) + sr // 10
    f = np.fft.rfftfreq(n, 1 / sr)
    db = np.interp(np.log10(f + 1), [np.log10(p[0] + 1) for p in points], [p[1] for p in points])
    return np.fft.irfft(np.fft.rfft(x, n) * 10 ** (db / 20), n)[:len(x)]


def at(x, where):
    return np.interp(where, np.arange(len(x)), x, left=0, right=0)


def layer(x, sr, ratio, window=0.045):
    """A copy at another pitch but the same length: two crossfaded sliding reads."""
    t, w = np.arange(len(x)), window * sr
    phase = (t * (1 - ratio) / w) % 1
    out = 0
    for p in (phase, (phase + .5) % 1):
        out = out + at(x, t - p * w) * np.sin(np.pi * p) ** 2
    return out


def growl(x, sr, amount, rate=38):
    rng = np.random.default_rng(1)
    t = np.arange(len(x))
    knots = np.arange(0, len(x) + sr // 60, sr // 60)
    wobble = np.interp(t, knots, rng.normal(0, 1, len(knots)))
    phase = 2 * np.pi * np.cumsum(rate * (1 + .18 * wobble)) / sr
    rough = x * (1 - amount + amount * (.5 + .5 * np.sin(phase)))
    peak = np.abs(rough).max() + 1e-9
    return np.tanh(rough / peak * (1 + 3 * amount)) * peak


def room(x, sr, seconds, mix, bright=0.0):
    """A soft echo."""
    n = int(seconds * sr)
    hit = np.random.default_rng(2).normal(0, 1, n) * np.exp(-5 * np.arange(n) / n)
    hit = eq(hit, sr, [(0, -20), (300, 0), (2500, 0), (9000, -12 + bright)])
    hit /= np.sqrt((hit ** 2).sum())
    size = len(x) + n
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(hit, size), size)
    return np.concatenate([x, np.zeros(n)]) + mix * wet


def smoky(x, sr, much):
    """A dark, husky warmth made from the voice's own low notes. Added breath or flutter sounds like static."""
    low = eq(x, sr, [(0, 0), (400, 0), (800, -40)])
    add = np.tanh(3 * low / (np.abs(low).max() + 1e-9) + .3)
    add = eq(add - add.mean(), sr, [(0, -60), (150, -30), (400, 0), (1800, 0), (3000, -12), (6000, -40)])
    return x + much * add * np.sqrt(np.mean(low ** 2) / (np.mean(add ** 2) + 1e-12))


def elf(x, sr):
    return room(eq(x, sr, [(0, 1), (200, 2), (3000, 0), (8000, -1)]), sr, .5, .06, -2)


def dwarf(x, sr):
    return eq(x, sr, [(0, 2), (180, 4), (600, 2), (2500, 2), (8000, -2)])


def ork(x, sr):
    return eq(x, sr, [(0, 2), (180, 4), (600, 2), (2500, 2), (8000, -2)])


def ogre(x, sr):
    return room(eq(x + .15 * layer(x, sr, .5), sr, [(0, 3), (150, 4), (700, 0), (2500, 4), (8000, 0)]), sr, .3, .08, -4)


def goblin(x, sr):
    return eq(growl(x, sr, .10, 75), sr, [(0, -12), (250, -5), (1200, 2), (3500, 2), (8000, 0)])


def cambion(x, sr):
    return room(x + .32 * eq(layer(x, sr, .67), sr, [(0, 0), (1500, 0), (5000, -10)]), sr, .4, .10, -4)


def fey(x, sr):
    return room(eq(smoky(x, sr, .3), sr, [(0, 1), (180, 3), (700, 0), (2800, 2), (8000, -2)]), sr, .3, .05, -4)


EFFECTS = {"Elf": elf, "Dwarf": dwarf, "Ork": ork, "Ogre": ogre, "Goblin": goblin, "Cambion": cambion, "Fey": fey}


def dress(audio, sr, race):
    """Adds the race's sound, then makes every race equally loud."""
    x = np.asarray(audio, np.float64)
    if race in EFFECTS:
        x = EFFECTS[race](x, sr)
    loud = np.abs(x) > .02 * (np.abs(x).max() + 1e-9)
    x = x * (.085 / (np.sqrt(np.mean(x[loud] ** 2)) + 1e-9)) if loud.any() else x
    return (np.tanh(x * 1.1) / 1.1).astype(np.float32)
