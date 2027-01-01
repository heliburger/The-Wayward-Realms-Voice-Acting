"""Downloads the voices once and checks they arrived whole. A download that is cut off carries on where it stopped.

light()    the simpler voices, which every computer can use (0.5 GB)
acting()   the voices with feeling (2.3 GB), for computers with a good graphics card
"""
import ctypes
import hashlib
import os
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
TONIC = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
LIGHT = [
    (KOKORO + "kokoro-v1.0.onnx", "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"),
    (KOKORO + "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    (f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{TONIC}.tar.bz2", "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427"),
]
QWEN = "https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/main/"
ACTING = [
    (QWEN + "qwen-tokenizer-12hz-Q8_0.gguf", "1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94"),
    (QWEN + "qwen-talker-1.7b-voicedesign-Q8_0.gguf", "575610ab1ddcca4dca6bd9a64bcd859d93bbad8764f9cab24e1dbc0c51f62276"),
]
home = Path(__file__).resolve().parent


class Trouble(Exception):
    """Something the player can put right. The words are shown to them."""


def place(url):
    """Where the finished file lives."""
    name = url.rsplit("/", 1)[1]
    if name.endswith(".tar.bz2"):
        return home / "models" / "supertonic"
    return (home / "acting" / "models" if url.startswith(QWEN) else home / "models") / name


def missing(files):
    return [f for f in files if not place(f[0]).exists()]


def _piece(url, part, tell):
    """Adds what is still missing to the .part file."""
    have = part.stat().st_size if part.exists() else 0
    ask = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    try:
        r = urllib.request.urlopen(ask, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416:           # nothing left to fetch
            return
        raise
    with r:
        if r.status != 206:         # the site sent the whole file again
            have = 0
        total = have + int(r.headers.get("Content-Length", 0))
        if shutil.disk_usage(part.parent).free < total - have + 300_000_000:
            raise Trouble("There is not enough free space on this drive for the voices.")
        with open(part, "ab" if have else "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
                have += len(chunk)
                tell(have / max(total, have))
    if have < total:
        raise OSError("cut off")


def fetch(url, want, to, tell=lambda share: None, waits=(2, 5, 15, 30)):
    to.parent.mkdir(parents=True, exist_ok=True)
    part, tries = to.with_name(to.name + ".part"), list(waits)
    while True:
        try:
            _piece(url, part, tell)
            with open(part, "rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == want:
                    break
            part.unlink()
            problem = "The voices did not download properly."
        except OSError as e:
            if getattr(e, "errno", None) == 28:
                raise Trouble("There is not enough free space on this drive for the voices.") from e
            problem = "I could not download the voices. Check the internet."
        if not tries:
            raise Trouble(problem + " Then close me and open me again.")
        time.sleep(tries.pop(0))
    os.replace(part, to)


def unpack(archive, to):
    """Copies out only the plain files, by name, into one new folder."""
    new = to.with_name(to.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    with tarfile.open(archive) as t:
        for m in t:
            if m.isfile():
                with t.extractfile(m) as src, open(new / Path(m.name).name, "wb") as out:
                    shutil.copyfileobj(src, out)
    os.replace(new, to)
    archive.unlink()


def _get(files, tell):
    todo = missing(files)
    for i, (url, want) in enumerate(todo, 1):
        to, count = place(url), f" ({i} of {len(todo)})" if len(todo) > 1 else ""
        share = lambda s: tell(f"{int(s * 100)}%{count}")
        if url.endswith(".tar.bz2"):
            pack = to.with_name("supertonic.tar.bz2")
            fetch(url, want, pack, share)
            unpack(pack, to)
        else:
            fetch(url, want, to, share)


def light(tell=lambda words: None):
    _get(LIGHT, tell)


def acting_wanted():
    """The acting voices need a modern processor and a graphics card driver. Nobody should download them for nothing."""
    if not (home / "acting" / "voices" / "cast.json").exists():
        return False                # the player took them out
    if sys.platform != "win32":
        return True
    try:
        ctypes.WinDLL("vulkan-1.dll")
    except OSError:
        return False
    return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))       # AVX2


def engine():
    """Takes the voice engine out of its zip: the first time, and again when a new version brings a new one."""
    pack, program = home / "acting" / "engine.zip", home / "acting" / "tts-server.exe"
    if pack.exists():
        new = program.with_suffix(".new")
        with zipfile.ZipFile(pack) as z, z.open("tts-server.exe") as src, open(new, "wb") as out:
            shutil.copyfileobj(src, out)
        os.replace(new, program)
        pack.unlink()


def acting(tell=lambda words: None):
    _get(ACTING, tell)
