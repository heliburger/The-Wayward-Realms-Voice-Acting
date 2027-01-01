"""Makes Wayward-Voice-Reader.zip, the one download a player needs. Runs on any computer with Python 3.11 or newer.

python tools/make_release.py OUT.zip [FOLDER FOR DOWNLOADS]

It adds Python, its parts and BepInEx to game-folder. Each is fetched from its own home and checked first.
"""
import hashlib
import io
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEPINEX = ("https://github.com/BepInEx/BepInEx/releases/download/v5.4.23.6/BepInEx_win_x64_5.4.23.6.zip",
           "6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755")
PYTHON = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
          "cpython-3.11.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz",
          "6d08094757f2f7a0dc7bd6f64bdbd4cab2210c4ba203344cd496b1d506c0379e")
MSVC = ("msvc-runtime==14.44.35112", ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"))
HOME = "Voice Reader/"
PY = HOME + ".venv/Scripts/"            # where the add-on looks for it
UNUSED = ("Lib/site-packages/", "Lib/idlelib/", "Lib/turtledemo/", "Lib/lib2to3/", "Lib/ensurepip/", "Lib/venv/", "Lib/test/",
          "include/", "libs/", "Scripts/", "tcl/tix", "tcl/tk8.6/demos/")
# Python looks only here, never at other Python parts already on the computer.
PTH = "Lib\nDLLs\nLib\\site-packages\n..\\..\n"


def get(url, want, folder):
    f = folder / url.rsplit("/", 1)[1]
    if not f.exists():
        with urllib.request.urlopen(url, timeout=120) as r:
            f.write_bytes(r.read())
    data = f.read_bytes()
    assert hashlib.sha256(data).hexdigest() == want, f"{f.name} is not the file it should be"
    return data


def wheels(folder, *what):
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "--platform", "win_amd64",
                    "--python-version", "3.11", "--implementation", "cp", "--only-binary=:all:", "--no-deps", "-d", str(folder), *what], check=True)
    return sorted(folder.glob("*.whl"))


def main(out, cache):
    cache.mkdir(parents=True, exist_ok=True)
    files = {}

    def add(name, data):
        assert ".." not in name.split("/") and not name.startswith("/"), name
        files[name] = data
    with zipfile.ZipFile(io.BytesIO(get(*BEPINEX, cache))) as z:
        for i in z.infolist():
            if not i.is_dir() and i.filename != "changelog.txt" and not i.filename.endswith(".xml"):
                add(i.filename, z.read(i))
    with tarfile.open(fileobj=io.BytesIO(get(*PYTHON, cache))) as t:
        for m in t:
            name = m.name.removeprefix("python/")
            if m.isfile() and not name.startswith(UNUSED) and "__pycache__" not in name and not name.endswith(".pdb"):
                add(PY + name, t.extractfile(m).read())
    (cache / "wheels").mkdir(exist_ok=True)
    for w in wheels(cache / "wheels", "--require-hashes", "-r", str(ROOT / "tools/requirements.lock")):
        with zipfile.ZipFile(w) as z:
            for i in z.infolist():
                skip = ".data/" in i.filename or "/tests/" in i.filename or i.filename.startswith("joblib/test/") or i.filename.endswith((".dylib", ".lib"))
                if not i.is_dir() and not skip:
                    add(PY + "Lib/site-packages/" + i.filename, z.read(i))
    (cache / "msvc").mkdir(exist_ok=True)
    with zipfile.ZipFile(wheels(cache / "msvc", MSVC[0])[0]) as z:
        for d in MSVC[1]:
            add(PY + d, z.read(next(n for n in z.namelist() if n.endswith(".data/data/Scripts/" + d))))
    add(PY + "python311._pth", PTH.encode())
    add(HOME + ".venv/ready2.txt", b"ok\n")          # tells the add-on that the reader can be opened
    ours = [f for f in (ROOT / "game-folder").rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    for f in ours:
        add(f.relative_to(ROOT / "game-folder").as_posix(), f.read_bytes())
    for f in (ROOT / "tools/licences").iterdir():
        add(HOME + "licences/" + f.name, f.read_bytes())
    for f in ("LICENSE", "THIRD-PARTY.md"):
        add(HOME + "licences/" + f, (ROOT / f).read_bytes())
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0)), files[name], zipfile.ZIP_DEFLATED)
    print(f"{out}: {len(files)} files, {Path(out).stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "build"))
