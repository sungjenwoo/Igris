"""Igris checks himself, repairs himself and updates himself."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from . import ROOT, VERSION, memory, paths

RAW = os.environ.get("IGRIS_RAW_URL", "https://raw.githubusercontent.com/sungjenwoo/igris/main")
ZIP = os.environ.get("IGRIS_ZIP_URL", "https://codeload.github.com/sungjenwoo/igris/zip/refs/heads/main")
OLD = "program-old"
HIDE = 0x08000000 if sys.platform == "win32" else 0  # no black window


def _get(url, limit=60_000_000, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Igris/1"}), timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("the download is far too big")
    return data


def digest(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def program_files(root: Path = ROOT):
    skip = {".git", "__pycache__", ".venv", "venv", ".github"}
    return sorted(p for p in root.rglob("*") if p.is_file() and not skip & set(p.relative_to(root).parts)
                  and p.suffix not in (".pyc", ".log") and p.name != "files.json")


def make_list(root: Path = ROOT):
    return {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in program_files(root)}


def look_at_files(root: Path | None = None):
    """(broken, changed): broken files are missing, empty or not readable as Python. Changed ones work, so they are left alone."""
    root, broken, changed = root or ROOT, [], []
    for name, sha in paths.read_json(root / "files.json", {}).items():
        p = root / name
        try:
            data = p.read_bytes()
            if digest(data) == sha:
                continue
            if name.endswith(".py"):
                compile(data, name, "exec")
            (changed if data.strip() else broken).append(name)
        except (OSError, SyntaxError, ValueError):
            broken.append(name)
    return broken, changed


def _online():
    try:
        _get(RAW + "/VERSION", 100, 6)
        return True
    except urllib.error.HTTPError:  # somebody answered, so the internet is there
        return True
    except OSError:
        return False


def check(mem, brain):
    """A list of {id, name, ok, text, fix}. fix is '' when Igris cannot or need not repair it himself."""
    out = []
    def add(i, name, ok, text, fix=""):
        out.append({"id": i, "name": name, "ok": ok, "text": text, "fix": "" if ok else fix})

    broken, changed = look_at_files()
    listed = (ROOT / "files.json").exists()
    add("files", "My program files", listed and not broken,
        ("Broken or missing: " + ", ".join(broken)) if broken else
        "The list of my files is missing." if not listed else
        f"All fine. {len(changed)} changed by you, and I leave those alone." if changed else "All fine.",
        "files")
    good = memory.healthy(mem.path)
    add("memory", "My memory", good, f"All fine. {len(mem.facts())} facts and {len(mem.orders())} orders." if good else "My memory file is broken.", "memory")
    newest = next((b for b in memory.backups() if memory.healthy(b)), None)
    age = (time.time() - newest.stat().st_mtime) / 3600 if newest else None
    add("backup", "Copy of my memory", age is not None and age < 36,
        f"Newest copy: {datetime.fromtimestamp(newest.stat().st_mtime):%d %b, %H:%M}." if newest else "There is no good copy yet.", "backup")
    p = paths.home() / "settings.json"
    try:
        ok = not p.exists() or isinstance(json.loads(p.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        ok = False
    add("settings", "My settings", ok, "All fine." if ok else "The settings file cannot be read.", "settings")
    free = shutil.disk_usage(paths.home()).free / 1e9
    add("disk", "Space on the disk", free > 1, f"{free:.0f} GB free." if free > 1 else f"Only {free:.1f} GB free. Please clear some space.")
    net = _online()
    add("net", "Internet", net, "Connected." if net else "I cannot reach the internet. I still remember, remind and answer simple things.")
    ready = brain.ready()
    if not ready:
        add("brain", "My brain", False, "No key yet. Say \"open brain\" and add a free one there.")
    elif net:
        bad = {b["name"]: why for b in ready if (why := brain.test(b["id"]))}
        fine = [b["name"] for b in ready if b["name"] not in bad]
        add("brain", "My brain", bool(fine), " ".join([f"{', '.join(fine)} ready."] * bool(fine) + [f"{n}: {w}." for n, w in bad.items()]))
    else:
        add("brain", "My brain", False, "It needs the internet.")
    return out


def fix_files():
    broken, _ = look_at_files()
    want = paths.read_json(ROOT / "files.json", {})
    done, failed = [], []
    for name in broken:
        try:
            data = _get(f"{RAW}/{name}")
            if digest(data) != want.get(name):
                failed.append(name)
                continue
            p = ROOT / name
            if p.exists():
                keep = paths.sub("broken-files") / f"{int(time.time())}-{p.name}"
                keep.write_bytes(p.read_bytes())
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            done.append(name)
        except OSError:
            failed.append(name)
    return done, failed


def repair(mem, brain):
    """Mend everything that is safe to mend. Returns (sentences, needs_restart, needs_yes_for_restore)."""
    said, restart, ask = [], False, False
    for c in check(mem, brain):
        if c["ok"] or not c["fix"]:
            if not c["ok"]:
                said.append(f"{c['name']}: {c['text']}")
            continue
        if c["fix"] == "files":
            done, failed = fix_files()
            if done:
                said.append(f"I replaced {len(done)} broken file{'s' * (len(done) > 1)}: {', '.join(done)}.")
                restart = True
            if failed or not done:
                said.append("I could not mend all my files. Updating me will put fresh ones in place.")
        elif c["fix"] == "backup":
            mem.backup()
            said.append("I made a fresh copy of my memory.")
        elif c["fix"] == "settings":
            p = paths.home() / "settings.json"
            p.replace(p.with_name(f"settings-broken-{int(time.time())}.json"))
            said.append("I started new settings. The broken file is kept.")
        elif c["fix"] == "memory":
            ask = True
    return said, restart, ask


# ---- updates -------------------------------------------------------------
def number(v: str):
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except ValueError:
        return ()


def newer():
    """The newer version's number, or '' when this one is the newest."""
    v = _get(RAW + "/VERSION", 100, 10).decode("ascii", "replace").strip()
    if not number(v):
        raise RuntimeError("the version number online cannot be read")
    return v if number(v) > number(VERSION) else ""


def _copy_program(src: Path, dst: Path):
    for p in program_files(src) + [src / "files.json"]:
        if p.exists():
            to = dst / p.relative_to(src)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, to)


def install():
    """Download, test, keep the old program, then put the new one in place. The caller restarts."""
    if (ROOT / ".git").exists():
        r = subprocess.run(["git", "-C", str(ROOT), "pull", "--ff-only"], capture_output=True, text=True, timeout=120, creationflags=HIDE)
        if r.returncode:
            raise RuntimeError("git could not update this folder, probably because files in it were changed. Nothing was touched")
        return
    work = paths.home() / "update"
    shutil.rmtree(work, ignore_errors=True)
    try:
        with zipfile.ZipFile(io.BytesIO(_get(ZIP, timeout=60))) as z:
            for n in z.namelist():
                if n.startswith(("/", "\\")) or ".." in Path(n).parts or ":" in n:
                    raise RuntimeError("the download has a file name I do not trust")
            z.extractall(work)
        new = next((p.parent for p in work.glob("*/VERSION")), None)
        if not new or not (new / "files.json").exists():
            raise RuntimeError("the download is not complete")
        broken, changed = look_at_files(new)
        if broken or changed:
            raise RuntimeError("some files in the download are damaged")
        env = {**os.environ, "IGRIS_HOME": str(work / "try")}
        t = subprocess.run([sys.executable, "-m", "igris", "--selftest"], cwd=new, env=env, capture_output=True, timeout=60, creationflags=HIDE)
        if t.returncode:
            raise RuntimeError("the new version did not pass its own test")
        old = paths.home() / OLD
        shutil.rmtree(old, ignore_errors=True)
        _copy_program(ROOT, old)
        paths.write_json(paths.home() / "updated.json", {"from": VERSION, "at": time.time()})
        _copy_program(new, ROOT)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":  # python -m igris.repair : write files.json before a release
    paths.write_json(ROOT / "files.json", make_list())
    print("files.json written")
