"""Small sounds between sentences, such as an ork's grunt or sharp breath in. A random few, never over the words."""
import logging
import random
import re
import wave

import numpy as np

log = logging.getLogger("wayward")


def load(path, sr):
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (sr, 1, 2):
            raise ValueError(f"{path}: wrong kind of sound file")
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768


def pauses(x, sr, text):
    """Where a new sentence starts inside the piece: the quiet spots that fit the full stops in the words."""
    breaks = [m.end() / len(text) for m in re.finditer(r"[.!?][\"')]*\s+(?=\S)", text)]
    n = sr // 100
    level = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], level < .06 * level.max(), [0]])))
    quiet = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= 12 and a > 0 and b < len(level)]
    spots = set()
    for f in breaks:
        near = [q for q in quiet if abs(q[1] / len(level) - f) < .15]
        if near:
            spots.add((max(near, key=lambda q: q[1] - q[0])[1] - 3) * n)        # just before the words start again
    return sorted(spots)


class Between:
    """At most one sound before each sentence. How often changes from moment to moment, around the chosen amount."""

    def __init__(self, folder, seed=None):
        self.folder, self.random = folder, random.Random(seed)
        self.last, self.busy, self.clips = {}, {}, {}

    def _clip(self, who, kind, names, sr):
        last = self.last.get((who, kind))
        name = self.random.choice([n for n in names if n != last] or names)
        self.last[who, kind] = name
        if name not in self.clips:
            self.clips[name] = load(self.folder / name, sr)
        x, r = self.clips[name], self.random
        x = np.interp(np.arange(0, len(x) - 1, r.uniform(.96, 1.04)), np.arange(len(x)), x)     # a little higher or lower
        return x * 10 ** (r.uniform(-1.5, 1.5) / 20)

    def _pick(self, who, sounds, mood):
        """Which sound comes now, if any."""
        r = self.random
        if who not in self.busy or r.random() < .5:
            self.busy[who] = r.uniform(.6, 1.4)           # some stretches are quiet, others busier
        chance = {k: s["per_line"] * self.busy[who] for k, s in sounds.items() if s["clips"] and mood not in s.get("skip", ())}
        most = max(1, sum(chance.values()) / .95)
        at = r.random()
        for kind, c in chance.items():
            at -= c / most
            if at < 0:
                return kind

    def _sound(self, sr, who, sounds, mood, loud):
        """One sound and the quiet after it, or nothing."""
        kind = self._pick(who, sounds, mood)
        if not kind:
            return np.zeros(0)
        x = self._clip(who, kind, sounds[kind]["clips"], sr) * loud / .10                # the clips fit speech this loud
        rest = 0 if kind == "grunt" else self.random.uniform(.07, .16)                   # a grunt runs into the words
        return np.concatenate([np.clip(x, -.97, .97), np.zeros(int(rest * sr))])

    def add(self, audio, sr, text, who, sounds, mood="plain"):
        """The spoken piece, with sounds in front of its sentences."""
        try:
            loud = np.sqrt(np.mean(audio[np.abs(audio) > .02] ** 2))
            at = [0] + pauses(audio, sr, text)
            parts = []
            for a, b in zip(at, at[1:] + [len(audio)]):
                parts += [self._sound(sr, who, sounds, mood, loud), audio[a:b]]
            return np.concatenate(parts).astype(np.float32)
        except Exception:                       # the words matter more than the grunts
            log.exception("could not add the small sounds")
            return audio
