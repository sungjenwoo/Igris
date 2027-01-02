"""Brings the parts of his voice onto the laptop, once: two Python packages and five models, about 700 MB.
A small laptop gets along without the biggest of them, his better ears: then it is about 220 MB.

They go into Igris's own data folder, never into Python itself. Each file has its fingerprint here, so a changed or broken
download is thrown away. A download that was cut off goes on where it stopped.
"""
import ctypes
import hashlib
import logging
import os
import shutil
import sys
import sysconfig
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

from .. import paths

log = logging.getLogger("igris")
FROM = os.environ.get("IGRIS_MODELS_URL", "https://github.com/k2-fsa/sherpa-onnx/releases/download/")
VERSION = "1"  # changes when the packages change

# For each Python: the two packages that belong to it. Made for 64-bit Windows.
PYTHONS = {
    "310": [("https://files.pythonhosted.org/packages/1f/3a/9859af00fbc1f2642dab899eb18a9af559cee47ef7926e1fe8fff61b7700/sherpa_onnx-1.13.8-cp310-cp310-win_amd64.whl",
             "8daac368dc1988f314a201df1dd45b62e5fb39be4f87c3ee4359c4a4f2a3f18d", 2283132), ("https://files.pythonhosted.org/packages/a3/dd/4b822569d6b96c39d1215dbae0582fd99954dcbcf0c1a13c61783feaca3f/numpy-2.2.6-cp310-cp310-win_amd64.whl",
             "f0fd6321b839904e15c46e0d257fdd101dd7f530fe03fd6359c1ea63738703f3", 12904620)],
    "311": [("https://files.pythonhosted.org/packages/a8/95/9325a66149d5a54c53161eba9ba77f8ea7068dc8f921c3d8b75174261211/sherpa_onnx-1.13.8-cp311-cp311-win_amd64.whl",
             "171e6fac715bae20e11829e8dbfc70ed990ede1b35e6332f8121b27691a002de", 2283357), ("https://files.pythonhosted.org/packages/aa/44/9fe81ae1dcc29c531843852e2874080dc441338574ccc4306b39e2ff6e59/numpy-2.3.5-cp311-cp311-win_amd64.whl",
             "a414504bef8945eae5f2d7cb7be2d4af77c5d1cb5e20b296c2c25b61dff2900c", 13078442)],
    "312": [("https://files.pythonhosted.org/packages/24/af/33e9dcaa527bbc0c2526959713626607a46da2d7b19871b7773d8607d356/sherpa_onnx-1.13.8-cp312-cp312-win_amd64.whl",
             "566e49ad3fb2aa8ceb723a52f9809aa6c2ee0a5eb3b0946c3fd2374af807a5c6", 2287856), ("https://files.pythonhosted.org/packages/2d/57/8aeaf160312f7f489dea47ab61e430b5cb051f59a98ae68b7133ce8fa06a/numpy-2.3.5-cp312-cp312-win_amd64.whl",
             "86945f2ee6d10cdfd67bcb4069c1662dd711f7e2a4343db5cecec06b87cf31aa", 12782922)],
    "313": [("https://files.pythonhosted.org/packages/52/1f/a96759b33dab99647e57f94040d678c332e0d7eb595127d1e0b4e0b9af27/sherpa_onnx-1.13.8-cp313-cp313-win_amd64.whl",
             "195455d8d6cc49f616e9d459b7d08f10a32daf2ddcbe90d4d479a8ba9aab28bf", 2288187), ("https://files.pythonhosted.org/packages/0c/88/e2eaa6cffb115b85ed7c7c87775cb8bcf0816816bc98ca8dbfa2ee33fe6e/numpy-2.3.5-cp313-cp313-win_amd64.whl",
             "00dc4e846108a382c5869e77c6ed514394bdeb3403461d25a829711041217d5b", 12779090)],
    "314": [("https://files.pythonhosted.org/packages/24/a5/100a7c200e696b2756838b0bdb83e9cf96f62e524d44d43daba0a8e9d6fe/sherpa_onnx-1.13.8-cp314-cp314-win_amd64.whl",
             "1ced230bdd02f4d50106ce5c41e5f9142b45248e67ca532c84439d0475932bb8", 2353481), ("https://files.pythonhosted.org/packages/a3/2e/235b4d96619931192c91660805e5e49242389742a7a82c27665021db690c/numpy-2.3.5-cp314-cp314-win_amd64.whl",
             "e6a0bc88393d65807d751a614207b7129a310ca4fe76a74e5c7da5fa5671417e", 12919388)],
}
# For a Python that is newer than these, or not a 64-bit one: a small Python of his own, from python.org's packages on nuget.org.
OWN = ("https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg", "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5", 14826465)
BOTH = ("https://files.pythonhosted.org/packages/94/38/64356ad97f68fffcf01fe7545407ad18a2ea86c1ffae5b0950f7fac73638/sherpa_onnx_core-1.13.8-py3-none-win_amd64.whl",
        "5579e80196d516e6dae23c8f629292ce3142ab8869925d32b94612fd86f93733", 16903581)
MODELS = [  # what it makes on the disk, what it is, file, fingerprint, bytes
    ("silero_vad.onnx", "knows speech from noise", "asr-models/silero_vad.onnx",
     "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6", 643854),
    ("sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8", "turns speech into words", "asr-models/sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2",
     "17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b", 104337827),
    ("sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01", "hears Arise", "kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2",
     "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a", 17626723),
    ("vits-piper-en_GB-alan-medium", "his voice without internet", "tts-models/vits-piper-en_GB-alan-medium.tar.bz2",
     "a48d4017da0f77668b27bed63fe6e04dd64c6397e1fadad4f460efb0ef7c9012", 67220121),
]
LAST = MODELS[-1][0]
BETTER = "better-ears"  # NVIDIA Parakeet 0.6b v2: understands people from everywhere far better, also from India, but needs 1 GB of memory
MODELS.append((BETTER, "his better ears", "asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2", "32138e576b4f074155bb3c51f3a7c242c741948b5fce2c6e670cfbf43ccd4775", 482423982))


class Stopped(Exception):
    pass


def folder():
    return paths.sub("voice")


def kind():
    """Which of PYTHONS fits: the Python that runs Igris, or else his own."""
    k = f"{sys.version_info[0]}{sys.version_info[1]}"
    return k if k in PYTHONS and sys.maxsize > 2 ** 32 and not sysconfig.get_config_var("Py_GIL_DISABLED") else "own"


def python():
    """The Python that runs the voice box."""
    return sys.executable if kind() != "own" else str(folder() / "python" / "python.exe")


def packages():
    return folder() / f"python{kind().replace('own', '313')}-{VERSION}"


def possible():
    """'' or why this computer cannot have the voice."""
    if sys.platform != "win32":
        return "my voice works only on Windows"
    if (os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE", "AMD64")).upper() != "AMD64":
        return "my voice needs 64-bit Windows with an Intel or AMD processor"
    return ""


def strong():
    """Is this laptop big enough for the better ears?"""
    if sys.platform != "win32":
        return True
    n = (ctypes.c_uint64 * 8)()  # a length and a percentage, then the memory in bytes
    ctypes.cast(n, ctypes.POINTER(ctypes.c_uint32))[0] = ctypes.sizeof(n)
    return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(n))) and n[1] > 7.0e9 and (os.cpu_count() or 1) >= 4


def missing(all_of_it=True):
    """[(where it goes, address, fingerprint, bytes)] of everything that is not there yet."""
    out = [(folder() / "python", *OWN)] if kind() == "own" and not (folder() / "python").exists() else []
    if not packages().exists():
        out += [(packages(), *row) for row in PYTHONS[kind().replace("own", "313")] + [BOTH]]
    return out + [(folder() / name, FROM + file, sha, size) for name, _, file, sha, size in MODELS if not (folder() / name).exists() and (all_of_it or name not in (LAST, BETTER)) and (name != BETTER or strong())]


def ready():
    """Can he hear and speak with what is there? The voice without internet and the better ears may still be missing."""
    return not missing(False)


def _load(url, sha, size, step, halt):
    """One file with its right fingerprint, as a path."""
    part = paths.sub("voice") / (sha[:16] + ".part")
    for left in range(5, -1, -1):
        have = part.stat().st_size if part.exists() else 0
        try:
            if have < size:
                req = urllib.request.Request(url, headers={"User-Agent": "Igris/3", **({"Range": f"bytes={have}-"} if have else {})})
                with urllib.request.urlopen(req, timeout=30) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                    have = f.tell()
                    while chunk := r.read(262144):
                        if halt.is_set():
                            raise Stopped
                        f.write(chunk)
                        have += len(chunk)
                        step(have)
            h = hashlib.sha256()
            with open(part, "rb") as f:
                while chunk := f.read(1 << 20):
                    h.update(chunk)
            if h.hexdigest() == sha:
                return part
            log.info("voice part: %s is not complete or was changed (%d of %d bytes)", url.rsplit("/", 1)[-1], part.stat().st_size, size)
            if part.stat().st_size >= size:
                part.unlink()
        except (OSError, urllib.error.URLError) as e:
            log.info("voice part: %s", e)
            if isinstance(e, urllib.error.HTTPError) and e.code == 416:
                part.unlink(missing_ok=True)
        if not left:
            raise RuntimeError("the download did not work. Please check the internet")
        for _ in range(20 - 3 * left):
            if halt.is_set():
                raise Stopped
            time.sleep(.1)


def _safe(names):
    for n in names:
        if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") or ":" in n:
            raise RuntimeError("the download has a file name I do not trust")


def _unpack(file, url, to):
    """Everything goes into a new folder first, so a half part never looks like a whole one."""
    if url.endswith(".nupkg"):
        with zipfile.ZipFile(file) as z:
            for n in z.namelist():
                if n.startswith("tools/") and not n.endswith("/") and not n.startswith(("tools/include/", "tools/libs/", "tools/Lib/site-packages/", "tools/Lib/ensurepip/", "tools/Lib/venv/")):
                    _safe([n])
                    p = to / n[6:]
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as a, open(p, "wb") as b:
                        shutil.copyfileobj(a, b)
    elif url.endswith(".whl"):
        with zipfile.ZipFile(file) as z:
            names = [n for n in z.namelist() if ".data/" not in n]
            _safe(names)
            z.extractall(to, names)
    elif url.endswith(".tar.bz2"):
        with tarfile.open(file, "r:bz2") as t:
            for m in t:  # one after another, so that the whole pack is read only once
                if not m.isfile() or "/test_wavs/" in m.name:
                    continue
                _safe([m.name])
                p = to / m.name.removeprefix("./").split("/", 1)[1]  # without the name of the outer folder
                p.parent.mkdir(parents=True, exist_ok=True)
                with t.extractfile(m) as a, open(p, "wb") as b:
                    shutil.copyfileobj(a, b)


def get(progress=lambda share: None, halt=None, all_of_it=True):
    """Fetch what is missing. progress gets 0.0 to 1.0."""
    halt, rows = halt or threading.Event(), missing(all_of_it)
    total, done, ready_ = sum(r[3] for r in rows) or 1, 0, []
    if shutil.disk_usage(folder()).free < 3 * total + 200_000_000:
        raise RuntimeError("there is not enough free space on the disk")
    try:
        for to, url, sha, size in rows:
            file = _load(url, sha, size, lambda have: progress((done + min(have, size)) / total), halt)
            done += size
            new = to.with_name(to.name + ".new")
            if url.endswith((".whl", ".tar.bz2", ".nupkg")):
                if new not in ready_:
                    shutil.rmtree(new, ignore_errors=True)
                    ready_.append(new)
                new.mkdir(exist_ok=True)
                _unpack(file, url, new)
                if url != BOTH[0] and url.endswith(".whl"):
                    continue  # the packages become one folder, together with the last of them
                os.replace(new, to)
            else:
                os.replace(file, to)
    finally:
        if not halt.is_set():
            for f in folder().glob("*.part"):
                if not any(f.name.startswith(r[2][:16]) for r in missing(all_of_it)):
                    f.unlink(missing_ok=True)
