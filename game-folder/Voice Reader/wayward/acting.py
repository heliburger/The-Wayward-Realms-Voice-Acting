"""The acting voices: one man and one woman for each race, who can sound glad, sad, tearful, angry or afraid.

They run on the graphics card, in a small helper program that only talks to this computer.
"""
import base64
import json
import logging
import os
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

log = logging.getLogger("wayward")
RATE = 24000
TALKER, CODEC = "qwen-talker-1.7b-voicedesign-Q8_0.gguf", "qwen-tokenizer-12hz-Q8_0.gguf"


HIGHEST = 2.2         # times their calm pitch; crying and shouting go up to about 1.9


def pitch_of(x, sr):
    """The middle pitch of the voice in Hz, or 0 when it can't be told."""
    n, step, size = int(.05 * sr), int(.03 * sr), 4096
    if len(x) < n:
        return 0
    f = np.lib.stride_tricks.sliding_window_view(x, n)[::step]
    f = f[np.sqrt((f ** 2).mean(1)) > .2 * np.sqrt((x ** 2).mean()) + 1e-4]
    if not len(f):
        return 0
    f = f - f.mean(1, keepdims=True)
    a = np.fft.irfft(np.abs(np.fft.rfft(f, size)) ** 2)[:, :n]
    lo, hi = sr // 450, sr // 55
    k = lo + a[:, lo:hi].argmax(1)
    good = a[np.arange(len(a)), k] > .5 * a[:, 0]
    return float(np.median(sr / k[good])) if good.sum() >= 3 else 0


def how_many(folder):
    """A function that tells how many acting voices a race and sex have, known before the voices have opened."""
    try:
        people = list(json.loads((Path(folder) / "voices" / "cast.json").read_text("utf-8"))["people"])
    except (OSError, ValueError, KeyError):
        people = []
    return lambda race, sex: len(_choices(people, race, sex))


def _choices(people, race, sex):
    me = _name(race, sex)
    return sorted(n for n in people if n == me or n.startswith(me + "-"))


class Actors:
    def __init__(self, folder, program=None):
        self.folder = Path(folder)
        self.program = str(program or self.folder / "tts-server.exe")
        self.cast = json.loads((self.folder / "voices" / "cast.json").read_text("utf-8"))
        self.ready = False
        self.server = self.url = None
        self.closing = False
        self.lock = threading.Lock()
        self.reopened = 0

    @staticmethod
    def installed(folder):
        f = Path(folder)
        return all((f / p).exists() for p in ("tts-server.exe", "voices/cast.json", "models/" + TALKER, "models/" + CODEC))

    def choices(self, race, sex):
        """The acting voices for this race and sex: usually one, none when they aren't made yet, two for the Fey."""
        return _choices(self.cast["people"], race, sex)

    def has(self, race, sex):
        return self.ready and bool(self.choices(race, sex))

    def who(self, race, sex, actor=0):
        """Everybody has a saved number, which always picks the same voice."""
        names = self.choices(race, sex)
        return names[(actor or 0) % len(names)]

    def effect(self, race, sex, actor=0):
        """A sound the program adds afterwards, such as the second low voice of a Cambion."""
        return self.cast["people"][self.who(race, sex, actor)].get("effect")

    def sounds(self, race, sex, actor=0):
        """Small sounds between sentences, such as an ork's grunts."""
        return self.cast["people"][self.who(race, sex, actor)].get("sounds")

    def start(self, patience=180, slowest=.7):
        """Opens the helper, hands it the voices and says two silent lines: one to warm up, one to time it.
        'slowest' is the most seconds of work allowed for each second of talking."""
        self._open(patience)
        who = next(iter(self.cast["people"]))
        self.make("Good morning to you.", *who.split("-")[:2], "plain", wait=120)
        t = time.monotonic()
        x, sr = self.make("The bridge is open again. You can reach the mill before dark.", *who.split("-")[:2], "plain", wait=120)
        cost = (time.monotonic() - t) / (len(x) / sr)
        if slowest and cost > slowest:
            self.close()
            raise RuntimeError(f"this computer is too slow for the acting voices ({cost:.2f})")
        self.ready = True

    def _open(self, patience):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        models = self.folder / "models"
        out = open(self.folder / "log.txt", "w")
        self.server = subprocess.Popen(
            [self.program, "--model", str(models / TALKER), "--codec", str(models / CODEC),
             "--host", "127.0.0.1", "--port", str(port), "--lang", "English"],
            stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out.close()
        _die_with_me(self.server)
        end = time.monotonic() + patience
        while True:
            try:
                urllib.request.urlopen(self.url + "/health", timeout=2).read()
                break
            except OSError:
                if self.server.poll() is not None or time.monotonic() > end or self.closing:
                    self.close()
                    raise RuntimeError("the acting voices did not open")
                time.sleep(.3)
        for name, clip in self.cast["clips"].items():
            b64 = lambda p: base64.b64encode((self.folder / "voices" / p).read_bytes()).decode()
            self._post("/v1/audio/voices", {"name": name, "ref_text": clip["text"], "spk_b64": b64(clip["spk"]),
                                            "rvq_b64": b64(clip["rvq"])})

    def revive(self):
        """After a failed line: opens the helper again if it has stopped, twice at most."""
        with self.lock:
            if self.closing or self.server.poll() is None:
                return
            self.ready = False
            self.reopened += 1
            if self.reopened > 2:
                log.error("the acting voices keep stopping, so they stay off")
                return
        try:
            self._open(60)
            self.make("Good morning to you.", *next(iter(self.cast["people"])).split("-")[:2], "plain", wait=60)
            self.ready = not self.closing
        except Exception:
            log.exception("the acting voices did not open again")

    def _post(self, path, body, wait=120):
        r = urllib.request.Request(self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=wait) as a:
            return a.read()

    def make(self, text, race, sex, mood="plain", wait=15, actor=0):
        """Returns the sound. Tries again when a take is silent or runs on far too long."""
        p = self.cast["people"][self.who(race, sex, actor)]
        clip = p.get("guides", {}).get(mood)
        feeling = p.get("moods", {}).get(mood) or self.cast["moods"].get(mood, "")
        feeling = feeling.replace("{They}", "He" if sex in ("Male", "man") else "She")
        usual, best = p.get("pitch"), None
        most = 3 + len(text) / (6 if mood == "weep" else 8)       # seconds; talking is about 14 letters a second
        for seed in (5, 6, 7):
            body = {"input": text, "voice": clip or p["plain"], "language": "English", "response_format": "pcm",
                    "seed": seed, "max_new_tokens": int(most * 12.5) + 1,
                    "instructions": f"{p['words']} {feeling}".strip()}
            x = np.frombuffer(self._post("/v1/audio/speech", body, wait), "<i2").astype(np.float32) / 32768
            if len(x) < (most - .3) * RATE and len(x) > RATE * min(.25, len(text) / 60) and np.abs(x).max() > .02:
                off = pitch_of(x, RATE) / usual if usual else 1
                if .55 < off < HIGHEST or off == 0:
                    return x, RATE
                if best is None or off < best[0]:         # it sounds like somebody else: keep the nearest one
                    best = off, x
        if best:
            return best[1], RATE
        raise ValueError("no good take")

    def close(self):
        self.closing, self.ready = True, False
        if self.server and self.server.poll() is None:
            self.server.terminate()


def _name(race, sex):
    return f"{race.lower()}-{'man' if sex in ('Male', 'man') else 'woman'}"


def _die_with_me(process):
    """Windows: the helper must never be left behind, even if the reader crashes."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job, info = k.CreateJobObjectW(None, None), Extended()
    info.basic.LimitFlags = 0x2000                  # close the helper when the reader goes
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and k.AssignProcessToJobObject(job, int(process._handle))):
        log.warning("the helper is not tied to the reader")
    _die_with_me.job = job                          # kept open on purpose
