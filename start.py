"""Starts Igris and stands behind him: restarts him after an update, and brings the old version back if a new one falls."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESTART = 42


def home() -> Path:
    if os.environ.get("IGRIS_HOME"):
        return Path(os.environ["IGRIS_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Igris"
    return Path.home() / ".igris"


def go_back() -> bool:
    """After a fresh update that does not stand, put the old program back."""
    mark, old = home() / "updated.json", home() / "program-old"
    try:
        json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not old.exists():
        return False
    for p in old.rglob("*"):
        if p.is_file():
            to = HERE / p.relative_to(old)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, to)
    mark.unlink(missing_ok=True)
    (home() / "went-back.txt").write_text("The new version did not start, so the old one was put back.", encoding="utf-8")
    return True


def main() -> int:
    home().mkdir(parents=True, exist_ok=True)
    falls, args = 0, sys.argv[1:]
    while True:
        began = time.time()
        log = home() / "igris.log"
        if log.exists() and log.stat().st_size > 2_000_000:
            os.replace(log, log.with_suffix(".old.log"))
        with open(log, "a", encoding="utf-8") as f:
            code = subprocess.call([sys.executable, "-m", "igris", *args], cwd=HERE, stdout=f, stderr=f, stdin=subprocess.DEVNULL)
        if code == 0:
            return 0
        if code == RESTART:
            falls = 0
            args = [a for a in args if a != "--no-window"] + ["--no-window"]  # the open window finds him again by itself
            continue
        falls = falls + 1 if time.time() - began < 60 else 1
        if falls == 1 and go_back():
            continue
        if falls >= 3:
            return code
        time.sleep(2)


def answers() -> bool:
    try:
        port = json.loads((home() / "run.json").read_text(encoding="utf-8"))["port"]
        with socket.create_connection(("127.0.0.1", port), 1):
            return True
    except (OSError, ValueError, KeyError):
        return False


def launch() -> int:
    """Used by Igris.bat: start him without a black window and stay only until he answers."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # detached, own group
    subprocess.Popen([str(quiet if quiet.exists() else sys.executable), str(HERE / "start.py"), *[a for a in sys.argv[1:] if a != "--launch"]],
                     cwd=HERE, creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        time.sleep(0.5)
        if answers():
            print("Igris is running. You can close this window.")
            return 0
    print("Igris did not start. The last lines of his log:\n")
    try:
        print("\n".join((home() / "igris.log").read_text(encoding="utf-8").splitlines()[-15:]))
    except OSError:
        print("There is no log yet.")
    return 1


if __name__ == "__main__":
    sys.exit(launch() if "--launch" in sys.argv else main())
