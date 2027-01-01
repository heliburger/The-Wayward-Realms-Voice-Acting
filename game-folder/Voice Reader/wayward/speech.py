"""Makes the speech and plays it, entirely on this computer."""
import logging
import os
import queue
import re
import threading
import time
import unicodedata
import zlib
from pathlib import Path

import numpy as np

from . import scots
from .acting import Actors
from .between import Between
from .effects import dress, eq
from .womanize import womanize

log = logging.getLogger("wayward")


def tidy(text):
    """Game text to plain words."""
    text = re.sub(r"</?(b|i|u|s|color|size|sprite|link|font|mark)\b[^<>]*>", "", text, flags=re.I)
    for a, b in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u2026", "... "),
                 (" \u2014 ", ", "), ("\u2014", ", "), (" - ", ", "), (" \u2013 ", ", ")):
        text = text.replace(a, b)
    for a, b in (("\u00e6", "ae"), ("\u00c6", "Ae"), ("\u00f8", "o"), ("\u00d8", "O"), ("\u00f0", "th"), ("\u00d0", "Th"),
                 ("\u00fe", "th"), ("\u00de", "Th"), ("\u00df", "ss"), ("@", " at "), ("&", " and ")):
        text = text.replace(a, b)
    text = re.sub(r"\d[\d,]*\d(?![.\d])(?!st|nd|rd|th)", _number, text)
    text = "".join(c for c in text if ord(c) < 0x250 or 0x2010 <= ord(c) <= 0x2026)  # no emoji
    return re.sub(r"\s+", " ", text).strip()


ONES = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
fifteen sixteen seventeen eighteen nineteen""".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def spell(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    for size, word in ((1_000_000, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            rest = n % size
            return f"{spell(n // size)} {word}" + (f"{' and' if rest < 100 else ''} {spell(rest)}" if rest else "")


def _number(m):
    digits = m.group().replace(",", "")
    plain_year = len(digits) == 4 and "," not in m.group()
    return m.group() if len(digits) < 3 or len(digits) > 9 or plain_year else spell(int(digits))


def sentences(text, longest=220, first=110):
    """Short pieces, so the first words come out quickly."""
    out = []
    for s in re.split(r"(?<=[.!?])[\"')]*\s+", tidy(text)):
        while len(s) > (most := longest if out else first):
            # The first piece is shorter so the talking starts sooner.
            cut = s.rfind(",", 40, most) if "," in s[40:most] else s.rfind(" ", 40, most)
            cut = cut if cut > 0 else most - 1
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if re.search(r"[A-Za-z0-9]", s):
            # Very short pieces sound flat, so they are joined to their neighbour.
            if out and len(out[-1]) < 45 and len(out[-1]) + len(s) < 160:
                out[-1] += " " + s
            else:
                out.append(s)
    return out


def shift(audio, pitch):
    """Plays the samples faster or slower, which makes a small or a large speaker."""
    if abs(pitch - 1) < 0.005:
        return audio
    n = len(audio)
    size = (n // 4096 + 2) * 4096
    k = np.fft.rfft(audio, size)
    if pitch > 1:                       # nothing may land above the top of the range
        k[int(len(k) / pitch):] = 0
    fine = np.fft.irfft(k, size * 4) * 4
    return np.interp(np.arange(0, n - 1, pitch) * 4, np.arange(len(fine)), fine).astype(np.float32)


def hurry(x, sr, speed):
    """Shorter or longer without changing the pitch: overlapping pieces, each slid to fit the last one."""
    if abs(speed - 1) < 0.02:
        return x
    half, look = int(.016 * sr), int(.010 * sr)
    win = np.hanning(2 * half + 1)[:-1]
    x = np.concatenate([np.zeros(look), x, np.zeros(2 * half + 2 * look)]).astype(np.float64)
    count = int((len(x) - 3 * half - 2 * look) / (half * speed))
    out = np.zeros((count + 2) * half)
    at = look
    for i in range(count):
        if i:
            want = x[at + half:at + 2 * half]
            lo = max(0, int(i * half * speed))       # = middle of search minus look (x has look zeros)
            zone = x[lo:lo + half + 2 * look]
            power = np.cumsum(np.concatenate([[0], zone ** 2]))
            fit = np.correlate(zone, want, "valid") / np.sqrt(power[half:] - power[:-half] + 1e-6)
            at = lo + int(np.argmax(fit))
        out[i * half:(i + 2) * half] += x[at:at + 2 * half] * win
    return out.astype(np.float32)


def soften(x, sr, limit=.35):
    """Turns hissing S sounds down, only while they are too strong."""
    n = len(x) + sr // 10
    k, f = np.fft.rfft(x, n), np.fft.rfftfreq(n, 1 / sr)
    hiss = np.fft.irfft(k * np.clip((f - 4000) / 1000, 0, 1), n)[:len(x)]
    def level(y, seconds):
        w = np.hanning(int(seconds * sr)); return np.sqrt(np.maximum(0, np.convolve(y ** 2, w / w.sum(), "same")))
    loud = np.abs(x) > .02 * (np.abs(x).max() + 1e-9)
    usual = np.sqrt(np.mean(x[loud] ** 2)) if loud.any() else 1
    return x - hiss * (1 - np.minimum(1, limit * usual / (level(hiss, .012) + 1e-9)))


def quiet_end(x, sr, text):
    """Fades the hissy breath after the last word, which turned "go" into "goes"."""
    if re.search(r"(s|x|z|ce|se|ge|ze|[sct]h|[fkptc]|[fkpt]e|gh)\W*$", text.lower()):
        return x  # the word itself ends in a breathy sound
    n = sr // 100
    voiced = eq(x, sr, [(0, 0), (2500, 0), (4000, -40)])  # the hiss is above this
    level = np.sqrt(np.mean(voiced[:len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    if not len(level) or not level.max():
        return x
    end = (np.flatnonzero(level > .12 * level.max())[-1] + 2) * n
    fade = np.ones(len(x))
    tail = len(x) - end
    if tail > 0:
        fade[end:] = np.maximum(0, 1 - np.arange(tail) / (.04 * sr)) ** 2
    return x * fade


def trim(x, sr):
    """Takes off the silence at each end, with a tiny fade so it never clicks."""
    loud = np.flatnonzero(np.abs(x) > .01 * np.abs(x).max())
    x = x[max(0, loud[0] - int(.03 * sr)):loud[-1] + int(.08 * sr)].copy()
    n = min(int(.005 * sr), len(x) // 2)
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    x[:n] *= ramp
    x[len(x) - n:] *= ramp[::-1]
    return x


def _session(path, threads):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


class Supertonic:
    """The main voice program. Every voice is a mix of two of its ten."""

    RATE, CHUNK = 44100, 512 * 6

    def __init__(self, folder, threads):
        folder = Path(folder)
        self.length, self.words, self.steps, self.sound = (
            _session(folder / f"{n}.int8.onnx", threads)
            for n in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder"))
        self.letters = np.fromfile(folder / "unicode_indexer.bin", "<i4")
        body = np.fromfile(folder / "voice.bin", "<f4", offset=48)
        self.style = body[:10 * 50 * 256].reshape(10, 50, 256), body[10 * 50 * 256:].reshape(10, 8, 16)

    def make(self, text, voices, speed, steps=8):
        text = unicodedata.normalize("NFKD", text)
        text = re.sub(r"[\u2010-\u2015]", "-", re.sub(r"[_\[\]|/#\\<>]", " ", text))
        text = re.sub(r"\s+", " ", text).strip()
        if not re.search(r"[.!?;:,'\")]$", text):
            text += "."
        ids = [int(self.letters[ord(c)]) for c in text if ord(c) < len(self.letters)]
        ids = [int(self.letters[ord(c)]) for c in "<en>"] + [i for i in ids if i >= 0] + \
            [int(self.letters[ord(c)]) for c in "</en>"]
        ids = np.array([ids], np.int64)
        mask = np.ones((1, 1, ids.shape[1]), np.float32)
        a, b = ((0 if v[0] == "F" else 5) + int(v[1]) - 1 for v in voices)
        look, pace = ((.62 * s[a] + .38 * s[b])[None].astype(np.float32) for s in self.style)
        seconds = float(self.length.run(None, {"text_ids": ids, "style_dp": pace, "text_mask": mask})[0][0]) / speed
        words = self.words.run(None, {"text_ids": ids, "style_ttl": look, "text_mask": mask})[0]
        n = max(1, int(np.ceil(seconds * self.RATE / self.CHUNK)))
        x = np.random.default_rng(zlib.crc32(f"{text}{voices}".encode())).standard_normal((1, 144, n), np.float32)
        for k in range(steps):
            x = self.steps.run(None, {
                "noisy_latent": x, "text_emb": words, "style_ttl": look, "text_mask": mask,
                "latent_mask": np.ones((1, 1, n), np.float32),
                "current_step": np.array([k], np.float32), "total_step": np.array([steps], np.float32)})[0]
        return self.sound.run(None, {"latent": x})[0].ravel()[:int(seconds * self.RATE)], self.RATE


class British:
    """Kokoro, used for the British high elves and the Scottish dwarfs. Pushed a little so it sounds less flat."""

    def __init__(self, model, voices, threads):
        from kokoro_onnx import Kokoro
        self.kokoro = Kokoro.from_session(_session(model, threads), str(voices))
        self.scot = None
        names = [v for v in self.kokoro.get_voices() if v[:3] in ("af_", "am_", "bf_", "bm_")]
        self.middle = np.mean([self.kokoro.get_voice_style(v) for v in names], axis=0)

    def scottish(self, text):
        from phonemizer.backend import EspeakBackend
        if self.scot is None:
            self.scot = EspeakBackend("en-gb-scotland", with_stress=True, preserve_punctuation=True)
        return scots.sounds(text, lambda w: self.scot.phonemize([w], strip=True)[0])

    def make(self, text, voices, speed, accent=None):
        a, b = (self.kokoro.get_voice_style(v) for v in voices)
        style = .8 * a + .2 * b
        style[..., 128:] = self.middle[..., 128:] + 1.4 * (style[..., 128:] - self.middle[..., 128:])
        said = self.scottish(text) if accent == "Scottish" else text
        x, sr, when = self.kokoro.create_timed(said, style.astype(np.float32), speed=speed, lang="en-gb",
                                               is_phonemes=accent == "Scottish")
        if accent == "Scottish":
            x = scots.roll(x, sr, when)
        n = len(x) + sr // 5  # take out a deep rumble that can't be heard but upsets the levels
        f = np.fft.rfftfreq(n, 1 / sr)
        return np.fft.irfft(np.fft.rfft(x, n) * np.clip((f - 30) / 30, 0, 1), n)[:len(x)].astype(np.float32), sr


class Synth:
    """The acting voices when this computer has them, and the light voices for everything else."""

    between = None

    def __init__(self, folder, acting=None):
        folder = Path(folder)
        threads = max(2, min(6, (os.cpu_count() or 4) // 2))
        self.main = Supertonic(folder / "supertonic", threads)
        self.british = British(folder / "kokoro-v1.0.onnx", folder / "voices-v1.0.bin", threads)
        self.actors = Actors(acting) if acting and Actors.installed(acting) else None

    def acts(self, voice):
        """Is there an acting voice for this person right now?"""
        return bool(self.actors and voice.get("sex") and self.actors.has(voice["race"], voice["sex"]))

    def one_voice(self, voice):
        """True when there is no other voice to try for this person."""
        return self.acts(voice) and len(self.actors.choices(voice["race"], voice["sex"])) < 2

    def start_actors(self):
        """Slow the first time, so it runs beside everything else. Returns True when they can be used."""
        if self.actors:
            try:
                self.actors.start()
                return True
            except Exception:
                log.exception("the acting voices could not start, using the light ones")
                self.actors = None
        return False

    def close(self):
        if self.actors:
            self.actors.close()

    def act(self, text, voice, rate, mood):
        audio, sr = self.actors.make(text, voice["race"], voice["sex"], mood, actor=voice.get("actor", 0))
        extra = self.actors.effect(voice["race"], voice["sex"], voice.get("actor", 0))
        if extra == "Woman":                # a man's line turned into a woman's, which keeps his accent
            audio = womanize(audio, sr, 1.42 if mood == "weep" else 1.7)      # crying lifts his voice already
        size = {"Child": 1.16}.get(voice.get("age"), 1.0)          # only children sound different; old people keep the normal voice
        audio = shift(audio, size)
        speed = rate * voice.get("tempo", 1.0) / size
        audio = hurry(audio, sr, min(1.7, max(.6, speed)))
        if extra == "Cambion":
            audio = dress(audio, sr, extra)
        rms = np.sqrt(np.mean(audio[np.abs(audio) > .02] ** 2)) + 1e-9
        loud = {"excited": .115, "angry": .125, "sad": .085, "afraid": .09}.get(mood, .10)
        audio = audio * min(loud / rms, .97 / np.abs(audio).max())
        audio = trim(audio.astype(np.float32), sr)
        sounds = self.actors.sounds(voice["race"], voice["sex"], voice.get("actor", 0))
        if sounds:
            if self.between is None:
                self.between = Between(self.actors.folder / "voices")
            audio = self.between.add(audio, sr, text, (voice["race"], voice["sex"]), sounds, mood)
        return audio, sr

    def stream(self, text, voice, rate=1.0, mood="plain"):
        """The line, whole. Starting before it was finished was tried, and it sounded worse."""
        yield self.make(text, voice, rate, mood)

    def make(self, text, voice, rate=1.0, mood="plain"):
        if self.acts(voice):
            try:
                return self.act(text, voice, rate, mood)
            except Exception:
                log.exception("the acting voice missed %r, using the light one", text)
                threading.Thread(target=self.actors.revive, daemon=True).start()
        return self.light(text, voice, rate)

    def light(self, text, voice, rate=1.0):
        speed = min(2.0, max(0.5, rate * voice.get("tempo", 1.0) * voice["pace"] / voice["pitch"]))
        if "_" in voice["voices"][0]:
            fey = voice.get("race") == "Fey"  # their rough voice loses words when it is made too fast
            made = min(1.2, speed) if fey else speed
            audio, sr = self.british.make(text, voice["voices"], made,
                                           "Scottish" if voice.get("race") == "Dwarf" else None)
            audio = shift(audio, voice["pitch"])
            if fey:
                audio = hurry(quiet_end(audio, sr, text), sr, speed / made if len(text) > 25 else min(1.15, speed / made))
        else:
            # This program drops words when hurried, so it talks calmly and is sped up afterwards.
            made = min(1.10, speed)
            for _ in range(4):
                audio, sr = self.main.make(text, voice["voices"], made)
                if len(audio) and np.abs(audio).max() > .05:
                    break
                made = max(.5, made * .88)
            audio = shift(audio, voice["pitch"])
            squeeze = speed / made if len(text) > 25 else min(1.15, speed / made)  # "Aye." must not be a blip
            audio = hurry(soften(audio.astype(np.float64), sr), sr, squeeze)
        if not len(audio) or np.abs(audio).max() < .02:
            raise ValueError("no sound was made")
        return trim(dress(audio, sr, voice.get("race")), sr), sr


class Speaker:
    """One thread makes the sound ahead of time, another plays it in order."""

    IDLE = 20          # seconds of quiet before the sound card is let go

    def __init__(self, synth, play=None, on_error=None):
        self.synth, self.rate, self.volume = synth, 1.0, 1.0
        self.on_error = on_error or (lambda m: None)
        self.turn, self.left, self.asked = 0, 0, None
        self.lock = threading.Lock()
        self.card = self.card_rate = None
        self.todo, self.ready = queue.Queue(), queue.Queue(maxsize=24)
        self._play = play or self._sound_card
        self.real = play is None
        for f in (self._make_loop, self._play_loop):
            threading.Thread(target=f, daemon=True).start()

    def say(self, text, voice, interrupt=True, mood="plain", asked=None):
        """'asked' is when the game showed the words, for the note in the log."""
        if interrupt:
            self.stop()
        pieces = sentences(text)
        with self.lock:
            self.left += len(pieces)
            if interrupt:
                self.asked = asked
        for s in pieces:
            self.todo.put((self.turn, s, voice, mood))

    def stop(self):
        with self.lock:
            self.turn += 1
            self.left, self.asked = 0, None

    @property
    def talking(self):
        return self.left > 0

    def _make_loop(self):
        while True:
            turn, text, voice, mood = self.todo.get()
            if turn != self.turn:
                continue
            if self.real and self.synth.acts(voice):
                self._put(turn, None, 24000)          # the sound card gets ready while the voice is being made
            try:
                pieces = self.synth.stream(text, voice, self.rate, mood)
                for audio, sr in pieces:
                    if not self._put(turn, audio, sr):
                        break
                pieces.close()                        # an answer that is no longer wanted is not finished
            except Exception:
                log.exception("could not speak %r", text)
            self._put(turn, "end", 24000)

    def _put(self, turn, audio, sr):
        """Waits for room, but never for a line that is no longer wanted."""
        while turn == self.turn:
            try:
                self.ready.put((turn, audio, sr), timeout=.1)
                return True
            except queue.Full:
                pass
        return False

    def _play_loop(self):
        rate = 24000
        while True:
            try:
                turn, audio, sr = self.ready.get(timeout=self.IDLE)
            except queue.Empty:
                self._let_go()
                continue
            if turn != self.turn:
                continue
            try:
                if audio is None:
                    self._open_card(sr)
                elif isinstance(audio, str):
                    self._play(turn, np.zeros(int(rate * .28), np.float32), rate)
                    with self.lock:
                        if turn == self.turn:
                            self.left -= 1
                else:
                    rate = sr
                    self._play(turn, audio, sr)
            except Exception:
                log.exception("sound problem")
                self._let_go()
                self.on_error("No sound came out. Check your speakers or headphones.")

    def _open_card(self, sr):
        import sounddevice as sd
        if self.card is None or self.card_rate != sr:
            self._let_go()
            self.card, self.card_rate = sd.OutputStream(samplerate=sr, channels=1, dtype="float32"), sr
        if self.card.stopped:
            self.card.start()

    def _let_go(self):
        card, self.card = self.card, None
        if card is not None:
            try:
                card.stop()        # lets the last words finish
                card.close()
            except Exception:
                log.exception("closing the sound card")

    def _sound_card(self, turn, audio, sr):
        self._open_card(sr)
        step = sr // 20
        for i in range(0, len(audio), step):
            if turn != self.turn:
                self.card.abort()
                return
            self.card.write(np.ascontiguousarray(np.clip(audio[i:i + step] * self.volume, -1, 1).reshape(-1, 1), np.float32))
            with self.lock:
                asked, self.asked = self.asked, None
            if asked:
                log.warning("first sound %.2f s after the words", time.monotonic() - asked)
